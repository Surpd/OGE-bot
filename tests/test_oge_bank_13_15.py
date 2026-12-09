from __future__ import annotations

from copy import deepcopy
from fractions import Fraction

import pytest

from app.bot.task_view import question_text, verified_photo
from app.math.inequalities import (
    EXAM_BANK_VERSION as INEQUALITY_BANK_VERSION,
)
from app.math.inequalities import (
    PRACTICE_GENERATOR_VERSION,
    Interval,
    format_set,
    generate,
    render_option_sheet_png,
    render_option_sheet_snapshot_png,
    validate_snapshot,
)
from app.math.oge13_practice import independent_solve
from app.math.oge13_scheduler import build_task13_candidate_batch
from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.oge15_complete import EXAM_BANK_VERSION as TRIANGLE_BANK_VERSION
from app.math.oge15_complete import VERSION as TRIANGLE_BASE_VERSION
from app.math.oge15_coordinate_oracle import audit_bank_condition, validate
from app.math.oge15_scheduler import build_task15_candidate_batch
from app.math.oge15_triangles import from_snapshot
from app.math.oge15_triangles import generate as generate_triangle
from app.math.progressions import A04, A11, audit_condition, solve_condition
from app.math.progressions import EXAM_BANK_VERSION as PROGRESSION_BANK_VERSION
from app.math.progressions import generate as generate_progression
from app.mini_app_math import solve_presentation
from app.persistence.image_retention import compact_snapshot, restore_graphic_snapshot


@pytest.mark.parametrize(
    ("seed", "expected", "answer"),
    [(0, "(−∞;-6) ∪ (6;+∞)", 1), (1, "(−∞;-8] ∪ [8;+∞)", 2), (6, "[0;4]", 3)],
)
def test_reverse_inequality_choices_and_target_graph(seed, expected, answer):
    problem = generate("OGE13-Q05", seed, INEQUALITY_BANK_VERSION)
    snapshot = problem.to_snapshot()
    assert snapshot["choice_layout"] == "reverse_graph"
    assert format_set(problem.solution_set, exact=True) == expected
    assert problem.correct_option_number == answer
    assert problem.accepts(str(answer))
    assert tuple(independent_solve(text) for text in problem.option_texts) == problem.options
    assert len(set(problem.options)) == 4
    image = render_option_sheet_snapshot_png(snapshot, mobile=True)
    assert image.startswith(b"\x89PNG")
    assert image == render_option_sheet_png(problem)
    assert image == verified_photo(13, snapshot)
    assert all(choice in question_text(13, snapshot) for choice in problem.option_texts)
    presentation = solve_presentation(13, snapshot, "/materials")
    assert len(presentation["answer_options"]) == 4
    assert all("text" in choice for choice in presentation["answer_options"])
    assert restore_graphic_snapshot(compact_snapshot(snapshot)) == snapshot


def test_reverse_inequality_bounds_and_snapshot_mutations():
    layouts = set()
    fingerprints = set()
    match_limit = False
    for seed in range(50):
        task = generate("OGE13-Q05", seed, INEQUALITY_BANK_VERSION)
        assert validate_snapshot(task.to_snapshot())
        fingerprints.add(task.fingerprint)
        layouts.add((task.special_cases[0], len(task.solution_set)))
        match_limit |= any(
            abs(point) == 16
            for interval in task.solution_set
            for point in (interval.left, interval.right)
            if point is not None
        )
    assert match_limit and len(layouts) == 4 and len(fingerprints) >= 35
    task = generate("OGE13-Q05", 1, INEQUALITY_BANK_VERSION)
    snapshot = task.to_snapshot()
    for key, value in {
        "option_texts": list(reversed(task.option_texts)),
        "option_svgs": list(reversed(task.option_svgs)),
        "reference_ids": [],
        "solution_set": [],
        "choice_layout": "text",
    }.items():
        assert not validate_snapshot({**snapshot, key: value})
    archive = generate("OGE13-Q05", 1, PRACTICE_GENERATOR_VERSION).to_snapshot()
    assert archive["content_provenance"] == "authored_practice"
    assert validate_snapshot(archive)
    assert snapshot["content_provenance"] == "generated_analogue"
    batch = build_task13_candidate_batch(
        {}, 4213, generator_version=INEQUALITY_BANK_VERSION, family_ids=("OGE13-Q05",)
    )
    assert batch and all(candidate["choice_layout"] == "reverse_graph" for candidate in batch)


def test_reverse_inequality_confirms_two_published_anchor_forms():
    assert independent_solve("x² - 7x > 0") == (Interval(None, 0), Interval(7, None))
    assert independent_solve("x² - 64 >= 0") == (
        Interval(None, -8, False, True), Interval(8, None, True, False)
    )


def test_disjoint_system_anchor_and_mixed_graph_sheet():
    for source_condition in ("6x - 48 > 0\n6 - 5x > -4", "-9 + 3x < 0\n2 - 3x < -10"):
        assert independent_solve(source_condition) == ()
    for seed in range(40):
        task = generate("OGE13-S04", seed, INEQUALITY_BANK_VERSION)
        assert independent_solve(task.condition) == ()
        assert task.options.count(()) == 1
        assert task.option_texts[task.correct_option_number - 1] == "нет решений"
        assert "нет решений" in task.option_svgs[task.correct_option_number - 1]
        assert validate_snapshot(task.to_snapshot())
    snapshot = task.to_snapshot()
    assert snapshot["choice_layout"] == "graph"
    assert restore_graphic_snapshot(compact_snapshot(snapshot)) == snapshot
    assert verified_photo(13, snapshot) == render_option_sheet_png(task)
    presentation = solve_presentation(13, snapshot, "/materials")
    assert [option["image"] for option in presentation["answer_options"]] == [
        "/materials/1", "/materials/2", "/materials/3", "/materials/4",
    ]
    assert not validate_snapshot({**snapshot, "special_cases": ["bounded", "exam_practice"]})
    batch = build_task13_candidate_batch(
        {}, 4213, generator_version=INEQUALITY_BANK_VERSION, family_ids=("OGE13-S04",)
    )
    assert batch and {snapshot["family_id"] for snapshot in batch} == {"OGE13-S04"}


@pytest.mark.parametrize(
    ("family", "exact", "unit"), [(A04, Fraction(106), "м"), (A11, Fraction(6, 5), "г")]
)
def test_bank_progression_condition_solve_and_reject_invalid_variants(family, exact, unit):
    for seed in range(40):
        problem = generate_progression(family, seed, PROGRESSION_BANK_VERSION)
        assert audit_condition(family, problem.condition, problem.parameters)
        assert solve_condition(family, problem.condition) == problem.exact_value
        assert problem.to_snapshot() == generate_progression(
            family, seed, PROGRESSION_BANK_VERSION
        ).to_snapshot()
    problem = generate_progression(family, 0, PROGRESSION_BANK_VERSION)
    assert problem.exact_value == exact
    assert solve_condition(family, problem.condition.replace(f" {unit}", " кг", 1)) is None
    batch = build_task14_candidate_batch(
        {}, 4214, generator_version=PROGRESSION_BANK_VERSION, family_ids=(family,)
    )
    assert batch and {snap["family_id"] for snap in batch} == {family}
    with pytest.raises(ValueError):
        generate_progression(family, 0)


@pytest.mark.parametrize(
    ("family", "seed", "expected", "source", "target"),
    [
        ("OGE15-F16", 0, "45", "FIPI-2026-DEMO-15", "AC"),
        ("OGE15-F16", 1, "10", "118", "AB"),
        ("OGE15-F16", 4, "40", "FIPI-2027-TRAINER-15-196", "BC"),
        ("OGE15-F23", 0, "31", "41017F", "AM"),
    ],
)
def test_bank_triangle_condition_geometry_and_replay(family, seed, expected, source, target):
    task = generate_triangle(family, seed, TRIANGLE_BANK_VERSION)
    snapshot = task.to_snapshot()
    assert snapshot["correct_answer"] == expected
    assert snapshot["provenance"]["task_id"] == source
    assert task.png_bytes.startswith(b"\x89PNG")
    assert from_snapshot(snapshot).to_snapshot() == snapshot
    number = int(family[-2:])
    params = tuple(snapshot["parameters"])
    exact = Fraction(expected)
    assert audit_bank_condition(number, params, snapshot["condition"]) == exact
    wrong_condition = snapshot["condition"].replace(f"Найдите {target}", "Найдите MC")
    with pytest.raises(ValueError):
        audit_bank_condition(number, params, wrong_condition)
    with pytest.raises(ValueError):
        from_snapshot({**snapshot, "correct_answer": str(exact + 1)})
    geometry = deepcopy(snapshot["geometry"])
    if family == "OGE15-F23":
        geometry["points"]["M"][0] += 0.5
    else:
        geometry["points"]["C"][1] += 1
    with pytest.raises(ValueError):
        validate(number, params, geometry, exact)


def test_bank_triangle_queue_and_legacy_snapshot():
    family = "OGE15-F23"
    batch = build_task15_candidate_batch(
        {}, 4215, enabled_families=(family,), bank_version=TRIANGLE_BANK_VERSION
    )
    assert batch and batch[0]["generator_version"] == TRIANGLE_BANK_VERSION
    old = generate_triangle("OGE15-F16", 4, TRIANGLE_BASE_VERSION).to_snapshot()
    assert from_snapshot(old).to_snapshot() == old
    assert old["provenance"]["task_id"] == "118"
    with pytest.raises(ValueError):
        generate_triangle(family, 0, TRIANGLE_BASE_VERSION)
