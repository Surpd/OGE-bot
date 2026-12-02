"""Bounded caches for rendered cards and Telegram's bot-specific photo IDs."""

import asyncio
import json
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict, is_dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from inspect import isawaitable, iscoroutinefunction
from pathlib import Path
from uuid import UUID

import asyncpg
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, Message

logger = logging.getLogger(__name__)
PHOTO_LIMIT = 10 * 1024 * 1024
PNG_LIMIT = 128
PNG_BYTES = 32 * 1024 * 1024
FILE_LIMIT = 2048
LAYOUT_VERSION = 1

Photo = str | BufferedInputFile
type Database = asyncpg.Connection | asyncpg.Pool
type RenderPng = Callable[[], bytes] | Callable[[], Awaitable[bytes]]


class CardImageUnavailable(ValueError):
    """The card could not be prepared. No message was sent."""


@lru_cache(maxsize=1)
def _artwork_version() -> str:
    app = Path(__file__).resolve().parents[1]
    assets = app / "bot" / "visual_assets"
    paths = [*assets.glob("*.png"), *assets.glob("bop/*.png"), *assets.glob("static/*.png"),
             *app.joinpath("admin", "visuals").rglob("*.py")]
    paths.extend(app / path for path in (
        "bot/visual_cards.py", "bot/visual_models.py", "bot/progress_image.py",
        "admin/visuals.py", "admin/screens.py", "persistence/training_insights.py",
    ))
    version = sha256()
    for path in sorted(paths):
        if path.is_file():
            version.update(str(path.relative_to(app).as_posix()).encode())
            version.update(sha256(path.read_bytes()).digest())
    return version.hexdigest()


def _normalize(data: object) -> object:
    if isinstance(data, Mapping):
        return {str(key): _normalize(value) for key, value in data.items()}
    if isinstance(data, list | tuple):
        return [_normalize(value) for value in data]
    if is_dataclass(data) and not isinstance(data, type):
        return _normalize(asdict(data))
    if isinstance(data, date | UUID | Decimal):
        return str(data)
    return data


def image_key(kind: str, data: object) -> str:
    """Fingerprint the display inputs without including callback or navigation state."""
    content = json.dumps(
        [LAYOUT_VERSION, _artwork_version(), kind, _normalize(data)],
        ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    return sha256(content.encode()).hexdigest()


class PngCache:
    def __init__(self, *, max_bytes: int | None = None, cancel_unused: bool = False) -> None:
        self.max_bytes = PNG_BYTES if max_bytes is None else max_bytes
        self._ready: OrderedDict[str, bytes] = OrderedDict()
        self._pending: dict[str, asyncio.Task[bytes]] = {}
        self._bytes = 0
        self._cancel_unused = cancel_unused
        self._waiters: dict[asyncio.Task[bytes], int] = {}

    @property
    def size_bytes(self) -> int:
        return self._bytes

    def clear(self) -> None:
        self._ready.clear()
        self._bytes = 0

    async def get(self, key: str, render: RenderPng) -> bytes:
        if key in self._ready:
            self._ready.move_to_end(key)
            return self._ready[key]
        task = self._pending.get(key)
        if task is None:
            task = asyncio.create_task(self._render(key, render))
            self._pending[key] = task
            task.add_done_callback(_retrieve_exception)
        if not self._cancel_unused:
            return await asyncio.shield(task)
        self._waiters[task] = self._waiters.get(task, 0) + 1
        try:
            return await asyncio.shield(task)
        finally:
            remaining = self._waiters[task] - 1
            if remaining:
                self._waiters[task] = remaining
            else:
                del self._waiters[task]
                if not task.done():
                    if self._pending.get(key) is task:
                        del self._pending[key]
                    task.cancel()

    async def _render(self, key: str, render: RenderPng) -> bytes:
        try:
            try:
                result: bytes | Awaitable[bytes]
                if iscoroutinefunction(render):
                    result = render()
                else:
                    result = await asyncio.to_thread(render)
                png = await result if isawaitable(result) else result
                if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > PHOTO_LIMIT:
                    raise ValueError("Invalid visual PNG")
            except Exception as error:
                raise CardImageUnavailable from error
            if len(png) <= self.max_bytes:
                self._ready[key] = png
                self._bytes += len(png)
                while len(self._ready) > PNG_LIMIT or self._bytes > self.max_bytes:
                    _, evicted = self._ready.popitem(last=False)
                    self._bytes -= len(evicted)
            return png
        finally:
            if self._pending.get(key) is asyncio.current_task():
                self._pending.pop(key, None)


def _retrieve_exception(task: asyncio.Task[bytes]) -> None:
    if not task.cancelled():
        task.exception()


png_cache = PngCache()


async def _lookup(db: Database, bot_id: int, key: str) -> str | None:
    value: str | None = await db.fetchval(
        """SELECT file_id FROM telegram_card_files
           WHERE bot_id=$1 AND image_key=$2 AND updated_at >= now() - interval '30 days'""",
        bot_id, key,
    )
    return value


async def _forget(db: Database, bot_id: int, key: str, file_id: str) -> None:
    await db.execute(
        "DELETE FROM telegram_card_files WHERE bot_id=$1 AND image_key=$2 AND file_id=$3",
        bot_id, key, file_id,
    )


async def _save(db: Database, bot_id: int, key: str, file_id: str) -> None:
    if isinstance(db, asyncpg.Pool):
        async with db.acquire() as connection:
            await _write(connection, bot_id, key, file_id)
    else:
        await _write(db, bot_id, key, file_id)


async def _write(db: asyncpg.Connection, bot_id: int, key: str, file_id: str) -> None:
    async with db.transaction():
        # Serialize eviction across workers using the same bot. Normal reads don't lock.
        await db.execute("SELECT pg_advisory_xact_lock(74120612, hashint8($1::bigint))", bot_id)
        await db.execute(
            """INSERT INTO telegram_card_files(bot_id, image_key, file_id)
               VALUES ($1, $2, $3)
               ON CONFLICT (bot_id, image_key) DO UPDATE
               SET file_id=excluded.file_id, updated_at=now()""",
            bot_id, key, file_id,
        )
        await db.execute(
            """DELETE FROM telegram_card_files
               WHERE bot_id=$1 AND (updated_at < now() - interval '30 days' OR image_key IN (
                   SELECT image_key FROM telegram_card_files WHERE bot_id=$1
                   ORDER BY updated_at DESC, image_key DESC OFFSET $2))""",
            bot_id, FILE_LIMIT,
        )


def invalid_file_id(error: TelegramBadRequest) -> bool:
    detail = error.message.lower().removeprefix("bad request: ").strip()
    return detail.startswith("wrong remote file identifier specified:") or detail in {
        "wrong file identifier/http url specified",
        "wrong file identifier",
        "invalid file id",
        "invalid file_id",
        "file_id not found",
        "file reference expired",
        "file_reference_expired",
    }


async def send_card_photo(
    message: Message, db: Database | None, key: str, filename: str,
    render: RenderPng, send: Callable[[Photo], Awaitable[Message | bool]],
    *, cache: PngCache | None = None,
    wait_png: Callable[[Awaitable[bytes]], Awaitable[bytes]] | None = None,
) -> Message | bool:
    """Reuse by bot and image key, tolerating cache outages and definitive stale IDs."""
    bot = getattr(message, "bot", None) if db is not None else None
    bot_id = bot.id if bot is not None else None
    if db is not None and bot_id is not None:
        try:
            file_id = await _lookup(db, bot_id, key)
        except Exception as error:
            logger.warning("card_file_read_failed type=%s", type(error).__name__)
            file_id = None
        if file_id is not None:
            try:
                return await send(file_id)
            except TelegramBadRequest as error:
                if not invalid_file_id(error):
                    raise
                try:
                    await _forget(db, bot_id, key, file_id)
                except Exception as forget_error:
                    logger.warning("card_file_delete_failed type=%s", type(forget_error).__name__)

    pending = (png_cache if cache is None else cache).get(key, render)
    png = await (pending if wait_png is None else wait_png(pending))
    sent = await send(BufferedInputFile(png, filename=filename))
    if db is not None and bot_id is not None and isinstance(sent, Message) and sent.photo:
        try:
            best = max(sent.photo, key=lambda size: size.width * size.height)
            await _save(db, bot_id, key, best.file_id)
        except Exception as error:
            # Never send again after an accepted upload.
            logger.warning("card_file_save_failed type=%s", type(error).__name__)
    return sent
