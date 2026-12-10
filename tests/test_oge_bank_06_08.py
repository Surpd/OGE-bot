from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from app.math import generator as task6
from app.math import oge07_graph as task7
from app.math import oge8 as task8
from app.math.oge07_scheduler import build_task7_candidate_batch
from app.math.oge07_validation import validate_task7_snapshot
from app.math.oge8_scheduler import build_task8_candidate_batch
from app.math.oracle import evaluate_rendered_condition
from app.math.registry import (
    ANSWER_POLICY_BY_SNAPSHOT,
    FRACTION_SUBTRACTION_FAMILY,
    MIXED_NOTATION_FAMILY,
    PARENTHESIZED_FRACTIONS_FAMILY,
)
from app.math.scheduler import build_candidate_batch


@pytest.mark.parametrize(
    ("family", "subtypes"),
    [
        (MIXED_NOTATION_FAMILY, {"add_ordinary_and_decimal"}),
        (
            PARENTHESIZED_FRACTIONS_FAMILY,
            {"divide_sum_of_ordinary_fractions", "multiply_sum_of_mixed_numbers"},
        ),
        (FRACTION_SUBTRACTION_FAMILY, {"fraction_difference_positive_or_negative"}),
    ],
)
def test_task6_exact_arithmetic_shapes_have_visible_oracle(
    family: str, subtypes: set[str],
) -> None:
    seen: set[str] = set()
    for seed in range(12):
        task = task6.generate(family, seed, task6.ARITHMETIC_EXAM_CONTENT_VERSION)
        seen.add(task.subtype)
        assert evaluate_rendered_condition(task.condition) == task.exact_value
        entered = task.correct_answer.replace(",", ".")
        assert task.answer_policy.accepts(entered, task.correct_answer)
        assert task.reference_ids
    assert seen == subtypes


def test_task6_expands_subtraction_without_changing_legacy_saved_policy() -> None:
    legacy = task6.generate(FRACTION_SUBTRACTION_FAMILY, 0)
    assert legacy.exact_value < 0
    assert legacy.answer_policy.required_decimal_places == 1
    assert legacy.answer_policy.version == "1"
    values = [
        task6.generate(FRACTION_SUBTRACTION_FAMILY, seed, task6.ARITHMETIC_EXAM_CONTENT_VERSION)
        for seed in range(30)
    ]
    assert {problem.exact_value < 0 for problem in values} == {True, False}
    assert {problem.answer_policy.version for problem in values} == {"2"}
    assert any(problem.exact_value.denominator == 100 for problem in values)
    for problem in (legacy, *values):
        key = problem.family_id, problem.answer_policy.policy_id, problem.answer_policy.version
        policy = ANSWER_POLICY_BY_SNAPSHOT[key]
        assert policy.accepts(problem.correct_answer, problem.correct_answer)


def test_task6_scopes_the_deck_to_requested_math_types() -> None:
    families = (MIXED_NOTATION_FAMILY, PARENTHESIZED_FRACTIONS_FAMILY)
    assert build_candidate_batch({}, 0, family_ids=families) == []
    queue = build_candidate_batch({}, 0, exam_content=True, family_ids=families)
    assert {row["family_id"] for row in queue} == set(families)
    target = build_candidate_batch({"selected_family_id": families[0]}, 1, exam_content=True)
    assert {row["family_id"] for row in target} == {families[0]}


@pytest.mark.parametrize(
    ("family", "version", "source"),
    [
        (task7.N03_FAMILY, task7.N03_EXAM_VERSION, "370464"),
        (task7.N05_FAMILY, task7.N05_EXAM_VERSION, "480152"),
    ],
)
def test_task7_graph_exact_answer_visible_source_and_snapshot(
    family: str, version: str, source: str,
) -> None:
    positions: set[int] = set()
    allowed_sources = {source, "317074"} if family == task7.N05_FAMILY else {source}
    used_sources: set[str] = set()
    for seed in range(32):
        task = task7.generate_graph_problem(family, seed, version)
        assert len(task.reference_ids) == 1
        used_sources.update(task.reference_ids)
        snapshot = task.to_snapshot()
        assert validate_task7_snapshot(snapshot)
        answer = task.correct_option_index
        positions.add(answer)
        assert not validate_task7_snapshot({**snapshot, "correct_option_index": answer % 4 + 1})
    assert positions == {1, 2, 3, 4}
    assert used_sources == allowed_sources


def test_task7_versioned_tenths_scale_and_unchanged_legacy_ticks() -> None:
    task = task7.generate_graph_problem(task7.N05_FAMILY, 2, task7.N05_EXAM_VERSION)
    snapshot = task.to_snapshot()
    assert task.graph_model["render_spec_version"] == task7.DECIMAL_SPEC
    ticks = [Fraction(*tick["value"]) for tick in task.graph_model["ticks"]]
    assert set(b - a for a, b in zip(ticks, ticks[1:], strict=False)) == {Fraction(1, 10)}
    assert not validate_task7_snapshot({**snapshot, "generator_version": task7.GENERATOR_VERSION})
    legacy = task7.generate_graph_problem(task7.N03_FAMILY, 0, task7.LEGACY_VERSION)
    for tick in legacy.graph_model["ticks"]:
        assert tick["label"] == str(tick["value"][0])
    assert validate_task7_snapshot(legacy.to_snapshot())


def test_task7_issues_only_the_requested_verified_graph_variations() -> None:
    families = (task7.N03_FAMILY, task7.N05_FAMILY)
    assert build_task7_candidate_batch({}, 3, family_ids=families) == []
    queue = build_task7_candidate_batch(
        {}, 3, family_ids=families, n03_version=task7.N03_EXAM_VERSION,
        n05_version=task7.N05_EXAM_VERSION,
    )
    assert {row["family_id"] for row in queue} == set(families)
    assert all(validate_task7_snapshot(row) for row in queue)


@pytest.mark.parametrize(
    ("family", "version", "seed", "subtype", "exact"),
    [
        (task8.R07, task8.RADICAL_DISTRIBUTION_EXAM_VERSION, None,
         "radical_difference_times_radical", None),
        (task8.R07, task8.RADICAL_DISTRIBUTION_EXAM_VERSION, None,
         "radical_sum_times_radical", None),
        (task8.R09, task8.ROOT_SQUARE_QUOTIENT_EXAM_VERSION, 1,
         "squared_radical_over_constant", Fraction(16, 25)),
        (task8.R10, task8.LITERAL_POWERS_EXAM_VERSION, 3,
         "divide_negative_nested_literal_power", Fraction(125)),
        (task8.R12, task8.PERFECT_SQUARE_EXAM_VERSION, 0,
         "root_square_of_sum_negative_assignment", Fraction(5)),
        (task8.R12, task8.PERFECT_SQUARE_EXAM_VERSION, 1,
         "root_square_of_difference", Fraction(13)),
        (task8.R12, task8.PERFECT_SQUARE_EXAM_VERSION, 4,
         "root_square_of_sum_fractional_assignments", Fraction(10)),
        (task8.R13, task8.LITERAL_ROOT_EXAM_VERSION, 1,
         "root_of_quotient_same_base", Fraction(6)),
    ],
)
def test_task8_verified_exam_variants_preserve_exact_math_and_versions(
    family: str, version: str, seed: int | None, subtype: str, exact: Fraction | None,
) -> None:
    if seed is None:
        candidates = [task8.generate(family, n, version) for n in range(12)]
        problem = next(candidate for candidate in candidates if candidate.subtype == subtype)
    else:
        problem = task8.generate(family, seed, version)
    assert problem.subtype == subtype
    assert exact is None or problem.exact_value == exact
    assert task8.verify_problem(problem)
    assert not task8.verify_problem(replace(problem, correct_answer="0"))
    assert task8.policy_for_snapshot(problem.to_snapshot()) == problem.answer_policy


def test_task8_restores_integer_and_finite_decimal_answer_policies_by_snapshot() -> None:
    legacy = task8.generate(task8.R09, 1)
    decimal = task8.generate(task8.R09, 1, task8.ROOT_SQUARE_QUOTIENT_EXAM_VERSION)
    with pytest.raises(ValueError):
        legacy.answer_policy.format(decimal.exact_value)
    assert decimal.answer_policy.accepts("0.64", decimal.correct_answer)
    assert decimal.answer_policy.accepts("0,64", decimal.correct_answer)
    assert task8.policy_for_snapshot(legacy.to_snapshot()) == task8.POLICY
    bad_policy = {**decimal.to_snapshot(), "answer_policy_version": "999"}
    assert task8.policy_for_snapshot(bad_policy) is None


def test_task8_scheduler_accepts_new_types_only_with_reviewed_versions() -> None:
    families = (task8.R07, task8.R10, task8.R12)
    assert build_task8_candidate_batch({}, 4, family_ids=families) == []
    queue = build_task8_candidate_batch(
        {}, 4, family_ids=families, r07_version=task8.RADICAL_DISTRIBUTION_EXAM_VERSION,
        r10_version=task8.LITERAL_POWERS_EXAM_VERSION,
        r12_version=task8.PERFECT_SQUARE_EXAM_VERSION,
    )
    assert {row["family_id"] for row in queue} == set(families)
    assert all(task8.policy_for_snapshot(row) is not None for row in queue)


def test_verified_radical_assignment_and_binomial_signs_in_task_eight() -> None:
    from app.math.oge8 import (
        BINOMIAL_SQUARE_EXAM_VERSION,
        POWER_SUBSTITUTION_EXAM_VERSION,
        R08,
        R11,
        _oracle_text,
        verify_problem,
    )
    from app.math.oge8 import (
        generate as generate8,
    )

    visible_anchor = "Вычислите: x^23·(y^5)^4/(x·y)^20\nПри x = 2, y = √(2)."
    assert _oracle_text(visible_anchor) == 8
    for seed in range(14):
        result = generate8(R11, seed, POWER_SUBSTITUTION_EXAM_VERSION)
        base, exponent, inner, outer = result.parameters
        assert result.exact_value == base ** (exponent - inner * outer)
        assert _oracle_text(result.condition) == result.exact_value
        assert verify_problem(result)
    signs = [generate8(R08, seed, BINOMIAL_SQUARE_EXAM_VERSION) for seed in range(14)]
    assert {problem.subtype for problem in signs} == {
        "square_sum_cancel_radical", "square_difference_cancel_radical",
    }
    assert all(verify_problem(problem) for problem in signs)
