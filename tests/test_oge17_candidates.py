"""Source examples, independent contradictions and isolation of the №17 trial set."""

import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest

from app.math import oge17_candidates as trial
from app.math.oge17_generator import fingerprint, from_snapshot, generate, parameters
from app.math.oge17_models import ENABLED_FAMILIES, POLICY
from app.math.oge17_oracle import audit_math
from app.math.oge17_scheduler import build_task17_candidate_batch

# The two 45° prompts give different pieces of information.
CASES = (
    ("R05", {"angle": 35}, "472355", "70"),
    ("R06", {"angle": 134}, "472365", "67"),
    ("P04", {"angle": 15}, "340156", "30"),
    ("T03", {"upper": 6, "height": 5}, "323796", "16"),
    ("T03", {"upper": 2, "lower": 5}, "463031", "3,5"),
    ("T09", {"angle": 68}, "472260", "78"),
    ("T10", {"angle": 74, "split": 21}, "472266", "53"),
)


@pytest.mark.parametrize("suffix,params,source,answer", CASES)
def test_source_geometry_and_different_targets(suffix, params, source, answer):
    family = "OGE17-" + suffix
    seed = trial.domain(family).index(params)
    snapshot = generate(family, seed, trial.VERSION).to_snapshot()
    assert snapshot["correct_answer"] == answer
    assert [s["task_id"] for s in snapshot["sources"]] == [source]
    assert audit_math(snapshot) == Fraction(answer.replace(",", "."))
    for field, replacement in (
        ("condition", snapshot["condition"].replace("ABCD", "ABDC")),
        ("correct_answer", answer + "1"),
        ("solution", ["Заменили разбор"]),
        ("segments", snapshot["segments"][:-1]),
        ("right_angles", [["A", "B", "C"]]),
        ("length_labels", {"AC": "10"}),
    ):
        with pytest.raises(ValueError):
            audit_math({**snapshot, field: replacement})
    bad = deepcopy(snapshot)
    bad["points"]["C"][1] += 0.1
    with pytest.raises(ValueError):
        audit_math(bad)


@pytest.mark.parametrize("family", trial.SOURCES)
def test_candidate_requires_explicit_version_and_family(family):
    assert family not in ENABLED_FAMILIES
    with pytest.raises(ValueError):
        generate(family, 1)
    with pytest.raises(ValueError):
        build_task17_candidate_batch({}, 0, enabled_families=(family,))
    with pytest.raises(ValueError):
        build_task17_candidate_batch({}, 0, generator_version=trial.VERSION)
    (issued,) = build_task17_candidate_batch(
        {}, 9, enabled_families=(family,), generator_version=trial.VERSION,
    )
    restored = from_snapshot(issued, expected_problem_id=issued["problem_id"])
    assert restored == generate(family, issued["seed"], trial.VERSION)
    if family in trial.ANGLES:
        for mode in ("practice", "recheck"):
            assert from_snapshot(
                {**issued, "_finite_review": mode}, expected_problem_id=issued["problem_id"],
            ) == restored
    (another,) = build_task17_candidate_batch(
        {"recent_fingerprints": [issued["fingerprint"]]}, 9,
        enabled_families=(family,), generator_version=trial.VERSION,
    )
    assert another["fingerprint"] != issued["fingerprint"]
    assert another["selection_attempts"] <= 12


@pytest.mark.parametrize("family", trial.SOURCES)
def test_oracle_and_substitution(family):
    seen = set()
    for seed in range(250):
        params = parameters(family, seed, trial.VERSION)
        data = trial.build(family, params)
        data.update(family_id=family, generator_version=trial.VERSION)
        assert POLICY.format(audit_math(data)) == data["correct_answer"]
        seen.add(data["condition"])
        if seed < 40:
            altered = deepcopy(data)
            altered["exact_model"]["parameters"][next(iter(params))] += 1
            with pytest.raises(ValueError):
                audit_math(altered)
    assert len(seen) >= min(100, len(trial.domain(family)))


def test_diagonal_and_base_angle_cannot_be_interchanged():
    f = "OGE17-T03"
    data = trial.build(f, {"lower": 5, "upper": 2})
    data.update(family_id=f, generator_version=trial.VERSION)
    with pytest.raises(ValueError):
        audit_math({**data, "condition": data["condition"].replace("CAD", "BAD")})
    with pytest.raises(ValueError):
        audit_math({**data, "correct_answer": "1,5"})


@pytest.mark.parametrize("family", trial.SOURCES)
def test_finite_set_exhaustion_never_reissues_a_recent_task(family):
    recent = [fingerprint(family, p) for p in trial.domain(family)]
    assert len(set(recent)) == len(recent)
    (last,) = build_task17_candidate_batch(
        {"recent_fingerprints": recent[:-1]}, 11,
        enabled_families=(family,), generator_version=trial.VERSION,
    )
    assert last["fingerprint"] == recent[-1] and last["selection_attempts"] == 1
    assert not build_task17_candidate_batch(
        {"recent_fingerprints": recent}, 11,
        enabled_families=(family,), generator_version=trial.VERSION,
    )


def test_practice_registry_preserves_sources_and_release_gate():
    atlas = json.loads(Path("atlas/oge17_reference_structures.json").read_text(encoding="utf-8"))
    trials = {
        row["family_id"]: row for row in atlas["scoped_families"]
        if row.get("generator_version") == trial.VERSION
    }
    assert set(trials) == set(trial.SOURCES)
    for family, row in trials.items():
        assert row["status"] == "enabled_scoped"
        assert row["gate"] == "practice"
        assert tuple(row["source_ids"]) == trial.SOURCES[family]


@pytest.mark.parametrize("family", trial.ANGLES)
def test_independent_issues_of_same_content_and_oldest_reuse(family):
    from app.math.practice_variants import finite_trial_reuse_history

    keys = [fingerprint(family, p) for p in trial.domain(family)]
    assert finite_trial_reuse_history(family, keys[:-1], trial.VERSION) is None
    assert finite_trial_reuse_history(family, keys) is None
    fresh = finite_trial_reuse_history(family, ["other", *keys], trial.VERSION)
    assert fresh == ["other", *keys[1:]]
    first, second = (
        build_task17_candidate_batch(
            {"recent_fingerprints": fresh}, seed, enabled_families=(family,),
            generator_version=trial.VERSION,
        )[0] for seed in (123, 456)
    )
    assert first["fingerprint"] == second["fingerprint"] == keys[0]
    assert first["problem_id"] != second["problem_id"]


def test_alternate_base_and_diagonal_in_direct_t03_training():
    family = "OGE17-T03"
    seen = []
    order = []
    for seed in range(6):
        item, = build_task17_candidate_batch(
            {"recent_fingerprints": seen}, seed, enabled_families=(family,),
            generator_version=trial.VERSION,
        )
        seen.append(item["fingerprint"])
        order.append(item["sources"][0]["task_id"])
    assert len(set(order[:2])) == 2 and order == order[:2] * 3
