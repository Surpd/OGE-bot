from __future__ import annotations

import base64
import math
import re
from dataclasses import replace
from fractions import Fraction
from typing import cast

import pytest

from app.math.equations import (
    GENERATOR_VERSION as EQUATION_LEGACY_VERSION,
)
from app.math.equations import L4A_EXAM_VERSION, generate_equation, validate_rendered_problem
from app.math.generator import GENERATOR_VERSION, UNIT_SUM_EXAM_VERSION, generate
from app.math.numbers import ROOT_BOUNDS_EXAM_VERSION, ROOT_BOUNDS_FAMILY
from app.math.numbers import generate as generate_number
from app.math.oge07_graph import (
    N02_EXAM_VERSION,
    N02_FAMILY,
    audit_graph_explanation,
    generate_graph_problem,
)
from app.math.oge07_scheduler import ENABLED_FAMILIES, build_task7_candidate_batch
from app.math.oge07_validation import validate_task7_snapshot
from app.math.oge9_scheduler import build_task9_candidate_batch
from app.math.oracle import evaluate_rendered_condition
from app.math.scheduler import build_candidate_batch

UNIT_FRACTIONS = "OGE06-F003-UNIT-SUM"
LINEAR_BRACKETS = "OGE09-L4A"


def test_unit_fraction_forms_keep_both_operations_exact_and_legacy_sum():
    variants = set()
    for seed in range(40):
        problem = generate(UNIT_FRACTIONS, seed, UNIT_SUM_EXAM_VERSION)
        assert problem == generate(UNIT_FRACTIONS, seed, UNIT_SUM_EXAM_VERSION)
        assert evaluate_rendered_condition(problem.condition) == Fraction(
            problem.correct_answer.replace(",", ".")
        )
        match = re.fullmatch(
            r"Найдите значение выражения: 1 : \(1/(\d+) ([+-]) 1/(\d+)\)",
            problem.condition,
        )
        assert match is not None
        a, operator, b = match.groups()
        limit = math.lcm(int(a), int(b))
        numerator = limit // int(a) + (1 if operator == "+" else -1) * (limit // int(b))
        assert Fraction(limit, numerator) == problem.exact_value <= 30
        assert limit <= 120
        assert ("341664" in problem.reference_ids) == (operator == "-")
        variants.add((operator, problem.exact_value.denominator))

    assert variants == {("+", 1), ("+", 2), ("-", 1), ("-", 2)}
    legacy = generate(UNIT_FRACTIONS, 2027, GENERATOR_VERSION)
    assert legacy.condition == "Найдите значение выражения: 1 : (1/15 + 1/35)"
    assert legacy.reference_ids == ("463020",)

    state = {"selected_family_id": UNIT_FRACTIONS}
    batch = build_candidate_batch(state, 11, unit_sum_version=UNIT_SUM_EXAM_VERSION)
    assert batch and all(row["generator_version"] == UNIT_SUM_EXAM_VERSION for row in batch)
    next_batch = build_candidate_batch(
        {**state, "recent_fingerprints": [row["fingerprint"] for row in batch]},
        11,
        unit_sum_version=UNIT_SUM_EXAM_VERSION,
    )
    assert {row["fingerprint"] for row in batch}.isdisjoint(
        row["fingerprint"] for row in next_batch
    )


def test_positive_improper_fraction_point_is_pinned_and_snapshot_is_checked():
    observed_options = set()
    seen_rank = set()
    for seed in range(32):
        problem = generate_graph_problem(N02_FAMILY, seed, N02_EXAM_VERSION)
        snapshot = problem.to_snapshot()
        assert snapshot["generator_version"] == N02_EXAM_VERSION
        assert snapshot["reference_ids"] == ["474133"]
        assert validate_task7_snapshot(snapshot)
        assert audit_graph_explanation(problem)
        target = Fraction(problem.condition.removesuffix("?").rsplit(" ", 1)[-1])
        assert target > 1 and target.denominator > 1
        points = [
            cast(dict[str, int], point["value_exact"])
            for point in problem.graph_model["points"]
        ]
        exact = [Fraction(point["numerator"], point["denominator"]) for point in points]
        rank = exact.index(target)
        assert exact == sorted(exact)
        assert list(map(math.floor, exact)) == list(
            range(math.floor(exact[0]), math.floor(exact[0]) + 4)
        )
        observed_options.add(problem.correct_option_index)
        seen_rank.add(rank)

    assert observed_options == {1, 2, 3, 4}
    assert seen_rank == {0, 1, 2, 3}
    sample = generate_graph_problem(N02_FAMILY, 0, N02_EXAM_VERSION)
    persisted = sample.to_snapshot()
    assert persisted == generate_graph_problem(N02_FAMILY, 0, N02_EXAM_VERSION).to_snapshot()
    assert base64.b64decode(str(persisted["graph_png_base64"])) == sample.png
    assert not validate_task7_snapshot({**persisted, "generator_version": "1.2.0"})
    assert not validate_task7_snapshot(
        {**persisted, "condition": sample.condition.replace("97", "98")}
    )
    assert not audit_graph_explanation(replace(sample, solution=("5 < 97/9 < 6.",)))
    assert N02_FAMILY not in ENABLED_FAMILIES
    assert not build_task7_candidate_batch({}, 0, family_ids=(N02_FAMILY,))
    rows = build_task7_candidate_batch(
        {}, 0, family_ids=(N02_FAMILY,), limit=2, n02_version=N02_EXAM_VERSION,
    )
    assert len(rows) == 2 and all(validate_task7_snapshot(row) for row in rows)


def test_one_or_two_groups_on_same_side_have_unique_bounded_root_and_fresh_scope():
    counts = set()
    for seed in range(40):
        problem = generate_equation(LINEAR_BRACKETS, seed, L4A_EXAM_VERSION)
        validate_rendered_problem(problem)
        left, right = problem.equation_text.split("=")
        assert abs(int(right)) <= 100
        assert abs(problem.target_root) <= 12
        assert len(problem.roots) == 1
        assert problem.reference_ids == ("480035" if left.count("(") == 1 else "480036",)
        counts.add(left.count("("))

    assert counts == {1, 2}
    legacy = generate_equation(LINEAR_BRACKETS, 4, EQUATION_LEGACY_VERSION)
    validate_rendered_problem(legacy)
    assert legacy.reference_ids == ("85",)
    current = generate_equation(LINEAR_BRACKETS, 2, L4A_EXAM_VERSION)
    assert current.equation_text == "4(x - 2) - 2(x + 2) = -10"
    with pytest.raises(ValueError, match="L4A must visibly require"):
        validate_rendered_problem(replace(current, condition="Решите про другое число."))
    batch = build_task9_candidate_batch(
        {"family_queue": [LINEAR_BRACKETS]}, 0, l4a_version=L4A_EXAM_VERSION,
    )
    assert batch and all(row["generator_version"] == L4A_EXAM_VERSION for row in batch)


def test_bounded_square_root_practice_keeps_small_squares_and_two_answer_layouts():
    layouts = set()
    for seed in range(48):
        problem = generate_number(ROOT_BOUNDS_FAMILY, seed, ROOT_BOUNDS_EXAM_VERSION)
        assert validate_task7_snapshot(problem.to_snapshot())
        value = int(problem.condition.split("√", 1)[1].removesuffix("?"))
        lower = math.isqrt(value)
        assert lower**2 < value < (lower + 1)**2 <= 400
        actual = problem.options[problem.correct_option_index - 1]
        if problem.condition.startswith("Какому"):
            assert actual == f"[{lower}; {lower + 1}]"
            layouts.add("closed")
        else:
            assert actual == f"между {lower} и {lower + 1}"
            layouts.add("pair")

    assert layouts == {"closed", "pair"}
    legacy = generate_number(ROOT_BOUNDS_FAMILY, 2027)
    assert legacy.condition.endswith("√3931?")
    assert validate_task7_snapshot(legacy.to_snapshot())
    rows = build_task7_candidate_batch(
        {}, 4, family_ids=(ROOT_BOUNDS_FAMILY,), limit=2, c02_version=ROOT_BOUNDS_EXAM_VERSION,
    )
    assert len(rows) == 2 and all(
        row["generator_version"] == ROOT_BOUNDS_EXAM_VERSION and validate_task7_snapshot(row)
        for row in rows
    )
