from __future__ import annotations

import random
from collections import Counter
from uuid import uuid4

from app.math.probability import (
    COMPLEMENT,
    COMPLEMENT_PRACTICE_VERSION,
    COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX,
    ENABLED_FAMILIES,
    GRAPH_FAMILIES,
    INDEPENDENT_TRIAL_VARIANT_COUNT,
    INDEPENDENT_TRIALS,
    event_questions,
    generate,
)

MAX_CANDIDATES = 36
SEEDS_PER_FAMILY = 3
TARGETED_DIAGRAM_ATTEMPT_LIMIT = 48


def _deck(seed: int, last_family: str | None, families: tuple[str, ...]) -> list[str]:
    rng = random.Random(f"oge10-deck:{seed}")
    deck = list(families)
    rng.shuffle(deck)
    if last_family is not None and len(deck) > 1 and deck[0] == last_family:
        deck[0], deck[1] = deck[1], deck[0]
    return deck


def build_task10_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    complement_version: str | None = None,
    context_version: str | None = None,
    enabled_families: tuple[str, ...] = ENABLED_FAMILIES,
) -> list[dict[str, object]]:
    stored = state.get("family_queue")
    queue = (
        [item for item in stored if isinstance(item, str) and item in enabled_families]
        if isinstance(stored, list)
        else []
    )
    if not queue:
        last = state.get("last_family_id")
        queue = _deck(seed, last if isinstance(last, str) else None, enabled_families)

    recent_value = state.get("recent_fingerprints", [])
    history = (
        [item for item in recent_value if isinstance(item, str)]
        if isinstance(recent_value, list)
        else []
    )
    recent = set(history)
    rng = random.Random(f"oge10-candidates:{seed}")
    candidates: list[dict[str, object]] = []
    attempts = 0
    for index, family_id in enumerate(queue):
        version = context_version or (complement_version if family_id == COMPLEMENT else None)
        complement_practice = version == COMPLEMENT_PRACTICE_VERSION
        first_variant = int(
            not history or not history[-1].startswith(COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX)
        )
        strata: list[int] = []
        if family_id in GRAPH_FAMILIES:
            masks = [question.mask for question in event_questions(family_id)]
            prefix = family_id + ":"
            seen_events = [fp.split(":")[1] for fp in history if fp.startswith(prefix)]
            counts = Counter(seen_events)
            last_event = seen_events[-1] if seen_events else None
            strata = list(range(len(masks)))
            rng.shuffle(strata)
            strata.sort(key=lambda i: (str(masks[i]) == last_event, counts[str(masks[i])]))
            preferred = state.get("probability_event")
            if isinstance(preferred, int) and preferred in masks:
                strata = [masks.index(preferred)]
            elif len(masks) == 2 and last_event is not None:
                # A two-question tree can alternate even when its previous visit
                # falls mostly outside the running window of №10 results.
                strata = [strata[0]] * SEEDS_PER_FAMILY + strata[1:]
        limit = TARGETED_DIAGRAM_ATTEMPT_LIMIT if strata and len(queue) == 1 else SEEDS_PER_FAMILY
        if family_id == INDEPENDENT_TRIALS:
            limit = INDEPENDENT_TRIAL_VARIANT_COUNT
            first_trial_seed = rng.randrange(2**62)
        accepted = 0
        for trial in range(limit):
            attempts += 1
            if strata:
                width = len(masks)
                candidate_seed = rng.randrange(2**63 // width) * width + strata[trial % len(strata)]
            elif family_id == INDEPENDENT_TRIALS:
                candidate_seed = first_trial_seed + trial
            elif complement_practice:
                candidate_seed = rng.randrange(2**62) * 2 + (first_variant + accepted) % 2
            else:
                candidate_seed = rng.randrange(2**63)
            try:
                problem = (
                    generate(family_id, candidate_seed, version)
                    if version is not None
                    else generate(family_id, candidate_seed)
                )
            except RuntimeError:
                continue
            if problem.fingerprint in recent or (
                strata and problem.fingerprint.rsplit(":", 1)[-1] in recent
            ):
                continue
            snapshot = problem.to_snapshot()
            snapshot.update(
                {
                    "problem_id": str(uuid4()),
                    "selection_attempts": attempts,
                    "_family_queue_after": queue[index + 1 :],
                    "_last_family_after": family_id,
                }
            )
            candidates.append(snapshot)
            accepted += 1
            if len(candidates) >= MAX_CANDIDATES:
                return candidates
            if accepted == SEEDS_PER_FAMILY:
                break
    return candidates
