from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import BufferedInputFile, CallbackQuery, Chat, Message, Update, User
from test_inline_dispatcher_postgres import TelegramSession

from app.admin import presentation
from app.admin import telegram as admin_telegram
from app.admin.repository import AdminRepository
from app.admin.service import AdminService
from app.admin.telegram import handle_admin_update
from app.bot import card_media
from app.persistence.repository import MemoryRepository


class ReportService:
    def __init__(self):
        self.calls = []

    async def load(self, screen, period, **kwargs):
        self.calls.append((screen, period, kwargs))
        data = {"registered": 8, "active": 3, "rows": []}
        if screen == "learners":
            data["rows"] = [
                {
                    "user_id": "17a8f719-f34a-4aa3-8e94-bd7f4d77eb01",
                    "display_name": "Дима",
                },
                {
                    "user_id": "17a8f719-f34a-4aa3-8e94-bd7f4d77eb02",
                    "display_name": "Дима",
                },
            ]
        elif screen == "tasks":
            data["rows"] = [{"number": 1}]
        elif screen == "types":
            data["rows"] = [{"family_id": "oge1_demo"}]
        elif screen == "usage":
            data.update(
                modes=[{"mode": f"task{number}", "users": 1} for number in range(12)],
                days=[{"day": datetime.now(UTC).date(), "active": 1} for _ in range(30)],
            )
        elif screen == "written":
            data.update({"rows": [{"number": 23}], "more": True, "submitted": 2})
        return SimpleNamespace(data=data, unavailable=None)


def _image_view(screen, data, **context):
    return b"\x89PNG\r\n\x1a\nsynthetic-png"


@pytest.fixture(autouse=True)
def clear_admin_png_cache():
    card_media.png_cache.clear()
    yield
    card_media.png_cache.clear()


def _message(bot, message_id, *, sender=None, text=None, photo=False):
    return Message(
        message_id=message_id,
        date=datetime.now(UTC),
        chat=Chat(id=42, type="private"),
        from_user=sender or User(id=42, is_bot=False, first_name="Synthetic owner"),
        text=text,
        photo=[{"file_id": "photo", "file_unique_id": "photo", "width": 1200, "height": 1400}]
        if photo
        else None,
    ).as_(bot)


def _click(bot, message, action):
    button = next(
        item
        for row in message.reply_markup.inline_keyboard
        for item in row
        if item.callback_data.endswith(f":{action}")
    )
    callback = CallbackQuery(
        id=f"synthetic-{action}",
        from_user=User(id=42, is_bot=False, first_name="Synthetic owner"),
        chat_instance="synthetic",
        message=message,
        data=button.callback_data,
    ).as_(bot)
    return callback


async def test_admin_photo_reuses_report_snapshot_and_refresh_reloads_data(bank_pool, monkeypatch):
    now = [datetime(2026, 11, 28, 7, 15, tzinfo=UTC)]
    service = AdminService(
        AdminRepository(bank_pool),
        media_pool=bank_pool,
        excluded=frozenset({42}),
        primary_id=987654,
        environment="test",
        budget=Decimal(5),
        now=lambda: now[0],
    )
    rendered = []

    def render(screen, data, **context):
        rendered.append((screen, data["registered"], context["updated_at"].minute))
        return _image_view(screen, data, **context)

    monkeypatch.setattr(presentation, "render_summary", render)
    session = TelegramSession()
    bot = Bot("123456:TEST", session=session)
    companion = SimpleNamespace(status="ready")
    state = {}
    start = _message(bot, 1, text="/start")
    try:
        await handle_admin_update(start, state, service, companion)
        first = session.messages[state["admin_menu"]]
        first_revision = state["admin_revision"]
        assert isinstance(session.calls[0].photo, BufferedInputFile)
        assert rendered == [("home", 2, 15)]

        # A later request still displays the snapshot timestamp. A persistent
        # file ID can satisfy it even when no rendered image is in this process.
        now[0] = now[0].replace(minute=17)
        monkeypatch.setattr(card_media, "png_cache", card_media.PngCache())
        await handle_admin_update(start, state, service, companion)
        second = session.messages[state["admin_menu"]]
        repeat = [call for call in session.calls if call.__api_method__ == "sendPhoto"][1]
        assert repeat.photo == first.photo[-1].file_id
        assert state["admin_revision"] != first_revision
        assert repeat.reply_markup == second.reply_markup
        assert rendered == [("home", 2, 15)]

        await bank_pool.execute("INSERT INTO users(telegram_user_id) VALUES(103)")
        await handle_admin_update(second, state, service, companion, _click(bot, second, "refresh"))
        edit = next(call for call in session.calls if call.__api_method__ == "editMessageMedia")
        assert isinstance(edit.media.media, BufferedInputFile)
        assert rendered == [("home", 2, 15), ("home", 3, 17)]
        assert state["admin_menu"] == second.message_id
    finally:
        await service.close()
        await bot.session.close()


def test_admin_learner_buttons_do_not_change_image_key():
    first = presentation.prepare_admin_card(
        "learners", {"rows": [{"display_name": "Аня"}]}, revision="one"
    )
    second = presentation.prepare_admin_card(
        "learners", {"rows": [{"display_name": "Вася"}]}, revision="two"
    )
    assert first.image_key == second.image_key
    assert first.markup != second.markup


@pytest.mark.asyncio
async def test_actual_dispatcher_preserves_themed_navigation_and_private_identity(monkeypatch):
    monkeypatch.setattr(presentation, "render_summary", _image_view)
    session = TelegramSession()
    bot = Bot("123456:TEST", session=session)
    repository = MemoryRepository()
    dispatcher = __import__("aiogram").Dispatcher()
    service = ReportService()

    # Run each complete update through aiogram's normal dispatcher, middleware,
    # and production companion router with only Telegram HTTP replaced.
    from app.bot.router import build_router
    from app.companion.middleware import CompanionMiddleware
    from app.config import Settings

    dispatcher.include_router(build_router())
    dispatcher.update.outer_middleware(
        CompanionMiddleware(
            Settings(_env_file=None, telegram_test_owner_ids="42"),
            frozenset({42}),
            "a" * 40,
            admin_service=service,
        )
    )
    start = _message(bot, 1, text="/start")
    update = Update(update_id=1, message=start).as_(bot)
    await dispatcher.feed_update(
        bot,
        update,
        repository=repository,
        oge15_repository=SimpleNamespace(),
        admin_service=service,
    )
    admin_photo = next(message for message in session.messages.values() if message.photo)
    assert admin_photo.reply_markup is not None
    assert "adm:" in admin_photo.reply_markup.inline_keyboard[0][0].callback_data

    update_id = 2

    async def click(action):
        nonlocal update_id
        current = session.messages[state_for_test["admin_menu"]]
        callback = _click(bot, current, action)
        await dispatcher.feed_update(
            bot,
            Update(update_id=update_id, callback_query=callback).as_(bot),
            repository=repository,
            oge15_repository=SimpleNamespace(),
            admin_service=service,
        )
        update_id += 1
        return session.messages[state_for_test["admin_menu"]]

    # state_for_test is held in the memory repository used by companion state.
    state_for_test = repository._staging_states[42]  # type: ignore[attr-defined]
    usage = await click("usage")
    assert usage.photo and usage.caption is None
    assert usage.message_id == admin_photo.message_id
    await click("period:28")
    modes = await click("modes:0")
    assert modes.photo and modes.caption is None
    assert state_for_test["admin_screen"] == "modes"
    assert state_for_test["admin_period"] == "28"
    assert state_for_test["admin_args"] == {"page": 0}
    assert service.calls[-1] == ("usage", "28", {"refresh": False})
    usage = await click("back")
    assert usage.photo and state_for_test["admin_screen"] == "usage"
    assert state_for_test["admin_period"] == "28"

    await click("learners:0")
    learners = session.messages[state_for_test["admin_menu"]]
    learner_callbacks = {
        button.text: button.callback_data
        for row in learners.reply_markup.inline_keyboard
        for button in row
    }
    assert learner_callbacks["1. Дима"].endswith(":learner:0")
    second_learner_callback = learner_callbacks["2. Дима"]
    assert second_learner_callback.endswith(":learner:1")
    assert "17a8f719" not in second_learner_callback
    profile = await click("learner:1")
    assert profile.photo and profile.caption is None
    assert state_for_test["admin_screen"] == "learner"
    assert state_for_test["admin_args"]["key"] == "17a8f719-f34a-4aa3-8e94-bd7f4d77eb02"
    assert profile.caption is None
    assert len(session.messages) == 1
    await bot.session.close()


@pytest.mark.asyncio
async def test_actual_dispatcher_routes_thematic_views_to_existing_reports_with_context(
    monkeypatch,
):
    monkeypatch.setattr(presentation, "render_summary", _image_view)
    session = TelegramSession()
    bot = Bot("123456:TEST", session=session)
    repository = MemoryRepository()
    service = ReportService()
    dispatcher = __import__("aiogram").Dispatcher()
    from app.bot.router import build_router
    from app.companion.middleware import CompanionMiddleware
    from app.config import Settings

    dispatcher.include_router(build_router())
    dispatcher.update.outer_middleware(
        CompanionMiddleware(
            Settings(_env_file=None, telegram_test_owner_ids="42"),
            frozenset({42}),
            "a" * 40,
            admin_service=service,
        )
    )
    await dispatcher.feed_update(
        bot,
        Update(update_id=1, message=_message(bot, 1, text="/start")).as_(bot),
        repository=repository,
        oge15_repository=SimpleNamespace(),
        admin_service=service,
    )
    saved = repository._staging_states[42]  # type: ignore[attr-defined]
    update_id = 2

    async def click(action):
        nonlocal update_id
        current = session.messages[saved["admin_menu"]]
        callback = _click(bot, current, action)
        await dispatcher.feed_update(
            bot,
            Update(update_id=update_id, callback_query=callback).as_(bot),
            repository=repository,
            oge15_repository=SimpleNamespace(),
            admin_service=service,
        )
        update_id += 1
        rendered = session.messages[saved["admin_menu"]]
        assert rendered.photo and rendered.caption is None
        return rendered

    await click("usage")
    await click("period:28")
    await click("retention")
    assert saved["admin_period"] == "28"
    assert service.calls[-1] == ("usage", "28", {"refresh": False})
    await click("back")
    await click("modes:0")
    await click("modes:1")
    await click("modes:2")
    assert saved["admin_args"] == {"page": 2}
    assert service.calls[-1] == ("usage", "28", {"refresh": False})
    await click("back")
    await click("back")
    await click("back")
    await click("activity_days:0")
    await click("activity_days:1")
    await click("activity_days:2")
    await click("activity_days:3")
    assert saved["admin_args"] == {"page": 3}
    assert service.calls[-1] == ("usage", "28", {"refresh": False})
    await click("back")

    await click("home")
    await click("tasks")
    await click("types:1:0:sample")
    await click("detail:1:0")
    assert saved["admin_screen"] == "task"
    assert saved["admin_args"] == {"number": 1, "key": "oge1_demo"}
    await click("task_help")
    assert saved["admin_screen"] == "task_help"
    assert service.calls[-1] == (
        "task",
        "28",
        {"refresh": False, "number": 1, "key": "oge1_demo"},
    )
    await click("back")
    await click("task_errors")
    assert saved["admin_screen"] == "task_errors"
    assert service.calls[-1][0:2] == ("task", "28")
    assert service.calls[-1][2]["number"] == 1
    assert service.calls[-1][2]["key"] == "oge1_demo"

    await click("home")
    await click("written")
    await click("written:23")
    await click("written_scores:23:0")
    await click("written_scores:23:1")
    assert saved["admin_screen"] == "written_scores"
    assert saved["admin_args"] == {"number": 23, "page": 1}
    assert service.calls[-1] == (
        "written",
        "28",
        {"refresh": False, "number": 23, "page": 1},
    )

    await click("home")
    await click("cost")
    await click("cost_diagnostics")
    assert service.calls[-1][0:2] == ("cost", "28")
    await click("back")
    await click("cost_checks")
    assert service.calls[-1][0:2] == ("cost", "28")

    await click("home")
    await click("system")
    await click("system_details")
    assert service.calls[-1] == ("system", "28", {"refresh": False})
    assert len(session.messages) == 1
    await bot.session.close()


@pytest.mark.asyncio
async def test_stale_admin_visual_callback_does_not_change_or_reload_report():
    session = TelegramSession()
    bot = Bot("123456:TEST", session=session)
    message = _message(bot, 12, sender=User(id=123456, is_bot=True, first_name="Bot"), photo=True)
    state = {
        "admin_revision": "current",
        "admin_menu": 12,
        "admin_actions": ["usage"],
        "admin_active": True,
        "admin_screen": "home",
    }
    service = ReportService()
    callback = CallbackQuery(
        id="old-revision",
        from_user=User(id=42, is_bot=False, first_name="Synthetic owner"),
        chat_instance="synthetic",
        message=message,
        data="adm:expired:usage",
    ).as_(bot)

    assert await handle_admin_update(message, state, service, SimpleNamespace(), callback)
    assert service.calls == []
    assert state["admin_revision"] == "current"
    assert session.calls[-1].__api_method__ == "answerCallbackQuery"
    await bot.session.close()


class FailedPhotoSession(TelegramSession):
    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 (aiogram interface)
        if method.__api_method__ == "sendPhoto":
            raise TelegramNetworkError(method=method, message="synthetic timeout")
        return await super().make_request(bot, method, timeout)


class RejectedPhotoSession(TelegramSession):
    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 (aiogram interface)
        if method.__api_method__ == "sendPhoto":
            self.calls.append(method)
            raise TelegramBadRequest(method=method, message="synthetic photo rejection")
        return await super().make_request(bot, method, timeout)


@pytest.mark.asyncio
async def test_start_does_not_replace_menu_revision_when_photo_send_is_ambiguous(monkeypatch):
    monkeypatch.setattr(presentation, "render_summary", _image_view)
    bot = Bot("123456:TEST", session=FailedPhotoSession())
    state = {"admin_revision": "old", "admin_menu": 10, "admin_active": True}
    message = _message(bot, 11, text="/start")

    with pytest.raises(TelegramNetworkError):
        await admin_telegram.present_admin(
            message,
            state,
            ReportService(),
            SimpleNamespace(status="ready", sha="test"),
        )

    assert state == {"admin_revision": "old", "admin_menu": 10, "admin_active": True}
    await bot.session.close()


@pytest.mark.asyncio
async def test_definite_photo_rejection_falls_back_once_to_the_full_html_menu(monkeypatch):
    monkeypatch.setattr(presentation, "render_summary", _image_view)
    session = RejectedPhotoSession()
    bot = Bot("123456:TEST", session=session)
    state = {}
    await admin_telegram.present_admin(
        _message(bot, 11, text="/start"),
        state,
        ReportService(),
        SimpleNamespace(status="ready", sha="test"),
    )

    assert [call.__api_method__ for call in session.calls] == ["sendPhoto", "sendMessage"]
    sent = session.messages[state["admin_menu"]]
    assert sent.text.startswith("<b>bop Admin · Обзор</b>")
    assert "Занимались  <b>3</b>" in sent.text
    assert sent.reply_markup is not None
    assert state["admin_revision"] in sent.reply_markup.inline_keyboard[0][0].callback_data
    await bot.session.close()


@pytest.mark.asyncio
async def test_legacy_toggle_callbacks_keep_compact_card_and_back_context(monkeypatch):
    monkeypatch.setattr(presentation, "render_summary", _image_view)
    class LearnerService(ReportService):
        async def load(self, screen, period, **kwargs):
            self.calls.append((screen, period, kwargs))
            return SimpleNamespace(
                data={
                    "found": True,
                    "display_name": "Демо ученик",
                    "username": "demo_user",
                    "rows": [{"user_id": identity, "username": "demo_user"}],
                },
                unavailable=None,
            )

    session = TelegramSession()
    bot = Bot("123456:TEST", session=session)
    service = LearnerService()
    companion = SimpleNamespace(status="ready", sha="test")
    identity = "17a8f719-f34a-4aa3-8e94-bd7f4d77eb01"
    state = {"admin_period": "7", "admin_history": []}
    await admin_telegram.present_admin(
        _message(bot, 1, text="/start"), state, service, companion, action="learners:1"
    )

    async def click(action):
        message = session.messages[state["admin_menu"]]
        await handle_admin_update(message, state, service, companion, _click(bot, message, action))
        return session.messages[state["admin_menu"]]

    card = await click("learner:0")
    assert card.photo and card.caption is None
    state["admin_history"][-1]["expanded"] = True
    assert identity not in " ".join(
        button.callback_data
        for row in card.reply_markup.inline_keyboard
        for button in row
        if button.callback_data
    )

    async def old_toggle(action):
        message = session.messages[state["admin_menu"]]
        state["admin_actions"].append(action)
        callback = CallbackQuery(
            id=f"old-{action}",
            from_user=User(id=42, is_bot=False, first_name="Synthetic owner"),
            chat_instance="synthetic",
            message=message,
            data=f"adm:{state['admin_revision']}:{action}",
        ).as_(bot)
        await handle_admin_update(message, state, service, companion, callback)
        return session.messages[state["admin_menu"]]

    assert (await old_toggle("expand")).photo
    assert "admin_expanded" not in state
    await click("period:28")
    await click("refresh")
    compact = await old_toggle("collapse")
    assert compact.photo and compact.caption is None
    assert "admin_expanded" not in state
    assert state["admin_period"] == "28"
    assert state["admin_args"] == {"key": identity}
    assert len(state["admin_history"]) == 1
    assert all(
        call[2].get("key") == identity for call in service.calls if call[0] == "learner"
    )
    restored = await click("back")
    assert restored.photo and restored.caption is None
    assert "admin_expanded" not in state
    assert state["admin_args"] == {"page": 1}
    assert state["admin_period"] == "28"
    await bot.session.close()


@pytest.mark.asyncio
async def test_written_score_pagination_keeps_number_and_uses_cohort_view(monkeypatch):
    monkeypatch.setattr(presentation, "render_summary", _image_view)
    class WrittenService(ReportService):
        async def load(self, screen, period, **kwargs):
            self.calls.append((screen, period, kwargs))
            return SimpleNamespace(
                data={"submitted": 3, "rows": [], "more": True}, unavailable=None
            )

    session = TelegramSession()
    bot = Bot("123456:TEST", session=session)
    service = WrittenService()
    state = {}
    companion = SimpleNamespace(status="ready")
    await admin_telegram.present_admin(_message(bot, 1, text="/start"), state, service, companion)
    compact = session.messages[state["admin_menu"]]
    callbacks = [b.callback_data for row in compact.reply_markup.inline_keyboard for b in row]
    assert any(value.endswith(":written") for value in callbacks)

    async def click(action):
        message = session.messages[state["admin_menu"]]
        await handle_admin_update(message, state, service, companion, _click(bot, message, action))
        return session.messages[state["admin_menu"]]

    await click("written")
    await click("written:23")
    await click("written_scores:23:0")
    second = await click("written_scores:23:1")
    assert second.photo and second.caption is None
    assert "admin_expanded" not in state
    assert state["admin_args"] == {"number": 23, "page": 1}
    assert service.calls[-1][0] == "written"
    assert service.calls[-1][2]["number"] == 23
    assert service.calls[-1][2]["page"] == 1
    await bot.session.close()
