"""Bounded closed-family queue; never count cosmetic changes as novelty."""

import random
from functools import lru_cache

from app.math.oge18 import (
    ENABLED_FAMILIES,
    GENERATOR_VERSION,
    GENERATOR_VERSION_V2,
    GRID_EXAM_FAMILIES,
    GRID_EXAM_VERSION,
    NEW_FAMILIES,
    OBLIQUE_FAMILY,
    PRACTICE_GENERATOR_VERSION,
    _model_for_seed,
    fingerprint,
    generate,
)
from app.math.oge18_render import VERSION_V3

# Observed shapes have an exact finite parameter space. Larger polygon and
# midline families keep the ordinary bounded random search.
CAPACITIES = {
    "OGE18-D05": 3,
    "OGE18-H01": 5,
    "OGE18-L01": 6,
    "OGE18-L02": 21,
    "OGE18-A05": 6,
    "OGE18-C01": 5,
}


@lru_cache(maxsize=1 + len(CAPACITIES))
def _shapes(family: str, generator_version: str = GENERATOR_VERSION_V2) -> frozenset[str]:
    capacity = (
        16 if family == "OGE18-A05" and generator_version == GRID_EXAM_VERSION
        else CAPACITIES[family]
    )
    found = set()
    for seed in range(1200):
        points, _ = _model_for_seed(family, seed, generator_version)
        found.add(fingerprint(family, points))
        if len(found) == capacity:
            return frozenset(found)
    raise ValueError(f"Finite parameter space disagrees with the registry: {family}")


def finite_grid_reuse_history(
    family: str, seen: list[str], generator_version: str | None = None,
) -> list[str] | None:
    """Expose the oldest grid shape only when the entire finite pool was seen."""
    if family not in CAPACITIES:
        return None
    pool = _shapes(family, generator_version or GENERATOR_VERSION_V2)
    recent_shapes = [fp for fp in dict.fromkeys(reversed(seen)) if fp in pool]
    if len(recent_shapes) != len(pool):
        return None
    oldest = recent_shapes[-1]
    return [fp for fp in seen if fp != oldest]


def build_task18_candidate_batch(
    state: dict[str, object], seed: int, *, enabled_families: tuple[str, ...] | None = None,
    generator_version: str | None = None,
) -> list[dict[str, object]]:
    if generator_version not in {None, PRACTICE_GENERATOR_VERSION, GRID_EXAM_VERSION}:
        raise ValueError("Unsupported practice version")
    available = (
        (OBLIQUE_FAMILY,) if generator_version == PRACTICE_GENERATOR_VERSION
        else GRID_EXAM_FAMILIES if generator_version == GRID_EXAM_VERSION
        else ENABLED_FAMILIES
    )
    families = available if enabled_families is None else enabled_families
    if generator_version and not set(families) <= set(available):
        raise ValueError("Family unsupported under requested practice version")
    stored = state.get("family_queue")
    queue = [f for f in stored if f in families] if isinstance(stored, list) else []
    rng = random.Random(seed)
    if not queue:
        queue = list(families)
        rng.shuffle(queue)
        if len(queue) > 1 and queue[0] == state.get("last_family_id"):
            queue.reverse()
    recent = state.get("recent_fingerprints", [])
    attempts = 0
    deferred = []
    for index, family in enumerate(queue):
        recent_list = recent if isinstance(recent, list) else []
        eligible = None
        reset_pool = None
        if family in CAPACITIES:
            pool = _shapes(family, generator_version or GENERATOR_VERSION_V2)
            eligible = pool.difference(recent_list)
            if not eligible:
                if generator_version == GRID_EXAM_VERSION:
                    continue
                if index + 1 < len(queue):
                    deferred.append(family)
                    continue
                local = state.get("local_fingerprints", recent_list)
                current = [fp for fp in local if fp in pool] if isinstance(local, list) else []
                eligible = pool.difference(current)
                if not eligible:
                    reset_pool = sorted(pool)
                    eligible = pool
                # Use the least recently seen eligible shape after exhaustion.
                history = [fp for fp in reversed(recent_list) if fp in eligible]
                if history:
                    eligible = frozenset([list(dict.fromkeys(history))[-1]])
        for _ in range(600 if eligible else 12):
            attempts += 1
            version = generator_version or (
                GENERATOR_VERSION_V2 if family in NEW_FAMILIES else GENERATOR_VERSION
            )
            candidate_seed = rng.randrange(2**63)
            points, _ = _model_for_seed(family, candidate_seed, version)
            fp = fingerprint(family, points)
            if (fp not in eligible if eligible is not None else fp in recent_list):
                continue
            snapshot = generate(
                family, candidate_seed, version, renderer_version=VERSION_V3
            ).to_snapshot()
            snapshot.update(
                {
                    "_family_queue_after": [*queue[index + 1 :], *deferred],
                    "_last_family_after": family,
                    "selection_attempts": attempts,
                }
            )
            if reset_pool:
                snapshot["_finite_cycle_fingerprints"] = reset_pool
            return [snapshot]
    return []
