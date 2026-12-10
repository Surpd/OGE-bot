from dataclasses import replace
from fractions import Fraction

from app.math.formulas import (
    R002,
    R002_EXAM_VERSION,
    R004,
    R004_EXAM_VERSION,
    R005,
    R005_BANK_VERSION,
    R014,
    R014_EXAM_VERSION,
    generate,
    validate_rendered_problem,
)


def test_decimal_radius_has_exact_student_scale() -> None:
    examples = [generate(R002, seed, R002_EXAM_VERSION) for seed in range(12)]
    assert {
        Fraction(item.variables["omega"].replace(",", ".")).denominator for item in examples
    } == {1, 2}
    assert {item.exact_value.denominator for item in examples} == {1, 2}
    for problem in examples:
        assert validate_rendered_problem(problem)
        omega = Fraction(problem.variables["omega"].replace(",", "."))
        assert omega**2 * problem.exact_value == Fraction(problem.variables["a"].replace(",", "."))


def test_celsius_exact_and_rounded_are_distinct_saved_formats() -> None:
    exact = [generate(R004, seed, R004_EXAM_VERSION) for seed in range(12)]
    assert {item.exact_value < 0 for item in exact} == {False, True}
    for problem in exact:
        assert validate_rendered_problem(problem)
        assert not validate_rendered_problem(
            replace(
                problem,
                condition=problem.condition + " Ответ округлите до десятых.",
            )
        )
    legacy = generate(R004, 12)
    assert validate_rendered_problem(legacy)
    assert "Ответ округлите до десятых." in legacy.condition


def test_quadrilateral_bank_checks_each_missing_factor() -> None:
    examples = [generate(R005, seed, R005_BANK_VERSION) for seed in range(24)]
    assert {item.target for item in examples} == {"sin_alpha", "d1", "d2"}
    assert any(Fraction(item.variables.get("sin_alpha", "1")).numerator > 1 for item in examples)
    for problem in examples:
        assert validate_rendered_problem(problem)
        if problem.target == "d1":
            assert not validate_rendered_problem(
                replace(
                    problem,
                    condition=problem.condition.replace(
                        "Найдите длину диагонали d₁", "Найдите длину диагонали d₂"
                    ),
                )
            )


def test_two_well_tariffs_preserve_bounded_number_of_rings() -> None:
    examples = [generate(R014, seed, R014_EXAM_VERSION) for seed in range(12)]
    assert {(item.variables["a"], item.variables["b"]) for item in examples} == {
        ("6000", "4100"),
        ("6500", "4000"),
    }
    for problem in examples:
        assert validate_rendered_problem(problem)
        assert int(problem.variables["n"]) in range(5, 21)
