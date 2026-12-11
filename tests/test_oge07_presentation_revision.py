import re
from fractions import Fraction

from app.math.numbers import ROOT_INTERVAL_FAMILY, ROOT_INTERVAL_VERSION, audit_condition, generate
from app.math.oge07_graph import (
    FONT_GENERATOR_VERSION,
    N03_EXAM_VERSION,
    N03_FAMILY,
    N05_EXAM_VERSION,
    N05_FAMILY,
    audit_graph_explanation,
    audit_graph_problem,
    generate_graph_problem,
    projection,
)
from app.math.oge07_scheduler import build_task7_candidate_batch
from app.math.oge07_validation import validate_task7_snapshot
from app.math.practice_variants import scoped_snapshot, verified_versions
from app.persistence.image_retention import compact_snapshot, restore_graphic_snapshot


def test_number_line_font_revision_keeps_stored_png_and_point_geometry() -> None:
    old = generate_graph_problem(N03_FAMILY, 7, N03_EXAM_VERSION)
    new = generate_graph_problem(N03_FAMILY, 7, FONT_GENERATOR_VERSION)
    assert "в некотором порядке" in new.condition
    assert projection(old.graph_model) == projection(new.graph_model)
    assert old.correct_option_index == new.correct_option_index
    assert old.to_snapshot()["fingerprint"] == new.to_snapshot()["fingerprint"]
    assert old.png != new.png
    assert validate_task7_snapshot(old.to_snapshot())
    assert validate_task7_snapshot(new.to_snapshot())
    for task in (old, new):
        stored = task.to_snapshot()
        restored = restore_graphic_snapshot(compact_snapshot(stored))
        assert restored is not None
        assert restored["graph_png_base64"] == stored["graph_png_base64"]


def test_scoped_number_lines_accept_both_preserved_and_current_versions() -> None:
    for family, old in ((N03_FAMILY, N03_EXAM_VERSION), (N05_FAMILY, N05_EXAM_VERSION)):
        assert verified_versions((family,)) == {family: FONT_GENERATOR_VERSION}
        for version in (old, FONT_GENERATOR_VERSION):
            task = scoped_snapshot(family, 42, version, [])
            assert task and task["generator_version"] == version
            assert validate_task7_snapshot(task)


def test_fraction_line_varies_ranges_and_distractors_with_exactly_one_answer() -> None:
    tasks = [generate_graph_problem(N05_FAMILY, seed, FONT_GENERATOR_VERSION) for seed in range(24)]
    assert len({task.graph_model["axis_min"] for task in tasks}) >= 12
    assert any(Fraction(*task.graph_model["axis_max"]) < 0 for task in tasks)
    assert any(Fraction(*task.graph_model["axis_min"]) > 1 for task in tasks)
    counts = {len({Fraction(choice).denominator for choice in task.options}) for task in tasks}
    assert {1, 2} <= counts
    assert len({task.reference_ids for task in tasks}) == 2
    assert all(audit_graph_problem(t) and audit_graph_explanation(t) for t in tasks)


def test_closed_radical_interval_includes_both_endpoints_without_changing_old_answer() -> None:
    condition = "Какое из чисел принадлежит отрезку [7; 8]?"
    for endpoint in (49, 64):
        assert audit_condition(
            ROOT_INTERVAL_FAMILY, condition, [f"√{endpoint}", "√48", "√65", "√67"], 1,
            ROOT_INTERVAL_VERSION,
        )
    assert not audit_condition(
        ROOT_INTERVAL_FAMILY, condition, ["√49", "√64", "√48", "√65"], 1,
        ROOT_INTERVAL_VERSION,
    )
    snapshot, = build_task7_candidate_batch({}, 42, family_ids=(ROOT_INTERVAL_FAMILY,), limit=1)
    assert snapshot["generator_version"] == ROOT_INTERVAL_VERSION
    assert "≤" in snapshot["hints"][1]
    assert re.search(r"\d+ ≤ n ≤ \d+", snapshot["solution"][0])
    assert validate_task7_snapshot(snapshot)
    old = generate(ROOT_INTERVAL_FAMILY, snapshot["seed"], "0.4.0")
    assert old.correct_option_index == snapshot["correct_option_index"]
    assert validate_task7_snapshot(old.to_snapshot())
