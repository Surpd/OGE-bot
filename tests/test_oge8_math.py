from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from app.math.oge8 import (
    ALL_FAMILIES,
    BINOMIAL_SQUARE_PRACTICE_VERSION,
    ENABLED_FAMILIES,
    GENERATOR_VERSION,
    POLICY,
    R01,
    R02,
    R03,
    R04,
    R05,
    R06,
    R08,
    R09,
    _oracle_text,
    generate,
    verify_problem,
)
from app.math.oge8_scheduler import build_task8_candidate_batch


def test_only_source_checked_numeric_families_are_enabled() -> None:
    assert ENABLED_FAMILIES == (R01, R02, R03, R04, R05, R06, R08, R09)
    assert set(ENABLED_FAMILIES) <= set(ALL_FAMILIES)


def test_atlas_keeps_unverified_structures_disabled_and_cites_active_sources() -> None:
    atlas = json.loads(Path("atlas/oge8_reference_structures.json").read_text(encoding="utf-8"))
    families = {item["family_id"]: item for item in atlas["families"]}
    assert set(atlas["metadata"]["enabled_families"]) == set(ENABLED_FAMILIES)
    assert families[R04]["active_reference_ids"] == ["137285"]
    assert families[R08]["active_reference_ids"] == ["400942"]
    assert sum(item["enabled"] for item in families.values()) == 8
    assert families["OGE08-R07"]["enabled"] is False
    assert families["OGE08-R15"]["enabled"] is False


@pytest.mark.parametrize("family", ENABLED_FAMILIES)
def test_generator_is_deterministic_and_rendered_condition_has_independent_oracle(
    family: str,
) -> None:
    for seed in range(250):
        first = generate(family, seed)
        second = generate(family, seed)
        assert first == second
        assert verify_problem(first)
        assert _oracle_text(first.condition) == first.exact_value
        assert POLICY.format(first.exact_value) == first.correct_answer
        assert first.to_snapshot()["expression_ast"]


def test_enabled_families_reach_200_distinct_conditions_within_budget() -> None:
    for family in ENABLED_FAMILIES:
        fingerprints: set[str] = set()
        attempts = 0
        while len(fingerprints) < 200 and attempts < 1_200:
            fingerprints.add(generate(family, attempts).fingerprint)
            attempts += 1
        assert len(fingerprints) >= 200
        assert attempts <= 1_200


@pytest.mark.parametrize("family,seed", [(R04, 1729), (R08, 14)])
def test_oracle_rejects_visible_condition_mutation(family: str, seed: int) -> None:
    problem = generate(family, seed)
    changed = replace(problem, condition=problem.condition.replace("√", "∛", 1))
    assert not verify_problem(changed)


@pytest.mark.parametrize(
    "condition,expected",
    [
        ("Вычислите: (sqrt(18)+2)**2-4*sqrt(18)", Fraction(22)),
        ("Вычислите: 3^(-4)·3^12/3^6", Fraction(9)),
        ("Вычислите: √(21)·√(14)/√(6)", Fraction(7)),
        ("Вычислите: (√(11)-3)·(√(11)+3)", Fraction(2)),
        ("Вычислите: 7^8·10^6/70^6", Fraction(49)),
        ("Вычислите: 4^(-10)·(4^3)^4", Fraction(16)),
        ("Вычислите: 72/(2·√(3))^2", Fraction(6)),
        ("Вычислите: sqrt(9)", Fraction(3)),
        ("Вычислите: √(0)", Fraction(0)),
        ("Вычислите: (-2)**4", Fraction(16)),
        ("Вычислите: -2**4", Fraction(-16)),
    ],
)
def test_visible_text_oracle_preserves_radicals_signs_and_precedence(
    condition: str, expected: Fraction
) -> None:
    assert _oracle_text(condition) == expected


@pytest.mark.parametrize(
    "condition",
    [
        "Вычислите: sqrt(-1)",
        "Вычислите: 1/0",
        "Вычислите: 0**-2",
        "Вычислите: (√(5)+2)^2+6·√(5)",
    ],
)
def test_visible_text_oracle_rejects_invalid_or_changed_expression(condition: str) -> None:
    with pytest.raises((ValueError, ZeroDivisionError)):
        _oracle_text(condition)


def test_candidate_scheduler_cycles_families_and_avoids_recent_fingerprints() -> None:
    first = build_task8_candidate_batch({}, 2026)
    assert {item["family_id"] for item in first} == set(ENABLED_FAMILIES)
    recent = [first[0]["fingerprint"]]
    second = build_task8_candidate_batch({"recent_fingerprints": recent}, 2026)
    assert all(item["fingerprint"] not in recent for item in second)


@pytest.mark.mass
def test_practice_radical_binomials_cover_three_distinct_cancellation_paths() -> None:
    seen: set[str] = set()
    subtypes: set[str] = set()
    coefficients: set[int] = set()
    for seed in range(300):
        task = generate(R08, seed, BINOMIAL_SQUARE_PRACTICE_VERSION)
        n, k, outside, mode = task.parameters
        assert verify_problem(task)
        assert _oracle_text(task.condition) == Fraction(
            (outside**2 * n + k**2) * (2 if mode == 2 else 1)
        )
        assert not task.reference_ids
        assert task.to_snapshot()["content_provenance"] == "authored_practice"
        assert task.answer_policy == POLICY
        assert len(task.hints) == 2 and len(task.solution) == 3
        seen.add(task.fingerprint)
        subtypes.add(task.subtype)
        coefficients.add(outside)
    assert len(seen) >= 200
    assert subtypes == {
        "square_sum_cancel_radical",
        "square_difference_cancel_radical",
        "sum_of_conjugate_squares",
    }
    assert coefficients == {1, 2, 3}


def test_r08_practice_requires_opt_in_and_detects_a_changed_operation() -> None:
    seed = 41
    assert generate(R08, seed) == generate(R08, seed, GENERATOR_VERSION)
    task = generate(R08, seed, BINOMIAL_SQUARE_PRACTICE_VERSION)
    assert task == generate(R08, seed, BINOMIAL_SQUARE_PRACTICE_VERSION)
    original_expression = task.expression
    changed_expression = original_expression.replace("^2", "^1", 1)
    assert changed_expression != original_expression
    assert not verify_problem(
        replace(
            task,
            expression=changed_expression,
            condition=f"Вычислите: {changed_expression}",
        )
    )
    state = {"family_queue": [R08]}
    assert {row["generator_version"] for row in build_task8_candidate_batch(state, seed)} == {
        GENERATOR_VERSION,
    }
    practice = build_task8_candidate_batch(
        state, seed, r08_version=BINOMIAL_SQUARE_PRACTICE_VERSION
    )
    assert {row["generator_version"] for row in practice} == {BINOMIAL_SQUARE_PRACTICE_VERSION}
