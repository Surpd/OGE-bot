from dataclasses import replace

import pytest

from app.math.probability import (
    COMPLEMENT,
    CONTEXT_VERSION,
    DRAW_CATEGORY,
    EMPIRICAL,
    enumerate_probability,
    generate,
    solve_rendered_condition,
    validate_rendered_problem,
)


@pytest.mark.parametrize("family,source", [
    (COMPLEMENT, "315173"), (DRAW_CATEGORY, "315159"), (EMPIRICAL, "315195")
])
def test_context_probability_from_visible_counts_and_sample_space(family, source):
    for seed in range(24):
        problem = generate(family, seed, CONTEXT_VERSION)
        assert problem.answer == solve_rendered_condition(problem)
        assert problem.answer == enumerate_probability(problem.sample_space, problem.event)
        assert validate_rendered_problem(problem)
        if seed % 2:
            assert problem.reference_ids == (source,)
            bad = replace(problem, condition=problem.condition.replace("вероятность", "длину"))
            assert not validate_rendered_problem(bad)
