from __future__ import annotations

import random

from app.math.formulas import (
    ENABLED_FAMILIES,
    MAX_CANDIDATES,
    R002,
    R004,
    R005,
    R010,
    R014,
    SEEDS_PER_FAMILY,
    generate,
)


def _deck(seed: int, last_family: str | None = None) -> list[str]:
    rng = random.Random(f"oge12-deck:{seed}")
    deck = list(ENABLED_FAMILIES)
    rng.shuffle(deck)
    if len(deck) > 1 and deck[0] == last_family:
        deck[0], deck[1] = deck[1], deck[0]
    return deck


def build_task12_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    r002_version: str | None = None,
    r004_version: str | None = None,
    r005_version: str | None = None,
    r010_version: str | None = None,
    r014_version: str | None = None,
) -> list[dict[str, object]]:
    stored = state.get("family_queue")
    if (
        isinstance(stored, list)
        and stored
        and all(isinstance(item, str) and item in ENABLED_FAMILIES for item in stored)
    ):
        queue = list(stored)
    else:
        last = state.get("last_family_id")
        queue = _deck(seed, last if isinstance(last, str) else None)

    recent_value = state.get("recent_fingerprints", [])
    recent = (
        {item for item in recent_value if isinstance(item, str)}
        if isinstance(recent_value, list)
        else set()
    )
    seen = set(recent)
    rng = random.Random(f"oge12-candidates:{seed}")
    versions = {
        R002: r002_version, R004: r004_version, R005: r005_version,
        R010: r010_version, R014: r014_version,
    }
    candidates: list[dict[str, object]] = []
    attempts = 0
    for index, family_id in enumerate(queue):
        for _ in range(SEEDS_PER_FAMILY):
            attempts += 1
            try:
                problem = generate(
                    family_id, rng.randrange(2**63), versions.get(family_id),
                )
            except RuntimeError:
                continue
            if problem.fingerprint in seen:
                continue
            seen.add(problem.fingerprint)
            snapshot = problem.to_snapshot()
            snapshot.update(
                {
                    "selection_attempts": attempts,
                    "_family_queue_after": queue[index + 1 :],
                    "_last_family_after": family_id,
                }
            )
            candidates.append(snapshot)
            if len(candidates) >= MAX_CANDIDATES:
                return candidates
    return candidates
