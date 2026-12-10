import json
import random
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from app.math.oge10_scheduler import build_task10_candidate_batch
from app.math.probability import (
    ANSWER_POLICY,
    COMPLEMENT,
    COMPLEMENT_PRACTICE_VERSION,
    ENABLED_FAMILIES,
    counted_phrase,
    generate,
    solve_rendered_condition,
    validate_rendered_problem,
)


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (1, "1 билет"),
        (2, "2 билета"),
        (4, "4 билета"),
        (5, "5 билетов"),
        (11, "11 билетов"),
        (14, "14 билетов"),
        (20, "20 билетов"),
        (21, "21 билет"),
        (22, "22 билета"),
        (25, "25 билетов"),
        (31, "31 билет"),
        (101, "101 билет"),
    ],
)
def test_russian_counted_noun_forms_follow_numeral_endings(count: int, expected: str) -> None:
    assert counted_phrase(count, ("билет", "билета", "билетов")) == expected


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (1, "1 синяя кабинка"),
        (2, "2 синие кабинки"),
        (4, "4 синие кабинки"),
        (5, "5 синих кабинок"),
        (11, "11 синих кабинок"),
        (21, "21 синяя кабинка"),
        (22, "22 синие кабинки"),
        (25, "25 синих кабинок"),
        (31, "31 синяя кабинка"),
        (101, "101 синяя кабинка"),
    ],
)
def test_russian_counted_adjective_agrees_with_count(count: int, expected: str) -> None:
    assert counted_phrase(
        count,
        ("кабинка", "кабинки", "кабинок"),
        ("синяя", "синие", "синих"),
    ) == expected


@pytest.mark.parametrize("family_id", ENABLED_FAMILIES)
@pytest.mark.mass
def test_enabled_probability_families_are_exact_rendered_and_diverse(family_id: str) -> None:
    rng = random.Random(f"quality:{family_id}")
    problems = [generate(family_id, rng.randrange(2**63)) for _ in range(250)]
    assert all(validate_rendered_problem(problem) for problem in problems)
    assert all(solve_rendered_condition(problem) == problem.answer for problem in problems)
    assert all(
        problem.answer == ANSWER_POLICY.parse(problem.correct_answer) for problem in problems
    )
    seen = {problem.fingerprint for problem in problems}
    while len(seen) < 200 and len(problems) < 1200:
        problems.append(generate(family_id, rng.randrange(2**63)))
        seen.add(problems[-1].fingerprint)
    assert len(seen) >= 200 and len(problems) <= 1200


def test_probability_generation_is_deterministic_and_identity_is_seeded() -> None:
    first = generate(ENABLED_FAMILIES[0], 4401)
    second = generate(ENABLED_FAMILIES[0], 4401)
    assert first == second
    assert first.seed == 4401
    assert first.problem_id == second.problem_id


def test_scheduler_rotates_structural_families_and_avoids_recent_fingerprints() -> None:
    state: dict[str, object] = {}
    issued: list[dict[str, object]] = []
    for index in range(len(ENABLED_FAMILIES)):
        candidates = build_task10_candidate_batch(state, 7812 + index)
        assert candidates
        selected = candidates[0]
        issued.append(selected)
        state = {
            "family_queue": selected["_family_queue_after"],
            "recent_fingerprints": [item["fingerprint"] for item in issued],
            "last_family_id": selected["_last_family_after"],
        }
    families = [str(item["family_id"]) for item in issued]
    assert len(set(families)) == len(ENABLED_FAMILIES)
    assert all(left != right for left, right in zip(families, families[1:], strict=False))


@pytest.mark.mass
def test_answer_distribution_is_bounded_exact_and_reportable() -> None:
    rng = random.Random("oge10-answer-distribution")
    generated = [
        generate(family, rng.randrange(2**63)) for family in ENABLED_FAMILIES for _ in range(250)
    ]
    values = [problem.answer for problem in generated]
    places = Counter(values)
    assert len(values) == 250 * len(ENABLED_FAMILIES)
    assert all(isinstance(value, Fraction) and 0 <= value <= 1 for value in places)
    assert all(
        ANSWER_POLICY.parse(problem.correct_answer) == problem.answer for problem in generated
    )


def test_unconfirmed_probability_families_remain_disabled() -> None:
    for family_id in ("OGE10-F003", "OGE10-F004", "OGE10-F005"):
        with pytest.raises(ValueError, match="not enabled"):
            generate(family_id, 1)


def test_known_task_311525_is_a_single_category_not_a_union() -> None:
    from app.math.probability import DISJOINT_UNION, DRAW_CATEGORY, SOURCE_IDS

    assert "311525" in SOURCE_IDS[DRAW_CATEGORY]
    assert "311525" not in SOURCE_IDS[DISJOINT_UNION]
    sample = next(generate(DRAW_CATEGORY, seed) for seed in range(250))
    assert sample.event["kind"] == "has"


def test_rendered_text_mutations_are_rejected_by_independent_oracle() -> None:
    problem = generate(ENABLED_FAMILIES[0], 8321)
    total = len(problem.sample_space)
    mutated_total = replace(
        problem, condition=problem.condition.replace(str(total), str(total + 1), 1)
    )
    assert not validate_rendered_problem(mutated_total)
    target_word = next(
        word for word in ("красную", "синюю", "зелёную") if word in problem.condition
    )
    wrong_target = next(word for word in ("красную", "синюю", "зелёную") if word != target_word)
    mutated_event = replace(
        problem,
        condition=problem.condition.replace(target_word, wrong_target, 1),
    )
    assert not validate_rendered_problem(mutated_event)


def test_source_registry_maps_every_enabled_family_to_concrete_examples() -> None:
    path = Path(__file__).resolve().parents[1] / "atlas" / "oge10_reference_structures.json"
    registry = json.loads(path.read_text(encoding="utf-8"))
    enabled = {item["family_id"]: item for item in registry["enabled"]}
    assert len(enabled) == len(ENABLED_FAMILIES)
    for family_id in ENABLED_FAMILIES:
        assert enabled[family_id]["examples"]
        assert enabled[family_id]["structure"]
        assert enabled[family_id]["generator"]


@pytest.mark.parametrize("family", [f for f in ENABLED_FAMILIES if f.startswith("OGE10-F005-")])
def test_graphical_task_ordinary_mixed_and_history_share_verified_original(family: str) -> None:
    from app.bot.mixed_training import _render_image
    from app.bot.task_view import verified_photo
    from app.math.probability_diagram import render_snapshot

    problem = generate(family, 42)
    snapshot = json.loads(json.dumps(problem.to_snapshot()))
    image = render_snapshot(snapshot)
    assert image.startswith(b"\x89PNG")
    assert _render_image(10, snapshot) == verified_photo(10, snapshot) == image
    snapshot["diagram"][0] += 1
    with pytest.raises(ValueError, match="Inconsistent"):
        render_snapshot(snapshot)


def test_equiprobable_outcomes_in_final_png_match_saved_areas() -> None:
    from io import BytesIO

    from PIL import Image, ImageDraw

    from app.math.probability import EQUAL_POINTS
    from app.math.probability_diagram import render_snapshot

    # Exercise every possible population (1..7) in each region.
    observed: set[tuple[int, int]] = set()
    for seed in range(4000):
        problem = generate(EQUAL_POINTS, seed)
        coverage = set(enumerate(problem.diagram))
        if coverage <= observed:
            continue
        observed |= coverage
        image = Image.open(BytesIO(render_snapshot(problem.to_snapshot()))).convert("RGB")
        counts = [0, 0, 0, 0]
        # The points have a solid circular core. Read their actual pixels
        # independently of the renderer's position table and region assignment.
        ink = (24, 43, 54)
        for y in range(image.height):
            for x in range(image.width):
                if image.getpixel((x, y)) != ink:
                    continue
                center_x, center_y = x + 2, y + 7
                in_a, in_b = (
                    ((center_x - cx) / 188) ** 2 + ((center_y - 175.5) / 97.5) ** 2 < 1
                    for cx in (260, 459)
                )
                region = {(True, False): 0, (True, True): 1, (False, True): 2, (False, False): 3}
                counts[region[in_a, in_b]] += 1
                ImageDraw.floodfill(image, (x, y), (255, 255, 255))
        assert tuple(counts) == problem.diagram
    assert len(observed) == 28


def test_saved_diagrams_from_main_restore_by_exact_version() -> None:
    from app.bot.task_view import verified_photo

    saved = Path(__file__).with_name("fixtures") / "oge10-legacy-snapshots.json"
    for snapshot in json.loads(saved.read_text()):
        family, seed = snapshot["family_id"], snapshot["seed"]
        assert generate(family, seed, snapshot["generator_version"]).to_snapshot() == snapshot
        assert generate(family, seed).to_snapshot() != snapshot
        assert (verified_photo(10, snapshot) or b"").startswith(b"\x89PNG")


def test_same_diagram_union_and_union_with_complement_are_distinct() -> None:
    from app.bot.task_view import verified_photo
    from app.math.probability import EULER_MASSES

    union = generate(EULER_MASSES, 574916)
    complement = generate(EULER_MASSES, 27608)
    assert union.diagram == complement.diagram == (10, 3, 28, 59)
    assert union.condition.endswith(r'\(A \cup B\) «A или B».')
    assert complement.condition.endswith(r'\(\overline{A} \cup B\) «не A или B».')
    assert union.answer == Fraction(41, 100)
    assert complement.answer == Fraction(90, 100)
    assert verified_photo(10, union.to_snapshot()) == verified_photo(10, complement.to_snapshot())
    assert union.fingerprint != complement.fingerprint
    assert not validate_rendered_problem(replace(complement, condition=union.condition))
    assert not validate_rendered_problem(replace(
        complement, condition=complement.condition.replace(r"\overline{A}", "A"),
    ))
    with pytest.raises(ValueError, match="Inconsistent"):
        verified_photo(10, {**union.to_snapshot(), "condition": complement.condition})


def test_independent_truth_table_and_explanation_for_every_diagram_event() -> None:
    from app.math.probability import GRAPH_FAMILIES, PROBABILITY_TREE, event_questions

    # Spell out memberships in the order "only A, both, only B, outside".
    regions_by_words = {
        "A": (0, 1),
        "B": (1, 2),
        "не A": (2, 3),
        "не B": (0, 3),
        "A или B": (0, 1, 2),
        "A и B": (1,),
        "A и не B": (0,),
        "не A и B": (2,),
        "A или не B": (0, 1, 3),
        "не A или B": (1, 2, 3),
        "ни A, ни B": (3,),
        "A и B не происходят одновременно": (0, 2, 3),
        "произошло ровно одно из событий A и B": (0, 2),
    }
    region_names = ("только A", "пересечение A и B", "только B", "вне обоих кругов")
    for family in GRAPH_FAMILIES:
        signatures = set()
        width = len(event_questions(family))
        for seed in range(width * 3):
            problem = generate(family, seed)
            assert generate(family, seed) == problem
            words = (
                problem.condition.split("«")[-1].split("»")[0] if "«" in problem.condition
                else problem.condition.rsplit(r"\(", 1)[-1].removesuffix(r"\).")
            )
            signatures.add(words)
            selected = regions_by_words[words]
            if family == PROBABILITY_TREE:
                a, left, right = (Fraction(value, 10) for value in problem.diagram)
                expected_b = a * left + (1 - a) * right
                expected = expected_b if words == "B" else 1 - expected_b
                assert f"«{words}»" in problem.hints[0]
                assert problem.solution[0].startswith(f"Первый путь: A, затем {words}.")
                assert problem.solution[1].startswith(f"Второй путь: не A, затем {words}.")
            else:
                counts = problem.diagram
                if len(counts) == 8:
                    counts = tuple(x + y for x, y in zip(counts[::2], counts[1::2], strict=True))
                expected = Fraction(sum(counts[i] for i in selected), sum(counts))
                assert f"«{words}»" in problem.hints[0]
                assert problem.solution[0] == (
                    "Берём следующие области: " + "; ".join(region_names[i] for i in selected) + "."
                )
            assert solve_rendered_condition(problem) == problem.answer == expected
        expected_words = {"B", "не B"} if family == PROBABILITY_TREE else set(regions_by_words)
        assert signatures == expected_words


def test_oge10_scheduler_rotates_events_and_keeps_similar_target() -> None:
    from app.math.probability import GRAPH_FAMILIES, event_questions, snapshot_event_mask

    for family in GRAPH_FAMILIES:
        seen: list[str] = []
        masks: set[int] = set()
        old = generate(family, 42, "0.1.0")
        target = snapshot_event_mask(old.to_snapshot())
        for seed in range(len(event_questions(family))):
            state = {"family_queue": [family], "recent_fingerprints": seen}
            issued = build_task10_candidate_batch(state, seed)[0]
            mask = snapshot_event_mask(issued)
            assert mask is not None and mask not in masks
            masks.add(mask)
            seen.append(str(issued["fingerprint"]))
            similar = build_task10_candidate_batch({
                **state, "probability_event": target,
                "recent_fingerprints": [*seen, old.fingerprint],
            }, seed)
            assert similar
            assert all(snapshot_event_mask(item) == target for item in similar)
            assert all(
                str(item["fingerprint"]).split(":")[-1] != old.fingerprint for item in similar
            )


def test_complement_practice_preserves_counts_and_adds_visible_probability() -> None:
    version = COMPLEMENT_PRACTICE_VERSION
    count, probability = (generate(COMPLEMENT, seed, version) for seed in range(2))
    original = generate(COMPLEMENT, 0)
    assert "не выучил" in count.condition
    assert count.seed == 0 and probability.seed == 1
    assert validate_rendered_problem(count)
    assert count.problem_id != original.problem_id
    assert generate(COMPLEMENT, 0) == original
    assert probability.reference_ids == ("325457", "325502")
    assert "0,66" in probability.condition
    assert probability.correct_answer == "0,34"
    assert solve_rendered_condition(probability) == Fraction(17, 50)
    assert "1 − 0,66 = 0,34" in probability.solution[-1]
    assert not validate_rendered_problem(
        replace(probability, condition=probability.condition.replace("0,66", "0,65"))
    )
    assert not validate_rendered_problem(
        replace(probability, condition=probability.condition.replace("пишет хорошо", "не пишет"))
    )
    assert not validate_rendered_problem(replace(probability, reference_ids=("149",)))

    candidates = build_task10_candidate_batch(
        {"family_queue": [COMPLEMENT]}, 17, complement_version=version
    )
    assert [item["seed"] % 2 for item in candidates] == [1, 0, 1]
    next_candidates = build_task10_candidate_batch(
        {"family_queue": [COMPLEMENT], "recent_fingerprints": [candidates[0]["fingerprint"]]},
        18,
        complement_version=version,
    )
    assert [item["seed"] % 2 for item in next_candidates] == [0, 1, 0]
    assert all(
        item["generator_version"] == version
        and isinstance(item["seed"], int)
        and item["condition"] == generate(COMPLEMENT, item["seed"], version).condition
        for item in candidates
    )
    old_items = build_task10_candidate_batch({"family_queue": [COMPLEMENT]}, 17)
    assert old_items[0]["generator_version"] == original.generator_version
