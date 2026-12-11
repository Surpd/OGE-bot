from fractions import Fraction

import pytest

from app.math.oge18 import (
    GRID_EXAM_FAMILIES,
    GRID_EXAM_ONLY,
    GRID_EXAM_VERSION,
    fingerprint,
    from_snapshot,
    generate,
)
from app.math.oge18_oracle import answer_family, final_grid_answer
from app.math.oge18_scheduler import (
    _shapes,
    build_task18_candidate_batch,
    finite_grid_reuse_history,
)
from app.math.variation_18 import axes


@pytest.mark.parametrize("family", GRID_EXAM_FAMILIES)
def test_versioned_geometry_and_material(family):
    for seed in range(10):
        snapshot = generate(family, seed, GRID_EXAM_VERSION).to_snapshot()
        points = tuple(tuple(point) for point in snapshot["points"])
        assert final_grid_answer(family, points) == Fraction(snapshot["correct_answer"])
        assert from_snapshot(snapshot).to_snapshot() == snapshot
    state = {"family_queue": [family]}
    issue = build_task18_candidate_batch(state, 71, generator_version=GRID_EXAM_VERSION)
    assert issue[0]["family_id"] == family
    assert issue[0]["generator_version"] == GRID_EXAM_VERSION


def test_catalog_composite_shape_already_matches_v2_oracle():
    points = ((2, 2), (7, 2), (8, 3), (2, 8))
    assert answer_family("OGE18-A06", points) == Fraction(41, 2)


@pytest.mark.parametrize(("family", "axis", "count"), [
    ("OGE18-A03", "Способ вычисления", 3),
    ("OGE18-A05", "Длины диагоналей", 2),
    ("OGE18-D06", "Как измеряется расстояние", 2),
])
def test_distinct_geometry_changes_solution_without_using_rotation_as_axis(family, axis, count):
    contents = {
        axes(family, generate(family, seed, GRID_EXAM_VERSION).to_snapshot())[axis]
        for seed in range(18)
    }
    assert len(contents) == count


def test_finite_grid_releases_only_oldest_after_full_cycle():
    family = "OGE18-D05"
    a, b, c = sorted(_shapes(family))
    assert finite_grid_reuse_history(family, [a, b]) is None
    assert finite_grid_reuse_history(family, [a, b, a, "other", c]) == [a, a, "other", c]
    assert all(
        item["family_id"] not in GRID_EXAM_ONLY
        for item in build_task18_candidate_batch({}, 0)
    )


def test_new_rhombus_pool_cannot_reuse_at_legacy_capacity():
    family = "OGE18-A05"
    assert finite_grid_reuse_history(family, sorted(_shapes(family)), GRID_EXAM_VERSION) is None
    full = sorted(_shapes(family, GRID_EXAM_VERSION))
    assert len(full) == 16
    assert finite_grid_reuse_history(family, full, GRID_EXAM_VERSION) == full[1:]



def test_point_line_fingerprint_removes_endpoint_permutation():
    a, b, c = (3, 5), (2, 2), (8, 2)
    assert fingerprint("OGE18-D06", (a, b, c)) == fingerprint("OGE18-D06", (a, c, b))


@pytest.mark.parametrize(("family", "points", "expected"), [
    ("OGE18-D06", ((2, 7), (2, 2), (6, 5)), Fraction(4)),
    ("OGE18-H02", ((2, 2), (5, 2), (6, 7), (3, 7)), Fraction(5)),
    ("OGE18-A03", ((2, 2), (5, 7), (8, 4)), Fraction(12)),
    ("OGE18-A05", ((8, 8), (9, 11), (12, 12), (11, 9)), Fraction(8)),
])
def test_reviewed_source_shapes(family, points, expected):
    assert final_grid_answer(family, points) == expected
