"""Telegram labels and routes for exam-number progress."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app.adaptive.content_types import TYPES_BY_ID, types_for_number
from app.adaptive.engine import CURRENT
from app.adaptive.gap_practice import MONTHS
from app.adaptive.session import BLOCK_SIZE
from app.adaptive.skills import title
from app.adaptive.store import sync
from app.config import get_settings

if TYPE_CHECKING:
    from app.adaptive.exam_progress import ExamProgress

STAGE_LABELS = {
    "unchecked": "Ещё не проверено",
    "practice": "Закрепляется",
    "check": "Нужно проверить",
    "gap": "Нужно потренировать",
    "confirmed": "Закреплено",
}
TILE_LABELS = {
    **STAGE_LABELS,
    "unchecked": "Нет данных",
    "practice": "В работе",
    "check": "Проверить",
    "gap": "Трудности",
}
EXAM_RULE = (
    "Для закрепления типа засчитываются новые варианты, решённые с первой попытки без "
    "подсказки. У каждого типа своя цель, например 4 зачёта из 5 последних проверок. "
    "Если у типа есть разные действия, нужно показать каждое.\n\n"
    "Исправление со второй попытки, решение с подсказкой и разбор остаются в истории. "
    "Пропуск и обычный повтор не меняют зачёт. После полного круга короткой серии "
    "через сутки возможна повторная проверка без XP.\n\n"
    "Номер закреплён, когда закреплены все его типы. После перерыва полезно повторить "
    "закреплённый тип. Этот прогресс показывает, что получилось в тренировках."
)


def type_title(identifier: str) -> str:
    if identifier == MONTHS.id:
        return MONTHS.title
    item = TYPES_BY_ID.get(identifier)
    return item.title if item else title(identifier)


def type_action(number: int, identifier: str, state: Mapping[str, Any] | None = None) -> str:
    for index, item in enumerate(types_for_number(number)):
        if item.id == identifier:
            if (state and (focus := state.get("focus")) and
                    (state.get("last") in {"helped", "wrong"} or
                     (state.get("missing") and state.get("stage") != "unchecked"))):
                return f"train:family:{focus[0]}"
            return f"train:g:{number}:0:{-(1 << index)}:{BLOCK_SIZE}:0"
    if number <= 5:
        family = state["focus"][0] if state and state.get("focus") else identifier
        return f"train:family:{family}"
    return f"train:number:{number}"


def type_status(state: Mapping[str, Any]) -> str:
    stage = state.get("stage", "unchecked")
    label = STAGE_LABELS[stage]
    if stage == "confirmed":
        if state.get("review_due"):
            return f"{label} · {state.get('next') or 'пора повторить'}"
        return label
    parts = ["Есть новое действие" if state.get("expanded") else label]
    if stage != "unchecked" and state.get("window"):
        parts.append(f"зачтено {state['practice']} из {state['target']}")
    step = state.get("next", "")
    if stage in {"gap", "check"} and step:
        parts.append(step)
    if (missing := state.get("missing")) and (missing[0] not in step or stage == "unchecked"):
        parts.append(f"проверить: {missing[0]}")
    elif missing and stage == "practice":
        parts.append(step)
    return " · ".join(parts)


def number_status(state: Mapping[str, Any]) -> str:
    label = STAGE_LABELS[state["stage"]]
    if not state["total"]:
        return label
    if state["stage"] == "confirmed":
        return f"{label} · все типы ({state['confirmed']} из {state['total']})"
    return f"{label} · закреплено типов {state['confirmed']} из {state['total']}"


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
