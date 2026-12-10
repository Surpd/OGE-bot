from dataclasses import replace
from fractions import Fraction

from app.math.formulas import (
    GENERATOR_VERSION,
    R005,
    R005_EXAM_VERSION,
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
