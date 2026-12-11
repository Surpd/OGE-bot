"""Recent-repeat protected family queue for OGE №17."""

from __future__ import annotations

import random

from app.math.oge17_exam import VARIED_FAMILIES
from app.math.oge17_generator import generate
from app.math.oge17_models import (
    ENABLED_FAMILIES,
    EXAM_VARIATION_VERSION,
    GENERATOR_VERSION,
    PRACTICE_GENERATOR_VERSION,
)
from app.math.oge17_trapezoids import MIDLINE_FAMILY


def build_task17_candidate_batch(
    state: dict[str, object], seed: int, *, enabled_families: tuple[str, ...] | None = None,
    generator_version: str = GENERATOR_VERSION,
) -> list[dict[str, object]]:
    available: tuple[str, ...]
    if generator_version == PRACTICE_GENERATOR_VERSION:
        available = (MIDLINE_FAMILY,)
    elif generator_version == EXAM_VARIATION_VERSION:
        available = VARIED_FAMILIES
    elif generator_version == GENERATOR_VERSION:
        available = ENABLED_FAMILIES
    else:
        raise ValueError("Unknown №17 generator contract")
    families = available if enabled_families is None else enabled_families
    if not set(families) <= set(available):
        raise ValueError("Family unsupported under requested generator contract")
    rng = random.Random(seed)
    queue = state.get("family_queue")
    queue = [f for f in queue if f in families] if isinstance(queue, list) else []
    if not queue:
        queue = list(families)
        rng.shuffle(queue)
        if len(queue) > 1 and queue[0] == state.get("last_family_id"):
            queue.reverse()
    recent = state.get("recent_fingerprints", [])
    attempts = 0
    for i, family in enumerate(queue):
        for _ in range(12):
            attempts += 1
            try:
                problem = generate(family, rng.randrange(2**63), generator_version).to_snapshot()
            except ValueError:
                continue
            if isinstance(recent, list) and problem["fingerprint"] in recent:
                continue
            problem.update(
                _family_queue_after=queue[i + 1 :],
                _last_family_after=family,
                selection_attempts=attempts,
            )
            return [problem]
    return []
