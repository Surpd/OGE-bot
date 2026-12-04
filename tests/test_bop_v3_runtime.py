"""Protect the production scene projection, static route and render admission."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from io import BytesIO
from threading import Event

import pytest
from aiogram.types import Chat, Message, Update, User
from PIL import Image

from app.bot.bop_v3 import service, visits
from app.bot.bop_v3.layout import render, wrap
from app.bot.bop_v3.scene import Bands, Grid, ProgressSummary, project
from app.bot.menu import main_menu_card
from app.bot.progress import _number_card
from app.bot.progress_image import overview_card
from app.bot.result_cards import result_card
from app.bot.visual_delivery import v3_enabled, visual_enabled
from app.config import Settings
from app.config import test_settings as current_settings

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    ("all_users", "allowlist", "expected"),
    [
        (False, "", (False, False)),
        (False, "41", (True, False)),
        (False, "41,broken", (False, False)),
        (True, "", (True, True)),
        (True, "41", (True, True)),
    ],
)
async def test_v3_public_rollout_and_optional_pilot(all_users, allowlist, expected):
    token = current_settings.set(Settings(
        _env_file=None, oge_visual_v3_all_users=all_users,
        oge_visual_v3_user_ids=allowlist, oge_visual_companion_only=False,
        oge_visual_part2_enabled=False, oge_visual_v3_disabled_screens="progress_summary",
    ))
    try:
        assert visits.audience_enabled() == any(expected)
        for user_id, allowed in zip((41, 987654), expected, strict=True):
            message = Message(
                message_id=1, date=datetime.now(UTC), chat=Chat(id=user_id, type="private"),
                from_user=User(id=user_id, first_name="Тест", is_bot=False), text="/start",
            )
            assert v3_enabled("menu", message) is allowed
            assert not v3_enabled("progress_summary", message)
            assert not v3_enabled("unknown_screen", message)
            assert not visual_enabled("part2", message)
            group = message.model_copy(update={"chat": Chat(id=-100, type="supergroup")})
            assert not v3_enabled("menu", group)
            with visits.track(Update(update_id=1, message=group), bot_id=10):
                assert visits._current.get() is None
        assert not visits.enabled("menu", None)
        assert not visits.enabled("menu", 0)
    finally:
        current_settings.reset(token)


async def test_public_rollout_respects_companion_only():
    token = current_settings.set(Settings(
        _env_file=None, oge_visual_v3_all_users=True, oge_visual_companion_only=True,
    ))
    try:
        assert not visits.audience_enabled()
        assert not visits.enabled("menu", 41)
    finally:
        current_settings.reset(token)


async def test_progress_grid_keeps_written_counters_and_missing_data_separate():
    model = overview_card({
        "total": {"correct": 5, "answered_tasks": 6, "skipped": 1},
        "numbers": {6: {"correct": 5, "answered_tasks": 6}},
        "written": {21: {"first_full": 1, "first_graded": 3, "first_points": 4}},
    })
    for name in ("bars", "marks", "map"):
        scene = project(model, grid_style=name)
        grid = next(block for block in scene.blocks if isinstance(block, Grid))
        assert grid.tiles[5].correct == 5
        assert grid.tiles[19].answered == 0
        assert (grid.tiles[20].correct, grid.tiles[20].answered) == (1, 3)
        assert not grid.tiles[20].enough
        with Image.open(BytesIO(render(scene))) as image:
            assert image.width == 1000 and image.height < 2100
            image.verify()


async def test_text_wrap_and_outcome_partitions_preserve_visible_content():
    long = "Сравнениеугловмногоугольниковсдополнительнымипостроениями"
    assert wrap("Верно\nПродолжаем?", 180, 15, 500, False) == ["Верно", "Продолжаем?"]
    assert "".join(wrap(long, 48, 15, 500, False)) == long
    model = result_card("Тренировка завершена", 5, 2, 1, 1)
    scene = project(model)
    band = next(block for block in scene.blocks if isinstance(block, Bands))
    assert tuple(value for _, value, _ in band.values) == (1, 1, 2, 1)
    number = project(_number_card({"numbers": {18: {"answered_tasks": 0}}}, 18))
    summary = next(block for block in number.blocks if isinstance(block, ProgressSummary))
    assert (summary.score.correct, summary.score.total) == (0, 0)
    assert summary.independent is None


async def test_packed_menu_reads_no_worker_and_dynamic_key_uses_only_visible_data(monkeypatch):
    def never():
        pytest.fail("A packaged card must not enter the render queue")

    monkeypatch.setattr(service, "render_queue", never)
    key, read, cache = service.prepare(main_menu_card(), 79)
    assert len(key) == 64 and cache is service.static_cache
    assert (await cache.get(key, read)).startswith(b"\x89PNG\r\n\x1a\n")
    card = result_card("Тренировка завершена", 5, 2, 1, 1, result_id="old")
    new_key, _, _ = service.prepare(card, 79)
    assert service.prepare(replace(card, result_id="new"), 79)[0] == new_key
    assert service.prepare(card, 80)[0] != new_key


async def test_queue_rejects_excess_and_keeps_single_worker_after_cancellation(monkeypatch):
    entered = Event()
    release = Event()

    def blocked(scene):
        entered.set()
        if not release.wait(5):
            raise TimeoutError("Test did not release render worker")
        return b"PNG"

    monkeypatch.setattr(service, "render", blocked)
    queue = service.RenderQueue(capacity=1)
    scene = project(main_menu_card())
    old = asyncio.create_task(queue.render(scene))
    try:
        assert await asyncio.to_thread(entered.wait, 2)
        old.cancel()
        with pytest.raises(asyncio.CancelledError):
            await old
        with pytest.raises(service.RenderBusy, match="full"):
            await queue.render(scene)
    finally:
        release.set()
        queue.worker.shutdown()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert not queue.admitted


@pytest.mark.parametrize("all_users", [False, True])
async def test_new_navigation_cancels_waiter_without_cancelling_shared_png(all_users):
    settings = current_settings.set(Settings(
        _env_file=None, oge_visual_v3_all_users=all_users,
        oge_visual_v3_user_ids="" if all_users else "41",
    ))
    cache = service.PngCache(max_bytes=8 * 1024, cancel_unused=True)
    ready = asyncio.Event()
    entered = asyncio.Event()
    expected = b"\x89PNG\r\n\x1a\n"
    renders = 0

    async def create():
        nonlocal renders
        renders += 1
        entered.set()
        await ready.wait()
        return expected

    def update(n):
        return Update(update_id=n, message=Message(
            message_id=n, date=datetime.now(UTC), chat=Chat(id=41, type="private"),
            from_user=User(id=41, first_name="Тест", is_bot=False), text="/start",
        ))

    async def predecessor():
        with visits.track(update(1), bot_id=10):
            return await visits.wait_png(cache.get("same", create))

    try:
        before = asyncio.create_task(predecessor())
        done, _ = await asyncio.wait(
            (before, asyncio.create_task(entered.wait())), timeout=3,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if before in done:
            before.result()
        assert entered.is_set()
        same = asyncio.create_task(cache.get("same", create))
        await asyncio.sleep(0)
        with visits.track(update(2), bot_id=10):
            visits.ensure_current()
        with pytest.raises(visits.StaleView):
            await before
        ready.set()
        assert await same == expected
        assert renders == 1
    finally:
        current_settings.reset(settings)


@pytest.mark.parametrize("all_users", [False, True])
async def test_learning_scope_defers_optional_queue_until_the_answer_finishes(all_users):
    from app.bot.bop_v3 import priority

    token = current_settings.set(Settings(
        _env_file=None, oge_visual_v3_all_users=all_users,
        oge_visual_v3_user_ids="" if all_users else "41",
    ))
    response = Update(update_id=88, message=Message(
        message_id=88, date=datetime.now(UTC), chat=Chat(id=41, type="private"),
        from_user=User(id=41, first_name="Тест", is_bot=False), text="42",
    ))
    entered = asyncio.Event()
    release = asyncio.Event()

    async def accept_answer():
        with priority.observe(response):
            entered.set()
            await release.wait()

    try:
        lesson = asyncio.create_task(accept_answer())
        await entered.wait()
        optional = asyncio.create_task(priority.prefer_learning())
        await asyncio.sleep(0)
        assert not optional.done()
        release.set()
        await asyncio.wait_for(optional, 2)
        await lesson
    finally:
        current_settings.reset(token)
