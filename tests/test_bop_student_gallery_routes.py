"""Dispatch synthetic student clicks and verify the actual media payloads."""

import json
import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    Chat,
    Message,
    MessageEntity,
    Update,
    User,
)
from test_inline_dispatcher_postgres import TelegramSession
from test_navigation_postgres import navigation_pool as navigation_pool

from app.bot.router import build_router
from app.config import Settings, get_settings, test_settings
from app.persistence.part2_bank import import_bank
from app.persistence.repository import PostgresRepository
from app.persistence.scenario_repository import ScenarioPostgresRepository

USER_ID = 42


async def capture_routes(repository, scenario_repository=None, *, layered=False):
    class CaptureTelegram(TelegramSession):
        def __init__(self):
            super().__init__()
            self.latest = None
            self.response = None
            self.media = {}

        async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109
            result = await super().make_request(bot, method, timeout)
            if isinstance(result, Message):
                api = method.__api_method__
                photo = (
                    method.photo if api == "sendPhoto"
                    else getattr(getattr(method, "media", None), "media", None)
                )
                if isinstance(photo, BufferedInputFile):
                    data = photo.data
                    file_id = "asset-" + sha256(data).hexdigest()
                    self.media[file_id] = data
                else:
                    data = self.media.get(photo)
                    file_id = photo
                if data and result.photo:
                    # Telegram IDs name media bytes, even when editMessageMedia reuses an ID.
                    sizes = [size.model_copy(update={"file_id": file_id}) for size in result.photo]
                    result = result.model_copy(update={"photo": sizes}).as_(bot)
                    self.messages[result.message_id] = result
                self.latest = result
                self.response = (api, data, result)
            return result

    transport = CaptureTelegram()
    bot = Bot("123456:TEST", session=transport)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router())
    user = User(id=USER_ID, is_bot=False, first_name="Синтетический ученик")
    update_id = 1

    async def feed(update):
        await dispatcher.feed_update(
            bot, update, repository=repository, oge15_repository=scenario_repository,
        )

    async def start():
        nonlocal update_id
        update_id += 1
        await feed(Update(update_id=update_id, message=Message(
            message_id=update_id, date=datetime.now(UTC), chat=Chat(id=USER_ID, type="private"),
            from_user=user, text="/start",
            entities=[MessageEntity(type="bot_command", offset=0, length=6)],
        )))

    async def click(action, *, prefix=False):
        nonlocal update_id
        update_id += 1
        message = transport.latest
        data = next(
            button.callback_data
            for row in message.reply_markup.inline_keyboard
            for button in row
            if button.callback_data and (
                button.callback_data.partition("~")[0].startswith(action) if prefix
                else button.callback_data.partition("~")[0] == action
            )
        )
        await feed(Update(update_id=update_id, callback_query=CallbackQuery(
            id=f"student-gallery-{update_id}", from_user=user,
            chat_instance="student-gallery", message=message, data=data,
        )))

    captures = {}

    def capture(name):
        api, media, message = transport.response
        assert media and media.startswith(b"\x89PNG\r\n\x1a\n"), (name, api, message.text)
        markup = message.reply_markup
        captures[name] = (
            media,
            {
                "method": api,
                "sha256": sha256(media).hexdigest(),
                "caption": message.caption or "",
                "keyboard": [[btn.text for btn in row] for row in markup.inline_keyboard],
                "callback_data": [[btn.callback_data.partition("~")[0] if btn.callback_data else ""
                                   for btn in row] for row in markup.inline_keyboard],
            },
        )

    await start()
    capture("welcome")
    if layered:
        await click("nav:display")
        capture("settings")
        await click("nav:main")
    await click("nav:trainings")
    capture("trainings")
    await click("train:areas")
    capture("adaptive-number-picker")
    await click("train:area:18")
    capture("picker-plain")
    picker_actions = {
        action for row in captures["picker-plain"][1]["callback_data"] for action in row
    }
    assert "train:number:18" in picker_actions
    assert any(action.startswith("train:c:18:") for action in picker_actions)
    await click("train:areas")
    await click("train:areas:1")
    capture("adaptive-written-picker")
    if layered:
        await click("p2:menu:20")
        capture("written-catalogue")
        assert any(data.startswith("p2:open:20:")
                   for row in captures["written-catalogue"][1]["callback_data"] for data in row)
        await start()
        await click("nav:trainings")
        await click("train:areas")
    else:
        await click("train:areas:0")
    await click("nav:linked")
    capture("story-linked")
    await start()
    await click("nav:progress")
    capture("progress-overview-empty")
    await click("progress:details")
    capture("progress-number-picker")
    await click("progress:number:18")
    capture("progress-empty")
    await click("progress:details")
    await click("progress:written:20")
    capture("written-progress")
    await click("progress:works:0")
    capture("written-works")
    await click("progress:summary")
    await click("progress:history:0")
    capture("history")
    await click("progress:errors:0")
    capture("errors")
    await click("progress:summary")
    await click("nav:main")
    capture("main-menu")

    await click("nav:trainings")
    await click("train:areas")
    await click("train:area:6")
    await click("train:number:6")
    for index in range(5):
        await click("ad:skip:", prefix=True)
        if index < 4:
            await click("ad:next:", prefix=True)
    capture("checkpoint-dispatch")
    await click("ad:finish:", prefix=True)
    capture("final-dispatch")
    assert captures["final-dispatch"][1]["method"] == "editMessageMedia"

    await click("train:hub")
    await click("train:areas")
    await click("train:area:6")
    await click("train:number:6")
    await click("ad:finish:", prefix=True)
    capture("early-dispatch")
    if layered:
        await start()
        await click("nav:trainings")
        await click("train:areas")
        await click("nav:linked")
        await click("oge15:unfinished")
        capture("story-unfinished-empty")
        await start()
        await click("nav:trainings")
        await click("train:areas")
        await click("nav:linked")
        await click("oge15:linked:PAPER")
        session = await scenario_repository.resume_session(USER_ID)
        assert session is not None
        await start()
        capture("welcome-resume")
        assert ["nav:resume"] in captures["welcome-resume"][1]["callback_data"]
        await click("nav:trainings")
        await click("train:areas")
        await click("nav:linked")
        await click("oge15:linked:PAPER")
        capture("story-resume-choice")
        resume = f"oge15:resume:{session.session_id}"
        assert [resume] in captures["story-resume-choice"][1]["callback_data"]
        await click("oge15:home")
        await click("oge15:unfinished")
        capture("story-unfinished")
        assert [resume] in captures["story-unfinished"][1]["callback_data"]
        await click("oge15:home")
        previous = test_settings.set(get_settings().model_copy(
            update={"oge_visual_v3_disabled_screens": "saved_training"},
        ))
        try:
            await click("oge15:unfinished")
            assert transport.response[1] is None
            assert "Бумага · пятёрка · №1" in transport.latest.text
        finally:
            test_settings.reset(previous)
        await click(resume)
        restored = await scenario_repository.resume_session(USER_ID)
        assert restored is not None and restored.session_id == session.session_id
        assert restored.current_position == session.current_position
        assert restored.prompt_message_id
    return captures


async def test_gallery_routes_emit_the_card_images_in_bot_api(navigation_pool):  # noqa: F811
    token = test_settings.set(Settings(
        _env_file=None, oge_adaptive_enabled=True, oge_part2_enabled=True,
        oge_visual_learner_enabled=True,
    ))
    try:
        repository = PostgresRepository(navigation_pool)
        scenario_repository = ScenarioPostgresRepository(navigation_pool)
        captures = await capture_routes(repository, scenario_repository)
    finally:
        test_settings.reset(token)
    assert {
        "welcome", "main-menu", "trainings", "adaptive-number-picker", "adaptive-written-picker",
        "story-linked", "progress-overview-empty", "progress-number-picker", "progress-empty",
        "history", "errors", "picker-plain", "written-progress", "written-works",
        "checkpoint-dispatch", "final-dispatch", "early-dispatch",
    } <= captures.keys()
    target = os.getenv("BOP_GALLERY_CAPTURE")
    if target:
        out = Path(target)
        out.mkdir(parents=True, exist_ok=True)
        media_dir = out / "dispatcher"
        media_dir.mkdir(exist_ok=True)
        for name, (media, _) in captures.items():
            (media_dir / f"{name}.png").write_bytes(media)
        payload = {name: proof for name, (_, proof) in captures.items()}
        (out / "dispatcher.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )


async def test_release_gallery_with_exam_progress_and_mini_app(navigation_pool):  # noqa: F811
    async with navigation_pool.acquire() as db:
        await import_bank(db)
    token = test_settings.set(Settings(
        _env_file=None, oge_adaptive_enabled=True, oge_exam_progress_enabled=True,
        oge_part2_enabled=True, oge_visual_v3_all_users=True, mini_app_enabled=True,
        mini_app_public_url="https://bop.example.test/next.html",
    ))
    try:
        captures = await capture_routes(
            PostgresRepository(navigation_pool), ScenarioPostgresRepository(navigation_pool),
            layered=True,
        )
    finally:
        test_settings.reset(token)
    assert ["Открыть bop Math"] in captures["welcome"][1]["keyboard"]
    target = os.getenv("BOP_RELEASE_GALLERY_CAPTURE")
    if target:
        out = Path(target)
        out.mkdir(parents=True, exist_ok=True)
        for name, (media, _) in captures.items():
            (out / f"{name}.png").write_bytes(media)
        (out / "dispatcher.json").write_text(json.dumps(
            {name: proof for name, (_, proof) in captures.items()}, ensure_ascii=False, indent=2,
        ) + "\n", encoding="utf-8")


@pytest.mark.parametrize("all_users", [False, True])
async def test_layered_pilot_routes_emit_1000_px_v3_and_keep_callback_contract(
    navigation_pool, all_users,  # noqa: F811
):
    from io import BytesIO

    from PIL import Image

    from app.bot.bop_v3.service import STATIC

    async with navigation_pool.acquire() as db:
        await import_bank(db)
    token = test_settings.set(Settings(
        _env_file=None, oge_adaptive_enabled=True, oge_part2_enabled=True,
        oge_visual_v3_all_users=all_users,
        oge_visual_v3_user_ids="" if all_users else str(USER_ID),
    ))
    try:
        captures = await capture_routes(
            PostgresRepository(navigation_pool), ScenarioPostgresRepository(navigation_pool),
            layered=True,
        )
    finally:
        test_settings.reset(token)
    for name, (data, proof) in captures.items():
        with Image.open(BytesIO(data)) as image:
            assert image.width == 1000, name
        assert proof["callback_data"]
    assert captures["main-menu"][1]["sha256"] != captures["trainings"][1]["sha256"]
    packaged = {sha256(path.read_bytes()).hexdigest() for path in STATIC.glob("*.png")}
    for name in ("welcome", "welcome-resume", "trainings",
                 "adaptive-number-picker", "adaptive-written-picker"):
        assert captures[name][1]["sha256"] in packaged
    target = os.getenv("BOP_V3_GALLERY_CAPTURE")
    if target:
        out = Path(target)
        out.mkdir(parents=True, exist_ok=True)
        for name, (media, _) in captures.items():
            (out / f"{name}.png").write_bytes(media)
        (out / "dispatcher.json").write_text(json.dumps(
            {name: proof for name, (_, proof) in captures.items()}, ensure_ascii=False, indent=2,
        ) + "\n", encoding="utf-8")
