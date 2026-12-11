"""Confirmed variants must survive math, coordinate, raster and snapshot checks."""

from copy import deepcopy

import pytest

from app.math.oge16_circles import (
    EXAM_VARIATION_VERSION,
    GENERATOR_VERSION,
    METRIC_VARIATION_VERSION,
    from_snapshot,
    generate,
)
from app.math.oge16_oracle import audit
from app.math.oge16_scheduler import build_task16_candidate_batch, finite_pool
from app.math.practice_variants import scoped_snapshot, verified_versions
from app.math.variation_16 import axes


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

@pytest.mark.parametrize(
    ("family", "lengths"),
    [
        ("OGE16-B01", ("40", "15", "21", "5")),
        ("OGE16-B03", ("24", "6", "30", "10")),
        ("OGE16-B04", ("4", "3", "6")),
    ],
)
def test_metric_profiles_vary_shape_and_keep_previous_pool(
    family: str, lengths: tuple[str, ...]
) -> None:
    legacy = generate(family, 0).to_snapshot()
    profiles = [
        generate(family, index, METRIC_VARIATION_VERSION).to_snapshot()
        for index in range(len(lengths))
    ]
    baseline = profiles[0]
    assert [s["correct_answer"] for s in profiles] == list(lengths)
    for field in ("condition", "solution", "geometry", "fingerprint", "figure"):
        assert legacy[field] == baseline[field]
    assert from_snapshot(legacy).to_snapshot() == legacy
    for profile in profiles:
        assert from_snapshot(profile).to_snapshot() == profile
    assert len({tuple(axes(family, profile).items()) for profile in profiles}) == len(lengths)

    old = set(fp for fp, _ in finite_pool(family, GENERATOR_VERSION))
    new = set(fp for fp, _ in finite_pool(family, METRIC_VARIATION_VERSION))
    assert old < new
    assert len(new) == 10 * len(lengths)
    assert verified_versions((family,)) == {family: METRIC_VARIATION_VERSION}
    selected = scoped_snapshot(family, 104, METRIC_VARIATION_VERSION, list(old))
    assert selected is not None
    assert selected["fingerprint"] in new - old

    forged = deepcopy(profiles[1])
    forged["generator_version"] = GENERATOR_VERSION
    with pytest.raises(ValueError, match="metric profile"):
        audit(forged, pixels=False)


def test_close_and_far_chords_are_audited_from_the_visible_geometry() -> None:
    family = "OGE16-B03"
    far = generate(family, 1, METRIC_VARIATION_VERSION).to_snapshot()
    close = generate(family, 2, METRIC_VARIATION_VERSION).to_snapshot()
    assert axes(family, far)["Положение хорды"] == "дальняя от центра"
    assert axes(family, close)["Положение хорды"] == "ближняя к центру"
    far["geometry"]["points"]["M"] = [0, -3]
    with pytest.raises(ValueError):
        audit(far, pixels=False)

def test_obtuse_tangents_are_rotated_and_audited() -> None:
    family = "OGE16-B02"
    v3 = generate(family, 0).to_snapshot()
    acute = generate(family, 0, METRIC_VARIATION_VERSION).to_snapshot()
    obtuse = generate(family, 11, METRIC_VARIATION_VERSION).to_snapshot()
    assert v3["fingerprint"] == acute["fingerprint"]
    assert v3["geometry"] == acute["geometry"]
    assert axes(family, acute)["Данный угол"] == "острый"
    assert axes(family, obtuse)["Данный угол"] == "тупой"
    assert obtuse["correct_answer"] == "57"
    assert len(finite_pool(family, METRIC_VARIATION_VERSION)) == 20
    assert from_snapshot(obtuse).to_snapshot() == obtuse
    forged = deepcopy(obtuse)
    forged["generator_version"] = GENERATOR_VERSION
    with pytest.raises(ValueError, match="Unpinned obtuse"):
        audit(forged, pixels=False)
