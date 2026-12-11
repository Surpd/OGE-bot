"""Regression coverage for new scoped variant selection and the issuance audit."""

from typing import Any

import pytest
from PIL import ImageFont

from app.adaptive.variant_rotation import (
    ROTATION_VERSION,
    VARIANT_ROTATION,
    content_axes,
    rotate_variant,
    uses_variant_rotation,
)
from app.bot.adaptive import generate
from app.math.inequalities import EXAM_BANK_VERSION
from app.math.probability import EULER_MASSES, PROBABILITY_TREE
from app.math.probability_diagram import render_snapshot


def test_new_type_rotation_detects_content_change_without_treating_numbers_as_variants():
    family = "OGE13-Q01"
    history = content_axes(family, {"condition": "x² - 2x < 0"})
    same = {"condition": "x² - 6x < 0", "fingerprint": "new-parameters"}
    different = {"condition": "0 ≥ -2x + x²", "fingerprint": "new-structure"}
    assert content_axes(family, same) == history
    assert content_axes(family, different) != history
    assert not uses_variant_rotation({}, family)
    assert uses_variant_rotation({VARIANT_ROTATION: ROTATION_VERSION}, family)
    candidates = iter((same, different, None))
    seen = ["previous"]
    generated_with: list[list[str]] = []

    def next_candidate(excluded: list[str]) -> dict[str, Any] | None:
        generated_with.append(list(excluded))
        return next(candidates)

    assert rotate_variant(family, seen, [history], next_candidate) is different
    assert ["previous", "new-parameters"] in generated_with
    assert seen == ["previous"]


def test_fraction_axes_inspect_the_displayed_denominators_before_reduction():
    family = "OGE06-F001-ADD"
    reduced = content_axes(family, {"condition": "Вычислите: 2/5 + 2/3"})
    unreduced = content_axes(family, {"condition": "Вычислите: 2/5 + 4/6"})
    assert reduced["сокращение дробей"] != unreduced["сокращение дробей"]


def test_certified_disjoint_inequality_system_dispatches_its_saved_version():
    family = "OGE13-S04"
    snapshot = generate(family, [], generator_version=EXAM_BANK_VERSION)
    assert snapshot is not None
    assert snapshot["family_id"] == family
    assert snapshot["generator_version"] == EXAM_BANK_VERSION
    assert snapshot["solution_set"] == []


@pytest.mark.parametrize("family", [EULER_MASSES, PROBABILITY_TREE])
def test_probability_materials_fall_back_to_bundled_fonts(family, monkeypatch):
    snapshot = generate(family, [])
    assert snapshot is not None
    load = ImageFont.truetype

    def missing_system_font(font, size, *args, **kwargs):
        if font in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
            raise OSError("No system font")
        return load(font, size, *args, **kwargs)

    monkeypatch.setattr(ImageFont, "truetype", missing_system_font)
    rendered = render_snapshot(snapshot)
    assert rendered.startswith(b"\x89PNG\r\n\x1a\n")

def test_exam_statement_rotation_balances_masks_without_forcing_answer_length() -> None:
    from app.adaptive.variant_rotation import _candidate_rank

    family = "OGE19-MIXED"
    axes = {"Форма высказываний": "свойства фигур", "Темы утверждений": "одна подтема"}
    history = [{**axes, "Позиции ответа": mask} for mask in ("1", "12", "23", "13")]
    # Position 2 is fresh, even though its answer length matches the previous task.
    def score(mask: str) -> tuple[bool, float, float]:
        return _candidate_rank(family, {"seed": 70}, {**axes, "Позиции ответа": mask}, history)

    assert score("2") < score("12")
    history[:3] = [{**axes, "Позиции ответа": mask} for mask in ("1", "2", "3")]
    assert score("23") < score("1")
