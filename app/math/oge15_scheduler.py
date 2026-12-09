"""Bounded closed-family queue; never count cosmetic changes as novelty."""

import random

from app.math.oge15_complete import (
    AREA_REARRANGEMENT_FAMILY,
    EXAM_BANK_FAMILIES,
    EXAM_VARIANT_FAMILIES,
    VERSION,
)
from app.math.oge15_triangles import ENABLED_FAMILIES, generate


def build_task15_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    enabled_families: tuple[str, ...] | None = None,
    f20_version: str | None = None,
    exam_version: str | None = None,
    bank_version: str | None = None,
) -> list[dict[str, object]]:
    families = ENABLED_FAMILIES if enabled_families is None else enabled_families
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
    for index, family in enumerate(queue):
        for _ in range(12):
            attempts += 1
            task_seed = rng.randrange(2**63)
            version = VERSION
            if family == AREA_REARRANGEMENT_FAMILY and f20_version:
                version = f20_version
            elif family in EXAM_VARIANT_FAMILIES and exam_version:
                version = exam_version
            elif family in EXAM_BANK_FAMILIES and bank_version:
                version = bank_version
            problem = generate(family, task_seed, version)
            if isinstance(recent, list) and problem.fingerprint in recent:
                continue
            snapshot = problem.to_snapshot()
            snapshot.update(
                {
                    "_family_queue_after": queue[index + 1 :],
                    "_last_family_after": family,
                    "selection_attempts": attempts,
                }
            )
            return [snapshot]
    return []
