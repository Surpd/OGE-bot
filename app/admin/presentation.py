"""Assemble a Telegram report without binding it to a chat or storage."""

from dataclasses import dataclass
from typing import Any

from aiogram.types import InlineKeyboardMarkup

from app.admin.screens import LABELS, Data, screen_copy
from app.admin.visuals import render_summary
from app.bot.visual_delivery import PHOTO_LIMIT, build_visual


@dataclass(frozen=True)
class AdminView:
    text: str
    markup: InlineKeyboardMarkup
    photo: bytes | None = None
    caption: str | None = None


def render_admin_view(screen: str, data: Data, **context: Any) -> AdminView:
    screen = screen if screen in LABELS else "home"
    copy = screen_copy(screen, data, **context)
    photo = build_visual(screen, lambda: render_summary(screen, data, **context))
    if photo is not None and 0 < len(photo) <= PHOTO_LIMIT:
        return AdminView(copy.text, copy.markup, photo)
    return AdminView(copy.text, copy.markup)
