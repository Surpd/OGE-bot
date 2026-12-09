from collections import Counter

import pytest

from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.progressions import (
    A01,
    A10,
    GENERATOR_VERSION,
    PRACTICE_GENERATOR_VERSION,
    audit_condition,
    generate,
    solve_condition,
)


def test_a10_keeps_legacy_seed_and_default_queue():
    legacy = generate(A10, 2026)
    assert legacy.generator_version == GENERATOR_VERSION
    assert legacy.fingerprint == "54f4300d25f86fc242a63459a937147693808d47bf6962e9b20b306e4658be7b"
    assert legacy.parameters == {"n": 7, "a1": 10, "d": 8, "k": 3}
    assert legacy.correct_answer == "26"
    assert all(
        item["generator_version"] == GENERATOR_VERSION
        for item in build_task14_candidate_batch({}, 417)
    )


def test_a10_practice_covers_both_directions_and_visible_oracle():
    directions: Counter[str] = Counter()
    fingerprints: set[str] = set()
    for seed in range(300):
        problem = generate(A10, seed, PRACTICE_GENERATOR_VERSION)
        p = problem.parameters
        count = p["a1"]
        sequence = [count]
        while len(sequence) < p["n"]:
            count += p["d"]
            sequence.append(count)
        assert all(0 < count <= 100 for count in sequence)
        assert problem.exact_value == sequence[p["k"] - 1]
        assert f"составило {sum(sequence)}." in problem.condition
        assert audit_condition(A10, problem.condition, p)
        assert solve_condition(A10, problem.condition) == problem.exact_value
        direction = "больше" if p["d"] > 0 else "меньше"
        reversed_direction = "меньше" if p["d"] > 0 else "больше"
        inconsistent = problem.condition.replace(direction, reversed_direction)
        assert solve_condition(A10, inconsistent) is None
        assert not audit_condition(A10, inconsistent, p)
        assert len(problem.hints) >= 2 and f"= {problem.correct_answer}." in problem.solution[2]
        directions[direction] += 1
        fingerprints.add(problem.fingerprint)
    assert min(directions.values()) >= 100
    assert len(fingerprints) >= 200


def test_a10_opted_in_queue_and_seed():
    queue = build_task14_candidate_batch(
        {"family_queue": [A01, A10]}, 417, generator_version=PRACTICE_GENERATOR_VERSION,
    )
    assert queue
    assert {item["family_id"] for item in queue} == {A10}
    assert {item["generator_version"] for item in queue} == {PRACTICE_GENERATOR_VERSION}
    assert {item["content_provenance"] for item in queue} == {"authored_practice"}
    expected = generate(A10, 417, PRACTICE_GENERATOR_VERSION)
    assert expected == generate(A10, 417, PRACTICE_GENERATOR_VERSION)
    with pytest.raises(ValueError):
        generate(A01, 417, PRACTICE_GENERATOR_VERSION)
