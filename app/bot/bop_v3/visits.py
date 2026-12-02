"""Navigation freshness for overlapping updates within one bot process."""

import asyncio
from collections.abc import Awaitable, Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache

from aiogram.types import Update

from app.config import get_settings


@lru_cache(maxsize=16)
def allowed_ids(value: str) -> frozenset[int]:
    parts = [part.strip() for part in value.split(",")]
    if not all(part.isascii() and part.isdecimal() and len(part) <= 20 for part in parts):
        return frozenset()
    return frozenset(int(part) for part in parts if int(part) > 0)


def audience_enabled() -> bool:
    settings = get_settings()
    return not settings.oge_visual_companion_only and (
        settings.oge_visual_v3_all_users or bool(allowed_ids(settings.oge_visual_v3_user_ids))
    )


def enabled(screen: str, user_id: int | None) -> bool:
    settings = get_settings()
    return (user_id is not None and user_id > 0
            and (settings.oge_visual_v3_all_users
                 or user_id in allowed_ids(settings.oge_visual_v3_user_ids))
            and not settings.oge_visual_companion_only
            and (not screen or screen not in {
                part.strip() for part in settings.oge_visual_v3_disabled_screens.split(",")
            }))


class StaleView(Exception):
    pass


@dataclass
class Visit:
    update_id: int
    group: "Visits"
    stale: asyncio.Event = field(default_factory=asyncio.Event)
    claimed: bool = False


@dataclass
class Visits:
    latest: int = -1
    active: list[Visit] = field(default_factory=list)


_active: dict[tuple[int, int], Visits] = {}
_current: ContextVar[Visit | None] = ContextVar("bop_v3_current_visit", default=None)


@contextmanager
def track(update: Update, bot_id: int) -> Iterator[None]:
    callback = update.callback_query
    message = update.message
    user = callback.from_user if callback else message.from_user if message else None
    callback_message = callback.message if callback else None
    chat = callback_message.chat if callback_message else message.chat if message else None
    if not user or not chat or chat.type != "private" or not enabled("", user.id):
        yield
        return
    key = bot_id, user.id
    group = _active.setdefault(key, Visits())
    visit = Visit(update.update_id, group)
    group.active.append(visit)
    token = _current.set(visit)
    try:
        words = message.text.split(maxsplit=1) if message and message.text else []
        if words and words[0].partition("@")[0] == "/start":
            claim()
        yield
    finally:
        _current.reset(token)
        group.active.remove(visit)
        if not group.active:
            del _active[key]


def claim() -> None:
    """Call after a callback claims its existing persisted navigation revision."""
    if (visit := _current.get()) is None:
        return
    visit.claimed = True
    visit.group.latest = max(visit.group.latest, visit.update_id)
    for active in visit.group.active:
        if active.claimed and active.update_id < visit.group.latest:
            active.stale.set()


def is_current() -> bool:
    visit = _current.get()
    return not visit or not visit.stale.is_set()


def ensure_current() -> None:
    if not is_current():
        raise StaleView


async def wait_png(awaitable: Awaitable[bytes]) -> bytes:
    visit = _current.get()
    if not visit or not visit.claimed:
        return await awaitable
    png = asyncio.ensure_future(awaitable)
    stale = asyncio.create_task(visit.stale.wait())
    try:
        await asyncio.wait((png, stale), return_when=asyncio.FIRST_COMPLETED)
        if visit.stale.is_set():
            raise StaleView
        return png.result()
    finally:
        stale.cancel()
        if not png.done():
            png.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await png
