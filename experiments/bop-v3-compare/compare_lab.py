"""Opt-in benchmark application over the existing real webhook and PostgreSQL lab."""

import asyncio
import os
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from components import HERE, LINKED_ASSETS, catalogue, progress_card, result_card
from raster import Engine
from runtime import SAMPLES, html_document
from scene import editorial, summary_card

from app.bot import progress_image
from app.bot.visual_models import VisualEntry

METHOD = os.environ["BOP_COMPARE"]
os.environ["BOP_MODE"] = "lazy" if METHOD == "chromium" else "baseline"
if METHOD == "control":
    os.environ["OGE_VISUAL_LEARNER_ENABLED"] = "false"

import lab  # noqa: E402

app = lab.app
width = int(os.environ.get("BOP_WIDTH", 1000))
renderer = lab.renderer
native = Engine(METHOD, width) if METHOD in {"svg", "layers"} else None
limit = asyncio.Semaphore(int(os.environ.get("BOP_SLOTS", 1)))
capacity = int(os.environ.get("BOP_CAPACITY", 3))
admitted = 0


async def render_native(markup):
    global admitted
    start = perf_counter()
    sample = {"queue_ms": 0.0}
    if (trace := SAMPLES.get()) is not None:
        trace.append(sample)
    if admitted >= capacity:
        sample["outcome"] = "queue_full"
        raise RuntimeError("Renderer queue full")
    admitted += 1
    try:
        try:
            async with asyncio.timeout(float(os.environ.get("BOP_QUEUE_TIMEOUT", 12))):
                await limit.acquire()
        except TimeoutError:
            sample.update(outcome="queue_timeout", queue_ms=(perf_counter()-start)*1000)
            raise RuntimeError("Renderer queue timeout") from None
        try:
            sample["queue_ms"] = (perf_counter()-start)*1000
            png, profile = await asyncio.to_thread(native.render, markup)
            sample.update(profile, outcome="png", renderer=METHOD)
            return png
        except Exception:
            sample["outcome"] = "error"
            raise
        finally:
            limit.release()
    finally:
        admitted -= 1


def backend(card):
    token = LINKED_ASSETS.set(True)
    try:
        data = lab.PROGRESS.get()
        if card.screen == "numbers" and card.v3:
            markup = catalogue(card)
        elif card.screen == "number_progress" and card.v3 and data:
            markup = progress_card(card, *data)
        elif card.screen == "training_result" and card.breakdown is not None:
            markup = result_card(card)
        elif card.screen in {"menu", "progress_summary", "progress_journal"}:
            markup = editorial(card)
        else:
            return None
    finally:
        LINKED_ASSETS.reset(token)

    html = html_document(markup)
    markup_key = sha256(html.encode()).hexdigest()
    static = card.screen == "numbers"
    key = sha256(f"compare-v1:{METHOD}:{width}:{markup_key}".encode()).hexdigest()

    async def render():
        if static:
            return await asyncio.to_thread((lab.STATIC / f"{markup_key}.png").read_bytes)
        if renderer is not None:
            try:
                return await renderer.render(html)
            except TimeoutError as error:
                raise RuntimeError("Browser render deadline") from error
        return await render_native(markup)

    return key, render, lab.cache


async def overview(message, repository, user_id, page="summary", *, edit_existing=False,
                   viewer=None):
    if METHOD == "control":
        return False
    insights = await progress_image.load_progress_page(repository, user_id, page)
    totals = insights["total"]
    metrics = tuple((str(totals.get(key, 0)), label) for key, label in (
        ("correct", "Верно"), ("answered_tasks", "С ответом"), ("issued", "Выдано")
    ))
    count = 25 if "written" in insights else 19
    entries = [
        VisualEntry(
            f"Задание №{number}", index=str(number), detail=rate,
            value=f"{correct}/{answered}", tone="good" if enough else "neutral",
        ) for number, correct, answered, rate, enough
        in progress_image.dashboard_tile_values(insights, count)
    ]
    card = summary_card(metrics, entries)
    markup = progress_image.progress_image_keyboard(insights)
    return await lab.visual_delivery.try_send_visual(
        message, repository, card, markup, user_id_override=user_id,
        edit_existing=edit_existing, edit_progress=edit_existing,
    ) is not None


async def learner_visual(message, repository, card, *args, **kwargs):
    if card.screen == "progress_summary":
        # The optional experiment extension uses the established progress feature flag.
        lab.visual_delivery._SCREEN_FLAGS.setdefault(
            "progress_summary", "oge_visual_number_progress_enabled",
        )
        lab.visual_delivery._LEARNER_SCREENS |= {"progress_summary"}
    if card.screen in {"menu", "progress_journal", "training_result"}:
        card = replace(card, v3=True)
    return await lab.original_delivery(message, repository, card, *args, **kwargs)


if METHOD in {"chromium", "svg", "layers"}:
    lab.progress._number_card = lab.progress_builder
    lab.adaptive.area_card = lab.v3_areas
    lab.menu.number_card = lambda **kwargs: lab.original_numbers(**(kwargs | {"v3": True}))
    lab.visual_delivery.try_send_visual = learner_visual
    lab.scenario_training.try_send_visual = learner_visual
    lab.visual_delivery.card_backend = backend
    progress_image.send_progress_image = overview
elif METHOD == "control":
    progress_image.send_progress_image = overview


@app.get("/lab/engine")
async def engine_configuration():
    return {
        "engine": METHOD, "width": width, "slots": int(os.environ.get("BOP_SLOTS", 1)),
        "capacity": capacity, "fonts": [str(HERE / "fonts" / f"{name}.ttf")
                                        for name in ("Oswald", "Onest")],
        "layers": Path("/opt/bop/layers").is_dir(),
    }
