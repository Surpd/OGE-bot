import json
from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageChops

from app.bot.mixed_training import _is_correct
from app.math.inequalities import (
    LEGACY_GENERATOR_VERSION,
    PRACTICE_GENERATOR_VERSION,
    generate,
    render_option_sheet_snapshot_png,
)
from app.mini_app_math import (
    materials_meta,
    math_text,
    prompt_text,
    saved_materials,
    solve_presentation,
)
from app.persistence.image_retention import compact_snapshot


def test_math_presentation_keeps_known_notation_and_explicit_math() -> None:
    text = r"Вычислите 2/3. Затем найдите √16, если \(x^2 = 4\)."
    formatted = math_text(text, {"family_id": "OGE06-F001-ADD"})

    assert r"\(\frac{2}{3}\)" in formatted
    assert r"\(\sqrt{16}\)" in formatted
    assert r"\(x^2 = 4\)" in formatted


def test_math_presentation_uses_the_same_font_for_points_and_signed_decimals() -> None:
    source = "Точки A, B, C и D. Координаты: −0,335; 0,649; −0,714; 0,152."
    assert math_text(source, {"family_id": "OGE07-N03"}) == (
        r"Точки \(A\), \(B\), \(C\) и \(D\). Координаты: "
        r"\(-0{,}335\); \(0{,}649\); \(-0{,}714\); \(0{,}152\)."
    )
    saved = {"family_id": "OGE07-C03", "generator_version": "0.4.0", "hints": ["49 < n < 64."]}
    assert math_text(saved["hints"][0], saved) == r"\(49 \leq n \leq 64\)."
    assert saved["hints"] == ["49 < n < 64."]


def test_calculation_prompt_gives_a_standalone_fraction_display_style() -> None:
    snapshot = {"family_id": "OGE08-X", "condition": "Вычислите: √16/2"}
    result = solve_presentation(8, snapshot, "/materials")

    assert result["display_prompt"] == "Вычислите:\n" + r"\[\frac{\sqrt{16}}{2}\]"


def test_inequality_options_leave_the_original_order_and_key_untouched() -> None:
    snapshot = generate("OGE13-Q07", 13, PRACTICE_GENERATOR_VERSION).to_snapshot()
    before = json.dumps(snapshot)
    result = solve_presentation(13, snapshot, "/materials")

    assert result["number_title"] == "Неравенства"
    assert result["display_prompt"].startswith(r"Решите неравенство." + "\n" + r"\[")
    assert [option["value"] for option in result["answer_options"]] == ["1", "2", "3", "4"]
    assert [option["text"] for option in result["answer_options"]] == [
        math_text(value, snapshot) if value != "∅" else r"\(\varnothing\)"
        for value in snapshot["option_texts"]
    ]
    assert all(
        option["text"].startswith(r"\(") and option["text"].endswith(r"\)")
        for option in result["answer_options"]
    )
    assert set(result["answer_options"][0]) == {"value", "text"}
    assert "1. " in prompt_text(13, snapshot)
    for option in result["answer_options"]:
        expected = option["value"] == snapshot["correct_answer"]
        assert _is_correct(13, snapshot, option["value"]) is expected
    assert json.dumps(snapshot) == before


def test_graph_panels_preserve_legacy_material_and_order() -> None:
    snapshot = generate("OGE13-L02", 13, LEGACY_GENERATOR_VERSION).to_snapshot()
    result = solve_presentation(13, snapshot, "/materials")
    assert [option["image"] for option in result["answer_options"]] == [
        f"/materials/{index}" for index in range(1, 5)
    ]

    owner = uuid4()
    _, materials = saved_materials(13, json.dumps(snapshot), owner)
    _, compacted_materials = saved_materials(13, json.dumps(compact_snapshot(snapshot)), owner)
    assert compacted_materials == materials
    assert len(materials) == 5
    assert materials_meta(13, snapshot, 1) == materials_meta(13, snapshot, len(materials))
    assert materials[0] == render_option_sheet_snapshot_png(snapshot)
    readable = render_option_sheet_snapshot_png(snapshot, mobile=True, legible_labels=True)
    with Image.open(BytesIO(readable)) as sheet:
        for index, panel_bytes in enumerate(materials[1:]):
            with Image.open(BytesIO(panel_bytes)) as panel:
                top = index * 250
                row = sheet.crop((86, top, 1195, top + 250))
                panel_ink = ImageChops.difference(panel, Image.new("RGB", panel.size, "white"))
                row_ink = ImageChops.difference(row, Image.new("RGB", row.size, "white"))
                assert panel.height < row.height
                assert ImageChops.difference(
                    panel_ink.crop(panel_ink.getbbox()), row_ink.crop(row_ink.getbbox())
                ).getbbox() is None


def test_statement_options_contain_only_public_text() -> None:
    snapshot = {
        "family_id": "OGE19-X",
        "answer_policy_id": "oge19.answer-true-statements",
        "condition": "Какие утверждения верны?\n\n1. Первое\n2. Второе\n3. Третье",
        "statements": [
            {"statement": "Первое", "is_true": False},
            {"statement": "Второе", "is_true": True},
            {"statement": "Третье", "is_true": False},
        ],
    }
    result = solve_presentation(19, snapshot, "/materials")

    assert result["display_prompt"] == "Какие утверждения верны?"
    assert result["multiple"] is True
    assert result["answer_options"] == [
        {"text": "Первое", "value": "1"},
        {"text": "Второе", "value": "2"},
        {"text": "Третье", "value": "3"},
    ]


def test_trial_angle_display_keeps_degrees_attached_to_the_value():
    from app.math.oge17_candidates import VERSION
    from app.mini_app_math import math_text

    text = "Угол равен 36°. Половина другого угла равна 42,5°."
    snapshot = {"family_id": "OGE17-R05", "generator_version": VERSION}
    rendered = math_text(text, snapshot)
    assert r"\(36^\circ\)." in rendered
    assert r"\(42{,}5^\circ\)." in rendered
    assert "°" not in rendered
    legacy_text = math_text(text, {**snapshot, "generator_version": "oge17-quadrilaterals-3"})
    assert r"\(36\)°." in legacy_text
