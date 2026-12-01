"""Optional presentation transport for the branded menu and progress cards."""

import logging
from collections.abc import Awaitable, Callable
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
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
    ReplyParameters,
)

from app.adaptive.session import Session
from app.bot.bop_history import ResultVoice, result_key
from app.bot.bop_v3 import visits
from app.bot.bop_voice import VoiceSelection, delivery_history
from app.bot.card_media import PHOTO_LIMIT as PHOTO_LIMIT
from app.bot.card_media import (
    CardImageUnavailable,
    Database,
    Photo,
    PngCache,
    RenderPng,
    image_key,
    invalid_file_id,
    send_card_photo,
)
from app.bot.presentation import MathDeliveryUncertain
from app.bot.visual_models import VisualCard, pose_for_card
from app.bot.visual_static import is_static, prebuilt_path
from app.config import get_settings
from app.persistence.repository import Repository

logger = logging.getLogger(__name__)
# Optional process-local adapter for the rendering experiment.
card_backend: Callable[[VisualCard], tuple[str, RenderPng, PngCache] | None] | None = None
_PROGRESS_CARDS = frozenset({
    "progress_numbers", "number_progress", "progress_journal", "progress_summary",
})
_SCREEN_FLAGS = {
    screen: f"oge_visual_{screen}_enabled"
    for screen in (
        "welcome", "numbers", "part2", "stories", "types",
        "number_progress", "progress_journal", "training_result",
    )
}
_SCREEN_FLAGS["progress_numbers"] = _SCREEN_FLAGS["number_progress"]
_LEARNER_SCREENS = frozenset(_SCREEN_FLAGS) | {
    "menu", "trainings", "personal_choice", "error_review",
}
_V3_SCREENS = _LEARNER_SCREENS | {
    "progress_summary", "written_state", "written_result", "saved_training", "settings",
}


def v3_enabled(screen: str, message: Message, user_id_override: int | None = None) -> bool:
    if screen not in _V3_SCREENS or not get_settings().oge_visual_v3_user_ids:
        return False
    return (message.chat.type == "private"
            and visits.enabled(screen, _viewer_id(message, user_id_override)))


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
    if v3_enabled(screen, message, user_id_override):
        return screen != "part2" or settings.oge_part2_enabled
    flag = _SCREEN_FLAGS.get(screen)
    if (
        screen not in _LEARNER_SCREENS
        or not (settings.oge_visual_learner_enabled
                or flag is not None and getattr(settings, flag)
                or screen == "part2" and settings.oge_visual_numbers_enabled)
        or settings.oge_visual_companion_only
        or (screen == "part2" and not settings.oge_part2_enabled)
        or message.chat.type != "private"
    ):
        return False
    user_id = _viewer_id(message, user_id_override)
    allowlist = settings.oge_visual_user_ids.strip()
    viewers = _allowed_users(allowlist)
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


def _card_png(card: VisualCard) -> bytes:
    path = prebuilt_path(card)
    return _read_static_png(path) if path is not None else _render_png(card)


def card_image_key(card: VisualCard, owner: int | None = None) -> str:
    if (path := prebuilt_path(card)) is not None:
        return image_key("v3-static-card" if card.v3 else "static-card", path.name)
    result = card.screen == "training_result" and card.breakdown is not None
    visible = replace(
        card, result_id="", result_scope="", voice_facts=(), pose=pose_for_card(card),
        metrics=() if result else card.metrics,
        practice=card.practice[:3] if result else card.practice,
        voice_event=(
            "progress_repeat_error" if card.voice and card.voice_event == "progress_repeat_error"
            else ""
        ),
        recommendation_action=(
            "visible" if card.voice and card.voice.is_recommendation and card.recommendation_action
            else ""
        ),
    )
    return image_key("v3-student-card" if card.v3 else "student-card",
                     (owner, visible, len(card.practice) if result else 0))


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
    use_layers = v3_enabled(card.screen, message, user_id)
    if use_layers:
        from app.bot.bop_v3.service import static_variants

        card = replace(card, v3=True)
        variants = static_variants(card)
        card = variants[(user_id or 0) % len(variants)]
    from app.bot.navigation import NavigationMessage, prepare_navigation_markup

    prepared = cast(InlineKeyboardMarkup | None, prepare_navigation_markup(markup))
    rows = prepared.inline_keyboard if prepared is not None else ()
    if card.recommendation_action and not any(
        (button.callback_data or "").partition("~")[0] == card.recommendation_action
        for row in rows
        for button in row
    ):
        card = replace(card, recommendation_action="")

    try:
        if use_layers:
            visits.ensure_current()
    except visits.StaleView:
        return message
    key = result_key(card.result_id)
    pool = getattr(repository, "_pool", None)
    sent = None
    if key is not None:
        if user_id is None or pool is None:
            return None
        store = Session(repository, user_id)
        delivering = False
        try:
            async with store.result_voice_lock() as conn:
                result = await ResultVoice.load(store, conn, key, card)
                if result is None:
                    return None

                async def before_send(displayed: VoiceSelection | None) -> None:
                    nonlocal delivering
                    delivering = False
                    await result.prepare(store, conn, key, displayed)
                    delivering = True

                sent, displayed = await _send_card(
                    message, replace(card, voice=result.selection), prepared, reply_parameters,
                    caption, edit_existing=edit_existing, edit_progress=edit_progress,
                    db=conn, before_send=before_send, owner=user_id, use_layers=use_layers,
                )
                attempted = delivering
                delivering = False
                if sent is None and attempted and result.is_new:
                    await store.reject_result_voice(conn, *key)
                if sent is not None:
                    try:
                        await result.confirm(store, conn, key, displayed)
                    except Exception:
                        # An idempotent retry also covers a lost database acknowledgement.
                        await result.confirm(store, conn, key, displayed)
        except visits.StaleView:
            return message
        except Exception as error:
            if delivering:
                raise
            logger.warning("visual_voice_storage_failed type=%s", type(error).__name__)
    else:
        visit = ""
        packed = is_static(card)
        if use_layers:
            from app.bot.bop_v3.service import is_static as v3_static

            packed = v3_static(card) and not card.personalized
        if use_layers and card.voice_event and not card.result_id and not packed:
            from app.bot.bop_v3.scene import project
            from app.bot.bop_v3.service import scene_hash

            visit = f"{card.screen}:{scene_hash(project(card))}"
        elif card.v3:
            source = message.visual_visit_id if isinstance(message, NavigationMessage) else ""
            source = source or f"message:{message.chat.id}:{message.message_id}"
            visit = f"{source}:{card.screen}"
        voice = card.voice if packed else (
            delivery_history.choose(user_id, card, visit) if user_id is not None else None
        )
        try:
            sent, displayed = await _send_card(
                message, replace(card, voice=voice), prepared, reply_parameters, caption,
                edit_existing=edit_existing, edit_progress=edit_progress,
                db=pool, use_layers=use_layers,
                owner=user_id if (
                    card.personalized or card.screen in _PROGRESS_CARDS
                    or card.screen == "training_result"
                ) else None,
            )
        except visits.StaleView:
            return message
        if sent is not None and user_id is not None:
            delivery_history.record(user_id, card, displayed, visit)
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
    db: Database | None = None,
    before_send: Callable[[VoiceSelection | None], Awaitable[None]] | None = None,
    owner: int | None = None,
    use_layers: bool = False,
) -> tuple[Message | None, VoiceSelection | None]:
    from app.bot.navigation import NavigationMessage, navigation_screen

    screen = navigation_screen(prepared)
    edit_progress = edit_progress and card.screen in _PROGRESS_CARDS
    edit_target = message if edit_existing else (
        message.visual_edit_target(progress=edit_progress)
        if isinstance(message, NavigationMessage) else None
    )
    filename = f"bop-{card.screen.replace('_', '-')}.png"

    retrying_invalid_id = False

    async def send(photo: Photo) -> Message | bool:
        nonlocal retrying_invalid_id
        if use_layers:
            visits.ensure_current()
        if before_send is not None:
            await before_send(card.voice)
        if edit_target is not None and (
            edit_existing or (screen and (reply_parameters is None or edit_progress))
        ):
            try:
                return await edit_target.edit_media(
                    InputMediaPhoto(media=photo, caption=caption, parse_mode=None),
                    reply_markup=prepared,
                )
            except (TelegramBadRequest, TelegramNotFound) as error:
                if isinstance(photo, str) and isinstance(error, TelegramBadRequest):
                    if invalid_file_id(error):
                        retrying_invalid_id = True
                        raise
                if edit_existing or retrying_invalid_id:
                    raise
                # A rejected navigation edit can be replaced by one fresh photo.
        return await message.answer_photo(
            photo, caption=caption, parse_mode=None, reply_markup=prepared,
            reply_parameters=reply_parameters,
        )

    async def deliver() -> Message | bool:
        backend: tuple[str, RenderPng, PngCache] | None
        try:
            if use_layers:
                from app.bot.bop_v3.service import prepare

                backend = prepare(card, owner)
            else:
                backend = card_backend(card) if card_backend is not None else None
        except Exception as error:
            raise CardImageUnavailable from error
        if backend is not None:
            key, render, cache = backend
            return await send_card_photo(
                message, db, key, filename, render, send, cache=cache,
                wait_png=visits.wait_png if use_layers else None,
            )
        return await send_card_photo(
            message, db, card_image_key(card, owner), filename, lambda: _card_png(card), send,
        )

    try:
        try:
            sent = await deliver()
        except CardImageUnavailable as error:
            if not isinstance(error.__cause__, OSError):
                raise
            if card.voice is not None:
                card = replace(card, voice=None)
            elif pose_for_card(card) and not is_static(card):
                card = replace(card, pose="")
            else:
                raise
            try:
                sent = await deliver()
            except CardImageUnavailable as fallback_error:
                if not pose_for_card(card) or not isinstance(fallback_error.__cause__, OSError):
                    raise
                card = replace(card, voice=None, pose="")
                sent = await deliver()
    except CardImageUnavailable as error:
        if use_layers:
            visits.ensure_current()
        logger.warning("visual_png_render_failed screen=%s type=%s",
                       card.screen, type(error.__cause__).__name__)
        return None, None
    except (TelegramBadRequest, TelegramNotFound) as error:
        logger.warning("visual_png_delivery_rejected screen=%s type=%s",
                       card.screen, type(error).__name__)
        return None, None
    except (TelegramNetworkError, TelegramServerError, ClientDecodeError, TimeoutError) as error:
        raise MathDeliveryUncertain from error
    return (sent if isinstance(sent, Message) else edit_target or message), card.voice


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
                async def send(cover: Photo) -> Message | bool:
                    return await message.edit_media(
                        InputMediaPhoto(media=cover, caption=text_html, parse_mode="HTML"),
                        reply_markup=prepared,
                    )

                edited = await send_card_photo(
                    message, getattr(repository, "_pool", None),
                    image_key("static-card", "finished-result.png"),
                    "bop-finished-result.png", _finished_cover, send,
                )
            except (CardImageUnavailable, TelegramBadRequest, TelegramNotFound):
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
    except (TelegramNetworkError, TelegramServerError, ClientDecodeError, TimeoutError) as error:
        raise MathDeliveryUncertain from error

    sent = edited if isinstance(edited, Message) else message
    await _bind_visual(message, repository, sent, prepared, user_id_override)
    return sent
