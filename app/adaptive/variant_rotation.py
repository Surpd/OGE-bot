"""Rank fresh conditions inside the already selected mathematical family."""

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from uuid import UUID

import asyncpg

from app.adaptive.content_types import TYPES_BY_FAMILY
from app.math import variation_06_08, variation_09_12, variation_13_15
from app.math.probability import COMPLEMENT, GRAPH_FAMILIES, INDEPENDENT_TRIALS

VARIANT_ROTATION = "content_variation"
ROTATION_VERSION = 1
_HISTORY_LENGTH = 10
# These builders already order their finite pool or use explicit event rotation.
_NATIVE_ROTATION = frozenset({COMPLEMENT, INDEPENDENT_TRIALS, *GRAPH_FAMILIES})
_NARROW_FAMILIES = frozenset().union(
    variation_06_08.NARROW_FAMILIES,
    variation_09_12.NARROW_FAMILIES,
    variation_13_15.NARROW_FAMILIES,
)


def uses_variant_rotation(scope: Mapping[str, Any], family: str) -> bool:
    return (
        scope.get(VARIANT_ROTATION) == ROTATION_VERSION
        and family in TYPES_BY_FAMILY
        and family not in _NATIVE_ROTATION
        and family not in _NARROW_FAMILIES
    )


def content_axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    if family not in TYPES_BY_FAMILY:
        return {}
    number = int(family[3:5])
    if number <= 8:
        return variation_06_08.axes(family, snapshot)
    if number <= 12:
        return variation_09_12.axes(family, snapshot)
    return variation_13_15.axes(family, snapshot)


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
    return [content_axes(family, json.loads(row["snapshot"])) for row in rows]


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


def rotate_variant(
    family: str,
    seen: list[str],
    history: Sequence[Mapping[str, str]],
    generate: Callable[[list[str]], dict[str, Any] | None],
) -> dict[str, Any] | None:
    first = generate(seen)
    if not first or not history or not (axes := content_axes(family, first)):
        return first
    best, score = first, _rank(axes, history)
    if score == (False, 0, 0):
        return best
    # Reserve a small bounded search. Graphics can be expensive to construct.
    attempts = 3 if family.startswith(("OGE07-", "OGE11-", "OGE15-")) else 6
    excluded = [*seen, first["fingerprint"]]
    for _ in range(attempts - 1):
        try:
            candidate = generate(excluded)
        except (ValueError, RuntimeError, KeyError, OSError):
            break
        if not candidate or candidate["fingerprint"] in excluded:
            break
        excluded.append(candidate["fingerprint"])
        if dimensions := content_axes(family, candidate):
            candidate_score = _rank(dimensions, history)
            if candidate_score < score:
                best, score = candidate, candidate_score
                if score == (False, 0, 0):
                    break
    return best
