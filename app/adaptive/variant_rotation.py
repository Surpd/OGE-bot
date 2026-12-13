"""Rank fresh conditions inside the already selected mathematical family."""

import json
import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from uuid import UUID

import asyncpg

from app.adaptive.content_types import TYPES_BY_FAMILY
from app.math import (
    oge17_candidates,
    variation_06_08,
    variation_09_12,
    variation_13_15,
    variation_16,
    variation_17,
    variation_18,
    variation_19,
)
from app.math.probability import GRAPH_FAMILIES, INDEPENDENT_TRIALS

VARIANT_ROTATION = "content_variation"
ROTATION_VERSION = 1
_HISTORY_LENGTH = 10
# These builders already order their finite pool or use explicit event rotation.
_NATIVE_ROTATION = frozenset({INDEPENDENT_TRIALS, *GRAPH_FAMILIES, *oge17_candidates.SOURCES})
_NARROW_FAMILIES = frozenset().union(
    variation_06_08.NARROW_FAMILIES,
    variation_09_12.NARROW_FAMILIES,
    variation_13_15.NARROW_FAMILIES,
    variation_16.NARROW_FAMILIES,
    variation_18.NARROW_FAMILIES,
)


def uses_variant_rotation(scope: Mapping[str, Any], family: str) -> bool:
    return (
        scope.get(VARIANT_ROTATION) == ROTATION_VERSION
        and family.startswith("OGE")
        and family in TYPES_BY_FAMILY
        and family not in _NATIVE_ROTATION
        and family not in _NARROW_FAMILIES
    )


def content_axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    if not family.startswith("OGE") or family not in TYPES_BY_FAMILY:
        return {}
    number = int(family[3:5])
    if number <= 8:
        return variation_06_08.axes(family, snapshot)
    if number <= 12:
        return variation_09_12.axes(family, snapshot)
    if number <= 15:
        return variation_13_15.axes(family, snapshot)
    if number == 16:
        return variation_16.axes(family, snapshot)
    if number == 17:
        return variation_17.axes(family, snapshot)
    if number == 18:
        return variation_18.axes(family, snapshot)
    return variation_19.axes(family, snapshot)


def _selection_axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    result = content_axes(family, snapshot)
    if family.startswith("OGE19-") and isinstance(snapshot.get("answer_mask"), str):
        result["Позиции ответа"] = snapshot["answer_mask"]
    return result


async def recent_content(
    conn: asyncpg.Connection | asyncpg.Pool,
    owner: UUID,
    family: str,
) -> list[dict[str, str]]:
    rows = await conn.fetch(
        """SELECT snapshot FROM issued_problems WHERE user_id=$1 AND family_id=$2
           ORDER BY issued_at DESC,id DESC LIMIT $3""",
        owner,
        family,
        _HISTORY_LENGTH,
    )
    return [_selection_axes(family, json.loads(row["snapshot"])) for row in rows]


def _rank(
    axes: Mapping[str, str],
    history: Sequence[Mapping[str, str]],
) -> tuple[bool, float, float]:
    previous = history[0]
    width = max(len(axes), 1)
    recent = sum(previous.get(k) == v for k, v in axes.items()) / width
    frequency = (
        sum(sum(old.get(k) == v for old in history) / len(history) for k, v in axes.items()) / width
    )
    # Compare independently on each axis so a fresh tuple of common values
    # does not crowd out a genuinely underrepresented mathematical form.
    return axes == previous, recent + frequency, frequency


def _candidate_rank(
    family: str, snapshot: Mapping[str, Any], axes: Mapping[str, str],
    history: Sequence[Mapping[str, str]],
) -> tuple[bool, float, float]:
    if not family.startswith("OGE19-"):
        return _rank(axes, history)
    # Balance the six masks across a window. An immediate change in the number
    # of true statements would make the next answer length easy to predict.
    mask = axes.get("Позиции ответа", "")
    masks = [old.get("Позиции ответа", "") for old in history]
    features = ("Форма высказываний", "Темы утверждений")
    common = sum(axes.get(k) == history[0].get(k) for k in features)
    jitter = random.Random(str(snapshot.get("seed", ""))).random()
    long_run = len(masks) >= 3 and all(len(m) == len(mask) for m in masks[:3])
    return long_run, masks.count(mask) + 0.3 * common + jitter, float(masks[0] == mask)


def rotate_variant(
    family: str,
    seen: list[str],
    history: Sequence[Mapping[str, str]],
    generate: Callable[[list[str]], dict[str, Any] | None],
) -> dict[str, Any] | None:
    first = generate(seen)
    if not first or not history or not (axes := _selection_axes(family, first)):
        return first
    best, score = first, _candidate_rank(family, first, axes, history)
    if score == (False, 0, 0):
        return best
    # Reserve a small bounded search. Graphics can be expensive to construct.
    graphics = ("OGE07-", "OGE11-", "OGE15-", "OGE16-", "OGE17-", "OGE18-")
    attempts = 3 if family.startswith(graphics) else 6
    excluded = [*seen, first["fingerprint"]]
    for _ in range(attempts - 1):
        try:
            candidate = generate(excluded)
        except (ValueError, RuntimeError, KeyError, OSError):
            break
        if not candidate or candidate["fingerprint"] in excluded:
            break
        excluded.append(candidate["fingerprint"])
        if dimensions := _selection_axes(family, candidate):
            candidate_score = _candidate_rank(family, candidate, dimensions, history)
            if candidate_score < score:
                best, score = candidate, candidate_score
                if score == (False, 0, 0):
                    break
    return best
