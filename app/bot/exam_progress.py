"""Telegram labels and routes for exam-number progress."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app.adaptive.content_types import TYPES_BY_ID, types_for_number
from app.adaptive.engine import CURRENT
from app.adaptive.session import BLOCK_SIZE
from app.adaptive.skills import title
from app.adaptive.store import sync
from app.config import get_settings

if TYPE_CHECKING:
    from app.adaptive.exam_progress import ExamProgress

STAGE_LABELS = {
    "unchecked": "Не проверено",
    "practice": "Закрепляется",
    "check": "Нужна проверка",
    "gap": "Нужна практика",
    "confirmed": "Закреплено",
}
TILE_LABELS = {
    **STAGE_LABELS,
    "unchecked": "Нет данных",
    "check": "Проверить",
    "gap": "Трудности",
}


def type_title(identifier: str) -> str:
    item = TYPES_BY_ID.get(identifier)
    return item.title if item else title(identifier)


def type_action(number: int, identifier: str) -> str:
    for index, item in enumerate(types_for_number(number)):
        if item.id == identifier:
            return f"train:g:{number}:0:{-(1 << index)}:{BLOCK_SIZE}:0"
    if number <= 5:
        return f"train:family:{identifier}"
    return f"train:number:{number}"


def type_status(state: Mapping[str, Any]) -> str:
    stage = state.get("stage", "unchecked")
    label = STAGE_LABELS[stage]
    if stage == "confirmed" and state.get("review_due"):
        return f"{label} · пора повторить"
    if stage in {"gap", "practice", "check"} and state.get("window"):
        detail = (
            f"зачтено {state['practice']}, цель — {state['target']} из {state['window']}"
        )
        if state.get("missing") and state["practice"] >= state["target"]:
            detail = "осталось проверить · " + state["missing"][0]
        return f"{label} · {detail}"
    return label


def number_status(state: Mapping[str, Any]) -> str:
    label = STAGE_LABELS[state["stage"]]
    return f"{label} · типы: {state['confirmed']}/{state['total']}" if state["total"] else label


def exam_progress_enabled() -> bool:
    return get_settings().oge_exam_progress_enabled


async def load_exam_progress(
    repository: Any, learner: int, available: dict[str, int],
) -> ExamProgress | None:
    if not exam_progress_enabled() or (pool := getattr(repository, "_pool", None)) is None:
        return None

    from app.adaptive.exam_progress import load_progress

    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            """SELECT id, EXISTS(SELECT FROM adaptive_dirty d WHERE d.owner=u.id)
            OR EXISTS(SELECT FROM adaptive_skills s WHERE s.owner=u.id AND policy<>$2) pending
            FROM users u WHERE u.telegram_user_id=$1""",
            learner, CURRENT.version,
        )
        if row is None:
            return None
        if row["pending"]:
            await sync(conn, row["id"])
        return await load_progress(conn, row["id"], available, datetime.now(UTC))
