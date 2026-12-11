from fractions import Fraction
from io import BytesIO

import pytest
from PIL import Image

from app.math.oge18 import (
    GRID_EXAM_FAMILIES,
    GRID_EXAM_ONLY,
    GRID_EXAM_VERSION,
    GRID_REVIEW_CAPACITIES,
    GRID_REVIEW_VERSION,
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
from app.math.practice_variants import scoped_snapshot, verified_versions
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


@pytest.mark.parametrize("family,capacity", GRID_REVIEW_CAPACITIES.items())
def test_reviewed_grid_pool_delivers_every_condition_before_reuse(family, capacity):
    seen = []
    states = []
    for index in range(capacity):
        state = {"family_queue": [family], "recent_fingerprints": seen}
        assert finite_grid_reuse_history(family, seen, GRID_REVIEW_VERSION) is None
        [snapshot] = build_task18_candidate_batch(
            state, index, generator_version=GRID_REVIEW_VERSION,
        )
        assert from_snapshot(snapshot).to_snapshot() == snapshot
        assert snapshot["fingerprint"] not in seen
        assert snapshot["selection_attempts"] == 1
        seen.append(snapshot["fingerprint"])
        states.append(snapshot)
    assert capacity >= 10
    exhausted = {"family_queue": [family], "recent_fingerprints": seen}
    assert not build_task18_candidate_batch(
        exhausted, capacity, generator_version=GRID_REVIEW_VERSION,
    )
    history = finite_grid_reuse_history(family, seen, GRID_REVIEW_VERSION)
    assert history == seen[1:]
    [reused] = build_task18_candidate_batch(
        {"family_queue": [family], "recent_fingerprints": history},
        capacity,
        generator_version=GRID_REVIEW_VERSION,
    )
    assert reused["fingerprint"] == seen[0]
    if family == "OGE18-C01":
        assert len({item["correct_answer"] for item in states}) == capacity
        assert len({axes(family, item)["Как измеряются радиусы"] for item in states}) == 3


@pytest.mark.parametrize("family", ("OGE18-D05", "OGE18-H01", "OGE18-L01"))
def test_reviewed_grid_orientations_share_the_same_variant_identity(family):
    count = GRID_REVIEW_CAPACITIES[family]
    samples = [
        generate(family, step * count, GRID_REVIEW_VERSION).to_snapshot() for step in range(8)
    ]
    assert len({sample["fingerprint"] for sample in samples}) == 1
    assert len({sample["image_sha256"] for sample in samples}) >= 2


@pytest.mark.parametrize("family", ("OGE18-D05", "OGE18-H01"))
def test_expanded_grid_survives_the_inner_280_pixel_card_width(family):
    capacity = GRID_REVIEW_CAPACITIES[family]
    variants = [generate(family, seed + capacity, GRID_REVIEW_VERSION) for seed in range(capacity)]
    widest = max(variants, key=lambda problem: max(p[0] for p in problem.to_snapshot()["points"]))
    # The outer padding is 2.5 cells. Grid lines and their spacing should remain
    # measurable at the narrowed inner card width, without relying on JPEG contrast.
    with Image.open(BytesIO(widest.png_bytes)) as raw:
        scale = 280 / raw.width
        cell = 32 * scale
        assert cell >= 9
        scaled = raw.resize((280, round(raw.height * scale)), Image.Resampling.LANCZOS).convert("L")
        y = round(cell * 0.25)
        for index in range(round(280 / cell)):
            x = round((index + 0.5) * cell)
            if 1 <= x < scaled.width - 1:
                assert min(scaled.getpixel((x + offset, y)) for offset in (-1, 0, 1)) < 240


@pytest.mark.parametrize("family,axis,allowed", [
    ("OGE18-D06", "Как измеряется расстояние", {"подсчёт клеток по перпендикуляру"}),
    ("OGE18-A03", "Способ вычисления", {"высота к стороне", "высота к продолжению стороны"}),
])
def test_reviewed_scope_excludes_supplementary_geometry_but_loads_old_version(
    family, axis, allowed,
):
    assert verified_versions((family,)) == {family: GRID_REVIEW_VERSION}
    saved = scoped_snapshot(family, 47, GRID_EXAM_VERSION, [])
    assert saved is not None
    assert saved["generator_version"] == GRID_EXAM_VERSION
    forms = {
        axes(family, generate(family, seed, GRID_REVIEW_VERSION).to_snapshot())[axis]
        for seed in range(18)
    }
    assert forms == allowed
