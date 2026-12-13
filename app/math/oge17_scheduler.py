"""Recent-repeat protected family queue for OGE №17."""

from __future__ import annotations

import random

from app.math import oge17_candidates
from app.math.oge17_exam import VARIED_FAMILIES
from app.math.oge17_generator import fingerprint, generate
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
    if generator_version == oge17_candidates.VERSION:
        if not enabled_families:
            raise ValueError("№17 practice requires explicit families")
        available = tuple(oge17_candidates.SOURCES)
    elif generator_version == PRACTICE_GENERATOR_VERSION:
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
        domain = (
            oge17_candidates.domain(family) if generator_version == oge17_candidates.VERSION else ()
        )
        requested = state.get("projection_source")
        if requested and family == "OGE17-T03" and domain:
            if requested not in oge17_candidates.SOURCES[family]:
                raise ValueError("Invalid trapezoid projection")
        start = rng.randrange(len(domain)) if domain else 0
        offsets: list[int] | range = range(len(domain) if domain else 12)
        if domain and family == "OGE17-T03" and isinstance(recent, list) and recent:
            # Alternate the two 45° constructions, even with no client rotation metadata.
            directions = {fingerprint(family, p): "height" in p for p in domain}
            last = next((directions[fp] for fp in reversed(recent) if fp in directions), None)
            if last is not None:
                offsets = sorted(
                    offsets, key=lambda i: ("height" in domain[(start + i) % len(domain)]) == last,
                )
        for offset in offsets:
            if domain:
                index = (start + offset) % len(domain)
                if (requested and family == "OGE17-T03"
                        and oge17_candidates.source(family, domain[index]) != requested):
                    continue
                key = fingerprint(family, domain[index])
                if isinstance(recent, list) and key in recent:
                    continue
                # A short domain indexes content, not a globally unique issuance.
                cycle = rng.randrange(2**63 // len(domain))
                candidate_seed = cycle * len(domain) + index
            else:
                candidate_seed = rng.randrange(2**63)
            attempts += 1
            try:
                problem = generate(family, candidate_seed, generator_version).to_snapshot()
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
