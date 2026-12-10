import re
from fractions import Fraction

import pytest

from app.math.generator import (
    ARITHMETIC_VARIATION_FAMILIES,
    ARITHMETIC_VARIATION_VERSION,
    generate,
)
from app.math.numbers import (
    FRAC_INTERVAL_EXAM_VERSION,
    FRAC_INTERVAL_FAMILY,
    audit_explanation,
)
from app.math.numbers import generate as generate_line
from app.math.oge07_validation import validate_task7_snapshot
from app.math.oge8 import NESTED_POWER_EXAM_VERSION, R02, policy_for_snapshot, verify_problem
from app.math.oge8 import generate as generate_power
from app.math.oracle import evaluate_rendered_condition


@pytest.mark.parametrize("family", ARITHMETIC_VARIATION_FAMILIES)
def test_updated_arithmetic_issues_exact_integer_and_decimal_results(family):
    results = [generate(family, seed, ARITHMETIC_VARIATION_VERSION) for seed in range(75)]
    assert all(evaluate_rendered_condition(p.condition) == p.exact_value for p in results)
    assert {p.exact_value.denominator == 1 for p in results} == {True, False}
    if family in {"OGE06-F001-SUB", "OGE06-F004-DEC-SUB"}:
        assert any(p.exact_value > 0 for p in results)
        assert any(p.exact_value < 0 for p in results)


def test_closed_fraction_intervals_vary_sign_and_include_exact_endpoint():
    conditions = set()
    bands = set()
    endpoint_answer = False
    for seed in range(40):
        problem = generate_line(FRAC_INTERVAL_FAMILY, seed, FRAC_INTERVAL_EXAM_VERSION)
        assert audit_explanation(problem)
        assert validate_task7_snapshot(problem.to_snapshot())
        assert (match := re.search(r"\[(-?\d+); (-?\d+)\]", problem.condition))
        lower, upper = map(int, match.groups())
        values = [Fraction(option) for option in problem.options]
        truth = [i for i, value in enumerate(values, 1) if lower <= value <= upper]
        assert truth == [problem.correct_option_index]
        conditions.add(problem.condition)
        bands.add("nonpositive" if upper <= 0 else "nonnegative" if lower >= 0 else "crosses")
        endpoint_answer |= values[truth[0] - 1] in (lower, upper)
    assert len(conditions) >= 5
    assert len(bands) == 3 and endpoint_answer


def test_nested_power_rotation_has_multiple_exact_visible_forms_and_answer_kinds():
    problems = [generate_power(R02, seed, NESTED_POWER_EXAM_VERSION) for seed in range(45)]
    assert {p.subtype for p in problems} == {
        "nested_power_product", "nested_power_denominator", "nested_power_negative_quotient",
    }
    assert any(p.exact_value == 1 for p in problems)
    assert any(p.exact_value.denominator > 1 for p in problems)
    for problem in problems:
        assert verify_problem(problem)
        assert policy_for_snapshot(problem.to_snapshot()) == problem.answer_policy

