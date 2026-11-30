from dataclasses import replace
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from app.bot import menu
from app.bot.bop_voice import restore_voice
from app.bot.visual_cards import CardLayoutError, _Canvas, _font, render_card
from app.bot.visual_models import (
    VisualBreakdown,
    VisualCard,
    VisualEntry,
    VisualMetric,
    VisualPractice,
    VisualSection,
)
from app.bot.visual_static import WELCOME_COVER


def _png(card: VisualCard) -> Image.Image:
    data = render_card(card)
    with Image.open(BytesIO(data)) as image:
        assert image.format == "PNG"
        assert image.mode == "RGB"
        assert image.width == 1200
        assert image.height <= 2700
        assert len(data) < 10 * 1024 * 1024
        return image.copy()


@pytest.fixture
def transcript(monkeypatch):
    entries = []
    original = _Canvas.text

    def record(canvas, x, y, text, size, **kwargs):
        entries.append((x, y, text))
        original(canvas, x, y, text, size, **kwargs)

    monkeypatch.setattr(_Canvas, "text", record)
    return entries


def test_welcome_matches_brand_and_hero_palette():
    card = VisualCard("welcome", "Математика для ОГЭ", "Тренажёр первой части")
    data = render_card(card)
    assert data == WELCOME_COVER.read_bytes()
    with Image.open(BytesIO(data)) as image:
        assert image.format == "PNG"
        assert image.mode == "RGB"
        assert image.size == (640, 360)


def test_main_menu_speech_bubble_starts_below_the_title_and_subtitle(monkeypatch, transcript):
    bubble_bounds = []
    original_rect = _Canvas.rect

    def record_bubble(canvas, box, fill, radius=0, *, outline=None):
        if fill == "warm":
            bubble_bounds.append(box)
        original_rect(canvas, box, fill, radius, outline=outline)

    monkeypatch.setattr(_Canvas, "rect", record_bubble)
    card = menu.main_menu_card()
    rendered = _png(card)

    assert len(bubble_bounds) == 1
    bubble_left, bubble_top, bubble_right, bubble_bottom = bubble_bounds[0]
    draw = ImageDraw.Draw(Image.new("RGB", rendered.size))
    title_boxes = []
    for x, y, text in transcript:
        if text not in {card.title, card.subtitle}:
            continue
        size, bold = (25, True) if text == card.title else (14, False)
        font = _font(size, bold)
        ascent, _ = font.getmetrics()
        position = (round(x * 3), round(y * 3) + int(ascent * 0.82))
        left, top, right, bottom = draw.textbbox(position, text, font=font, anchor="ls")
        title_boxes.append((left / 3, top / 3, right / 3, bottom / 3))

    assert len(title_boxes) == 2
    assert all(right <= bubble_left or bubble_right <= left or
               bottom <= bubble_top or bubble_bottom <= top
               for left, top, right, bottom in title_boxes)


def test_number_tiles_fit_complete_geometry_names_in_approved_columns(transcript):
    card = VisualCard("numbers", "Выбери номер", "Первая часть · №1–19", sections=(
        VisualSection("Практические задачи", tuple(VisualEntry(str(n)) for n in range(1, 6)),
                      layout="practical"),
        VisualSection("Алгебра и вероятность", (VisualEntry("Вычисления", key="6"),),
                      layout="tiles"),
        VisualSection("Геометрия", (
            VisualEntry("Четырёхугольники", key="17"),
            VisualEntry("Фигуры на клетчатой сетке", key="18"),
            VisualEntry("Геометрические утверждения", key="19"),
        ), layout="tiles"),
    ))
    image = _png(card)

    positions = {text: (x, y) for x, y, text in transcript}
    assert {str(n) for n in range(1, 6)} <= positions.keys()
    assert positions["Четырёхугольники"][0] > positions["Вычисления"][0] + 180
    right_label = next((x, y) for x, y, text in transcript if text.startswith("Фигуры"))
    assert positions["Четырёхугольники"][0] == right_label[0]
    assert positions["Геометрические"][1] > right_label[1]
    assert {"Геометрические", "утверждения"} <= positions.keys()
    assert image.height < 1100


def test_silent_checkpoint_and_empty_progress_render_a_character(transcript):
    checkpoint = VisualCard(
        "training_result", "Промежуточный итог", "Задания 1–5",
        breakdown=VisualBreakdown(1, 0, 2, 2), result_id="example:block:5",
    )
    empty = VisualCard("number_progress", "№19 · Прогресс", note="Пока нет данных")
    for card in (checkpoint, empty):
        with_bop = _png(card)
        technical_reserve = _png(replace(card, pose=""))
        assert (with_bop.size, with_bop.tobytes()) != (
            technical_reserve.size, technical_reserve.tobytes(),
        )



def test_all_six_story_descriptions_and_long_type_rows_render(transcript):
    stories = (
        ("Шины", "TYRES", "Размеры колёс"), ("Бумага", "PAPER", "Форматы листов"),
        ("Печи", "STOVE", "Размеры и цены"), ("Тарифы", "TARIFF", "Минуты и оплата"),
        ("Участки", "GARDEN", "План участка"), ("Квартиры", "FLAT", "План квартиры"),
    )
    _png(VisualCard("stories", "Выбери сюжет", "Практические задачи · №5", sections=(
        VisualSection("", tuple(VisualEntry(name, icon=icon) for name, icon, _ in stories),
                      layout="tiles"),
    )))
    painted = " ".join(text for _, _, text in transcript)
    for name, _, description in stories:
        assert f"{name} {description}" in painted

    transcript.clear()
    title = "Нахождение площади поверхности и объёма прямоугольного параллелепипеда"
    _png(VisualCard("types", "Выбери тип", "№15", sections=(VisualSection("", (
        VisualEntry(title, key="12", detail="Закрепление · 2/3", value="100/149 верно"),
    )),)))
    assert title in " ".join(text for _, _, text in transcript)
    assert "Закрепление · 2/3" in {text for _, _, text in transcript}
    assert "100/149 верно" in " ".join(text for _, _, text in transcript)


def test_progress_shows_three_unequal_metric_columns_and_a_diagnostic(transcript):
    card = VisualCard("number_progress", "№6 · Прогресс", "Вычисления", metrics=(
        VisualMetric("1313 из 1818", "Решено верно"), VisualMetric("72%", "Успешность"),
        VisualMetric("710", "Новых самостоятельно", "good"),
    ), note="Выдано: 2000 · Пропущено: 182", hint="Вычитание обыкновенных дробей")
    image = _png(card)

    painted = " ".join(text for _, _, text in transcript)
    assert "1313 из 1818" in painted
    assert "Новых самостоятельно" in painted
    assert "Вычитание обыкновенных дробей" in painted
    assert image.getpixel((25 * 3, (image.height // 3 - 25) * 3)) == (248, 232, 200)


def test_result_legend_preserves_distinct_outcomes_and_layout_is_bounded(transcript):
    entries = tuple(VisualEntry(label, key=f"№{i}", tone=tone, icon=icon)
                    for i, (label, tone, icon) in enumerate((
                        ("Самостоятельно", "good", "independent"),
                        ("Со второй попытки", "good", "retry"),
                        ("С подсказкой", "good", "hint"),
                        ("Верно", "good", "correct"),
                        ("Неверно", "bad", "wrong"),
                        ("Пропущено", "muted", "skipped"),
                        ("Открыт разбор", "muted", "solution"),
                        ("Не завершено", "muted", "pending"),
                    ), 1))
    card = VisualCard("training_result", "Итог тренировки", sections=(
        VisualSection("По заданиям", entries, "outcomes"),
    ))
    _png(card)
    painted = {text for _, _, text in transcript}
    assert {entry.label for entry in entries} <= painted
    assert {entry.key for entry in entries} <= painted

    with pytest.raises(CardLayoutError, match="exceeds"):
        render_card(VisualCard("types", "Типы", sections=(
            VisualSection("", (VisualEntry("Уравнение"),) * 100),
        )))


@pytest.mark.parametrize(("title", "breakdown", "practice", "recommendation", "colors"), (
    ("Промежуточный итог", VisualBreakdown(3, 2, 0, 0),
     (VisualPractice("Медиана к гипотенузе по клеткам", 2, 3),), "",
     ((120, (37, 96, 67)), (310, (135, 165, 131)))),
    ("Промежуточный итог", VisualBreakdown(3, 0, 2, 0), (), "",
     ((120, (37, 96, 67)), (310, (144, 61, 52)))),
    ("Итог тренировки", VisualBreakdown(1, 0, 3, 1),
     (VisualPractice("Какой корень принадлежит отрезку", 1, 3),), "№19 · Прямые и углы",
     ((50, (37, 96, 67)), (180, (144, 61, 52)), (345, (128, 145, 138)))),
), ids=("checkpoint-practice", "checkpoint-no-change", "final-recommendation"))
def test_aggregate_summary_examples_at_mobile_widths(
    transcript, title, breakdown, practice, recommendation, colors,
):
    sections = ((VisualSection("Что повторить", (VisualEntry(recommendation),)),)
                if recommendation else ())
    card = VisualCard("training_result", title, "5 заданий", sections=sections,
                      breakdown=breakdown, practice=practice)
    image = _png(card)

    positions = {text: (x, y) for x, y, text in transcript}
    label_x, label_y = positions["Решено верно"]
    assert label_x == positions[str(breakdown.independent + breakdown.assisted)][0]
    assert positions["/ 5"][0] > label_x
    assert positions["/ 5"][1] < label_y
    assert f"{breakdown.independent} · Самостоятельно" in positions
    assert f"{breakdown.skipped} · Пропущено" in positions
    assert f"{breakdown.assisted} · Другие верные" in positions
    assert "По заданиям" not in positions
    assert ("Изменения по типам" in positions) == bool(practice)
    assert ("Что повторить" in positions) == bool(recommendation)
    assert not {"Продолжить", "Мой прогресс", "В меню"} & positions.keys()
    painted = " ".join(text for _, _, text in transcript)

    for display_width in (360, 390, 430):
        ratio = display_width / 400
        display_height = round(image.height * display_width / image.width)
        display = image.resize((display_width, display_height), Image.Resampling.LANCZOS)
        assert display.height < 500
        for logical_x, color in colors:
            bar_y = positions[f"{breakdown.independent} · Самостоятельно"][1] - 14
            pixel = display.getpixel((round(logical_x * ratio), round(bar_y * ratio)))
            assert all(abs(actual - expected) < 6
                       for actual, expected in zip(pixel, color, strict=True))
        if practice:
            skill = practice[0]
            assert skill.status in painted
            count_x, count_y = positions[f"{skill.count}/{skill.target}"]
            assert skill.label in painted
            assert any(y == count_y and x < count_x and skill.label.startswith(text)
                       for x, y, text in transcript)


@pytest.mark.parametrize("breakdown", (
    VisualBreakdown(5, 0, 0, 0),
    VisualBreakdown(0, 0, 5, 0),
    VisualBreakdown(0, 0, 0, 0),
    VisualBreakdown(3, 0, 1, 0),
    VisualBreakdown(30, 20, 13, 2),
    VisualBreakdown(5, 7, 6, 1),
), ids=("perfect", "no-correct", "ended-before-issuance", "ended-early", "long", "first-part"))
def test_aggregate_only_summary_never_infers_an_outcome_order(transcript, breakdown):
    _png(VisualCard("training_result", "Итог тренировки", breakdown=breakdown))

    painted = {text for _, _, text in transcript}
    assert f"/ {breakdown.total}" in painted
    assert str(breakdown.independent + breakdown.assisted) in painted
    assert all(f"{count} · {label}" in painted for count, label in (
        (breakdown.independent, "Самостоятельно"), (breakdown.assisted, "Другие верные"),
        (breakdown.unsolved, "Не решено"), (breakdown.skipped, "Пропущено"),
    ))
    assert not {"По заданиям", "№1", "Изменения по типам"} & painted


def test_practice_marks_only_a_confirmed_type_as_finished(transcript):
    card = VisualCard("training_result", "Итог тренировки", breakdown=VisualBreakdown(1, 0, 0, 0),
                      practice=(VisualPractice("Корни уравнения", 3, 3, confirmed=True),))
    _png(card)

    assert "Тип закреплён" in {text for _, _, text in transcript}
    assert all("Ещё 0" not in text for _, _, text in transcript)

@pytest.mark.parametrize(("phrase", "pose"), (
    ("BOP-236", "arms-crossed-confident"), ("BOP-026", "tablet-focused"),
    ("BOP-001", "victory-fist"), ("BOP-031", "coffee-left"),
))
def test_speech_wraps_without_covering_the_score_or_adding_a_row(transcript, phrase, pose):
    base = VisualCard("training_result", "Итог", breakdown=VisualBreakdown(5, 0, 0, 0))
    plain = _png(base)
    label_x, label_y = next((x, y) for x, y, t in transcript if t == "Решено верно")
    transcript.clear()
    speaker = restore_voice(phrase, pose)
    assert speaker is not None
    image = _png(replace(base, voice=speaker))
    painted = " ".join(text for _, _, text in transcript)
    assert speaker.text in painted
    label_box = (int(label_x * 3), int(label_y * 3), int((label_x + 118) * 3),
                 int((label_y + 18) * 3))
    assert image.crop(label_box).tobytes() == plain.crop(label_box).tobytes()
    assert image.height - plain.height <= 38 * 3


def test_journal_aligns_long_topics_and_keeps_status_dates_and_row_numbers(transcript):
    card = VisualCard(
        "progress_journal", "История и ошибки",
        sections=(VisualSection("", (
            VisualEntry(
                "Площадь составного четырёхугольника с дополнительными построениями",
                key="№18", detail="30.11.2026", value="Верно со второй попытки",
                tone="good", icon="had_error", index="9",
            ),
            VisualEntry(
                "Квадратные уравнения с ограничением на допустимые значения переменной",
                key="№20", detail="29.11.2026", value="Проверено · повтор", index="10",
            ),
        ), "journal"),),
    )
    rendered = _png(card)
    positions = {line: (x, y) for x, y, line in transcript}
    assert positions["9"][0] == positions["10"][0]
    assert positions["№18 · 30.11.2026"][0] == positions["№20 · 29.11.2026"][0]
    assert "Была ошибка" in " ".join(line for _, _, line in transcript)
    assert "Проверено · повтор" in " ".join(line for _, _, line in transcript)
    assert rendered.height < 960
