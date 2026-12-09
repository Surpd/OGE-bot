from collections import Counter
from copy import deepcopy
from fractions import Fraction

import pytest

from app.math.oge17_generator import from_snapshot, generate
from app.math.oge17_models import GENERATOR_VERSION, PRACTICE_GENERATOR_VERSION
from app.math.oge17_oracle import audit_math
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.oge17_trapezoids import MIDLINE_FAMILY


def test_inverse_midline_both_targets_and_visible_geometry():
    targets: Counter[str] = Counter()
    fingerprints: set[str] = set()
    for seed in range(300):
        problem = generate(MIDLINE_FAMILY, seed, PRACTICE_GENERATOR_VERSION)
        data = problem.to_snapshot()
        points = data["points"]
        lengths = {"BC": points["C"][0] - points["B"][0], "AD": points["D"][0]}
        target = data["condition"].split()[-1].rstrip(".")
        assert data["sources"] == [] and data["provenance"] == "authored_practice"
        assert data["segments"] == ["AB", "BC", "CD", "DA", "MN"]
        assert Fraction(data["correct_answer"]) == pytest.approx(lengths[target])
        assert audit_math(data) == Fraction(data["correct_answer"])
        targets[target] += 1
        fingerprints.add(problem.fingerprint)
    assert min(targets["AD"], targets["BC"]) >= 100
    assert len(fingerprints) >= 200


def test_inverse_midline_rejects_bad_annotation_or_wrong_question():
    data = generate(MIDLINE_FAMILY, 2026, PRACTICE_GENERATOR_VERSION).to_snapshot()
    expected = data["problem_id"]
    assert from_snapshot(data, expected_problem_id=expected).to_snapshot() == data
    wrong_base = deepcopy(data)
    wrong_base["condition"] = data["condition"].replace("BC", "zz").replace("AD", "BC").replace(
        "zz", "AD",
    )
    wrong_midpoint = deepcopy(data)
    wrong_midpoint["points"]["M"][0] += 0.5
    wrong_answer = {**data, "correct_answer": str(int(data["correct_answer"]) + 1)}
    old_version = {**data, "generator_version": GENERATOR_VERSION}
    for changed in (wrong_base, wrong_midpoint, wrong_answer, old_version):
        with pytest.raises(ValueError):
            audit_math(changed)


def test_inverse_midline_preserves_legacy_replay_and_is_opt_in():
    legacy = generate(MIDLINE_FAMILY, 2026).to_snapshot()
    assert legacy["problem_id"] == "52c2c187-604f-5bc7-bfd1-b6a49937ff5d"
    assert legacy["fingerprint"] == (
        "ae8d726ccf1109c65270ff918d00a256a830d02f56c63a490aed222411c2f0f1"
    )
    assert legacy["correct_answer"] == "18,5"
    assert from_snapshot(legacy, expected_problem_id=legacy["problem_id"]).to_snapshot() == legacy
    old_batch = build_task17_candidate_batch({}, 9, enabled_families=(MIDLINE_FAMILY,))
    assert old_batch[0]["generator_version"] == GENERATOR_VERSION
    practice = build_task17_candidate_batch({}, 9, generator_version=PRACTICE_GENERATOR_VERSION)
    assert practice[0]["family_id"] == MIDLINE_FAMILY
    assert practice[0]["generator_version"] == PRACTICE_GENERATOR_VERSION
    with pytest.raises(ValueError):
        generate("OGE17-T04", 9, PRACTICE_GENERATOR_VERSION)
