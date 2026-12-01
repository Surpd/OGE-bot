"""Runtime cache and bounded, low-priority render worker for learner cards."""

import asyncio
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from app.bot.bop_v3.layout import render
from app.bot.bop_v3.priority import prefer_learning
from app.bot.bop_v3.raster import layers
from app.bot.bop_v3.scene import Scene, project
from app.bot.bop_v3.tokens import ASSETS, WIDTH
from app.bot.card_media import PngCache, RenderPng
from app.bot.visual_models import VisualCard

STATIC = ASSETS / "cards"
STATIC_SCREENS = frozenset({
    "welcome", "menu", "trainings", "numbers", "part2", "stories", "types", "progress_numbers",
    "written_result",
})
DESIGN_VERSION = "arc-v3.1"
logger = logging.getLogger("uvicorn.error.bop_v3")
png_cache = PngCache(max_bytes=8 * 1024 * 1024, cancel_unused=True)
static_cache = PngCache(max_bytes=0)
measurements: ContextVar[list[dict[str, object]] | None] = ContextVar(
    "bop_v3_measurements", default=None,
)


class RenderBusy(ValueError):
    pass


def _background_priority() -> None:
    if hasattr(os, "setpriority"):
        try:
            os.setpriority(os.PRIO_PROCESS, 0, 5)
        except OSError:
            logger.info("bop_v3_priority_unavailable")


class RenderQueue:
    def __init__(self, capacity: int = 10, timeout: float = 14) -> None:
        self.capacity = capacity
        self.timeout = timeout
        self.admitted = 0
        self.slot = asyncio.Semaphore(1)
        self.worker = ThreadPoolExecutor(max_workers=1, initializer=_background_priority,
                                         thread_name_prefix="bop-v3")

    async def render(self, scene: Scene) -> bytes:
        sample: dict[str, object] = {}
        if (trace := measurements.get()) is not None:
            trace.append(sample)
        if self.admitted >= self.capacity:
            sample["outcome"] = "queue_full"
            logger.info("bop_v3_dropped reason=queue_full")
            raise RenderBusy("Learner card queue is full")
        self.admitted += 1
        queued = perf_counter()
        acquired = False
        try:
            try:
                async with asyncio.timeout(self.timeout):
                    await self.slot.acquire()
                    acquired = True
                    await prefer_learning()
            except TimeoutError:
                sample["outcome"] = "queue_timeout"
                logger.info("bop_v3_dropped reason=queue_deadline")
                raise RenderBusy("Learner card queue deadline") from None
        except BaseException:
            sample.setdefault("outcome", "cancelled")
            if acquired:
                self.slot.release()
            self.admitted -= 1
            raise
        started = perf_counter()
        job = asyncio.get_running_loop().run_in_executor(self.worker, render, scene)

        def release(finished: asyncio.Future[bytes]) -> None:
            self.admitted -= 1
            self.slot.release()
            if not finished.cancelled():
                error = finished.exception()
                sample.update(
                    queue_ms=(started - queued) * 1000,
                    render_ms=(perf_counter() - started) * 1000,
                    outcome=type(error).__name__ if error else "png",
                    png_bytes=0 if error else len(finished.result()),
                )
                logger.info(
                    "bop_v3_render queue_ms=%.2f render_ms=%.2f outcome=%s png_bytes=%d "
                    "decoded_cache_bytes=%d png_cache_bytes=%d",
                    (started - queued) * 1000, (perf_counter() - started) * 1000,
                    type(error).__name__ if error else "png",
                    0 if error else len(finished.result()), layers.bytes, png_cache.size_bytes,
                )

        job.add_done_callback(release)
        return await asyncio.shield(job)


@cache
def render_queue() -> RenderQueue:
    return RenderQueue()


def is_static(card: VisualCard) -> bool:
    return card.screen in STATIC_SCREENS and (
        not card.personalized or card.screen in {"menu", "welcome"}
    )


def static_variants(card: VisualCard) -> tuple[VisualCard, ...]:
    if (card.screen == "menu" and not card.personalized and card.voice
            and card.voice.id == "BOP-120"):
        return card, replace(card, pose="coffee-right", voice=None)
    poses = {"welcome": "coffee-left", "numbers": "coffee-left", "trainings": "coffee-right"}
    if (pose := poses.get(card.screen)) and not card.personalized and card.pose is None:
        return card, replace(card, pose=pose)
    return (card,)


def scene_hash(scene: Scene) -> str:
    payload = json.dumps(asdict(scene), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def static_path(card: VisualCard, scene: Scene) -> Path:
    return STATIC / f"{card.screen.replace('_', '-')}-{scene_hash(scene)[:24]}.png"


@cache
def style_hash() -> bytes:
    fingerprint = sha256(f"{DESIGN_VERSION}:{WIDTH}".encode())
    sources = [
        *Path(__file__).parent.glob("*.py"),
        *ASSETS.joinpath("layers").glob("*.png"),
        *ASSETS.joinpath("fonts").glob("*.ttf"),
        *ASSETS.with_name("bop").glob("*.png"),
    ]
    for path in sorted(sources):
        fingerprint.update(path.name.encode())
        fingerprint.update(sha256(path.read_bytes()).digest())
    return fingerprint.digest()


def prepare(card: VisualCard, owner: int | None) -> tuple[str, RenderPng, PngCache]:
    scene = project(card)
    if is_static(card):
        path = static_path(card, scene)

        def read() -> bytes:
            try:
                return path.read_bytes()
            except FileNotFoundError as error:
                raise ValueError(f"V3 packaged image missing: {path.name}") from error

        # Exact byte identity separates images across builds. Statics use a manifest of
        # packed hashes so a cache lookup does not read the PNG.
        key = sha256(style_hash() + packed_hashes().get(path.name, path.name).encode()).hexdigest()
        return key, read, static_cache

    async def create() -> bytes:
        return await render_queue().render(scene)

    key = sha256(style_hash() + f"{owner}:{scene_hash(scene)}".encode()).hexdigest()
    return key, create, png_cache


@cache
def packed_hashes() -> dict[str, str]:
    return dict(json.loads((STATIC / "manifest.json").read_text()))
