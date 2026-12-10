"""Fail-closed validation for persisted OGE-7 problem snapshots."""

from __future__ import annotations

import base64
from typing import cast

from app.math.numbers import (
    FAMILIES as TEXT_FAMILIES,
)
from app.math.numbers import (
    FRAC_INTERVAL_EXAM_VERSION,
    FRAC_INTERVAL_FAMILY,
    FRAC_INTERVAL_PRACTICE_VERSION,
    POLICY,
    ROOT_BOUNDS_EXAM_VERSION,
    ROOT_BOUNDS_FAMILY,
    audit_condition,
    audit_explanation,
    generate,
)
from app.math.numbers import (
    GENERATOR_VERSION as TEXT_GENERATOR_VERSION,
)
from app.math.numbers import LEGACY_GENERATOR_VERSIONS as TEXT_LEGACY_GENERATOR_VERSIONS
from app.math.oge07_graph import (
    EXAM_GRAPH_VERSIONS,
    GRAPH_SOURCES,
    LEGACY_VERSION,
    GraphModel,
    GraphProblem,
    _build_graph_problem,
    audit_graph_explanation,
    audit_graph_problem,
)
from app.math.oge07_graph import (
    GENERATOR_VERSION as GRAPH_GENERATOR_VERSION,
)


def _json_shape(value: object) -> object:
    if isinstance(value, dict):
        return {key: _json_shape(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_json_shape(item) for item in value]
    return value


def _matches_expected(snapshot: dict[str, object], expected: dict[str, object]) -> bool:
    return all(
        _json_shape(snapshot.get(key)) == _json_shape(value) for key, value in expected.items()
    )


def validate_task7_snapshot(value: object) -> bool:
    """Validate stored task content, answer policy, solution and graph pixels."""
    if not isinstance(value, dict):
        return False
    snapshot = cast(dict[str, object], value)
    family = snapshot.get("family_id")
    seed = snapshot.get("seed")
    if not isinstance(family, str) or type(seed) is not int:
        return False
    version = snapshot.get("generator_version")
    practice = family == FRAC_INTERVAL_FAMILY and version == FRAC_INTERVAL_PRACTICE_VERSION
    provenance = "authored_practice" if practice else "generated_analogue"
    if (
        snapshot.get("content_provenance") != provenance
        or snapshot.get("answer_policy_id") != POLICY.policy_id
        or snapshot.get("answer_policy_version") != POLICY.version
    ):
        return False
    options = snapshot.get("options")
    answer_index = snapshot.get("correct_option_index")
    if (
        not isinstance(options, list)
        or len(options) != 4
        or any(not isinstance(option, str) or not option.strip() for option in options)
        or len(set(options)) != 4
        or type(answer_index) is not int
        or answer_index not in range(1, 5)
        or snapshot.get("correct_answer") != str(answer_index)
    ):
        return False
    try:
        if family in TEXT_FAMILIES:
            generator_version = snapshot.get("generator_version")
            bounded_roots = family == ROOT_BOUNDS_FAMILY and version == ROOT_BOUNDS_EXAM_VERSION
            varied_interval = (
                family == FRAC_INTERVAL_FAMILY and version == FRAC_INTERVAL_EXAM_VERSION
            )
            if not (practice or bounded_roots or varied_interval) and generator_version not in {
                TEXT_GENERATOR_VERSION,
                *TEXT_LEGACY_GENERATOR_VERSIONS,
            }:
                return False
            expected_problem = generate(family, seed, str(generator_version))
            expected = expected_problem.to_snapshot()
            return (
                audit_condition(
                    family,
                    str(snapshot.get("condition", "")),
                    options,
                    answer_index,
                    str(generator_version),
                )
                and audit_explanation(expected_problem)
                and _matches_expected(snapshot, expected)
            )
        if family not in GRAPH_SOURCES:
            return False
        version = snapshot.get("generator_version")
        if not isinstance(version, str):
            return False
        exam_version = EXAM_GRAPH_VERSIONS.get(family) == version
        if version not in (GRAPH_GENERATOR_VERSION, LEGACY_VERSION) and not exam_version:
            return False
        png_value = snapshot.get("graph_png_base64")
        model_value = snapshot.get("graph_model")
        if not isinstance(png_value, str) or not isinstance(model_value, dict):
            return False
        png = base64.b64decode(png_value, validate=True)
        graph = GraphProblem(
            problem_id=str(snapshot.get("problem_id", "")),
            family_id=family,
            seed=seed,
            reference_ids=tuple(cast(list[str], snapshot.get("reference_ids", []))),
            condition=str(snapshot.get("condition", "")),
            options=cast(tuple[str, str, str, str], tuple(cast(list[str], options))),
            correct_option_index=answer_index,
            graph_model=cast(GraphModel, model_value),
            png=png,
            png_sha256=str(snapshot.get("graph_png_sha256", "")),
            hints=tuple(cast(list[str], snapshot.get("hints", []))),
            solution=tuple(cast(list[str], snapshot.get("solution", []))),
            generator_version=version if exam_version else None,
        )
        expected_graph = _build_graph_problem(family, seed, png, version)
        expected = expected_graph.to_snapshot()
        return (
            audit_graph_problem(graph)
            and audit_graph_explanation(graph)
            and audit_graph_explanation(expected_graph)
            and _matches_expected(snapshot, expected)
        )
    except Exception:
        return False
