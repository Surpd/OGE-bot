"""Opt-in measurement with PostgreSQL, actual rendering, and synthetic Telegram."""

import os
from dataclasses import dataclass
from time import perf_counter

import pytest
from aiogram import Bot
from aiogram.types import BufferedInputFile
from test_inline_dispatcher_postgres import TelegramSession
from test_navigation_postgres import navigation_pool as navigation_pool
from test_progress_visual_route import progress_settings, seed_progress
from test_visual_delivery import source

from app.bot import card_media, progress_image
from app.config import test_settings as current_settings
from app.persistence.repository import PostgresRepository

__all__ = ["navigation_pool"]


@dataclass
class Timing:
    data: float = 0.0
    png: float = 0.0
    telegram: float = 0.0
    total: float = 0.0
    renders: int = 0
    uploads: int = 0


@pytest.mark.skipif(
    os.getenv("RUN_CARD_BENCHMARK") != "1", reason="opt-in card delivery benchmark",
)
async def test_measure_progress_card_paths(navigation_pool, monkeypatch):
    repository = PostgresRepository(navigation_pool)
    await seed_progress(repository)
    timing = Timing()
    load = progress_image.load_progress_page
    render = progress_image.render_progress_image

    async def load_timed(repository, user_id, page):
        started = perf_counter()
        try:
            return await load(repository, user_id, page)
        finally:
            timing.data += perf_counter() - started

    def render_timed(insights):
        started = perf_counter()
        timing.renders += 1
        try:
            return render(insights)
        finally:
            timing.png += perf_counter() - started

    class TimedTransport(TelegramSession):
        async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109
            started = perf_counter()
            try:
                assert method.__api_method__ == "sendPhoto"
                timing.uploads += isinstance(method.photo, BufferedInputFile)
                return await super().make_request(bot, method, timeout)
            finally:
                timing.telegram += perf_counter() - started

    async def measure(label, expected, *, restart=False, changed=False):
        nonlocal timing, repository
        if restart:
            repository = PostgresRepository(navigation_pool)
            monkeypatch.setattr(card_media, "png_cache", card_media.PngCache())
            card_media._artwork_version.cache_clear()
        if changed:
            assert await navigation_pool.execute(
                """UPDATE issued_problems
                   SET outcome='solution_viewed', solution_viewed_at=issued_at
                   WHERE outcome='skipped'""",
            ) == "UPDATE 1"
        timing = Timing()
        transport = TimedTransport()
        async with Bot("123456:TEST", session=transport) as bot:
            started = perf_counter()
            assert await progress_image.send_progress_image(source(bot), repository, 42)
            timing.total = perf_counter() - started
        assert len(transport.calls) == 1
        assert timing.renders == timing.uploads == expected
        if expected == 0:
            assert transport.calls[0].photo == "photo-100"
        milliseconds = [value * 1000 for value in
                        (timing.data, timing.png, timing.telegram, timing.total)]
        print("|", label, "|", " | ".join(f"{value:.3f}" for value in milliseconds),
              f"| {timing.renders} | {timing.uploads} |")

    monkeypatch.setattr(progress_image, "load_progress_page", load_timed)
    monkeypatch.setattr(progress_image, "render_progress_image", render_timed)
    monkeypatch.setattr(card_media, "png_cache", card_media.PngCache())
    card_media._artwork_version.cache_clear()
    version = await navigation_pool.fetchval("SHOW server_version")
    print(f"PostgreSQL {version}, synthetic Telegram")
    print("| Scenario | Data ms | PNG ms | Telegram ms | Total ms | Renders | Uploads |")
    token = current_settings.set(progress_settings())
    try:
        await measure("First open", 1)
        await measure("Unchanged repeat", 0)
        await measure("Empty process PNG cache", 0, restart=True)
        await measure("Changed data", 1, changed=True)
    finally:
        current_settings.reset(token)
