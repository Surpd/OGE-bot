from __future__ import annotations

import random

from app.math.oge8 import (
    ENABLED_FAMILIES,
    EXAM_ONLY_FAMILY_VERSIONS,
    MAX_CANDIDATES,
    R02,
    R04,
    R05,
    R07,
    R08,
    R09,
    R10,
    R11,
    R12,
    R13,
    SEEDS_PER_FAMILY,
    generate,
    verify_problem,
)


def build_task8_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    r02_version: str | None = None,
    r04_version: str | None = None,
    r07_version: str | None = None,
    r08_version: str | None = None,
    r09_version: str | None = None,
    r10_version: str | None = None,
    r11_version: str | None = None,
    r12_version: str | None = None,
    r13_version: str | None = None,
    family_ids: tuple[str, ...] | None = None,
) -> list[dict[str, object]]:
    versions = {
        R02: r02_version,
        R04: r04_version, R07: r07_version, R08: r08_version, R09: r09_version, R10: r10_version,
        R11: r11_version, R12: r12_version, R13: r13_version,
    }
    optional = tuple(
        family for family, version in EXAM_ONLY_FAMILY_VERSIONS.items()
        if versions[family] == version
    )
    active_families = (*ENABLED_FAMILIES, *optional)
    if family_ids is not None:
        active_families = tuple(family for family in active_families if family in family_ids)
    limit = MAX_CANDIDATES + len(optional) * SEEDS_PER_FAMILY
    stored = state.get("family_queue")
    if isinstance(stored, list) and stored and all(
        isinstance(item, str) and item in active_families for item in stored
    ):
        queue = list(stored)
    else:
        queue = list(active_families)
        random.Random(f"oge8-deck:{seed}").shuffle(queue)
        previous = state.get("last_family_id")
        if len(queue) > 1 and queue[0] == previous:
            queue[0], queue[1] = queue[1], queue[0]

    recent_value = state.get("recent_fingerprints", [])
    seen = (
        {item for item in recent_value if isinstance(item, str)}
        if isinstance(recent_value, list)
        else set()
    )
    rng = random.Random(f"oge8-candidates:{seed}")
    candidates: list[dict[str, object]] = []
    attempts = 0
    for index, family_id in enumerate(queue):
        for _ in range(SEEDS_PER_FAMILY):
            attempts += 1
            try:
                construction_seed = rng.randrange(2**63)
                if version := versions.get(family_id):
                    problem = generate(family_id, construction_seed, version)
                else:
                    problem = generate(family_id, construction_seed)
            except (ArithmeticError, RuntimeError, ValueError):
                continue
            if family_id == R05:
                left, right, denominator = problem.parameters
                if denominator in (left, right):
                    continue
            if not verify_problem(problem) or problem.fingerprint in seen:
                continue
            seen.add(problem.fingerprint)
            snapshot = problem.to_snapshot()
            snapshot.update({
                "selection_attempts": attempts,
                "_family_queue_after": queue[index + 1 :],
                "_last_family_after": family_id,
            })
            candidates.append(snapshot)
            if len(candidates) >= limit:
                return candidates
    return candidates
