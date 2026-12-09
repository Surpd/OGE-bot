from dataclasses import replace
from fractions import Fraction
from math import gcd

import pytest

from app.math.answer_policy import decimal_places
from app.math.ast import Binary, Decimal, FractionLiteral, Group, render
from app.math.generator import (
    FRACTION_ADDITION_PRACTICE_VERSION,
    GENERATOR_SPECS,
    GENERATOR_VERSION,
    generate,
)
from app.math.oracle import validate_rendered_problem
from app.math.scheduler import build_candidate_batch, build_family_deck
from scripts.oge6_quality_report import analyze_family


def test_all_enabled_task6_families_pass_250_sample_exam_shape_gate() -> None:
    reports = [analyze_family(spec) for spec in GENERATOR_SPECS]
    assert len(reports) == 12
    assert all(report["sample_count"] == 250 for report in reports)
    assert all(
        report["acceptance_unique_count"] >= report["acceptance_unique_target"]
        for report in reports
    )
    assert all(report["reference_structure_match"] for report in reports)


def test_generator_is_deterministic_and_rendered_condition_has_independent_oracle() -> None:
    for spec in GENERATOR_SPECS:
        first = generate(spec.family_id, 742)
        second = generate(spec.family_id, 742)
        assert first.to_snapshot() == second.to_snapshot()
        validate_rendered_problem(first)


def test_decimal_rendering_preserves_exam_operand_scale() -> None:
    assert render(Decimal(50, 1)) == "5,0"
    assert render(Decimal(500, 2)) == "5,00"


@pytest.mark.parametrize(
    ("family_id", "condition"),
    [
        ("OGE06-F004-DEC-ADD", "Вычислите: 5 + 4,6"),
        ("OGE06-F004-DEC-SUB", "Вычислите: 5,0 - 4,6"),
        ("OGE06-F004-DEC-MUL", "Вычислите: 5 · 4,6"),
    ],
)
def test_oracle_rejects_rendered_decimal_family_shape_changes(
    family_id: str, condition: str
) -> None:
    problem = generate(family_id, 742)
    malformed = replace(
        problem,
        expression=Binary("+", Decimal(50, 1), Decimal(46, 1)),
        condition=condition,
        exact_value=Fraction(48, 5),
        correct_answer="9,6",
    )
    with pytest.raises(AssertionError, match="Displayed"):
        validate_rendered_problem(malformed)


def test_family_scheduler_cycles_all_confirmed_enabled_types_before_extras() -> None:
    deck = build_family_deck(104)
    enabled = {spec.family_id for spec in GENERATOR_SPECS}
    assert len(deck[: len(enabled)]) == len(enabled)
    assert set(deck[: len(enabled)]) == enabled
    assert all(family_id in enabled for family_id in deck)


def test_scheduler_filters_recent_fingerprints() -> None:
    first_batch = build_candidate_batch({}, 209)
    first_fingerprint = str(first_batch[0]["fingerprint"])
    filtered = build_candidate_batch({"recent_fingerprints": [first_fingerprint]}, 209)
    assert filtered
    assert all(item["fingerprint"] != first_fingerprint for item in filtered)


def test_consecutive_issuances_rotate_even_across_skip_and_old_queue() -> None:
    previous = "OGE06-F004-DEC-SUB"
    state = {"family_queue": [previous] * 4, "last_family_id": previous}
    issued = []
    for seed in range(120):
        chosen = build_candidate_batch(state, seed)[0]
        family = chosen["family_id"]
        assert family != previous
        issued.append(family)
        previous = family
        state = {"family_queue": chosen["_family_queue_after"], "last_family_id": previous}
    assert all(issued.count(spec.family_id) == 10 for spec in GENERATOR_SPECS)


@pytest.mark.parametrize(
    "family,capacity", [("OGE06-F004-DEC-DIV", 35), ("OGE06-F003-UNIT-SUM", 8)]
)
def test_finite_bank_is_exhaustive_and_scheduler_falls_through(family: str, capacity: int) -> None:
    fingerprints = {generate(family, seed).fingerprint for seed in range(350)}
    assert len(fingerprints) == capacity
    batch = build_candidate_batch(
        {"family_queue": [family, "OGE06-F001-ADD"], "recent_fingerprints": list(fingerprints)}, 12
    )
    assert batch and all(p["family_id"] == "OGE06-F001-ADD" for p in batch)
    tail = build_candidate_batch(
        {"family_queue": [family], "recent_fingerprints": list(fingerprints)}, 12
    )
    assert tail and all(p["family_id"] != family for p in tail)


@pytest.mark.mass
def test_fraction_addition_practice_covers_signs_and_denominator_relationships() -> None:
    family = "OGE06-F001-ADD"
    signs = set()
    denominators = set()
    fingerprints = set()
    has_non_decimal_operand = False
    has_unreduced_operand = False
    for seed in range(300):
        problem = generate(family, seed, FRACTION_ADDITION_PRACTICE_VERSION)
        validate_rendered_problem(problem)
        expr = problem.expression
        assert isinstance(expr, Binary)
        left = expr.left
        right = expr.right.child if isinstance(expr.right, Group) else expr.right
        assert isinstance(left, FractionLiteral) and isinstance(right, FractionLiteral)
        signs.add((left.numerator < 0, right.numerator < 0))
        a, b = sorted((left.denominator, right.denominator))
        denominators.add("same" if a == b else "multiple" if b % a == 0 else "different")
        has_non_decimal_operand |= any(
            decimal_places(value.value) is None for value in (left, right)
        )
        has_unreduced_operand |= any(
            gcd(value.numerator, value.denominator) > 1 for value in (left, right)
        )
        assert Fraction(problem.correct_answer.replace(",", ".")) == left.value + right.value > 0
        assert problem.answer_policy.accepts(problem.correct_answer, problem.correct_answer)
        assert not problem.reference_ids
        fingerprints.add(problem.fingerprint)
    assert signs == {(False, False), (True, False), (False, True)}
    assert denominators == {"same", "multiple", "different"}
    assert has_non_decimal_operand and has_unreduced_operand
    assert len(fingerprints) >= 200


def test_fraction_addition_opt_in_preserves_policy_and_checks_visible_operands() -> None:
    family = "OGE06-F001-ADD"
    standard = generate(family, 24)
    practice = generate(family, 24, FRACTION_ADDITION_PRACTICE_VERSION)
    assert standard.to_snapshot() == generate(family, 24, GENERATOR_VERSION).to_snapshot()
    assert (
        practice.to_snapshot()
        == generate(family, 24, FRACTION_ADDITION_PRACTICE_VERSION).to_snapshot()
    )
    assert practice.answer_policy == standard.answer_policy
    assert standard.reference_ids == ("314264",)

    expr = practice.expression
    assert isinstance(expr, Binary) and isinstance(expr.left, FractionLiteral)
    left = expr.left
    original = render(left)
    changed = render(FractionLiteral(2 * left.numerator, 2 * left.denominator))
    equal_value_different_tokens = practice.condition.replace(f": {original} ", f": {changed} ")
    assert equal_value_different_tokens != practice.condition
    with pytest.raises(AssertionError, match="operands differ"):
        validate_rendered_problem(replace(practice, condition=equal_value_different_tokens))

    state = {"selected_family_id": family}
    assert {problem["generator_version"] for problem in build_candidate_batch(state, 24)} == {
        GENERATOR_VERSION,
    }
    extended = build_candidate_batch(
        state, 24, fraction_add_version=FRACTION_ADDITION_PRACTICE_VERSION
    )
    assert {problem["generator_version"] for problem in extended} == {
        FRACTION_ADDITION_PRACTICE_VERSION
    }
