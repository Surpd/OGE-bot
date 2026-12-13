import json
import math
import re
from dataclasses import replace
from fractions import Fraction
from itertools import groupby
from pathlib import Path

import pytest

from app.math import equations
from app.math.equations import (
    CANDIDATE_FAMILIES,
    ENABLED_FAMILIES,
    EQUATION_CANDIDATE_VERSION,
    GENERATOR_VERSION,
    generate_equation,
    k6_parameter_domain,
    solve_rendered_equation,
    validate_rendered_problem,
)
from app.math.oge9_scheduler import _deck


@pytest.mark.parametrize("family_id", ENABLED_FAMILIES)
@pytest.mark.mass
def test_equation_generator_is_deterministic_and_rendered_equation_has_exact_roots(
    family_id: str,
) -> None:
    for seed in range(300):
        problem = generate_equation(family_id, seed)
        assert problem.to_snapshot() == generate_equation(family_id, seed).to_snapshot()
        assert solve_rendered_equation(problem.equation_text) == problem.roots
        expected = max(problem.roots) if problem.answer_target == "greater" else min(problem.roots)
        assert problem.target_root == expected
        validate_rendered_problem(problem)


@pytest.mark.parametrize("family_id", ENABLED_FAMILIES)
@pytest.mark.mass
def test_each_enabled_template_reaches_200_distinct_equations_within_budget(
    family_id: str,
) -> None:
    fingerprints: set[str] = set()
    for seed in range(1200):
        problem = generate_equation(family_id, seed)
        validate_rendered_problem(problem)
        fingerprints.add(problem.fingerprint)
    assert len(fingerprints) >= 200


def test_zero_negative_fractional_and_equal_quadratic_roots_are_handled() -> None:
    # The enabled quadratic structures use all roots internally, even when the
    # visible answer policy asks for the smaller one.
    zero_root = generate_equation("OGE09-K6", 3)
    assert zero_root.roots[0] < 0 < zero_root.roots[-1]
    assert solve_rendered_equation(zero_root.equation_text) == zero_root.roots

    linear_zero = next(
        problem
        for problem in (generate_equation("OGE09-L1", seed) for seed in range(200))
        if problem.target_root == 0
    )
    assert solve_rendered_equation(linear_zero.equation_text) == (Fraction(0),)

    fractional = next(
        problem
        for problem in (generate_equation("OGE09-L1", seed) for seed in range(100))
        if problem.target_root.denominator != 1
    )
    assert fractional.correct_answer.replace(",", ".")
    assert solve_rendered_equation(fractional.equation_text) == (fractional.target_root,)

    quadratic_fraction = next(
        problem
        for problem in (generate_equation("OGE09-K3", seed) for seed in range(200))
        if any(root.denominator > 1 for root in problem.roots)
    )
    assert solve_rendered_equation(quadratic_fraction.equation_text) == quadratic_fraction.roots
    assert quadratic_fraction.answer_target == "lesser"


def test_greater_root_hint_matches_the_displayed_answer_target() -> None:
    problem = generate_equation("OGE09-K2", 2)
    assert problem.answer_target == "greater"
    assert "больший" in problem.hints[1]


def test_task9_solutions_choose_a_method_that_matches_the_equation() -> None:
    vieta = generate_equation("OGE09-K2", 2)
    assert any("Виета" in step for step in vieta.solution)
    assert not any("Дискриминант" in step for step in vieta.solution)

    quadratic = generate_equation("OGE09-K3", 2)
    assert any("Коэффициенты: a =" in step for step in quadratic.solution)
    assert any("D = b² − 4ac" in step for step in quadratic.solution)
    assert any("x₁,₂ =" in step for step in quadratic.solution)

    incomplete = generate_equation("OGE09-K6", 3)
    assert any("x² =" in step for step in incomplete.solution)
    assert any("x = ±" in step for step in incomplete.solution)
    assert not any("D =" in step for step in incomplete.solution)

    grouped = generate_equation("OGE09-L4A", 4)
    assert any("Раскроем скобки" in step for step in grouped.solution)
    linear = generate_equation("OGE09-L1", 4)
    assert any("Запишем уравнение" in step for step in linear.solution)


@pytest.mark.parametrize("family_id", ENABLED_FAMILIES)
def test_task9_solution_has_no_malformed_coefficient_terms(family_id: str) -> None:
    for seed in range(20):
        solution = " ".join(generate_equation(family_id, seed).solution)
        assert re.search(r"\b0x(?:²)?\b", solution) is None
        assert re.search(r"\b1x(?:²)?\b", solution) is None
        assert re.search(r"\+\s+-", solution) is None
        assert "\\frac" not in solution


def test_catalog_grouping_prototypes_have_separate_visible_generators() -> None:
    from app.math.equations import solve_rendered_equation

    assert solve_rendered_equation("2 - 3(2x + 2) = 5 - 4x") == (Fraction(-9, 2),)
    assert solve_rendered_equation("-x - 2 + 3(x - 3) = 3(4 - x) - 3") == (Fraction(4),)
    one_group = generate_equation("OGE09-L4A", 123)
    two_groups = generate_equation("OGE09-L4B", 123)
    assert one_group.reference_ids == ("85",)
    assert two_groups.reference_ids == ("338495",)
    assert one_group.equation_text.count("(") == 1
    assert two_groups.equation_text.count("(") == 2
    validate_rendered_problem(one_group)
    validate_rendered_problem(two_groups)


def test_degenerate_and_unapproved_historical_types_stay_disabled() -> None:
    with pytest.raises(KeyError):
        generate_equation("OGE09-K1", 1)
    with pytest.raises(KeyError):
        generate_equation("OGE09-K4", 1)
    with pytest.raises(ValueError, match="degenerate"):
        from app.math.equations import Equation, Number, solve_equation

        equation = Equation(Number(Fraction(0)), Number(Fraction(0)))
        solve_equation(equation)
    with pytest.raises(ValueError, match="no exact real"):
        solve_rendered_equation("x² + 1 = 0")


def test_task9_schedule_balances_groups_without_strict_alternation_or_long_runs() -> None:
    for seed in range(100):
        deck = _deck(seed)
        linear = [family for family in deck if family.startswith("OGE09-L")]
        quadratic = [family for family in deck if family.startswith("OGE09-K")]
        assert len(linear) == len(quadratic) == 4
        groups = ["linear" if family.startswith("OGE09-L") else "quadratic" for family in deck]
        assert any(left == right for left, right in zip(groups, groups[1:], strict=False))
        assert max(len(list(run)) for _, run in groupby(groups)) <= 3
        assert all(left != right for left, right in zip(deck, deck[1:], strict=False))


def test_task9_schedule_respects_saved_group_run_at_deck_boundary() -> None:
    for seed in range(100):
        deck = _deck(seed, last_group="linear", group_run_length=2)
        groups = ["linear" if family.startswith("OGE09-L") else "quadratic" for family in deck]
        whole = ["linear", "linear", *groups]
        run_length = 0
        previous = None
        for group in whole:
            run_length = run_length + 1 if group == previous else 1
            previous = group
            assert run_length <= 3


def test_k6_exact_fingerprint_domain_is_limited_but_exceeds_acceptance_floor() -> None:
    domain = k6_parameter_domain()
    assert len(set(domain)) == 212
    assert len(domain) >= len(set(domain))
    for value, coefficient in domain:
        constant = coefficient * value * value
        assert value in range(1, 13)
        assert coefficient > 0
        assert constant.denominator == 1 and constant <= 196


def test_factorised_reference_asks_for_lesser_root() -> None:
    assert solve_rendered_equation("(-5x + 3)·(-x + 6) = 0") == (Fraction(3, 5), Fraction(6))
    problem = generate_equation("OGE09-K5", 58)
    assert problem.target_root == min(problem.roots)
    assert all("= 0" in step for step in problem.solution[:2])


def test_negative_coefficient_is_squared_as_a_signed_number_and_legacy_snapshot_replays():
    import hashlib
    import json

    from app.bot.family_display import typeset_family_text

    legacy = generate_equation("OGE09-K3", 64, "0.2.0")
    raw = json.dumps(
        legacy.to_snapshot(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    assert hashlib.sha256(raw.encode()).hexdigest() == (
        "109e3c70f06fef6870bc60d701db90874da540f2297d8eb90b7e5cad812e0b70"
    )
    corrected = generate_equation("OGE09-K3", 64)
    assert corrected.generator_version == "0.2.1"
    assert corrected.equation_text == legacy.equation_text
    assert corrected.fingerprint == legacy.fingerprint
    assert corrected.correct_answer == legacy.correct_answer == "2,5"
    expected = "D = b² − 4ac = (-24)² − 4·4·(35) = 16."
    assert expected in corrected.solution
    assert typeset_family_text(legacy.solution[2], legacy.to_snapshot()) == expected
    assert generate_equation("OGE09-K3", 64, corrected.generator_version) == corrected


@pytest.mark.parametrize(
    ("equation", "roots"),
    [
        ("3 - x/7 = x/3", (Fraction(63, 10),)),  # 316225
        ("4 - x/7 = x/9", (Fraction(63, 4),)),  # 316278
        ("(x + 1)/8 + 1 = x/2", (Fraction(3),)),  # 316315
        ("(5x + 4)/2 + 3 = 9x/4", (Fraction(-20),)),  # 311755
        ("(x - 6)/2 - x/3 = 3", (Fraction(36),)),  # 316341
        ("7x - 2 = 3x + 6", (Fraction(2),)),  # 338500
        ("8x² = 72x", (Fraction(0), Fraction(9))),  # 448849
        ("10x² = 80x", (Fraction(0), Fraction(8))),  # 449682
    ],
)
def test_candidate_reference_values_follow_the_visible_equation(equation, roots):
    assert solve_rendered_equation(equation) == roots


def _candidate_roots_from_text(family: str, text: str) -> tuple[Fraction, ...]:
    if family == "OGE09-L5":
        match = re.fullmatch(r"(-?\d+) - x/(\d+) = x/(\d+)", text)
        assert match is not None
        constant, left_den, right_den = map(int, match.groups())
        multiple = math.lcm(left_den, right_den)
        assert 2 <= left_den < right_den <= 12
        assert multiple <= 72 and abs(constant * multiple) <= 360
        # Both x terms move to the same side after clearing denominators.
        slope = multiple // left_den + multiple // right_den
        return (Fraction(constant * multiple, slope),)
    if family == "OGE09-L6":
        match = re.fullmatch(r"\(x ([+-]) (\d+)\)/(\d+) ([+-]) (\d+) = x/(\d+)", text)
        assert match is not None
        shift_sign, shift, left, constant_sign, constant, right = match.groups()
        left_den, right_den = int(left), int(right)
        multiple = math.lcm(left_den, right_den)
        assert left_den != right_den and 2 <= left_den <= 9 and 2 <= right_den <= 9
        assert multiple <= 40
        scaled_shift = int(shift_sign + shift) * (multiple // left_den)
        scaled_constant = int(constant_sign + constant) * multiple
        assert 0 < abs(scaled_shift + scaled_constant) <= 350
        slope = multiple // right_den - multiple // left_den
        return (Fraction(scaled_shift + scaled_constant, slope),)
    match = re.fullmatch(r"(\d*)x² = (-?)(\d*)x", text)
    assert match is not None
    leading = int(match[1] or "1")
    slope = int(match[2] + (match[3] or "1"))
    assert 1 <= leading <= 20 and 1 <= abs(slope) <= 120 and math.gcd(leading, slope) == 1
    nonzero = Fraction(slope, leading)
    assert abs(nonzero) <= 16
    return tuple(sorted((Fraction(0), nonzero)))


@pytest.mark.parametrize("family_id", CANDIDATE_FAMILIES)
@pytest.mark.mass
def test_candidate_equations_have_verified_conditions_solutions_and_diversity(family_id):
    correct_answers = set()
    for seed in range(250):
        problem = generate_equation(family_id, seed, EQUATION_CANDIDATE_VERSION)
        snapshot = problem.to_snapshot()
        repeated = generate_equation(family_id, seed, EQUATION_CANDIDATE_VERSION)
        assert snapshot == repeated.to_snapshot()
        assert snapshot["content_mode"] == (
            "practice" if family_id == "OGE09-K1" else "research_only"
        )
        assert snapshot["content_provenance"] == "generated_analogue"
        assert _candidate_roots_from_text(family_id, problem.equation_text) == problem.roots
        assert Fraction(problem.correct_answer.replace(",", ".")) == problem.roots[0]
        for step in problem.solution[:2]:
            intermediate = step.partition(": ")[2].removesuffix(".").replace("−", "-")
            assert solve_rendered_equation(intermediate) == problem.roots
        assert problem.solution[-1].endswith(f"{problem.correct_answer}.")
        correct_answers.add(problem.target_root)
    assert min(correct_answers) < 0
    if family_id == "OGE09-K1":
        assert max(correct_answers) == 0
    else:
        assert max(correct_answers) > 0
    assert any(value.denominator > 1 for value in correct_answers)

    fingerprints: set[str] = set()
    for seed in range(250, 1450):
        problem = generate_equation(family_id, seed, EQUATION_CANDIDATE_VERSION)
        fingerprints.add(problem.fingerprint)
        if len(fingerprints) >= 200:
            break
    assert len(fingerprints) == 200


def test_candidate_catalog_evidence_matches_the_generated_snapshots():
    registry_path = Path(__file__).resolve().parents[1] / "atlas/oge9_reference_structures.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    by_family = {entry["id"]: entry for entry in registry["structures"]}
    for family_id in CANDIDATE_FAMILIES:
        entry = by_family[family_id]
        expected = "enabled_scoped" if family_id == "OGE09-K1" else "research_only"
        assert entry["status"] == expected
        assert entry["generator_id"] == family_id
        assert entry["generator_version"] == EQUATION_CANDIDATE_VERSION
        assert len(entry["reference_ids"]) == len(entry["urls"])
        problem = generate_equation(family_id, 0, EQUATION_CANDIDATE_VERSION)
        generated_references = entry.get("generated_reference_ids", entry["reference_ids"])
        assert problem.reference_ids == tuple(generated_references)


@pytest.mark.parametrize("family_id", CANDIDATE_FAMILIES)
def test_candidates_require_explicit_version_and_stay_out_of_legacy_deck(family_id):
    assert family_id not in ENABLED_FAMILIES
    assert all(family_id not in _deck(seed) for seed in range(20))
    for version in (None, GENERATOR_VERSION):
        with pytest.raises(KeyError):
            generate_equation(family_id, 0, version)
    with pytest.raises(KeyError):
        generate_equation("OGE09-L1", 0, EQUATION_CANDIDATE_VERSION)


@pytest.mark.parametrize("family_id", CANDIDATE_FAMILIES)
def test_candidate_oracle_rejects_rewritten_prompt_or_policy(family_id):
    problem = generate_equation(family_id, 0, EQUATION_CANDIDATE_VERSION)
    with pytest.raises(ValueError, match="differs from its structure"):
        validate_rendered_problem(replace(problem, condition=problem.equation_text))
    with pytest.raises(ValueError, match="differs from its structure"):
        validate_rendered_problem(replace(problem, answer_policy_version="wrong"))


@pytest.mark.parametrize(
    ("family_id", "same_root_equation", "condition"),
    [
        ("OGE09-L5", "6 - x/4 = x/2", "Решите уравнение: 6 - x/4 = x/2"),
        ("OGE09-L6", "x + 20 = 2x", "Решите уравнение: x + 20 = 2x"),
        ("OGE09-K1", "20x² = 74x", "Найдите меньший корень уравнения 20x² = 74x"),
    ],
)
def test_same_roots_do_not_hide_changes_to_candidates(
    family_id, same_root_equation, condition, monkeypatch
):
    problem = generate_equation(family_id, 0, EQUATION_CANDIDATE_VERSION)
    assert solve_rendered_equation(same_root_equation) == problem.roots
    monkeypatch.setattr(equations, "render_equation", lambda _: same_root_equation)
    with pytest.raises(ValueError, match="Rendered sides differ"):
        generate_equation(family_id, 0, EQUATION_CANDIDATE_VERSION)
    if family_id == "OGE09-L6":
        with pytest.raises(ValueError, match="differs from its structure"):
            validate_rendered_problem(
                replace(problem, equation_text=same_root_equation, condition=condition)
            )


@pytest.mark.parametrize("family_id", ("OGE09-L5", "OGE09-L6"))
def test_candidate_fractions_render_in_the_shared_learner_notation(family_id):
    from app.bot.math_notation import math_spans

    problem = generate_equation(family_id, 0, EQUATION_CANDIDATE_VERSION)
    condition_math = [span.latex for span in math_spans(problem.condition) if span.latex]
    assert len(condition_math) == 1
    assert condition_math[0].count(r"\frac") == 2
    if family_id == "OGE09-L6":
        assert r"\frac{\left(x + " in condition_math[0]


def test_fraction_solution_stops_once_x_is_isolated():
    example = generate_equation("OGE09-L6", 42, EQUATION_CANDIDATE_VERSION)
    assert example.solution[-1].endswith("x = -16.")
    assert len(example.solution) == 2
