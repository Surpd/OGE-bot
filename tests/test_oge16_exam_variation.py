"""Confirmed variants must survive math, coordinate, raster and snapshot checks."""

from copy import deepcopy

import pytest

from app.math.oge16_circles import EXAM_VARIATION_VERSION, from_snapshot, generate
from app.math.oge16_oracle import audit
from app.math.oge16_scheduler import build_task16_candidate_batch, finite_pool


@pytest.mark.parametrize(
    ("family", "seed", "source", "expected"),
    [
        ("A06", 1, "EF5960", "18"),
        ("C02", 2, "1AE9FC", "20"),
        ("D02", 3, "B0A54A", "8"),
        ("D03", 1, "994045", "8"),
        ("D04", 1, "F216F4", "18"),
    ],
)
def test_current_source_variation(family: str, seed: int, source: str, expected: str) -> None:
    family = "OGE16-" + family
    snapshot = generate(family, seed, EXAM_VARIATION_VERSION).to_snapshot()
    assert snapshot["correct_answer"] == expected
    assert snapshot["provenance"]["task_id"] == source
    assert from_snapshot(snapshot).to_snapshot() == snapshot
    old = set(fingerprint for fingerprint, _ in finite_pool(family))
    new = set(fingerprint for fingerprint, _ in finite_pool(family, EXAM_VARIATION_VERSION))
    assert old < new
    assert len(new - old) == 10
    batch = build_task16_candidate_batch(
        {"selected_family_id": family, "recent_fingerprints": list(old)},
        seed,
        generator_version=EXAM_VARIATION_VERSION,
    )
    assert batch[0]["fingerprint"] in new - old
    forged = deepcopy(snapshot)
    forged["generator_version"] = "oge16-circles-3"
    with pytest.raises(ValueError):
        audit(forged, pixels=False)


def test_obtuse_angle_is_verified_from_geometry() -> None:
    task = generate("OGE16-D04", 1, EXAM_VARIATION_VERSION).to_snapshot()
    task["geometry"]["points"]["C"] = [-18.0, 0.0]
    with pytest.raises(ValueError):
        audit(task, pixels=False)
