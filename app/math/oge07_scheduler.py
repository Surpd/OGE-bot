"""No-fallback candidate deck for OGE-7; only accepted families can be issued."""

from __future__ import annotations

import random

from app.math.numbers import ENABLED_FAMILIES as TEXT_ENABLED
from app.math.numbers import FAMILIES as TEXT_FAMILIES
from app.math.numbers import (
    FRAC_INTERVAL_FAMILY,
    ROOT_BOUNDS_FAMILY,
    ROOT_INTERVAL_FAMILY,
    ROOT_INTERVAL_VERSION,
    generate,
)
from app.math.oge07_graph import (
    EXAM_GRAPH_VERSIONS,
    FONT_GENERATOR_VERSION,
    GRAPH_SOURCES,
    N01_FAMILY,
    N01_PRACTICE_VERSION,
    N02_FAMILY,
    N03_FAMILY,
    N05_FAMILY,
    generate_graph_problem,
)

ALL_FAMILIES = (*TEXT_FAMILIES, *GRAPH_SOURCES)
ENABLED_FAMILIES: tuple[str, ...] = (
    *TEXT_ENABLED,
    "OGE07-N01",
    "OGE07-N04",
)
MAX_CANDIDATES = 54
SEEDS_PER_FAMILY = 6


def build_task7_candidate_batch(
    state: dict[str, object],
    seed: int,
    *,
    family_ids: tuple[str, ...] | None = None,
    limit: int = MAX_CANDIDATES,
    c04_version: str | None = None,
    c02_version: str | None = None,
    n01_version: str | None = N01_PRACTICE_VERSION,
    n02_version: str | None = None,
    n03_version: str | None = None,
    n05_version: str | None = None,
) -> list[dict[str, object]]:
    """Build candidates in stable shuffled order; no fallback to held families."""
    requested = family_ids if family_ids is not None else ENABLED_FAMILIES
    graph_versions = {
        family: version
        for family, version in (
            (N01_FAMILY, n01_version),
            (N02_FAMILY, n02_version), (N03_FAMILY, n03_version), (N05_FAMILY, n05_version)
        )
        if version is not None and version in (EXAM_GRAPH_VERSIONS[family], FONT_GENERATOR_VERSION)
    }
    available = (*ENABLED_FAMILIES, *graph_versions)
    selected = tuple(f for f in requested if f in available)
    if not selected:
        return []
    recent_raw = state.get("recent_fingerprints", [])
    recent = (
        {x for x in recent_raw if isinstance(x, str)} if isinstance(recent_raw, list) else set()
    )
    rng = random.Random(f"oge07-candidates:{seed}")
    saved = state.get("family_queue")
    tail = (
        list(dict.fromkeys(f for f in saved if isinstance(f, str) and f in selected))
        if isinstance(saved, list)
        else []
    )
    fresh = [f for f in selected if f not in tail]
    rng.shuffle(fresh)
    if len(fresh) > 1 and fresh[0] == state.get("last_family_id"):
        fresh[0], fresh[1] = fresh[1], fresh[0]
    candidates: list[dict[str, object]] = []
    for deck in (tail, fresh):
        for index, family in enumerate(deck):
            for _ in range(SEEDS_PER_FAMILY):
                task_seed = rng.randrange(2**63)
                if family == FRAC_INTERVAL_FAMILY and c04_version is not None:
                    snapshot = generate(family, task_seed, c04_version).to_snapshot()
                elif family == ROOT_BOUNDS_FAMILY and c02_version is not None:
                    snapshot = generate(family, task_seed, c02_version).to_snapshot()
                elif family == ROOT_INTERVAL_FAMILY:
                    snapshot = generate(family, task_seed, ROOT_INTERVAL_VERSION).to_snapshot()
                elif graph_version := graph_versions.get(family):
                    snapshot = generate_graph_problem(
                        family, task_seed, graph_version
                    ).to_snapshot()
                elif family in TEXT_FAMILIES:
                    snapshot = generate(family, task_seed).to_snapshot()
                else:
                    snapshot = generate_graph_problem(
                        family, task_seed, FONT_GENERATOR_VERSION,
                    ).to_snapshot()
                fingerprint = snapshot.get("fingerprint")
                if not isinstance(fingerprint, str) or fingerprint in recent:
                    continue
                recent.add(fingerprint)
                snapshot["selection_attempts"] = len(candidates) + 1
                snapshot["_family_queue_after"] = deck[index + 1 :]
                snapshot["_last_family_after"] = family
                candidates.append(snapshot)
                if len(candidates) >= limit:
                    return candidates
        if candidates:
            break
    return candidates
