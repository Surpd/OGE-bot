from fractions import Fraction

import pytest

from app.math.oge18 import (
    GENERATOR_VERSION_V2,
    OBLIQUE_FAMILY,
    PRACTICE_GENERATOR_VERSION,
    from_snapshot,
    generate,
)
from app.math.oge18_scheduler import build_task18_candidate_batch


def test_oblique_triangle_practice_visible_vertices_and_snapshot_replay():
    fingerprints = set()
    half_integer_answers = 0
    for seed in range(300):
        problem = generate(OBLIQUE_FAMILY, seed, PRACTICE_GENERATOR_VERSION)
        data = problem.to_snapshot()
        a, b, c = data["points"]
        assert len({p[0] for p in (a, b, c)}) == len({p[1] for p in (a, b, c)}) == 3
        area = Fraction(abs(
            a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1])
        ), 2)
        assert Fraction(data["correct_answer"]) == area
        assert data["provenance"] == {"kind": "authored_practice"}
        assert from_snapshot(data).to_snapshot() == data
        fingerprints.add(problem.fingerprint)
        half_integer_answers += area.denominator == 2
    assert len(fingerprints) >= 200
    assert half_integer_answers >= 50


def test_practice_keeps_old_area_seed_and_requires_explicit_version():
    legacy = generate(OBLIQUE_FAMILY, 2026, GENERATOR_VERSION_V2).to_snapshot()
    assert legacy["fingerprint"] == (
        "d7561553c232bbc617ecbbfee6603411f0d017907669613c04724b5dd68cb491"
    )
    assert legacy["correct_answer"] == "9"
    assert from_snapshot(legacy).to_snapshot() == legacy
    default = build_task18_candidate_batch({}, 9, enabled_families=(OBLIQUE_FAMILY,))
    assert default[0]["generator_version"] == GENERATOR_VERSION_V2
    practice = build_task18_candidate_batch({}, 9, generator_version=PRACTICE_GENERATOR_VERSION)
    assert practice[0]["generator_version"] == PRACTICE_GENERATOR_VERSION
    assert practice[0]["family_id"] == OBLIQUE_FAMILY
    with pytest.raises(ValueError):
        generate("OGE18-A01", 9, PRACTICE_GENERATOR_VERSION)
