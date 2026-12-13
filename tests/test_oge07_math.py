from __future__ import annotations

import base64
import math
import re
import struct
import zlib
from dataclasses import replace
from fractions import Fraction

import pytest

from app.math import oge07_graph
from app.math.numbers import (
    ENABLED_FAMILIES as TEXT_ENABLED_FAMILIES,
)
from app.math.numbers import (
    FAMILIES,
    FRAC_INTERVAL_FAMILY,
    FRAC_INTERVAL_PRACTICE_VERSION,
    GENERATOR_VERSION,
    LEGACY_GENERATOR_VERSIONS,
    POLICY,
    ROOT_INTERVAL_VERSION,
    _decimal,
    audit_condition,
    audit_explanation,
    generate,
)
from app.math.oge07_graph import (
    FONT_GENERATOR_VERSION,
    GRAPH_SOURCES,
    N01_FAMILY,
    N01_PRACTICE_VERSION,
    audit_graph_explanation,
    audit_graph_problem,
    audit_png,
    generate_graph_problem,
    projection,
)
from app.math.oge07_scheduler import ENABLED_FAMILIES, build_task7_candidate_batch
from app.math.oge07_validation import validate_task7_snapshot


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Fraction(1, 2), "0,5"),
        (Fraction(1, 4), "0,25"),
        (Fraction(3, 5), "0,6"),
        (Fraction(1), "1"),
        (Fraction(1, 20), "0,05"),
        (Fraction(-3, 20), "−0,15"),
        (Fraction(1, 3), "1/3"),
    ],
)
def test_decimal_format_is_exact_and_terminates(value: Fraction, expected: str) -> None:
    assert _decimal(value) == expected


@pytest.mark.parametrize("family", FAMILIES)
def test_generation_is_deterministic_and_has_four_options(family: str) -> None:
    one = generate(family, 713)
    assert one == generate(family, 713)
    assert len(one.options) == 4
    assert len(set(one.options)) == 4
    assert one.correct_option_index in range(1, 5)
    assert one.to_snapshot()["answer_policy_id"] == POLICY.policy_id
    assert one.to_snapshot()["content_provenance"] == "generated_analogue"


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.mass
def test_generation_has_diverse_fingerprints(family: str) -> None:
    assert len({generate(family, seed).fingerprint for seed in range(300)}) >= 200


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.mass
def test_independent_visible_condition_oracle(family: str) -> None:
    for seed in range(300):
        problem = generate(family, seed)
        assert audit_condition(
            family, problem.condition, problem.options, problem.correct_option_index
        )
        assert not audit_condition(
            family, problem.condition + "?", problem.options, problem.correct_option_index
        )
        wrong = problem.correct_option_index % 4 + 1
        assert not audit_condition(family, problem.condition, problem.options, wrong)
        mutated_options = list(problem.options)
        correct_slot = problem.correct_option_index - 1
        mutated_options[correct_slot] = re.sub(
            r"-?\d+", "9999999", mutated_options[correct_slot], count=1
        )
        assert not audit_condition(
            family, problem.condition, mutated_options, problem.correct_option_index
        )
        assert not audit_condition(
            family,
            problem.condition.replace("?", "!"),
            problem.options,
            problem.correct_option_index,
        )


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.mass
def test_text_explanations_match_visible_math_across_300_seeds(family: str) -> None:
    for seed in range(300):
        problem = generate(family, seed)
        assert audit_condition(
            family, problem.condition, problem.options, problem.correct_option_index
        )
        assert audit_explanation(problem), (family, seed, problem.hints, problem.solution)


def test_c01_explanation_handles_both_inclusive_boundaries() -> None:
    problem = generate("OGE07-C01", 1)
    assert problem.condition.endswith("22/44?")
    assert problem.solution[0] == "0,4 < 22/44 = 0,5."
    assert audit_explanation(problem)

    options = list(problem.options)
    options[problem.correct_option_index - 1] = "[0,5; 0,6]"
    left_edge = replace(
        problem,
        options=tuple(options),
        hints=(problem.hints[0], "0,5 = 22/44 < 0,6."),
        solution=("0,5 = 22/44 < 0,6.", problem.solution[1]),
    )
    assert audit_explanation(left_edge)
    assert not audit_explanation(
        replace(left_edge, solution=("0,4 < 22/44 < 0,5.", left_edge.solution[1]))
    )
    assert not audit_explanation(
        replace(left_edge, hints=(left_edge.hints[0], "0,4 < 22/44 = 0,6."))
    )


@pytest.mark.parametrize(
    ("family", "expected_index", "expected_answer"),
    [("OGE07-C02", 3, "между 72 и 73"), ("OGE07-C06", 2, "между 1 и 2")],
)
def test_shuffled_answer_number_is_used_in_explanation(
    family: str, expected_index: int, expected_answer: str
) -> None:
    problem = generate(family, 0)
    assert problem.correct_option_index == expected_index
    assert problem.options[expected_index - 1] == expected_answer
    assert problem.solution[-1] == f"Ответ: вариант {expected_index}."
    assert audit_explanation(problem)
    wrong = expected_index % 4 + 1
    solution = (*problem.solution[:-1], f"Ответ: вариант {wrong}.")
    assert not audit_explanation(replace(problem, solution=solution))
    changed_sign = (
        *problem.solution[:-2],
        problem.solution[-2].replace(" < ", " > "),
        problem.solution[-1],
    )
    assert not audit_explanation(replace(problem, solution=changed_sign))


@pytest.mark.parametrize("family", FAMILIES)
def test_text_explanation_oracle_rejects_sign_boundary_and_answer_mutations(family: str) -> None:
    problem = generate(family, 29)
    assert audit_explanation(problem)
    if family == "OGE07-C01":
        changed = replace(
            problem,
            hints=(problem.hints[0], problem.hints[1].replace(" < ", " > ")),
        )
    elif family in {"OGE07-C02", "OGE07-C06"}:
        changed_step = problem.solution[-2].replace(" < ", " > ")
        changed = replace(
            problem,
            solution=(*problem.solution[:-2], changed_step, *problem.solution[-1:]),
        )
    elif family == "OGE07-C03":
        changed_step = problem.solution[0].replace(" < ", " ≤ ")
        changed = replace(problem, solution=(changed_step, *problem.solution[1:]))
    elif family == "OGE07-C04":
        changed_step = problem.solution[0].replace(" < ", " ≤ ", 1)
        changed = replace(problem, solution=(changed_step, *problem.solution[1:]))
    else:
        changed = replace(
            problem,
            hints=(problem.hints[0], problem.hints[1].replace(" < ", " ≤ ")),
        )
    assert not audit_explanation(changed)


@pytest.mark.mass
def test_c03_c04_seed_samples_are_strict_plausible_and_unambiguous() -> None:
    c03_positions: set[int] = set()
    c04_positions: set[int] = set()
    for seed in (*range(300), 6, 1246166628730915550):
        c03 = generate("OGE07-C03", seed)
        match = re.fullmatch(
            r"Какое из чисел принадлежит отрезку \[(\d+); (\d+)\]\?", c03.condition
        )
        assert match is not None
        lower, upper = map(int, match.groups())
        assert upper == lower + 1
        radicands = [int(re.fullmatch(r"√(\d+)", option)[1]) for option in c03.options]
        correct = radicands[c03.correct_option_index - 1]
        assert lower * lower < correct < upper * upper
        assert math.isqrt(correct) ** 2 != correct
        assert all(
            min(abs(value - lower * lower), abs(value - upper * upper)) <= 3
            for index, value in enumerate(radicands)
            if index != c03.correct_option_index - 1
        )
        wrong_radicands = [
            value for index, value in enumerate(radicands) if index != c03.correct_option_index - 1
        ]
        assert any(value < lower * lower for value in wrong_radicands)
        assert any(value > upper * upper for value in wrong_radicands)
        assert all(
            value not in {lower * lower, upper * upper}
            for index, value in enumerate(radicands)
            if index != c03.correct_option_index - 1
        )
        assert sum(lower * lower <= value <= upper * upper for value in radicands) == 1
        assert audit_condition("OGE07-C03", c03.condition, c03.options, c03.correct_option_index)
        assert audit_explanation(c03)
        c03_positions.add(c03.correct_option_index)

        c04 = generate("OGE07-C04", seed)
        assert c04.condition == "Какая обыкновенная дробь принадлежит отрезку [3; 4]?"
        parsed = [re.fullmatch(r"(\d+)/(\d+)", option) for option in c04.options]
        assert all(parsed)
        denominators = {int(match[2]) for match in parsed if match is not None}
        assert len(denominators) == 1
        denominator = denominators.pop()
        assert 7 <= denominator <= 20
        numerators = [int(match[1]) for match in parsed if match is not None]
        target = numerators[c04.correct_option_index - 1]
        assert 3 * denominator < target < 4 * denominator
        assert all(
            min(abs(value - 3 * denominator), abs(value - 4 * denominator)) <= 3
            for index, value in enumerate(numerators)
            if index != c04.correct_option_index - 1
        )
        assert sum(3 * denominator < value < 4 * denominator for value in numerators) == 1
        assert audit_condition("OGE07-C04", c04.condition, c04.options, c04.correct_option_index)
        assert audit_explanation(c04)
        c04_positions.add(c04.correct_option_index)
    assert c03_positions == c04_positions == {1, 2, 3, 4}


def test_c03_oracle_counts_closed_interval_endpoints_as_correct() -> None:
    problem = generate("OGE07-C03", 6)
    wrong_position = next(index for index in range(1, 5) if index != problem.correct_option_index)
    options = list(problem.options)
    lower = int(re.search(r"\[(\d+);", problem.condition)[1])
    options[wrong_position - 1] = f"√{lower * lower}"
    assert not audit_condition(
        "OGE07-C03", problem.condition, options, problem.correct_option_index
    )
    assert not audit_explanation(replace(problem, options=tuple(options)))


def test_legacy_c03_c04_snapshots_remain_valid_after_generator_revision() -> None:
    assert LEGACY_GENERATOR_VERSIONS == {"0.3.0"}
    old_c03 = generate("OGE07-C03", 1246166628730915550, generator_version="0.3.0")
    old_c04 = generate("OGE07-C04", 6, generator_version="0.3.0")
    assert old_c03.condition == "Какое из чисел принадлежит отрезку [7; 9]?"
    assert old_c03.options[old_c03.correct_option_index - 1] == "√81"
    assert old_c04.condition == "Какое из чисел принадлежит отрезку [0; 2]?"
    assert old_c04.options[old_c04.correct_option_index - 1] == "0"
    assert validate_task7_snapshot(old_c03.to_snapshot())
    assert validate_task7_snapshot(old_c04.to_snapshot())
    assert generate("OGE07-C03", 1246166628730915550).generator_version == GENERATOR_VERSION


def test_historical_families_are_not_generator_targets() -> None:
    with pytest.raises(ValueError):
        generate("OGE07-H03", 1)


def test_only_audited_families_are_enabled_and_scheduler_fails_closed() -> None:
    expected = {
        "OGE07-C01",
        "OGE07-C02",
        "OGE07-C03",
        "OGE07-C04",
        "OGE07-C06",
        "OGE07-N01",
        "OGE07-N04",
    }
    assert set(ENABLED_FAMILIES) == expected
    assert set(TEXT_ENABLED_FAMILIES) == expected.intersection(FAMILIES)
    assert build_task7_candidate_batch({}, 1, family_ids=()) == []
    assert build_task7_candidate_batch({}, 1, family_ids=("OGE07-C05", "OGE07-N03")) == []
    selected = build_task7_candidate_batch({}, 1, family_ids=("OGE07-C02", "OGE07-N04"))
    assert selected
    assert {item["family_id"] for item in selected} == {"OGE07-C02", "OGE07-N04"}


@pytest.mark.parametrize("family", ("OGE07-C03", "OGE07-C04"))
@pytest.mark.mass
def test_scheduler_batches_issue_only_valid_new_interval_questions(family: str) -> None:
    for seed in range(50):
        batch = build_task7_candidate_batch({}, seed, family_ids=(family,), limit=6)
        assert batch
        for snapshot in batch:
            assert snapshot["family_id"] == family
            expected = ROOT_INTERVAL_VERSION if family == "OGE07-C03" else GENERATOR_VERSION
            assert snapshot["generator_version"] == expected
            assert validate_task7_snapshot(snapshot)


def test_graph_snapshot_restores_identical_png_and_answer(monkeypatch) -> None:
    problem = generate_graph_problem("OGE07-N01", 104)
    snapshot = problem.to_snapshot()
    restored_png = base64.b64decode(str(snapshot["graph_png_base64"]))
    assert restored_png == problem.png
    assert snapshot["graph_model"] == problem.graph_model
    assert snapshot["correct_answer"] == str(problem.correct_option_index)

    def unexpected_render(*args, **kwargs):
        pytest.fail("Validation rendered a second PNG")

    monkeypatch.setattr(oge07_graph, "render_png", unexpected_render)
    assert validate_task7_snapshot(snapshot)


def test_n01_practice_varies_distractors_and_keeps_old_layout_versioned() -> None:
    signatures = set()
    for seed in range(32):
        problem = generate_graph_problem(N01_FAMILY, seed, N01_PRACTICE_VERSION)
        snapshot = problem.to_snapshot()
        assert problem.generator_version == N01_PRACTICE_VERSION
        assert audit_graph_problem(problem)
        assert audit_graph_explanation(problem)
        assert validate_task7_snapshot(snapshot)

        match = re.fullmatch(
            r"Какой точке на координатной прямой соответствует число √(\d+)\?",
            problem.condition,
        )
        assert match
        radicand = int(match[1])
        base = math.isqrt(radicand)
        plotted = problem.graph_model["points"]
        target = next(point for point in plotted if point["value_exact"] == {"sqrt": radicand})
        target_label = str(target["label"])
        distractors = [point for point in plotted if point is not target]
        offsets = []
        for point in distractors:
            coordinate = point["value_exact"]
            value = Fraction(coordinate["numerator"], coordinate["denominator"])
            assert value.numerator // value.denominator != base
            offsets.append(value - base)
        signatures.add(tuple(sorted(offsets)))

        # Independently locate √n between neighboring integer tick pixels.
        lo = Fraction(*problem.graph_model["axis_min"])
        hi = Fraction(*problem.graph_model["axis_max"])
        projection_map = projection(problem.graph_model)
        expected_x = 72 + round((math.sqrt(radicand) - float(lo)) / float(hi - lo) * 816)
        lower_tick = 72 + round((base - float(lo)) / float(hi - lo) * 816)
        upper_tick = 72 + round((base + 1 - float(lo)) / float(hi - lo) * 816)
        assert lower_tick < projection_map[target_label] < upper_tick
        assert projection_map[target_label] == expected_x

    assert len(signatures) >= 24

    issued = build_task7_candidate_batch({}, 143_007, family_ids=(N01_FAMILY,), limit=1)
    assert issued and issued[0]["generator_version"] == N01_PRACTICE_VERSION
    assert oge07_graph.supports_graph_version(N01_FAMILY, N01_PRACTICE_VERSION)
    assert not oge07_graph.supports_graph_version("OGE07-N02", N01_PRACTICE_VERSION)
    assert not oge07_graph.supports_graph_version("OGE07-N04", N01_PRACTICE_VERSION)
    foreign_version = generate_graph_problem("OGE07-N04", 0, FONT_GENERATOR_VERSION).to_snapshot()
    foreign_version["generator_version"] = N01_PRACTICE_VERSION
    assert not validate_task7_snapshot(foreign_version)

    previous = generate_graph_problem(N01_FAMILY, 0, FONT_GENERATOR_VERSION)
    assert previous.generator_version == FONT_GENERATOR_VERSION
    previous_points = sorted(
        Fraction(point["value_exact"]["numerator"], point["value_exact"]["denominator"])
        for point in previous.graph_model["points"]
        if isinstance(point["value_exact"], dict) and "sqrt" not in point["value_exact"]
    )
    previous_target = next(
        point
        for point in previous.graph_model["points"]
        if "sqrt" in point["value_exact"]
    )
    previous_base = math.isqrt(int(previous_target["value_exact"]["sqrt"]))
    assert previous_points == sorted(
        [
            Fraction(previous_base) - Fraction(3, 2),
            Fraction(previous_base) - Fraction(3, 4),
            Fraction(previous_base) + Fraction(5, 4),
        ]
    )


@pytest.mark.parametrize("family", (*FAMILIES, *GRAPH_SOURCES))
def test_task7_snapshot_validator_accepts_generated_snapshots(family: str) -> None:
    snapshot = (
        generate(family, 713).to_snapshot()
        if family in FAMILIES
        else generate_graph_problem(family, 713).to_snapshot()
    )
    assert validate_task7_snapshot(snapshot)


@pytest.mark.parametrize("family", (*FAMILIES, *GRAPH_SOURCES))
def test_task7_snapshot_validator_rejects_content_mutations(family: str) -> None:
    snapshot = (
        generate(family, 713).to_snapshot()
        if family in FAMILIES
        else generate_graph_problem(family, 713).to_snapshot()
    )
    assert validate_task7_snapshot(snapshot)
    mutations: list[tuple[str, object]] = [
        ("generator_version", "999.0.0"),
        ("condition", str(snapshot["condition"]) + "!"),
        ("correct_answer", "99"),
        ("correct_option_index", 0),
        ("hints", ["изменённая подсказка"]),
        ("solution", ["изменённое решение"]),
    ]
    for field, value in mutations:
        changed = dict(snapshot)
        changed[field] = value
        assert not validate_task7_snapshot(changed), (family, field)
    changed_options = list(snapshot["options"])
    changed_options[0] = "мутация"
    changed = dict(snapshot)
    changed["options"] = changed_options
    assert not validate_task7_snapshot(changed)
    if family in GRAPH_SOURCES:
        changed_model = dict(snapshot["graph_model"])
        changed_model["axis_max"] = [999, 1]
        changed = dict(snapshot)
        changed["graph_model"] = changed_model
        assert not validate_task7_snapshot(changed)
        changed = dict(snapshot)
        changed["graph_png_sha256"] = "0" * 64
        assert not validate_task7_snapshot(changed)
        changed = dict(snapshot)
        changed["graph_png_base64"] = "not-base64"
        assert not validate_task7_snapshot(changed)


@pytest.mark.parametrize("family", ("OGE07-N04", "OGE07-N05"))
def test_graph_audit_checks_exact_visible_point_condition(family: str) -> None:
    problem = generate_graph_problem(family, 91)
    changed = replace(problem, condition="Какая точка отмечена на рисунке?")
    assert not audit_graph_problem(changed)


@pytest.mark.parametrize("family", tuple(GRAPH_SOURCES))
@pytest.mark.mass
def test_graph_problem_semantics_png_and_diversity_across_300_seeds(family: str) -> None:
    first = generate_graph_problem(family, 104)
    assert first == generate_graph_problem(family, 104)
    assert set(first.reference_ids) == set(GRAPH_SOURCES[family])
    fingerprints: set[str] = set()
    for seed in range(300):
        problem = generate_graph_problem(family, seed)
        assert audit_graph_problem(problem)
        assert audit_graph_explanation(problem), (family, seed, problem.hints, problem.solution)
        snapshot = problem.to_snapshot()
        fingerprint = snapshot["fingerprint"]
        assert isinstance(fingerprint, str)
        fingerprints.add(fingerprint)
        positions = projection(problem.graph_model)
        assert all(72 <= x < problem.graph_model["width"] - 72 for x in positions.values())
        assert len(set(positions.values())) == len(positions)
    assert len(fingerprints) >= 200


@pytest.mark.parametrize("family", tuple(GRAPH_SOURCES))
def test_graph_mutations_are_rejected(family: str) -> None:
    problem = generate_graph_problem(family, 288)
    assert audit_graph_explanation(problem)
    if family == "OGE07-N01":
        changed_hints = (*problem.hints[:1], problem.hints[1].replace(" < ", " > "))
        assert not audit_graph_explanation(replace(problem, hints=changed_hints))
    elif family in {"OGE07-N02", "OGE07-N03"}:
        changed_solution = (re.sub(r"-?\d+(?:[,/]\d+)?", "9999999", problem.solution[0], count=1),)
        assert not audit_graph_explanation(replace(problem, solution=changed_solution))
    elif family == "OGE07-N04":
        changed_hints = (*problem.hints[:1], problem.hints[1].replace(" < ", " > "))
        assert not audit_graph_explanation(replace(problem, hints=changed_hints))
    else:
        changed_hints = (problem.hints[0], problem.hints[1].replace(" = ", " < "))
        assert not audit_graph_explanation(replace(problem, hints=changed_hints))
    mutated_model = dict(problem.graph_model)
    mutated_model["correct_option_index"] = problem.correct_option_index % 4 + 1
    assert not audit_graph_problem(replace(problem, graph_model=mutated_model))
    mutated_model = dict(problem.graph_model)
    mutated_points = [dict(point) for point in problem.graph_model["points"]]
    mutated_points[0]["label"] = "Z"
    mutated_model["points"] = mutated_points
    assert not audit_png(mutated_model, problem.png)
    mutated_model = dict(problem.graph_model)
    mutated_ticks = [dict(tick) for tick in problem.graph_model["ticks"]]
    mutated_ticks[0]["label"] = "999"
    mutated_model["ticks"] = mutated_ticks
    assert not audit_png(mutated_model, problem.png)


def _replace_png_pixels(png: bytes, pixels: bytearray, width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        checksum = struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        return struct.pack(">I", len(data)) + body + checksum

    rows = b"".join(b"\x00" + pixels[y * width * 3 : (y + 1) * width * 3] for y in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


@pytest.mark.parametrize("family", tuple(GRAPH_SOURCES))
def test_png_pixel_oracle_rejects_shifted_point_with_unchanged_model(family: str) -> None:
    problem = generate_graph_problem(family, 366)
    data = problem.png
    cursor = 8
    compressed = bytearray()
    while cursor < len(data):
        length = struct.unpack(">I", data[cursor : cursor + 4])[0]
        kind = data[cursor + 4 : cursor + 8]
        body = data[cursor + 8 : cursor + 8 + length]
        if kind == b"IHDR":
            width, height = struct.unpack(">2I", body[:8])
        elif kind == b"IDAT":
            compressed.extend(body)
        cursor += length + 12
    raw = zlib.decompress(compressed)
    pixels = bytearray()
    stride = width * 3
    for y in range(height):
        row = y * (stride + 1)
        assert raw[row] == 0
        pixels.extend(raw[row + 1 : row + stride + 1])
    center = projection(problem.graph_model)[str(problem.graph_model["points"][0]["id"])]
    point_y, radius = 145, 8
    white, blue = (255, 255, 255), (35, 105, 190)
    for y in range(point_y - radius, point_y + radius + 1):
        for x in range(center - radius, center + radius + 1):
            if (x - center) ** 2 + (y - point_y) ** 2 <= radius**2:
                offset = (y * width + x) * 3
                pixels[offset : offset + 3] = bytes(white)
    shifted = center + 7
    for y in range(point_y - radius, point_y + radius + 1):
        for x in range(shifted - radius, shifted + radius + 1):
            if (x - shifted) ** 2 + (y - point_y) ** 2 <= radius**2:
                offset = (y * width + x) * 3
                pixels[offset : offset + 3] = bytes(blue)
    mutated_png = _replace_png_pixels(data, pixels, width, height)
    assert not audit_png(problem.graph_model, mutated_png)


def test_pre_axis_fix_snapshot_restores_original_point_pixels() -> None:
    problem = generate_graph_problem("OGE07-N01", 104, "1.1.0")
    assert problem.png_sha256 == "5e071c6247902510c42fe2e85e43309daaadb0fd0553f8c46db7eb3d5dbb1785"
    assert validate_task7_snapshot(problem.to_snapshot())


def test_saved_task7_queue_rotates_all_families_across_cycle_boundaries():
    state = {}
    issued = []
    for seed in range(21):
        first = build_task7_candidate_batch(state, seed, limit=1)[0]
        issued.append(first["family_id"])
        state = {
            "last_family_id": first["family_id"],
            "family_queue": first["_family_queue_after"],
            "recent_fingerprints": [*state.get("recent_fingerprints", []), first["fingerprint"]],
        }
    assert all(a != b for a, b in zip(issued, issued[1:], strict=False))
    for start in (0, 7, 14):
        assert set(issued[start : start + 7]) == set(ENABLED_FAMILIES)


@pytest.mark.mass
def test_c04_practice_covers_signed_intervals_distinct_denominators_and_four_brackets():
    brackets = set()
    fingerprints = set()
    positions = set()
    boundary_answers = 0
    excluded_boundaries = 0
    for seed in range(300):
        problem = generate(FRAC_INTERVAL_FAMILY, seed, FRAC_INTERVAL_PRACTICE_VERSION)
        bracket_left, lower, upper, bracket_right = re.search(
            r"([\[(])(-?\d+); (-?\d+)([\])])\?$", problem.condition
        ).groups()
        brackets.add((bracket_left, bracket_right))
        lo, hi = int(lower), int(upper)
        values = [Fraction(option) for option in problem.options]
        membership = [
            (lo < number or lo == number and bracket_left == "[")
            and (number < hi or number == hi and bracket_right == "]")
            for number in values
        ]
        index = problem.correct_option_index - 1
        assert membership.count(True) == 1 and membership[index]
        assert len({option.split("/")[1] for option in problem.options}) == 4
        assert len(set(values)) == 4
        assert validate_task7_snapshot(problem.to_snapshot())
        assert not problem.reference_ids
        fingerprints.add(problem.fingerprint)
        positions.add(index)
        boundary_answers += values[index] in (lo, hi)
        excluded_boundaries += any(
            number in (lo, hi) and not membership[i] for i, number in enumerate(values)
        )
    assert brackets == {("[", "]"), ("[", ")"), ("(", "]"), ("(", ")")}
    assert positions == {0, 1, 2, 3}
    assert boundary_answers >= 50 and excluded_boundaries >= 150
    assert len(fingerprints) >= 200


def test_c04_practice_audit_distinguishes_closed_from_open_at_a_boundary():
    family, version = FRAC_INTERVAL_FAMILY, FRAC_INTERVAL_PRACTICE_VERSION
    options = ["-8/4", "-5/2", "8/7", "9/8"]
    prefix = "Какая обыкновенная дробь принадлежит промежутку "
    assert audit_condition(family, prefix + "[-2; 1)?", options, 1, version)
    assert not audit_condition(family, prefix + "(-2; 1)?", options, 1, version)
    assert not audit_condition(family, prefix + "[-2; 1)?", [*options[:3], "-6/3"], 1, version)

    task = generate(family, 17, version)
    assert not audit_explanation(replace(task, solution=("invalid", *task.solution[1:])))
    snapshot = task.to_snapshot()
    assert not validate_task7_snapshot({**snapshot, "content_provenance": "generated_analogue"})
    assert generate(family, 17) == generate(family, 17, GENERATOR_VERSION)
    state = {"family_queue": [family]}
    assert (
        build_task7_candidate_batch(state, 17, limit=1)[0]["generator_version"] == GENERATOR_VERSION
    )
    selected = build_task7_candidate_batch(state, 17, limit=1, c04_version=version)[0]
    assert selected["generator_version"] == version
    assert validate_task7_snapshot(selected)
