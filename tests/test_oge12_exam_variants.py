from dataclasses import replace
from fractions import Fraction

from app.math.formulas import (
    GENERATOR_VERSION,
    R005,
    R005_EXAM_VERSION,
    R005_QUADRILATERAL_VERSION,
    generate,
    solve_rendered_condition,
    validate_rendered_problem,
)
from app.math.oge12_scheduler import build_task12_candidate_batch


def test_quadrilateral_scope_includes_both_checked_unknowns() -> None:
    examples = [generate(R005, seed, R005_EXAM_VERSION) for seed in range(32)]
    assert {example.target for example in examples} == {"d2", "sin_alpha"}
    for example in examples:
        assert validate_rendered_problem(example)
        values = {
            k: Fraction(v.replace(",", ".")) for k, v in example.variables.items()
        }
        if example.target == "d2":
            assert example.reference_ids == ("341054",)
            assert values["d1"] * Fraction(example.correct_answer.replace(",", ".")) * (
                values["sin_alpha"] / 2
            ) == values["S"]
            assert not validate_rendered_problem(replace(
                example,
                condition=example.condition.replace("Найдите длину диагонали d₂", "Найдите d₁"),
            ))
            assert not validate_rendered_problem(replace(
                example, condition=example.condition.replace("sin(α)/2", "sin(α)/3"),
            ))
        else:
            assert example.reference_ids == ("311543",)

    legacy = generate(R005, 0)
    assert legacy.generator_version == GENERATOR_VERSION and legacy.target == "sin_alpha"
    assert generate(R005, 0, GENERATOR_VERSION).to_snapshot() == legacy.to_snapshot()
    batch = build_task12_candidate_batch(
        {"family_queue": [R005]}, 13, r005_version=R005_EXAM_VERSION,
    )
    assert batch and all(row["generator_version"] == R005_EXAM_VERSION for row in batch)
    assert all(
        solve_rendered_condition(R005, str(row["condition"])) is not None for row in batch
    )


def test_diagonal_practice_can_require_dividing_by_a_fraction() -> None:
    tasks = [generate(R005, seed, R005_QUADRILATERAL_VERSION) for seed in range(32)]
    diagonals = [task for task in tasks if task.target == "d2"]
    divisors = [
        Fraction(task.variables["d1"].replace(",", "."))
        * Fraction(task.variables["sin_alpha"].replace(",", "."))
        for task in diagonals
    ]
    assert {divisor.denominator == 1 for divisor in divisors} == {True, False}
    assert all(validate_rendered_problem(task) for task in tasks)
    assert {task.target for task in tasks} == {"d1", "d2", "sin_alpha"}


def test_exact_celsius_uses_the_substitution_selection_without_changing_skill() -> None:
    from app.adaptive.content_types import TYPES_BY_ID
    from app.adaptive.practice import select_families
    from app.adaptive.skills import adaptive_skill_id
    from app.math.formulas import R004

    assert adaptive_skill_id(R004) == "oge12_temperature_inverse"
    item = TYPES_BY_ID["oge12_type_temperature_reverse"]
    assert item.topic_id == "oge12_topic_formula_substitution"
    assert select_families({R004: 12}, number=12, topic_ids=[item.topic_id]) == {R004: 12}
