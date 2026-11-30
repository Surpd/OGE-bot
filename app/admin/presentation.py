"""Assemble a Telegram report without binding it to a chat or storage."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from aiogram.types import InlineKeyboardMarkup

from app.admin.screens import LABELS, MOSCOW, Data, page_rows, screen_copy
from app.admin.visuals import render_summary, summary_period_label
from app.bot.card_media import image_key
from app.bot.visual_delivery import PHOTO_LIMIT, build_visual


@dataclass(frozen=True)
class AdminView:
    text: str
    markup: InlineKeyboardMarkup
    photo: bytes | None = None
    caption: str | None = None


@dataclass(frozen=True)
class AdminCard:
    text: str
    markup: InlineKeyboardMarkup
    image_key: str
    render: Callable[[], bytes]


def prepare_admin_card(
    screen: str, data: Data, *, revision: str = "preview", **context: Any
) -> AdminCard:
    screen = screen if screen in LABELS else "home"
    copy = screen_copy(screen, data, revision=revision, **context)
    image_context = dict(context)
    period = image_context.pop("period", "7")
    window = image_context.pop("window", None)
    updated_at = image_context.pop("updated_at", None)
    if screen == "usage":
        image_context["period"] = period
    if screen not in {"home", "system"}:
        image_context.pop("companion_status", None)
    if screen != "system_details":
        image_context.pop("release", None)
    if screen == "learners" and not data.get("unavailable"):
        # Names and selectors belong to buttons on this screen.
        image_data: Data = {
            "count": len(page_rows(screen, data, image_context.get("page", 0))),
            "total": data.get("total"),
        }
    else:
        image_data = data
    key = image_key(
        f"admin:{screen}",
        {
            "data": image_data,
            "context": image_context,
            "window": summary_period_label(window, period if screen != "tools" else ""),
            "updated": updated_at.astimezone(MOSCOW).strftime("%H:%M") if updated_at else "",
        },
    )

    def render() -> bytes:
        photo = render_summary(screen, data, **context)
        if photo is None or not 0 < len(photo) <= PHOTO_LIMIT:
            raise ValueError("Invalid admin photo")
        return photo

    return AdminCard(copy.text, copy.markup, key, render)


def render_admin_view(screen: str, data: Data, **context: Any) -> AdminView:
    card = prepare_admin_card(screen, data, **context)
    return AdminView(card.text, card.markup, build_visual(screen, card.render))
