from copy import deepcopy

import pytest

from app.math.oge17_exam import VARIED_FAMILIES, build
from app.math.oge17_generator import from_snapshot, generate, parameters
from app.math.oge17_models import EXAM_VARIATION_VERSION, POLICY
from app.math.oge17_oracle import audit_math
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.variation_17 import axes


@pytest.mark.parametrize("family", VARIED_FAMILIES)
def test_exam_variation_rendering_and_restore(family):
    seed = 0
    (candidate,) = build_task17_candidate_batch(
        {"selected_family_id": family},
        seed,
        enabled_families=(family,),
        generator_version=EXAM_VARIATION_VERSION,
    )
    restored = from_snapshot(candidate, expected_problem_id=candidate["problem_id"])
    assert restored == generate(family, candidate["seed"], EXAM_VARIATION_VERSION)
    assert candidate["sources"]
    assert candidate["png_sha256"]


@pytest.mark.parametrize("family", VARIED_FAMILIES)
def test_exam_variation_visible_parameter_and_geometric_oracles(family):
    forms = set()
    for seed in range(50):
        p = parameters(family, seed, EXAM_VARIATION_VERSION)
        data = build(family, p)
        data.update(family_id=family, generator_version=EXAM_VARIATION_VERSION)
        assert POLICY.format(audit_math(data)) == data["correct_answer"]
        forms.add(tuple(axes(family, data).items()))
        changed = deepcopy(data)
        x, y = changed["points"]["B"]
        changed["points"]["B"] = x + 1, y
        with pytest.raises(ValueError):
            audit_math(changed)
    if family != "OGE17-P05":
        assert len(forms) >= 2


@pytest.mark.parametrize(
    ("family", "p", "answer"),
    [
        ("OGE17-P02", {"first": 30, "second": 45, "mode": 1}, "105"),
        ("OGE17-P02", {"first": 60, "second": 55, "mode": 2}, "65"),
        ("OGE17-P05", {"short": 5, "long": 10, "height": 4}, "8"),
        ("OGE17-T01", {"first": 25, "second": 40, "mode": 1}, "115"),
        ("OGE17-T01", {"first": 30, "second": 50, "mode": 2}, "80"),
        ("OGE17-R03", {"angle_b": 52, "side": 10, "short_diagonal": 2}, "64"),
        ("OGE17-T07", {"angle": 49, "smaller": 2}, "49"),
    ],
)
def test_individually_checked_exam_examples(family, p, answer):
    data = build(family, p)
    data.update(family_id=family, generator_version=EXAM_VARIATION_VERSION)
    assert POLICY.format(audit_math(data)) == answer
