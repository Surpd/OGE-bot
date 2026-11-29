"""Optional presentation transport for the branded menu and progress cards."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import cast

from aiogram.exceptions import (
    ClientDecodeError,
    TelegramAPIError,
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramNotFound,
    TelegramServerError,
)
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
    ReplyParameters,
)

from app.adaptive.session import Session
from app.bot.bop_history import ResultVoice, result_key
from app.bot.bop_voice import VoiceSelection, delivery_history
from app.bot.presentation import MathDeliveryUncertain
from app.bot.visual_models import VisualCard
from app.bot.visual_static import is_static, static_path
from app.config import get_settings
from app.persistence.repository import Repository

logger = logging.getLogger(__name__)
PHOTO_LIMIT = 10 * 1024 * 1024
_PROGRESS_CARDS = frozenset({"progress_numbers", "number_progress", "progress_journal"})
_SCREEN_FLAGS = {
    screen: f"oge_visual_{screen}_enabled"
    for screen in (
        "welcome", "numbers", "part2", "stories", "types",
        "number_progress", "progress_journal", "training_result",
    )
}
_SCREEN_FLAGS["progress_numbers"] = _SCREEN_FLAGS["number_progress"]


def _viewer_id(message: Message, override: int | None) -> int | None:
    if override is not None:
        return override
    viewer = message.from_user
    return viewer.id if viewer is not None and not viewer.is_bot else None


@lru_cache(maxsize=16)
def _allowed_users(value: str) -> frozenset[int]:
    parts = [part.strip() for part in value.split(",")]
    if not all(part.isascii() and part.isdecimal() and len(part) <= 20 for part in parts):
        return frozenset()
    return frozenset(int(part) for part in parts if int(part) > 0)


def visual_enabled(screen: str, message: Message, user_id_override: int | None = None) -> bool:
    settings = get_settings()
    flag = _SCREEN_FLAGS.get(screen)
    if (
        flag is None
        or not (getattr(settings, flag)
                or screen == "part2" and settings.oge_visual_numbers_enabled)
        or settings.oge_visual_companion_only
        or (screen == "part2" and not settings.oge_part2_enabled)
        or message.chat.type != "private"
    ):
        return False
    user_id = _viewer_id(message, user_id_override)
    allowlist = settings.oge_visual_user_ids.strip()
    viewers = _allowed_users(allowlist)
    if screen in _PROGRESS_CARDS:
        return len(viewers) == 1 and user_id in viewers
    return user_id is not None and (not allowlist or user_id in viewers)


def build_visual[T](screen: str, factory: Callable[[], T]) -> T | None:
    """A failing optional projection should leave the original navigation intact."""
    try:
        return factory()
    except Exception as error:
        logger.warning(
            "visual_png_projection_failed screen=%s type=%s", screen, type(error).__name__
        )
        return None


def _render_png(card: VisualCard) -> bytes:
    from app.bot.visual_cards import render_card

    return _checked_png(render_card(card))


def _checked_png(png: bytes) -> bytes:
    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > PHOTO_LIMIT:
        raise ValueError("Invalid visual PNG")
    return png


@lru_cache(maxsize=128)
def _read_static_png(path: Path) -> bytes:
    return _checked_png(path.read_bytes())


@lru_cache(maxsize=48)
def _render_preference_png(card: VisualCard) -> bytes:
    return _render_png(card)


def _card_png(card: VisualCard) -> bytes:
    if is_static(card):
        return _read_static_png(static_path(card))
    if card.personalized:
        return _render_preference_png(card)
    return _render_png(card)


async def _bind_visual(
    source: Message, repository: Repository, sent: Message,
    markup: InlineKeyboardMarkup | None, user_id_override: int | None,
) -> None:
    from app.bot.navigation import bind_navigation, navigation_revision, navigation_screen

    screen = navigation_screen(markup)
    user_id = _viewer_id(source, user_id_override)
    if screen is not None and user_id is not None:
        await bind_navigation(sent, repository, user_id, screen, navigation_revision(markup))


async def try_send_visual(
    message: Message,
    repository: Repository,
    card: VisualCard,
    markup: InlineKeyboardMarkup | None = None,
    *,
    user_id_override: int | None = None,
    reply_parameters: ReplyParameters | None = None,
    caption: str | None = None,
    edit_existing: bool = False,
    edit_progress: bool = False,
) -> Message | None:
    """Return None for the legacy path when the card cannot be created or accepted."""
    if not visual_enabled(card.screen, message, user_id_override):
        return None
    user_id = _viewer_id(message, user_id_override)
    from app.bot.navigation import prepare_navigation_markup

    prepared = cast(InlineKeyboardMarkup | None, prepare_navigation_markup(markup))

    async def deliver(voice: VoiceSelection | None) -> tuple[Message | None, VoiceSelection | None]:
        return await _send_card(
            message, replace(card, voice=voice), prepared, reply_parameters, caption,
            edit_existing=edit_existing, edit_progress=edit_progress,
        )

    key = result_key(card.result_id)
    sent = None
    if user_id is not None and key is not None and getattr(repository, "_pool", None) is not None:
        store = Session(repository, user_id)
        delivering = False
        try:
            async with store.result_voice_lock() as conn:
                result = await ResultVoice.load(store, conn, key, card)
                delivering = True
                sent, displayed = await deliver(result.selection)
                delivering = False
                if (sent is None and not result.confirmed and not result.uncertain_rare
                        and result.selection and result.selection.rare):
                    await store.release_rare_hold(conn, key[0])
                if sent is not None:
                    try:
                        await result.confirm(store, conn, key, displayed)
                    except Exception:
                        # An idempotent retry also covers a lost database acknowledgement.
                        await result.confirm(store, conn, key, displayed)
        except Exception as error:
            if delivering:
                raise
            logger.warning("visual_voice_storage_failed type=%s", type(error).__name__)
    else:
        voice = delivery_history.choose(user_id, card) if user_id is not None else None
        sent, displayed = await deliver(voice)
        if sent is not None and user_id is not None:
            delivery_history.record(user_id, card, displayed)
    if sent is not None:
        # Once Telegram accepted the photo, a DB failure cannot trigger the fallback transport.
        try:
            await _bind_visual(message, repository, sent, prepared, user_id_override)
        except Exception as error:
            logger.warning("visual_bind_failed type=%s", type(error).__name__)
    return sent


async def _send_card(
    message: Message,
    card: VisualCard,
    prepared: InlineKeyboardMarkup | None,
    reply_parameters: ReplyParameters | None,
    caption: str | None,
    *,
    edit_existing: bool,
    edit_progress: bool,
) -> tuple[Message | None, VoiceSelection | None]:
    from app.bot.navigation import (
        NavigationMessage,
        navigation_screen,
    )

    try:
        try:
            png = await asyncio.to_thread(_card_png, card)
        except OSError:
            if card.voice is None:
                raise
            # A missing prepared asset must not hide the result or its actions.
            card = replace(card, voice=None)
            png = await asyncio.to_thread(_card_png, card)
    except Exception as error:
        logger.warning(
            "visual_png_render_failed screen=%s type=%s", card.screen, type(error).__name__
        )
        return None, None

    screen = navigation_screen(prepared)
    photo = BufferedInputFile(png, filename=f"bop-{card.screen.replace('_', '-')}.png")
    edit_progress = edit_progress and card.screen in _PROGRESS_CARDS
    edit_target = message if edit_existing else (
        message.visual_edit_target(progress=edit_progress)
        if isinstance(message, NavigationMessage) else None
    )
    sent = None
    if edit_target is not None and (
        edit_existing or (screen and (reply_parameters is None or edit_progress))
    ):
        try:
            edited = await edit_target.edit_media(
                InputMediaPhoto(media=photo, caption=caption, parse_mode=None),
                reply_markup=prepared,
            )
            sent = edited if isinstance(edited, Message) else edit_target
        except (TelegramBadRequest, TelegramNotFound) as error:
            if edit_existing:
                logger.warning(
                    "visual_png_edit_rejected screen=%s type=%s", card.screen, type(error).__name__
                )
                return None, None
            # A rejected edit has no delivery side effect. Try a fresh photo once.
        except (
            TelegramNetworkError, TelegramServerError, ClientDecodeError, TimeoutError,
        ) as error:
            raise MathDeliveryUncertain from error
    if sent is None:
        try:
            sent = await message.answer_photo(
                photo, caption=caption, parse_mode=None, reply_markup=prepared,
                reply_parameters=reply_parameters,
            )
        except (TelegramBadRequest, TelegramNotFound) as error:
            logger.warning(
                "visual_png_delivery_rejected screen=%s type=%s", card.screen, type(error).__name__
            )
            return None, None
        except (
            TelegramNetworkError, TelegramServerError, ClientDecodeError, TimeoutError,
        ) as error:
            raise MathDeliveryUncertain from error
    return sent, card.voice


@lru_cache(maxsize=1)
def _finished_cover() -> bytes:
    return Path(__file__).with_name("visual_assets").joinpath("finished-result.png").read_bytes()


async def edit_visual_fallback(
    message: Message, repository: Repository, text_html: str,
    markup: InlineKeyboardMarkup | None, *, user_id_override: int | None = None,
) -> Message:
    """Replace a checkpoint in place. Never publish another message for this action."""
    from app.bot.navigation import prepare_navigation_markup

    prepared = cast(InlineKeyboardMarkup | None, prepare_navigation_markup(markup))
    edited: Message | bool
    try:
        if message.photo:
            # The caption carries the complete cumulative result. A prebuilt cover
            # removes the old block's figures even when the renderer is unavailable.
            try:
                cover = BufferedInputFile(_finished_cover(), filename="bop-finished-result.png")
                edited = await message.edit_media(
                    InputMediaPhoto(media=cover, caption=text_html, parse_mode="HTML"),
                    reply_markup=prepared,
                )
            except (OSError, TelegramBadRequest, TelegramNotFound):
                edited = await message.edit_caption(
                    caption=text_html, parse_mode="HTML", show_caption_above_media=True,
                    reply_markup=prepared,
                )
        else:
            edited = await message.edit_text(text_html, parse_mode="HTML", reply_markup=prepared)
    except (TelegramBadRequest, TelegramNotFound) as error:
        logger.warning("visual_result_edit_unavailable type=%s", type(error).__name__)
        with suppress(TelegramAPIError, OSError):
            await message.edit_reply_markup(reply_markup=None)
        return message

    sent = edited if isinstance(edited, Message) else message
    await _bind_visual(message, repository, sent, prepared, user_id_override)
    return sent
