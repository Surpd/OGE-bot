import json
from fractions import Fraction
from hashlib import sha256

import pytest

from app.math.oge15_complete import EXAM_BANK_VERSION, EXAM_VARIANTS_VERSION, VERSION, content
from app.math.oge15_coordinate_oracle import (
    audit_bank_condition,
    audit_exam_variant_condition,
    validate,
)
from app.math.oge15_geometry import construct
from app.math.oge15_scheduler import build_task15_candidate_batch
from app.math.oge15_triangles import from_snapshot, generate


@pytest.mark.parametrize(
    ("number", "parameters", "answer", "incorrect_target"),
    [
        (6, (6, 1), 18, ("высоту", "сторону")),
        (12, (20, 1), 60, ("четырёхугольника ABED", "треугольника ABC")),
    ],
)
def test_source_controls_verify_visible_target_and_geometry(
    number, parameters, answer, incorrect_target,
):
    condition, _, _, computed = content(number, parameters)
    audit_exam_variant_condition(number, parameters, condition)
    assert computed == answer
    scene = construct(number, parameters)
    validate(number, parameters, scene, Fraction(answer))
    with pytest.raises(ValueError, match="Visible triangle variant"):
        audit_exam_variant_condition(number, parameters, condition.replace(*incorrect_target))
    with pytest.raises(ValueError):
        validate(number, parameters, scene, Fraction(answer + 1, 1))


@pytest.mark.parametrize(
    ("family", "original_source", "added_source", "legacy_fingerprint"),
    [
        (
            "OGE15-F06", "350010", "350250",
            "5e31da5dbecb3d4d2376294cec8f60a92b447df6ea6bb53ad598b803281afceb",
        ),
        (
            "OGE15-F12", "341524", "341409",
            "c739ed3aa1ab8f5dc5bb4d07d058fca782a16f0da2484ae0a3f437c53296c54e",
        ),
    ],
)
def test_scoped_exam_version_issues_both_targets_and_replays_legacy(
    family, original_source, added_source, legacy_fingerprint,
):
    legacy = generate(family, 42, VERSION).to_snapshot()
    assert legacy["fingerprint"] == legacy_fingerprint
    assert from_snapshot(legacy).to_snapshot() == legacy

    sources = set()
    for seed in range(12):
        snapshot = generate(family, seed, EXAM_VARIANTS_VERSION).to_snapshot()
        source = snapshot["provenance"]["task_id"]
        sources.add(source)
        base = generate(family, seed, VERSION).to_snapshot()
        if source == added_source:
            assert snapshot["fingerprint"] != base["fingerprint"]
            assert snapshot["png_base64"] != base["png_base64"]
        else:
            assert snapshot["fingerprint"] == base["fingerprint"]
            assert snapshot["png_base64"] == base["png_base64"]
        assert from_snapshot(snapshot).to_snapshot() == snapshot
    assert sources == {original_source, added_source}

    selected = build_task15_candidate_batch(
        {"family_queue": [family]}, 17, exam_version=EXAM_VARIANTS_VERSION,
    )
    assert selected[0]["family_id"] == family
    assert selected[0]["generator_version"] == EXAM_VARIANTS_VERSION
    assert build_task15_candidate_batch(
        {"family_queue": [family]}, 17,
    )[0]["generator_version"] == VERSION


def test_triangle_exam_version_rejects_unscoped_families():
    with pytest.raises(ValueError):
        generate("OGE15-F05", 0, EXAM_VARIANTS_VERSION)


def test_tangent_practice_varies_known_cathetus_and_preserves_archived_diagram():
    family = "OGE15-F17"
    sources = set()
    for seed in range(8):
        legacy = generate(family, seed, VERSION).to_snapshot()
        snapshot = generate(family, seed, EXAM_BANK_VERSION).to_snapshot()
        assert from_snapshot(legacy).to_snapshot() == legacy
        assert from_snapshot(snapshot).to_snapshot() == snapshot
        source = snapshot["provenance"]["task_id"]
        sources.add(source)
        if source == "A915AF":
            assert snapshot["condition"].endswith("Найдите AC.")
            assert snapshot["fingerprint"] != legacy["fingerprint"]
            with pytest.raises(ValueError, match="Visible tangent task"):
                audit_bank_condition(
                    17, tuple(snapshot["parameters"]), snapshot["condition"].replace("tg B", "tg A")
                )
        else:
            assert snapshot["fingerprint"] == legacy["fingerprint"]
    assert len(sources) == 2 and "A915AF" in sources


def test_similarity_practice_uses_both_area_targets_and_shares_midline_identity():
    family = "OGE15-F13"
    sources = set()
    for seed in range(7):
        snapshot = generate(family, seed, EXAM_BANK_VERSION).to_snapshot()
        source = snapshot["provenance"]["task_id"]
        sources.add(source)
        assert from_snapshot(snapshot).to_snapshot() == snapshot
        if source == "341524":
            assert snapshot["condition"].endswith("Найдите площадь треугольника ABC.")
            small_area = int(snapshot["correct_answer"]) // 4
            legacy_key = json.dumps(["OGE15-F12", (small_area,)]).encode()
            assert snapshot["fingerprint"] == sha256(legacy_key).hexdigest()
        else:
            assert snapshot["fingerprint"] == generate(family, seed, VERSION).fingerprint
    assert sources == {"341524", "356242"}
