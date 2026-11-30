from dataclasses import replace
from importlib import import_module
from io import BytesIO
from math import cos, radians, sin
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image, ImageColor, ImageDraw

from app.bot import menu, visual_cards, visual_delivery
from app.bot.bop_history import _decode, _encode, select_result_voice
from app.bot.bop_voice import DeliveryHistory, restore_voice, select_voice, voice_candidates
from app.bot.trainings import TRAININGS
from app.bot.visual_models import VisualMetric
from app.bot.visual_static import prebuilt_path


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("bop_v3_pilot")


async def test_pairs_keep_labels_data_and_keyboard_use_four_prebuilt_cards(pilot):
    for pair, (card, markup) in (await pilot.scenes()).items():
        left, right = pilot.variants(pair, card)
        assert replace(left, voice=None) == replace(right, voice=None) == card
        assert left.voice != right.voice
        assert visual_cards.v3_composition(left) != visual_cards.v3_composition(right)
        assert visual_delivery.card_image_key(left) != visual_delivery.card_image_key(right)
        for variant in (left, right):
            path = prebuilt_path(variant)
            assert (path is not None) == (pair in {"M", "N"})
            png = visual_delivery._card_png(variant)
            if path is not None:
                assert png == path.read_bytes()
            if pair == "M":
                assert "nav:resume" in sum(pilot.gallery.actions(markup), [])
        if pair == "N":
            assert [entry.key for section in card.sections for entry in section.entries] == [
                str(number) for number in range(1, 20)
            ]
            assert [entry.label for section in card.sections[1:] for entry in section.entries] == [
                training.title for training in TRAININGS
            ]
            assert not left.voice.text and not right.voice.text
        elif pair == "P":
            snapshot = pilot.progress_snapshot()
            assert sum(row["correct"] for row in snapshot["families"]) == 9
            assert sum(row["answered_tasks"] for row in snapshot["families"]) == 15
            assert [metric.value for metric in card.metrics] == ["9/15", "60%"]
        elif pair == "H":
            assert (card.breakdown.independent, card.breakdown.assisted,
                    card.breakdown.unsolved, card.breakdown.skipped) == (1, 1, 2, 1)


async def test_silent_variants_use_confirmed_history_and_retry_keeps_visit(pilot):
    scenes = await pilot.scenes()
    menu_card, _ = scenes["M"]
    assert not voice_candidates(replace(menu_card, recommendation_action=""))
    ordinary = replace(menu.main_menu_card(), v3=True)
    assert select_voice(ordinary) == restore_voice("BOP-120", "peek-bottom-up")
    assert select_voice(ordinary).text == "Ну что, погнали?"

    catalog, _ = scenes["N"]
    history = DeliveryHistory()
    pending = history.choose(42, catalog, "callback:retry")
    first = history.choose(42, catalog, "callback:first")
    assert pending == first and not first.text
    history.record(42, catalog, first, "callback:first")
    second = history.choose(42, catalog, "callback:second")
    assert second.asset != first.asset and not second.text
    history.record(42, catalog, second, "callback:second")
    assert history.choose(42, catalog, "callback:retry") == first
    assert history.choose(42, catalog, "callback:first") == first
    assert _decode(_encode(first)) == first
    assert _decode(_encode(None)) is None

    hard, _ = scenes["H"]
    original = select_result_voice(hard, ())
    reopened = replace(hard, result_id=f"{uuid4()}:final")
    assert select_result_voice(reopened, (original,)) != original
    assert _decode(_encode(original)) == original
    silent = voice_candidates(replace(hard, voice_facts=(), recommendation_action=""))
    assert {line.asset for line in silent if not line.text} == {"tablet-focused", "thinking"}


@pytest.mark.parametrize("outcomes, colors", [
    (((5, "arc"), (0, "bad")), ["arc"] * 5),
    (((1, "arc"), (1, "other_correct"), (2, "bad"), (1, "skipped_segment")),
     ["arc", "other_correct", "bad", "bad", "skipped_segment"]),
])
def test_result_arc_has_one_task_per_mark_and_distinct_skip(outcomes, colors):
    canvas = visual_cards._Canvas(v3=True)
    visual_cards._v3_score(canvas, 20, sum(count for count, _ in outcomes[:2]), 5,
                           "Решено верно", outcomes)
    rgb = canvas.image.getpixel
    # Sample the centre of each mark from the actual raster and its separating gaps.
    for index, color in enumerate(colors):
        angle = radians(198 + index * 36)
        x = round((93.5 + 72 * cos(angle)) * 3)
        y = round((97.5 + 72 * sin(angle)) * 3)
        assert rgb((x, y)) == ImageColor.getrgb(canvas.palette[color])
    for index in range(1, 5):
        angle = radians(180 + index * 36)
        x = round((93.5 + 72 * cos(angle)) * 3)
        y = round((97.5 + 72 * sin(angle)) * 3)
        assert rgb((x, y)) == ImageColor.getrgb(canvas.palette["paper"])


def test_progress_arc_changes_fill_at_the_exact_share():
    canvas = visual_cards._Canvas(v3=True)
    visual_cards._v3_score(canvas, 20, 9, 15, "Верно")
    boundary = 180 + 180 * 9 / 15
    for angle, color in ((boundary - 2, "arc"), (boundary + 2, "line")):
        x = round((93.5 + 72 * cos(radians(angle))) * 3)
        y = round((97.5 + 72 * sin(radians(angle))) * 3)
        assert canvas.image.getpixel((x, y)) == ImageColor.getrgb(canvas.palette[color])


async def test_bop_dialogue_and_long_content_fit_inside_round_card(pilot, monkeypatch):
    artwork = []
    bubbles = []
    portrait = visual_cards._v3_portrait
    rectangle = visual_cards._Canvas.rect

    def track_portrait(*args, **kwargs):
        left, top, width, height = portrait(*args, **kwargs)
        artwork.append((left, top, left + width, top + height))
        return left, top, width, height

    def track_bubble(canvas, box, fill, radius=0, **kwargs):
        if fill == "paper" and kwargs.get("outline"):
            bubbles.append(box)
        return rectangle(canvas, box, fill, radius, **kwargs)

    monkeypatch.setattr(visual_cards, "_v3_portrait", track_portrait)
    monkeypatch.setattr(visual_cards._Canvas, "rect", track_bubble)
    scenes = await pilot.scenes()
    progress, _ = scenes["P"]
    dense = replace(pilot.variants("P", progress)[0], metrics=(
        *progress.metrics, VisualMetric("12", "Новых самостоятельных решений по этому номеру"),
    ))
    menu_card = pilot.variants("M", scenes["M"][0])[1]
    long_menu = replace(menu_card, title="Продолжение самостоятельной тренировки по математике",
                        voice=replace(menu_card.voice, text="Продолжим с того места, где мы "
                                      "остановились в прошлый раз. Этот результат уже сохранён."))
    variants = [card for pair, (base, _) in scenes.items() for card in pilot.variants(pair, base)]
    for card in [*variants, dense, long_menu]:
        artwork.clear()
        bubbles.clear()
        with Image.open(BytesIO(visual_cards.render_card(card))) as png:
            mask = Image.new("L", png.size)
            ImageDraw.Draw(mask).rounded_rectangle(
                (24, 24, png.width - 25, png.height - 25), radius=60, fill=255,
            )
            assert len(artwork) == 1
            assert len(bubbles) == int(bool(card.voice.text))
            for box in artwork + bubbles:
                pixel_box = tuple(round(v * 3) for v in box)
                assert mask.crop(pixel_box).getextrema() == (255, 255)
            if bubbles:
                left, top, right, bottom = artwork[0]
                bx, by, end_x, end_y = bubbles[0]
                assert min(right, end_x) <= max(left, bx) or min(bottom, end_y) <= max(top, by)
