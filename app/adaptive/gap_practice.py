"""Inactive practice definitions for the #146 acceptance run. No runtime switch."""

from dataclasses import replace
from typing import Any

from app.adaptive.content_types import PracticeType
from app.math.equations import CANDIDATE_FAMILIES, EQUATION_CANDIDATE_VERSION, generate_equation
from app.math.oge17_candidates import SOURCES, VERSION
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.scenarios.stories.TARIFF import (
    COUNT_MINUTES_FAMILY,
    GB_MONTHS_FAMILY,
    MINUTES_FAMILY,
)

NUMBERS = {
    GB_MONTHS_FAMILY: 1, COUNT_MINUTES_FAMILY: 3,
    **dict.fromkeys(CANDIDATE_FAMILIES, 9), **dict.fromkeys(SOURCES, 17),
}
# Keep the existing key for minutes, so historical successes are still found.
MONTHS = PracticeType(
    MINUTES_FAMILY, "Месяцы по расходу минут или интернета", "TARIFF",
    (MINUTES_FAMILY, GB_MONTHS_FAMILY),
)
PROJECTIONS = PracticeType(
    "oge17_type_trapezoid_45", "Основания и высота при угле 45°",
    "oge17_topic_trapezoids", ("OGE17-T03",),
)
EXTENSIONS = {
    "oge09_type_linear": ("OGE09-L5",),
    "oge09_type_linear_brackets": ("OGE09-L6",),
    "oge09_type_quadratic_product": ("OGE09-K1",),
    "oge17_type_rhombus_angles": ("OGE17-R05", "OGE17-R06"),
    "oge17_type_angles": ("OGE17-P04",),
    "oge17_type_trapezoid_diagonal": ("OGE17-T09", "OGE17-T10"),
}
# Existing actions are required alongside the new ones, not inferred from them.
ACTIONS = {
    "OGE09-L5": "Убрать знаменатели",
    "OGE09-L6": "Раскрыть числитель после умножения",
    "OGE09-K5": "Приравнять готовые множители к нулю",
    "OGE09-K1": "Вынести x за скобки",
    "OGE17-R05": "Найти острый угол по перпендикуляру",
    "OGE17-R06": "Выбрать большую диагональ и найти угол с высотой",
    "OGE17-P04": "Биссектриса и параллельные стороны",
    "OGE17-T01": "Сложить части угла",
    "OGE17-T09": "Биссектриса и сумма углов треугольника",
    "OGE17-T10": "Восстановить угол по разности",
    "OGE17-T03": "Найти основание по высоте",
}
DIAGONAL_ACTION = "Найти высоту по диагонали под углом 45°"


def expanded_types(current: tuple[PracticeType, ...]) -> tuple[PracticeType, ...]:
    result = []
    for item in current:
        if item.id in EXTENSIONS:
            item = replace(item, family_ids=item.family_ids + EXTENSIONS[item.id])
        if item.id == "oge09_type_quadratic_product":
            item = replace(item, title="Нулевое произведение и общий множитель")
        result.append(item)
    return (*result, PROJECTIONS)


def candidates(state: dict[str, object], seed: int) -> list[dict[str, Any]]:
    family = str(state["selected_family_id"])
    if family in SOURCES:
        return build_task17_candidate_batch(
            state, seed, enabled_families=(family,), generator_version=VERSION,
        )
    if family not in CANDIDATE_FAMILIES:
        raise ValueError("Unknown closed practice family")
    recent = state.get("recent_fingerprints", [])
    for offset in range(32):
        p = generate_equation(family, (seed + offset) % 2**63, EQUATION_CANDIDATE_VERSION)
        if isinstance(recent, list) and p.fingerprint not in recent:
            return [p.to_snapshot()]
    return []
