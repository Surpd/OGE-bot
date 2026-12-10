from __future__ import annotations

import random
from typing import cast
from uuid import uuid4

from app.math.generator import (
    ARITHMETIC_EXAM_CONTENT_VERSION,
    ARITHMETIC_VARIATION_FAMILIES,
    ARITHMETIC_VARIATION_VERSION,
    generate,
    training_rejection,
)
from app.math.registry import (
    EXAM_CONTENT_SPECS,
    FRACTION_SUBTRACTION_FAMILY,
    GENERATOR_SPECS,
    SPEC_BY_ID,
)

FINGERPRINT_HISTORY_LIMIT = 30
MAX_FAMILY_QUEUE_CANDIDATES = 60
SEEDS_PER_FAMILY_SLOT = 4


def _weighted_unique_order(seed: int, family_ids: tuple[str, ...]) -> list[str]:
    rng = random.Random(f"oge6-family-cycle:{seed}")
    return sorted(
        family_ids,
        key=lambda family_id: rng.random() ** (1 / SPEC_BY_ID[family_id].selection_weight),
        reverse=True,
    )


def build_family_deck(
    seed: int, previous: object = None, *, family_ids: tuple[str, ...] | None = None,
) -> list[str]:
    """Rotate all distinct constructions once; weights only influence their order."""
    if family_ids is None:
        family_ids = tuple(spec.family_id for spec in GENERATOR_SPECS)
    deck = _weighted_unique_order(seed, family_ids)
    if len(deck) > 1 and deck[0] == previous:
        deck[0], deck[1] = deck[1], deck[0]
    return deck


def build_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    fraction_add_version: str | None = None,
    unit_sum_version: str | None = None,
    exam_content: bool = False,
    variation: bool = False,
    family_ids: tuple[str, ...] | None = None,
) -> list[dict[str, object]]:
    versions = {
        family: version
        for family, version in (
            ("OGE06-F001-ADD", fraction_add_version),
            ("OGE06-F003-UNIT-SUM", unit_sum_version),
        )
        if version is not None
    }
    available = tuple(spec.family_id for spec in GENERATOR_SPECS)
    if exam_content:
        versions.update(
            {spec.family_id: ARITHMETIC_EXAM_CONTENT_VERSION for spec in EXAM_CONTENT_SPECS}
        )
        versions[FRACTION_SUBTRACTION_FAMILY] = ARITHMETIC_EXAM_CONTENT_VERSION
        available += tuple(spec.family_id for spec in EXAM_CONTENT_SPECS)
    if variation:
        versions.update(dict.fromkeys(ARITHMETIC_VARIATION_FAMILIES, ARITHMETIC_VARIATION_VERSION))
    if family_ids is not None:
        available = tuple(family for family in available if family in family_ids)
    selected = state.get("selected_family_id")
    if isinstance(selected, str):
        return (
            _candidates_from_queue(state, seed, [selected], versions)
            if selected in available
            else []
        )
    stored_queue = state.get("family_queue")
    previous = state.get("last_family_id")
    if (
        isinstance(stored_queue, list)
        and stored_queue
        and all(isinstance(item, str) and item in available for item in stored_queue)
    ):
        family_queue = list(dict.fromkeys(cast(list[str], stored_queue)))
        if family_queue[0] == state.get("last_family_id"):
            family_queue = family_queue[1:]
        if not family_queue:
            family_queue = build_family_deck(seed, previous, family_ids=available)
    else:
        family_queue = build_family_deck(seed, previous, family_ids=available)

    candidates = _candidates_from_queue(state, seed, family_queue, versions)
    if candidates:
        return candidates
    # The tail of an old deck can contain only an exhausted finite family.
    fresh = [
        family
        for family in build_family_deck(seed, previous, family_ids=available)
        if family not in family_queue
    ]
    return _candidates_from_queue(state, seed, fresh, versions)


def _candidates_from_queue(
    state: dict[str, object], seed: int, family_queue: list[str],
    versions: dict[str, str],
) -> list[dict[str, object]]:
    stored_recent = state.get("recent_fingerprints", [])
    recent = (
        {item for item in stored_recent if isinstance(item, str)}
        if isinstance(stored_recent, list)
        else set()
    )
    rng = random.Random(f"oge6-task-candidates:{seed}")
    candidates: list[dict[str, object]] = []
    fingerprints = set(recent)
    selection_attempts = 0
    for slot, family_id in enumerate(family_queue):
        for _ in range(SEEDS_PER_FAMILY_SLOT):
            selection_attempts += 1
            try:
                construction_seed = rng.randrange(2**63)
                if version := versions.get(family_id):
                    problem = generate(family_id, construction_seed, version)
                else:
                    problem = generate(family_id, construction_seed)
            except RuntimeError:
                # A family that exhausts its own bounded construction retries is
                # skipped for this issuance; later families can still produce a task.
                continue
            if problem.fingerprint in fingerprints or training_rejection(problem):
                continue
            fingerprints.add(problem.fingerprint)
            snapshot = problem.to_snapshot()
            snapshot.update(
                {
                    "problem_id": str(uuid4()),
                    "selection_attempts": selection_attempts,
                    "_family_queue_after": family_queue[slot + 1 :],
                }
            )
            candidates.append(snapshot)
            if len(candidates) >= MAX_FAMILY_QUEUE_CANDIDATES:
                return candidates
    return candidates
