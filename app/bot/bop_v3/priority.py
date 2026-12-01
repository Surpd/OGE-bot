"""Defer new optional renders while accepted classroom work is under way."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar

from aiogram.types import Update

from app.config import get_settings

_own_work: ContextVar[bool] = ContextVar("bop_v3_learning_work", default=False)
_active = 0
_idle: asyncio.Event | None = None


def is_learning(update: Update) -> bool:
    if message := update.message:
        return bool(message.photo or (
            message.text and not message.text.lstrip().startswith("/")
        ))
    callback = update.callback_query
    return bool(callback and callback.data and callback.data.startswith((
        "nav:begin:", "p2:check:", "ad:next:", "ad:skip:",
    )))


@contextmanager
def observe(update: Update) -> Iterator[None]:
    global _active
    if not get_settings().oge_visual_v3_user_ids or not is_learning(update):
        yield
        return
    token = _own_work.set(True)
    _active += 1
    try:
        yield
    finally:
        _active -= 1
        if not _active and _idle:
            _idle.set()
        _own_work.reset(token)


async def prefer_learning() -> None:
    """A bounded grace period retains useful photos if lessons stay busy."""
    global _idle
    if not _active or _own_work.get():
        return
    if _idle is None or _idle.is_set():
        _idle = asyncio.Event()
    with suppress(TimeoutError):
        async with asyncio.timeout(7):
            await _idle.wait()
