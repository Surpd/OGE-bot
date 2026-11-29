"""Owner-only Telegram controller for analytics in the isolated companion bot."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

import asyncpg
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InputMediaPhoto,
    Message,
)

from app.admin.presentation import AdminCard, prepare_admin_card
from app.admin.screens import LABELS
from app.bot.card_media import CardImageUnavailable, invalid_file_id, send_card_photo

PERIODS = {"today", "7", "28"}
logger = logging.getLogger("oge_trainer")


def start_payload(text: str | None) -> str:
    words = (text or "").split(maxsplit=1)
    return words[1].strip() if len(words) == 2 else ""


def _parse_action(action: str, state: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    """Return view, load args, and stable state key for a compact callback action."""
    period = state.get("admin_period", "7")
    if period not in PERIODS:
        period = "7"
    is_period_filter = action.startswith("period:")
    is_detail_toggle = action in {"expand", "collapse"}
    if is_detail_toggle:
        # Older production keyboards exposed expanded text reports. Keep their
        # callbacks harmless and route them back to the current compact screen.
        action = state.get("admin_screen", "home")
    if is_period_filter:
        candidate = action.partition(":")[2]
        if candidate in PERIODS:
            state["admin_period"] = period = candidate
        action = state.get("admin_screen", "home")
    if action == "refresh":
        action = state.get("admin_screen", "home")
        if action not in LABELS:
            action = "home"
        state["admin_refresh"] = True
    args: dict[str, Any] = {}
    screen = action
    try:
        if action.startswith("learners:"):
            screen = "learners"
            args["page"] = max(0, int(action.split(":", 1)[1]))
        elif action.startswith("learner:"):
            screen = "learner"
            selector = action.split(":", 1)[1]
            if selector.isdecimal():
                learner_keys = state.get("admin_learner_keys", [])
                index = int(selector)
                if index >= len(learner_keys) or not learner_keys[index]:
                    raise ValueError("Invalid learner selection")
                args["key"] = str(learner_keys[index])
            else:
                # Old revision-bound callbacks used the UUID directly.
                args["key"] = selector
        elif action.startswith("types:"):
            _, number, page, sort = (action.split(":", 3) + ["sample"] * 4)[:4]
            screen = "types"
            args.update(number=int(number), page=max(0, int(page)), sort=sort)
        elif action.startswith("tasks:"):
            screen = "tasks"
            args["page"] = max(0, int(action.split(":", 1)[1]))
        elif action.startswith("task:"):
            screen = "task"
            args["number"] = int(action.split(":", 1)[1])
        elif action.startswith("detail:"):
            _, number_raw, index_raw = action.split(":", 2)
            screen = "task"
            family_keys = state.get("admin_type_keys", [])
            selected = int(index_raw)
            if selected < 0 or selected >= len(family_keys):
                raise ValueError("Invalid family selection")
            args.update(number=int(number_raw), key=family_keys[selected])
        elif action.startswith("written:"):
            screen = "written"
            parts = action.split(":")
            args["number"] = int(parts[1])
            if len(parts) == 3:
                args["page"] = max(0, int(parts[2]))
        elif action.startswith("written_scores:"):
            screen = "written_scores"
            parts = action.split(":")
            if len(parts) not in (2, 3):
                raise ValueError("Invalid written score selection")
            args["number"] = int(parts[1])
            if len(parts) == 3:
                args["page"] = max(0, int(parts[2]))
        elif action.startswith("modes:"):
            screen = "modes"
            args["page"] = max(0, int(action.split(":", 1)[1]))
        elif action.startswith("activity_days:"):
            screen = "activity_days"
            args["page"] = max(0, int(action.split(":", 1)[1]))
        elif action.startswith("replays:"):
            screen = "replays"
            args["page"] = max(0, int(action.split(":", 1)[1]))
    except (ValueError, TypeError, IndexError):
        screen, args = "home", {}
    context_screens = {"task_help", "task_errors"}
    if screen in context_screens and isinstance(state.get("admin_args"), dict):
        args = {
            name: state["admin_args"][name]
            for name in ("number", "key")
            if name in state["admin_args"]
        }
    if (is_period_filter or is_detail_toggle) and isinstance(state.get("admin_args"), dict):
        args = dict(state["admin_args"])
    if screen not in LABELS:
        screen, args = "home", {}
    return screen, args, period


async def present_admin(
    message: Message,
    state: dict[str, Any],
    service: Any,
    companion: Any,
    *,
    action: str = "home",
    callback: CallbackQuery | None = None,
) -> None:
    # Prepare navigation state separately. A failed Telegram delivery must leave
    # the currently visible menu revision valid and usable.
    next_state = deepcopy(state)
    next_state["active"] = False
    next_state["revision"] = None
    next_state["actions"] = []
    is_refresh = action == "refresh"
    is_back = action == "back"
    last_args = next_state.get("admin_args", {})
    if is_back:
        history = next_state.get("admin_history", [])
        previous = history.pop() if history else state.get("admin_back")
        next_state["admin_history"] = history
        if isinstance(previous, dict):
            action = previous.get("action", "home")
            last_args = previous.get("args", {})
        else:
            action = "home"
    screen, args, period = _parse_action(action, next_state)
    if is_back and isinstance(last_args, dict):
        args = dict(last_args)
    if is_refresh and not args and isinstance(last_args, dict):
        args = dict(last_args)
    next_state.pop("admin_expanded", None)
    refresh = bool(next_state.pop("admin_refresh", False))
    revision = secrets.token_hex(5)
    if callback is not None:
        await callback.answer()
    report = None
    load_unavailable: str | None = None
    try:
        if screen != "tools":
            service_screen = screen
            service_args = dict(args)
            if screen in {"retention", "modes", "activity_days"}:
                service_screen = "usage"
                service_args.clear()
            elif screen in {"task_help", "task_errors"}:
                service_screen = "task"
            elif screen == "written_scores":
                service_screen = "written"
            elif screen in {"cost_diagnostics", "cost_checks"}:
                service_screen = "cost"
            elif screen == "system_details":
                service_screen = "system"
            report = await service.load(service_screen, period, refresh=refresh, **service_args)
    except TimeoutError as exc:
        load_unavailable = "timeout"
        logger.warning("admin_report_timeout view=%s type=%s", screen, type(exc).__name__)
    except Exception as exc:
        # Operational detail stays in server logs; this private view gets no exception text.
        logger.warning("admin_report_failed view=%s type=%s", screen, type(exc).__name__)
        load_unavailable = "error"
    data: Mapping[str, Any] = getattr(report, "data", {}) if report is not None else {}
    unavailable = getattr(
        report,
        "unavailable",
        None if screen == "tools" else load_unavailable or "unavailable",
    )
    data = dict(data)
    if unavailable:
        data["unavailable"] = unavailable
    if screen == "types":
        next_state["admin_type_keys"] = [
            str(row.get("family_id", "")) for row in data.get("rows", [])
        ]
    if screen == "learners":
        next_state["admin_learner_keys"] = [
            str(row.get("user_id", "")) for row in data.get("rows", [])
        ]
    view = prepare_admin_card(
        screen,
        data,
        revision=revision,
        period=period,
        companion_status=getattr(companion, "status", "unavailable"),
        release=getattr(companion, "sha", ""),
        window=getattr(report, "window", None),
        number=args.get("number", 0),
        page=args.get("page", 0),
        sort=args.get("sort", "sample"),
        family_id=args.get("key", "") if screen in {"task", "task_help", "task_errors"} else "",
        updated_at=getattr(report, "updated_at", None),
    )
    markup = view.markup
    next_state.update(
        {
            "admin_active": True,
            "admin_screen": screen,
            "admin_args": args,
            "admin_revision": revision,
            "admin_actions": [
                button.callback_data.split(":", 2)[2]
                for row in markup.inline_keyboard
                for button in row
                if button.callback_data and button.callback_data.startswith(f"adm:{revision}:")
            ],
        }
    )
    media_pool: asyncpg.Pool | None = getattr(service, "media_pool", None)
    allow_photo = True
    if callback is not None and message.photo:
        stale_photo = False

        async def edit_photo(photo: str | BufferedInputFile) -> Message | bool:
            nonlocal stale_photo
            try:
                return await message.edit_media(
                    media=InputMediaPhoto(media=photo), reply_markup=markup
                )
            except TelegramBadRequest as error:
                if isinstance(photo, str) and invalid_file_id(error):
                    stale_photo = True
                raise

        try:
            edited = await send_card_photo(
                message, media_pool, view.image_key, "bop-admin.png", view.render, edit_photo
            )
        except CardImageUnavailable:
            allow_photo = False
        except TelegramBadRequest:
            # A stale identifier already triggered its one replacement upload.
            allow_photo = not stale_photo
        else:
            next_state["admin_menu"] = (
                edited.message_id if isinstance(edited, Message) else message.message_id
            )
            _replace_state(state, next_state)
            return
    old_message_id = message.message_id if callback is not None else next_state.get("admin_menu")
    sent = await _send_view(
        message, view, media_pool, allow_photo=allow_photo,
        edit_text_on_render_failure=callback is not None and not message.photo,
    )
    next_state["admin_menu"] = sent.message_id
    _replace_state(state, next_state)
    await _delete_previous_menu(message, old_message_id, sent.message_id)


def _replace_state(state: dict[str, Any], next_state: dict[str, Any]) -> None:
    state.clear()
    state.update(next_state)


async def _send_view(
    message: Message,
    view: AdminCard,
    media_pool: asyncpg.Pool | None,
    *,
    allow_photo: bool,
    edit_text_on_render_failure: bool,
) -> Message:
    if allow_photo:
        async def send_photo(photo: str | BufferedInputFile) -> Message:
            return await message.answer_photo(photo, reply_markup=view.markup)

        try:
            sent = await send_card_photo(
                message, media_pool, view.image_key, "bop-admin.png", view.render, send_photo
            )
            assert isinstance(sent, Message)
            return sent
        except CardImageUnavailable:
            if edit_text_on_render_failure:
                try:
                    edited = await message.edit_text(
                        view.text,
                        reply_markup=view.markup,
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                    )
                    return edited if isinstance(edited, Message) else message
                except TelegramBadRequest:
                    pass
        except TelegramBadRequest as exc:
            logger.warning("admin_photo_rejected type=%s", type(exc).__name__)
    return await message.answer(
        view.text,
        reply_markup=view.markup,
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def _delete_previous_menu(message: Message, previous_id: object, replacement_id: int) -> None:
    if not isinstance(previous_id, int) or previous_id == replacement_id:
        return
    bot = message.bot
    if bot is None:
        return
    try:
        await bot.delete_message(message.chat.id, previous_id)
    except TelegramAPIError as exc:
        # A replaced message can no longer authorize callbacks. Keep Telegram's
        # harmless cleanup failure out of the report path.
        logger.info("admin_previous_menu_cleanup_rejected type=%s", type(exc).__name__)


async def handle_admin_update(
    message: Message,
    state: dict[str, Any],
    service: Any,
    companion: Any,
    callback: CallbackQuery | None = None,
) -> bool | str:
    """Handle explicit dashboard start and revision-bound navigation only."""
    if callback and (callback.data or "").startswith("adm:"):
        parts = (callback.data or "").split(":", 2)
        if (
            len(parts) != 3
            or parts[1] != state.get("admin_revision")
            or message.message_id != state.get("admin_menu")
            or parts[2] not in state.get("admin_actions", [])
        ):
            await callback.answer("Эта кнопка устарела. Откройте /start.", show_alert=False)
            return True
        action = parts[2]
        next_state = deepcopy(state)
        if action not in {"back", "refresh", "expand", "collapse"} and not action.startswith(
            "period:"
        ):
            history = next_state.setdefault("admin_history", [])
            history.append(
                {
                    "action": next_state.get("admin_screen", "home"),
                    "args": next_state.get("admin_args", {}),
                    "period": next_state.get("admin_period", "7"),
                }
            )
            del history[:-10]
        if action == "tools_open":
            await callback.answer()
            next_state["admin_active"] = False
            next_state["admin_revision"] = None
            next_state["admin_actions"] = []
            _replace_state(state, next_state)
            return "tools"
        if action == "qa_family":
            await callback.answer()
            next_state["admin_active"] = False
            next_state["admin_revision"] = None
            next_state["admin_actions"] = []
            _replace_state(state, next_state)
            return "qa_family"
        await present_admin(
            message, next_state, service, companion, action=action, callback=callback
        )
        _replace_state(state, next_state)
        return True
    text = message.text or ""
    words = text.split(maxsplit=1)
    if words and words[0].split("@")[0] == "/start":
        # `start=qa` is the explicit deep link back to the established exact-test UI.
        if start_payload(text) == "qa":
            return False
        next_state = deepcopy(state)
        next_state["admin_history"] = []
        await present_admin(message, next_state, service, companion)
        _replace_state(state, next_state)
        return True
    if state.get("admin_active"):
        return True
    return False
