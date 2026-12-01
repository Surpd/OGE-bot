"""File reuse is tested through Telegram methods and a real PostgreSQL schema."""

import asyncio
from dataclasses import replace
from threading import Event

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup
from test_navigation_postgres import navigation_pool, register  # noqa: F401
from test_visual_delivery import CardSession, keyboard, source, synthetic_png  # noqa: F401

from app.bot import card_media, visual_delivery
from app.bot.bop_voice import DeliveryHistory, restore_voice
from app.bot.menu import welcome_card
from app.bot.presentation import MathDeliveryUncertain
from app.bot.visual_models import VisualCard, VisualEntry, VisualSection
from app.bot.visual_static import static_path
from app.config import Settings
from app.config import test_settings as current_settings
from app.persistence.repository import MemoryRepository

CARD = VisualCard("types", "Выбери тип", "№6", personalized=True)


@pytest.fixture(autouse=True)
def cache_settings(monkeypatch):
    token = current_settings.set(Settings(
        _env_file=None, oge_visual_welcome_enabled=True, oge_visual_types_enabled=True,
    ))
    monkeypatch.setattr(visual_delivery, "delivery_history", DeliveryHistory())
    card_media.png_cache.clear()
    try:
        yield
    finally:
        current_settings.reset(token)
        card_media.png_cache.clear()


class RejectReference(CardSession):
    def __init__(self, reason):
        super().__init__()
        self.reason = reason

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109
        photo = getattr(method, "photo", getattr(getattr(method, "media", None), "media", None))
        if isinstance(photo, str):
            self.calls.append(method)
            raise self.reason[0](method=method, message=self.reason[1])
        return await super().make_request(bot, method, timeout)


async def show(repository, session, card=CARD, *, bot_id=123456, label="Кнопка"):
    return await visual_delivery.try_send_visual(
        source(Bot(f"{bot_id}:TEST", session=session)), repository, card, keyboard(label),
    )


async def test_static_uses_packaged_png_then_file_id(navigation_pool, monkeypatch):  # noqa: F811
    repository, _ = await register(navigation_pool)
    read = visual_delivery._read_static_png
    reads = []

    def spy(path):
        reads.append(path.name)
        return read(path)

    def unexpected_renderer(_card):
        pytest.fail("Static cards must use the package")

    monkeypatch.setattr(visual_delivery, "_read_static_png", spy)
    monkeypatch.setattr(visual_delivery, "_render_png", unexpected_renderer)
    session = CardSession()
    assert (await show(repository, session, welcome_card())), reads
    assert isinstance(session.calls[-1].photo, BufferedInputFile)
    assert session.calls[-1].photo.data == static_path(welcome_card()).read_bytes()
    card_media.png_cache.clear()
    assert await show(type(repository)(navigation_pool), session, welcome_card())
    assert session.calls[-1].photo == "photo-100"
    assert reads == ["welcome.png"]


async def test_key_cache_and_current_keyboard_across_restarts_and_bots(
    navigation_pool, synthetic_png, monkeypatch,  # noqa: F811
):
    repository, _ = await register(navigation_pool)
    session = CardSession()
    first = await show(repository, session)
    second = await show(repository, session, label="Актуальная кнопка")
    assert second.reply_markup.inline_keyboard[0][0].text == "Актуальная кнопка"
    assert session.calls[1].photo == first.photo[-1].file_id
    assert len(synthetic_png) == 1
    card_media.png_cache.clear()
    assert await show(type(repository)(navigation_pool), session)
    assert session.calls[-1].photo == first.photo[-1].file_id
    assert len(synthetic_png) == 1
    changed = replace(CARD, subtitle="№7")
    assert await show(repository, session, changed)
    assert isinstance(session.calls[-1].photo, BufferedInputFile)
    assert len(synthetic_png) == 2
    path1 = visual_delivery.card_image_key(CARD)
    assert visual_delivery.card_image_key(replace(CARD, result_id="different")) == path1
    reaction = restore_voice("BOP-026")
    assert visual_delivery.card_image_key(replace(CARD, voice=reaction)) != path1
    monkeypatch.setattr(card_media, "LAYOUT_VERSION", 999)
    assert visual_delivery.card_image_key(CARD) != path1
    assert await show(repository, session)
    assert isinstance(session.calls[-1].photo, BufferedInputFile)
    assert await show(repository, session, bot_id=123457)
    assert isinstance(session.calls[-1].photo, BufferedInputFile)
    other_id = session.messages[session.next_message_id - 1].photo[-1].file_id
    assert await show(repository, session, bot_id=123457)
    assert session.calls[-1].photo == other_id
    assert await show(repository, session)
    assert session.calls[-1].photo != other_id and isinstance(session.calls[-1].photo, str)


async def test_stale_file_id_uploads_once_and_replaces_reference(
    navigation_pool, synthetic_png,  # noqa: F811
):
    repository, _ = await register(navigation_pool)
    regular = CardSession()
    assert await show(repository, regular)
    for error_cls, reason in (
        (TelegramBadRequest, "message caption is too long"),
        (TelegramNetworkError, "timed out"),
    ):
        bad = RejectReference((error_cls, reason))
        if error_cls is TelegramNetworkError:
            with pytest.raises(MathDeliveryUncertain):
                await show(repository, bad)
        else:
            assert await show(repository, bad) is None
        assert [call.photo for call in bad.calls] == ["photo-100"]
    stale = RejectReference((TelegramBadRequest, "wrong file identifier/HTTP URL specified"))
    stale.next_message_id = 200
    assert await show(repository, stale)
    assert len(stale.calls) == 2
    assert stale.calls[0].photo == "photo-100"
    assert isinstance(stale.calls[1].photo, BufferedInputFile)
    assert len(synthetic_png) == 1  # The process has the PNG. Retry only uploads it.
    assert await show(repository, regular)
    assert regular.calls[-1].photo == "photo-200"


async def test_cached_media_is_used_in_edits_and_stale_id_is_replaced_in_place(
    navigation_pool, synthetic_png,  # noqa: F811
):
    repository, _ = await register(navigation_pool)
    session = RejectReference((TelegramBadRequest, "file reference expired"))
    original = await show(repository, session)
    updated = await visual_delivery.try_send_visual(
        original, repository, CARD, keyboard("Новая кнопка"),
        user_id_override=42, edit_existing=True,
    )
    assert updated.message_id == original.message_id
    assert [method.__api_method__ for method in session.calls] == [
        "sendPhoto", "editMessageMedia", "editMessageMedia",
    ]
    assert session.calls[1].media.media == original.photo[-1].file_id
    assert isinstance(session.calls[2].media.media, BufferedInputFile)
    assert updated.reply_markup.inline_keyboard[0][0].text == "Новая кнопка"
    assert len(synthetic_png) == 1


async def test_file_cache_failure_allows_upload_without_resending(
    navigation_pool, synthetic_png, monkeypatch,  # noqa: F811
):
    repository, _ = await register(navigation_pool)

    async def unavailable(*args):
        raise RuntimeError("fixture cache outage")

    monkeypatch.setattr(card_media, "_lookup", unavailable)
    monkeypatch.setattr(card_media, "_save", unavailable)
    session = CardSession()
    assert await show(repository, session)
    assert len(session.calls) == len(synthetic_png) == 1
    assert isinstance(session.calls[0].photo, BufferedInputFile)


async def test_recommendation_with_missing_action_cannot_reuse_old_projection(synthetic_png):  # noqa: F811
    action = "train:family:OGE06-L1"
    card = replace(
        CARD, voice_event="recommend_same_number", recommendation_action=action,
        sections=(VisualSection("", (VisualEntry("Тип", icon="target"),)),),
    )
    target = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Тип", callback_data=action)],
    ])
    repository = MemoryRepository()
    session = CardSession()
    message = source(Bot("123456:TEST", session=session))
    assert await visual_delivery.try_send_visual(message, repository, card, target)
    assert synthetic_png[-1].voice.id == "BOP-077"
    assert await visual_delivery.try_send_visual(message, repository, card, keyboard("Меню"))
    assert len(synthetic_png) == 2 and synthetic_png[-1].voice is None


async def test_same_image_renders_once_with_bounded_memory(monkeypatch):
    monkeypatch.setattr(card_media, "PNG_LIMIT", 2)
    monkeypatch.setattr(card_media, "PNG_BYTES", 24)
    cache = card_media.PngCache()
    ready = Event()
    calls = []
    data = b"\x89PNG\r\n\x1a\nbytes"

    def render():
        calls.append("render")
        ready.wait(4)
        return data

    first = asyncio.create_task(cache.get("a", render))
    second = asyncio.create_task(cache.get("a", render))
    await asyncio.sleep(0)
    ready.set()
    assert await asyncio.gather(first, second) == [data, data]
    await cache.get("b", render)
    await cache.get("a", render)
    assert calls == ["render"] * 3


async def test_async_card_render_is_shared_across_waiters():
    data = b"\x89PNG\r\n\x1a\nrender"
    cache = card_media.PngCache(max_bytes=len(data))
    started = asyncio.Event()
    ready = asyncio.Event()
    calls = 0

    async def render():
        nonlocal calls
        calls += 1
        started.set()
        await ready.wait()
        return data

    cancelled = asyncio.create_task(cache.get("same pixels", render))
    await started.wait()
    waiting = asyncio.create_task(cache.get("same pixels", render))
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    ready.set()
    assert await waiting == data
    assert await cache.get("same pixels", render) == data
    assert calls == 1

    assert await cache.get("different pixels", render) == data
    assert await cache.get("same pixels", render) == data
    assert calls == 3
