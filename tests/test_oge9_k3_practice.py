from collections import Counter
from dataclasses import replace
from fractions import Fraction

import pytest

from app.math.equations import (
    GENERATOR_VERSION,
    K3_PRACTICE_VERSION,
    K3_SOLUTION_VERSION,
    generate_equation,
    solve_rendered_equation,
    validate_rendered_problem,
)
from app.math.oge9_scheduler import build_task9_candidate_batch

FAMILY = "OGE09-K3"


@pytest.mark.mass
def test_k3_practice_300_seeds_cover_signed_and_transformed_full_quadratics():
    counts = Counter()
    fingerprints = set()
    for seed in range(300):
        problem = generate_equation(FAMILY, seed, K3_PRACTICE_VERSION)
        left, right = map(str.strip, problem.equation_text.split("="))
        shape = "linear_right" if "x" in right else "standard" if right == "0" else "constant_right"
        counts[(left.startswith("-"), shape)] += 1
        fingerprints.add(problem.fingerprint)
        exact_roots = solve_rendered_equation(problem.equation_text)
        assert len(exact_roots) == 2 and problem.target_root == min(exact_roots)
        assert Fraction(problem.correct_answer.replace(",", ".")) == min(exact_roots)
        assert problem.answer_policy_id == "oge9.numeric-lesser-root"
        assert not problem.reference_ids
        assert problem.to_snapshot()["content_provenance"] == "authored_practice"
    assert len(counts) == 6 and min(counts.values()) >= 30
    assert len(fingerprints) >= 200


def test_practice_shape_fails_closed_for_tampered_prompt_and_answer():
    task = generate_equation(FAMILY, 0, K3_PRACTICE_VERSION)
    with pytest.raises(ValueError, match="prompt"):
        validate_rendered_problem(replace(task, condition="Найдите больший корень"))
    with pytest.raises(ValueError, match="answer"):
        validate_rendered_problem(replace(task, target_root=Fraction(100)))


def test_k3_exam_versions_and_default_candidate_deck_preserve_old_family():
    older = generate_equation(FAMILY, 64, GENERATOR_VERSION)
    current = generate_equation(FAMILY, 64, K3_SOLUTION_VERSION)
    assert older.equation_text == current.equation_text
    assert current == generate_equation(FAMILY, 64)
    assert current.reference_ids == ("357133", "357135")
    state = {"family_queue": [FAMILY]}
    ordinary = build_task9_candidate_batch(state, 51)
    extended = build_task9_candidate_batch(state, 51, k3_version=K3_PRACTICE_VERSION)
    assert {problem["generator_version"] for problem in ordinary} == {K3_SOLUTION_VERSION}
    assert {problem["generator_version"] for problem in extended} == {K3_PRACTICE_VERSION}
