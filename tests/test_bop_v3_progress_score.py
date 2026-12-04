from io import BytesIO
from math import cos, radians, sin

import pytest
from PIL import Image, ImageColor

from app.bot.bop_v3.layout import Layout, render
from app.bot.bop_v3.raster import Canvas, font, px
from app.bot.bop_v3.scene import Bands, ProgressSummary, Score, project
from app.bot.bop_v3.tokens import PALETTE, ScoreArc
from app.bot.progress import _number_card, render_progress
from app.persistence.training_insights import summarize


@pytest.mark.parametrize(("correct", "total"), [
    (0, 5), (1, 1), (3, 5), (9, 10), (10, 12), (99, 100), (100, 100), (999, 1200),
    (28127, 37501), (1, 1200), (600, 1200), (1000012223334445, 7200000000000000),
])
def test_score_keeps_the_ink_centered_and_clear_of_the_arc(monkeypatch, correct, total):
    geometry = ScoreArc(186)
    x, y, width = 20, 10, 204
    center_x, center_y = px(x + width / 2), px(y + geometry.radius)
    canvas = Canvas(250)
    canvas.arc(x + (width - geometry.diameter) / 2, y, geometry, correct / total)
    track = canvas.image.copy()
    positions = {}
    original = Canvas.text

    def paint(self, left, baseline, value, size, weight, tone, display):
        if value in {str(correct), f"из {total}"}:
            xy = (px(left), px(baseline))
            bbox = font(display, px(size), weight).getbbox(value, anchor="ls")
            positions[value] = (xy[0] + bbox[0], xy[1] + bbox[1],
                                xy[0] + bbox[2], xy[1] + bbox[3], xy[1], size)
        original(self, left, baseline, value, size, weight, tone, display)

    monkeypatch.setattr(Canvas, "text", paint)
    layout = Layout()
    layout.highlight(Score(correct, total, "Верно из задач с ответом"), x, y, width, arc=geometry)
    for draw in layout.commands:
        draw(canvas)
    numerator, denominator = positions[str(correct)], positions[f"из {total}"]
    assert numerator[5] > denominator[5]
    left = min(numerator[0], denominator[0])
    right = max(numerator[2], denominator[2])
    assert abs((left + right) / 2 - center_x) < 3
    if numerator[3] < center_y:
        assert numerator[4] == denominator[4]
    else:
        assert min(numerator[1], denominator[1]) > center_y
    colors = {ImageColor.getrgb(PALETTE[token]) for token in ("accent", "line")}
    for box in (numerator, denominator):
        assert not colors.intersection(track.crop(box[:4]).get_flattened_data())


@pytest.mark.parametrize("portion", [0, .01, .5, .99, 1])
def test_arc_uses_the_same_circle_for_track_and_precise_accepted_share(portion):
    arc = ScoreArc(186)
    x, y = 20, 10
    canvas = Canvas(125)
    canvas.arc(x, y, arc, portion)
    radius = arc.radius - arc.stroke / 2
    for step in (0.004, .02, .25, .48, .52, .75, .98, .996):
        angle = radians(180 + 180 * step)
        point = (px(x + arc.radius + radius * cos(angle)),
                 px(y + arc.radius + radius * sin(angle)))
        assert canvas.image.getpixel(point) == ImageColor.getrgb(
            PALETTE["accent" if step < portion else "line"],
        )


def test_progress_without_answers_has_no_arc_and_no_zero_ratio(monkeypatch):
    canvas = Canvas(150)
    rendered = []
    monkeypatch.setattr(Canvas, "arc", lambda *_: pytest.fail("No answers have no arc"))
    monkeypatch.setattr(Canvas, "text", lambda _, x, y, value, *args: rendered.append(value))
    layout = Layout()
    layout.highlight(Score(0, 0, "Верно из задач с ответом"), 20, 10, 204, arc=ScoreArc(186))
    for draw in layout.commands:
        draw(canvas)
    assert rendered == ["—", "Пока нет ответов"]
    assert "Пока нет задач с ответом." in render_progress(summarize([]), "number:10")


def test_number_view_groups_unanswered_outcomes_and_keeps_correct_axes_separate():
    def row(outcome, *attempts):
        return {"number": 10, "family_id": "OGE10-F005-TREE", "outcome": outcome,
                "attempt_records": list(attempts)}

    initial_error = {"attempt_no": 1, "is_correct": False}
    data = summarize([
        row("solved", {"attempt_no": 1, "is_correct": True, "used_hint": True}),
        row("solved", initial_error, {"attempt_no": 2, "is_correct": True, "used_hint": False}),
        row("solved", {"attempt_no": 3, "is_correct": True, "used_hint": False}),
        row("solved"), row("failed"), row("skipped", initial_error),
        row("solution_viewed", initial_error), row("skipped"), row("solution_viewed"),
        row("issued"), row("unknown"),
    ])
    data["independent_count"] = 0
    card = _number_card(data, 10)
    scene = project(card)
    summary = next(block for block in scene.blocks if isinstance(block, ProgressSummary))
    assert (summary.score.correct, summary.score.total) == (4, 7)
    assert summary.independent is not None and summary.independent.value == "0"
    assert card.note == (
        "Выдано: 11\nБез ответа · Пропущено: 1 · С разбором: 1 · В работе: 1 · "
        "Без сведений о статусе: 1"
    )
    attempts, assistance = (block for block in scene.blocks if isinstance(block, Bands))
    assert [count for _, count, _ in attempts.values] == [1, 1, 1, 1]
    assert [count for _, count, _ in assistance.values] == [2, 1, 1]
    body = render_progress(data, "number:10")
    assert card.note in body and "Решено правильно: 4 из 7" in body
    assert "Новых задач решено самостоятельно: 0" in body
    assert "С другой попытки: 1" in body and "Попытка неизвестна: 1" in body
    with Image.open(BytesIO(render(scene))) as png:
        assert png.width == 1000
