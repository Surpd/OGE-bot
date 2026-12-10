from __future__ import annotations

import io
from dataclasses import replace
from fractions import Fraction

import pytest
from PIL import Image, ImageDraw

from app.math.equations import (
    EQUATION_EXAM_VERSION,
    generate_equation,
    solve_rendered_equation,
)
from app.math.equations import (
    validate_rendered_problem as verify_equation,
)
from app.math.oge9_scheduler import build_task9_candidate_batch
from app.math.oge10_scheduler import build_task10_candidate_batch
from app.math.oge11 import (
    ROOT_MATCH_EXAM_VERSION,
    ROOT_MATCH_FAMILY,
    from_snapshot,
)
from app.math.oge11 import (
    generate as generate_graphs,
)
from app.math.oge11 import (
    verify as verify_graphs,
)
from app.math.oge11_render import CURVE, PLOT, ROW_HEIGHT, audit_png
from app.math.oge11_scheduler import build_task11_candidate_batch
from app.math.probability import (
    INDEPENDENT_TRIAL_FINGERPRINT_PREFIX,
    INDEPENDENT_TRIAL_VARIANT_COUNT,
    INDEPENDENT_TRIALS,
    INDEPENDENT_TRIALS_VERSION,
)
from app.math.probability import (
    generate as generate_probability,
)
from app.math.probability import (
    validate_rendered_problem as verify_probability,
)


@pytest.mark.parametrize(
    ("equation", "roots"),
    [("x - (6/5) = -1", (Fraction(1, 5),)), ("x² - 5x = 14", (Fraction(-2), Fraction(7)))],
)
def test_equation_source_examples(equation, roots):
    assert solve_rendered_equation(equation) == roots


@pytest.mark.parametrize("family_id", ("OGE09-L1", "OGE09-K2"))
def test_equation_exam_extension_keeps_existing_family_and_both_forms(family_id):
    cases = [generate_equation(family_id, seed, EQUATION_EXAM_VERSION) for seed in range(40)]
    assert len({case.reference_ids for case in cases}) == 2
    for case in cases:
        verify_equation(case)
        assert case.to_snapshot()["content_provenance"] == "generated_analogue"
        assert case.target_root == case.roots[-1]
    legacy = generate_equation(family_id, 0)
    assert legacy.generator_version != EQUATION_EXAM_VERSION
    assert "content_provenance" not in legacy.to_snapshot()
    verify_equation(legacy)
    candidates = build_task9_candidate_batch(
        {"family_queue": [family_id]}, 51, bank_version=EQUATION_EXAM_VERSION,
    )
    assert candidates and {entry["generator_version"] for entry in candidates} == {
        EQUATION_EXAM_VERSION,
    }


def test_equation_exam_rejects_mislabeled_source():
    problem = generate_equation("OGE09-K2", 1, EQUATION_EXAM_VERSION)
    with pytest.raises(ValueError, match="source structure"):
        verify_equation(replace(problem, reference_ids=("357568",)))


def test_all_independent_trial_variants_have_exact_oracle_and_bounded_selection():
    problems = [
        generate_probability(INDEPENDENT_TRIALS, seed)
        for seed in range(INDEPENDENT_TRIAL_VARIANT_COUNT)
    ]
    assert len({problem.fingerprint for problem in problems}) == len(problems) == 17
    assert all(
        problem.fingerprint.startswith(INDEPENDENT_TRIAL_FINGERPRINT_PREFIX) for problem in problems
    )
    assert {problem.correct_answer for problem in problems} == {
        "0,125", "0,25", "0,375", "0,5", "0,75"
    }
    assert {len(problem.sample_space) for problem in problems} == {4, 8, 36}
    assert all(verify_probability(problem) for problem in problems)
    target = problems[7]
    assert target.correct_answer == "0,25" and "4 или 7" in target.condition
    assert not verify_probability(replace(target, condition=problems[8].condition))
    assert not verify_probability(replace(target, event={"kind": "has", "label": "sum:7"}))
    queue = build_task10_candidate_batch(
        {"recent_fingerprints": [case.fingerprint for case in problems[:-1]]},
        21,
        enabled_families=(INDEPENDENT_TRIALS,),
    )
    assert len(queue) == 1
    assert queue[0]["fingerprint"] == problems[-1].fingerprint
    assert queue[0]["generator_version"] == INDEPENDENT_TRIALS_VERSION


def test_square_root_graph_source_forms_and_snapshot_preserve_raster():
    samples = [generate_graphs(ROOT_MATCH_FAMILY, seed) for seed in range(12)]
    assert {case.generator_version for case in samples} == {ROOT_MATCH_EXAM_VERSION}
    assert any(not case.graphs[1].coefficients[1] for case in samples)
    assert any(case.graphs[1].coefficients[1] for case in samples)
    assert {case.graphs[2].coefficients[0] > 0 for case in samples} == {False, True}
    assert all(case.graph_labels == ("А", "Б", "В") for case in samples)
    assert all("y=√x" in case.options and verify_graphs(case)[0] for case in samples)
    case = samples[5]
    assert case.graphs[0].value(Fraction(4)) == 2
    with pytest.raises(ValueError, match="negative x"):
        case.graphs[0].value(Fraction(-1))
    snapshot = case.to_snapshot()
    assert from_snapshot(snapshot).png_bytes == case.png_bytes
    with pytest.raises(ValueError, match="source provenance"):
        from_snapshot({**snapshot, "reference_ids": ["369530"]})
    [candidate] = build_task11_candidate_batch(
        {"family_queue": [ROOT_MATCH_FAMILY]}, 25, enabled_families=(ROOT_MATCH_FAMILY,), limit=1
    )
    assert candidate["generator_version"] == ROOT_MATCH_EXAM_VERSION


def test_square_root_raster_rejects_a_curve_at_negative_x():
    case = generate_graphs(ROOT_MATCH_FAMILY, 0)
    panel = case.graph_order.index(0)
    image = Image.open(io.BytesIO(case.png_bytes)).convert("RGB")
    draw = ImageDraw.Draw(image)
    x, y = PLOT[:2]
    y += panel * ROW_HEIGHT
    draw.line((x + 20, y + 100, x + 120, y + 100), fill=CURVE, width=4)
    output = io.BytesIO()
    image.save(output, format="PNG")
    with pytest.raises(ValueError, match="negative x"):
        audit_png(
            output.getvalue(), case.graphs, case.graph_order, case.viewport, case.family_id,
            case.graph_labels,
        )
