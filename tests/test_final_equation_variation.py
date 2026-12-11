from fractions import Fraction

import pytest

from app.math.equations import (
    EQUATION_VARIATION_VERSION,
    generate_equation,
    solve_rendered_equation,
)
from app.math.inequalities import LINEAR_VARIATION_VERSION, generate, validate_snapshot


@pytest.mark.parametrize("suffix", ("K2", "K3", "K5", "K6"))
def test_root_selection_varies_within_each_family(suffix: str) -> None:
    family = f"OGE09-{suffix}"
    tasks = [generate_equation(family, seed, EQUATION_VARIATION_VERSION) for seed in range(32)]
    assert {problem.answer_target for problem in tasks} == {"greater", "lesser"}
    for problem in tasks:
        roots = solve_rendered_equation(problem.equation_text)
        assert len(roots) == 2
        selected = -1 if problem.answer_target == "greater" else 0
        assert problem.target_root == roots[selected]
    if suffix == "K6":
        assert any(p.roots[1].denominator == 2 for p in tasks)
        assert any(p.equation_text.partition(" = ")[2] != "0" for p in tasks)
        assert any(p.equation_text.startswith("-") for p in tasks)
        assert any(p.equation_text.startswith("(") for p in tasks)
        assert all(p.roots[1] > Fraction() and p.roots[0] == -p.roots[1] for p in tasks)


def test_l3_brackets_have_two_terms_in_new_version() -> None:
    for seed in range(32):
        exercise = generate_equation("OGE09-L3", seed, EQUATION_VARIATION_VERSION)
        assert "(x)" not in exercise.equation_text and "(x + 0)" not in exercise.equation_text


def test_confirmed_parallel_systems_have_both_ray_directions() -> None:
    tasks = [generate("OGE13-S02", seed, LINEAR_VARIATION_VERSION) for seed in range(24)]
    assert {task.solution_set[0].left is None for task in tasks} == {True, False}
    for task in tasks:
        assert len(task.solution_set) == 1
        validate_snapshot(task.to_snapshot())


@pytest.mark.parametrize("family", ("OGE13-L01", "OGE13-L02"))
def test_linear_inequality_boundaries_include_fractions(family: str) -> None:
    tasks = [generate(family, seed, LINEAR_VARIATION_VERSION) for seed in range(24)]
    limits = [
        p.solution_set[0].right if p.solution_set[0].left is None else p.solution_set[0].left
        for p in tasks
    ]
    assert {value.denominator == 1 for value in limits if value is not None} == {True, False}

