from __future__ import annotations

import random

from app.math.inequalities import (
    ENABLED_FAMILIES,
    EXAM_BANK_REFERENCES,
    EXAM_BANK_VERSION,
    EXAM_DIFFERENCE_HINT_REFERENCES,
    EXAM_DIFFERENCE_HINT_VERSION,
    EXAM_PRACTICE_REFERENCES,
    EXAM_PRACTICE_VERSION,
    GENERATOR_VERSION,
    LINEAR_VARIATION_REFERENCES,
    LINEAR_VARIATION_VERSION,
    PRACTICE_FAMILIES,
    PRACTICE_GENERATOR_VERSION,
    SUPPORTED_GENERATOR_VERSIONS,
    generate,
)

MAX_CANDIDATES = 54
SEEDS_PER_FAMILY = 6


def _deck(seed: int, enabled: tuple[str, ...], last_family: str | None = None) -> list[str]:
    rng = random.Random(f"oge13-deck:{seed}")
    deck = list(enabled)
    rng.shuffle(deck)
    if len(deck) > 1 and deck[0] == last_family:
        deck[0], deck[1] = deck[1], deck[0]
    return deck


def build_task13_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    limit: int = MAX_CANDIDATES,
    generator_version: str = GENERATOR_VERSION,
    family_ids: tuple[str, ...] | None = None,
) -> list[dict[str, object]]:
    if generator_version not in SUPPORTED_GENERATOR_VERSIONS:
        raise ValueError(f"Unsupported OGE13 generator version: {generator_version}")
    available = {
        PRACTICE_GENERATOR_VERSION: PRACTICE_FAMILIES,
        EXAM_PRACTICE_VERSION: tuple(EXAM_PRACTICE_REFERENCES),
        EXAM_DIFFERENCE_HINT_VERSION: tuple(EXAM_DIFFERENCE_HINT_REFERENCES),
        EXAM_BANK_VERSION: tuple(EXAM_BANK_REFERENCES),
        LINEAR_VARIATION_VERSION: tuple(LINEAR_VARIATION_REFERENCES),
    }.get(generator_version, ENABLED_FAMILIES)
    enabled = (
        available
        if family_ids is None
        else tuple(family for family in dict.fromkeys(family_ids) if family in available)
    )
    if limit <= 0 or not enabled:
        return []
    stored = state.get("family_queue")
    if (
        isinstance(stored, list)
        and stored
        and all(isinstance(item, str) and item in enabled for item in stored)
    ):
        queue = list(stored)
    else:
        last = state.get("last_family_id")
        queue = _deck(seed, enabled, last if isinstance(last, str) else None)

    recent_value = state.get("recent_fingerprints", [])
    seen = (
        {item for item in recent_value if isinstance(item, str)}
        if isinstance(recent_value, list)
        else set()
    )
    rng = random.Random(f"oge13-candidates:{seed}")
    candidates: list[dict[str, object]] = []
    for index, family_id in enumerate(queue):
        for _ in range(SEEDS_PER_FAMILY):
            try:
                problem = generate(
                    family_id, rng.randrange(2**63), generator_version=generator_version
                )
            except RuntimeError:
                continue
            fingerprint = str(getattr(problem, "fingerprint", ""))
            if not fingerprint or fingerprint in seen:
                continue
            seen.add(fingerprint)
            snapshot = problem.to_snapshot()
            if not isinstance(snapshot, dict):
                continue
            snapshot.update(
                {
                    "selection_attempts": len(candidates) + 1,
                    "_family_queue_after": queue[index + 1 :],
                    "_last_family_after": family_id,
                }
            )
            candidates.append(snapshot)
            if len(candidates) >= limit:
                return candidates
    return candidates
