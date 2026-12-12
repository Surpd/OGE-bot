from copy import deepcopy
from fractions import Fraction
from io import BytesIO

import pytest
from PIL import Image

from app.bot.task_view import question_text, verified_photo
from app.math.inequalities import (
    EXAM_DIFFERENCE_HINT_VERSION,
    EXAM_PRACTICE_REFERENCES,
    EXAM_PRACTICE_VERSION,
    GENERATOR_VERSION,
    LEGACY_GENERATOR_VERSION,
    PRACTICE_FAMILIES,
    PRACTICE_GENERATOR_VERSION,
    Interval,
    generate,
    validate_snapshot,
)
from app.math.oge13_practice import independent_solve
from app.math.oge13_scheduler import build_task13_candidate_batch
from app.mini_app_math import solve_presentation
from app.persistence.image_retention import compact_snapshot, restore_graphic_snapshot


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("x² - 6x + 9 <= 0", (Interval(Fraction(3), Fraction(3), True, True),)),
        ("x² - 6x + 9 < 0", ()),
        ("x² - 6x + 9 >= 0", (Interval(None, None),)),
        ("x² - 6x + 9 > 0", (Interval(None, Fraction(3)), Interval(Fraction(3), None))),
        ("-x² + 6x - 10 >= 0", ()),
        ("-x² + 6x - 10 < 0", (Interval(None, None),)),
        (
            "x² - 3x - 9 <= -x + 6",
            (Interval(Fraction(-3), Fraction(5), True, True),),
        ),
        (
            "-(2x - 1)(x + 3) < 0",
            (Interval(None, Fraction(-3)), Interval(Fraction(1, 2), None)),
        ),
        ("-2(x + 1) >= -8\nx >= 3", (Interval(Fraction(3), Fraction(3), True, True),)),
        ("-2(x + 1) > -8\nx >= 3", ()),
    ],
)
def test_independent_visible_condition_vectors(text, expected):
    assert independent_solve(text) == expected


@pytest.mark.mass
@pytest.mark.parametrize("family_id", PRACTICE_FAMILIES)
def test_practice_varies_and_passes_visible_oracle_for_300_seeds(family_id):
    tasks = [generate(family_id, seed, PRACTICE_GENERATOR_VERSION) for seed in range(300)]
    assert {task.correct_option_number for task in tasks} == {1, 2, 3, 4}
    assert all(len(set(task.options)) == 4 and len(task.hints) >= 2 for task in tasks)
    assert all(len(task.solution) >= 3 and task.accepts(task.correct_answer) for task in tasks)
    assert len({task.fingerprint for task in tasks}) >= (90 if family_id == "OGE13-Q06" else 170)
    visible = [
        task.option_texts[task.correct_option_number - 1]
        if family_id == "OGE13-Q05"
        else task.condition
        for task in tasks
    ]
    operators = {
        rel for condition in visible for rel in condition.split() if rel in ("<", ">", "<=", ">=")
    }
    assert operators == {"<", ">", "<=", ">="}
    if family_id in {
        "OGE13-Q01",
        "OGE13-Q02",
        "OGE13-Q03",
        "OGE13-Q04",
        "OGE13-Q05",
        "OGE13-Q06",
        "OGE13-Q08",
    }:
        assert any(condition.startswith("-") for condition in visible)
        assert any(not condition.startswith("-") for condition in visible)
        assert {len(task.solution_set) for task in tasks} == {1, 2}
    if family_id == "OGE13-Q09":
        assert {task.special_cases[0] for task in tasks} == {
            "double_root",
            "negative_discriminant",
        }
        assert any(task.solution_set == (Interval(None, None),) for task in tasks)
        assert any(task.solution_set == () for task in tasks)
        assert any(
            len(task.solution_set) == 1
            and task.solution_set[0].left == task.solution_set[0].right is not None
            for task in tasks
        )


def test_reverse_graph_and_visible_choices_restore_and_fail_closed():
    task = generate("OGE13-Q05", 34, PRACTICE_GENERATOR_VERSION)
    snapshot = task.to_snapshot()
    assert all(choice in question_text(13, snapshot) for choice in task.option_texts)
    assert restore_graphic_snapshot(compact_snapshot(snapshot)) == snapshot
    png = verified_photo(13, snapshot)
    assert png is not None
    with Image.open(BytesIO(png)) as image:
        assert image.size == (1280, 230)
        assert image.getpixel((640, 135)) == (
            (23, 105, 170)
            if any(
                (interval.left is None or interval.left < 0)
                and (interval.right is None or interval.right > 0)
                for interval in task.solution_set
            )
            else (34, 34, 34)
        )
        for interval in task.solution_set:
            for endpoint, closed in (
                (interval.left, interval.left_closed),
                (interval.right, interval.right_closed),
            ):
                if endpoint is not None:
                    assert image.getpixel((640 + int(endpoint) * 36, 135)) == (
                        (23, 105, 170) if closed else (255, 255, 255)
                    )
    changed = deepcopy(snapshot)
    changed["option_texts"][0] = changed["option_texts"][1]
    assert not validate_snapshot(changed)
    assert not validate_snapshot({**snapshot, "choice_layout": "text"})


def test_batches_use_opt_in_version_and_keep_determinism():
    family = ("OGE13-Q05", "OGE13-Q08")
    assert build_task13_candidate_batch({}, 10, family_ids=family) == []
    kwargs = {"generator_version": PRACTICE_GENERATOR_VERSION, "family_ids": family}
    first = build_task13_candidate_batch({}, 10, **kwargs)
    assert first == build_task13_candidate_batch({}, 10, **kwargs)
    assert {task["family_id"] for task in first} == set(family)
    second = build_task13_candidate_batch(
        {"recent_fingerprints": [first[0]["fingerprint"]]}, 10, **kwargs
    )
    assert all(task["fingerprint"] != first[0]["fingerprint"] for task in second)
    legacy = [
        generate("OGE13-Q01", 10, version).to_snapshot()
        for version in (LEGACY_GENERATOR_VERSION, GENERATOR_VERSION)
    ]
    assert all(validate_snapshot(snapshot) for snapshot in legacy)
    assert all("choice_layout" not in snapshot for snapshot in legacy)


def test_fractional_exam_boundaries_match_the_rendered_options_and_saved_answer():
    task = generate("OGE13-Q06", 176, EXAM_DIFFERENCE_HINT_VERSION)
    snapshot = task.to_snapshot()
    assert task.condition == "0 > 81x² - 16"
    assert task.solution_set == (Interval(Fraction(-4, 9), Fraction(4, 9)),)
    assert "разность квадратов" in task.hints[0].lower()
    assert "дискриминант" not in task.hints[0].lower()
    assert task.option_texts[task.correct_option_number - 1] == "(-4/9;4/9)"
    assert task.solution[-1] == "Ответ: (-4/9;4/9)."
    assert all("-4/9" in svg and "4/9" in svg for svg in task.option_svgs)
    assert restore_graphic_snapshot(compact_snapshot(snapshot)) == snapshot
    assert snapshot["choice_layout"] == "graph"
    assert task.accepts(task.correct_answer)

    png = verified_photo(13, snapshot)
    assert png is not None
    with Image.open(BytesIO(png)) as image:
        line_y = 185 + (task.correct_option_number - 1) * 250
        assert image.getpixel((640, line_y)) == (23, 105, 170)
        assert image.getpixel((220, line_y)) == image.getpixel((1060, line_y)) == (255, 255, 255)

    wrong_labels = [text.replace("4/9", "0,44") for text in task.option_texts]
    assert not validate_snapshot({**snapshot, "option_texts": wrong_labels})


def test_q06_hint_revision_preserves_old_versioned_snapshots():
    old = generate("OGE13-Q06", 24, EXAM_PRACTICE_VERSION)
    old_snapshot = old.to_snapshot()
    assert old.generator_version == EXAM_PRACTICE_VERSION
    assert old.hints[0] == "Вычислите дискриминант, чтобы определить число корней."
    assert validate_snapshot(old_snapshot)
    assert restore_graphic_snapshot(compact_snapshot(old_snapshot)) == old_snapshot
    assert generate("OGE13-Q06", 24, EXAM_PRACTICE_VERSION).to_snapshot() == old_snapshot

    revised = generate("OGE13-Q06", 24, EXAM_DIFFERENCE_HINT_VERSION)
    revised_snapshot = revised.to_snapshot()
    assert "разность квадратов" in revised.hints[0].lower()
    assert validate_snapshot(revised_snapshot)
    assert revised_snapshot["rendering_version"] == "svg-line-3"
    assert revised_snapshot["fingerprint"] == revised.fingerprint
    assert restore_graphic_snapshot(compact_snapshot(revised_snapshot)) == revised_snapshot
    assert generate(
        "OGE13-Q06", 24, EXAM_DIFFERENCE_HINT_VERSION
    ).to_snapshot() == revised_snapshot

    candidates = build_task13_candidate_batch(
        {}, 42, limit=1, generator_version=EXAM_DIFFERENCE_HINT_VERSION,
        family_ids=("OGE13-Q06",),
    )
    assert len(candidates) == 1
    assert candidates[0]["family_id"] == "OGE13-Q06"
    assert candidates[0]["generator_version"] == EXAM_DIFFERENCE_HINT_VERSION
    assert validate_snapshot(candidates[0])
    assert build_task13_candidate_batch(
        {}, 42, limit=1, generator_version=EXAM_DIFFERENCE_HINT_VERSION,
        family_ids=("OGE13-Q01",),
    ) == []
    with pytest.raises(ValueError, match="exam practice family"):
        generate("OGE13-Q01", 24, EXAM_DIFFERENCE_HINT_VERSION)


def test_exam_practice_has_two_answer_layouts_and_excludes_author_only_families():
    candidates = build_task13_candidate_batch({}, 10, generator_version=EXAM_PRACTICE_VERSION)
    assert {task["family_id"] for task in candidates} == EXAM_PRACTICE_REFERENCES.keys()
    assert {task["choice_layout"] for task in candidates} == {"text", "graph"}
    with pytest.raises(ValueError, match="exam practice family"):
        generate("OGE13-Q09", 10, EXAM_PRACTICE_VERSION)

    task = generate("OGE13-Q01", 0, EXAM_PRACTICE_VERSION)
    snapshot = task.to_snapshot()
    presentation = solve_presentation(13, snapshot, "/materials")
    assert [option["value"] for option in presentation["answer_options"]] == list("1234")
    assert all(option["text"] for option in presentation["answer_options"])
    assert r"\[" in presentation["display_prompt"]
    assert all(choice in question_text(13, snapshot) for choice in task.option_texts)
