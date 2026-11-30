"""Render paired composition sketches against the same copy, content and Bop sprite."""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.bot.visual_cards import _font as card_font

ROOT = Path(__file__).resolve().parents[1]
POSES = ROOT / "app/bot/visual_assets/bop"
OUTPUT = ROOT / "reports/bop-student-gallery/compositions/comparisons.png"

CASES = (
    ("Меню", "bop Math", "Выбери, чем заняться",
     ("Тренировки", "Мой прогресс", "Настройки"), "peek-bottom-up",
     "Персонаж под заголовком", "Персонаж у правого края", "hero", 0, "rail", 1),
    ("Номера", "Выбор номера", "Первая часть · №1–19",
     ("№1–5 Практические задания", "№6–14 Алгебра и вероятность", "№15–19 Геометрия"),
     "peek-right-down",
     "Сгруппированный указатель", "Длинный указатель", "header", 2, "header", 1),
    ("Сюжеты", "Задания №1–5", "Выбери сюжет",
     ("Квартиры", "Тарифы", "Планы участка", "Маршруты"), "peek-right-horizontal",
     "Список во всю ширину", "Сюжеты в сетке", "header", 1, "header", 2),
    ("Типы и персональный выбор", "Графики функций", "Выбери математический тип",
     ("Линейная функция", "График квадратичной функции",
      "Соответствие между графиками и формулами"),
     "peek-right-down", "Строки во всю ширину", "Персонаж справа от списка",
     "header", 1, "rail", 1),
    ("Результат", "Итог тренировки", "Пять заданий",
     ("3 Самостоятельно", "1 С помощью", "1 Без решения"), "tablet-focused",
     "Сопоставимые показатели", "Вертикальный отчёт", "header", 3, "header", 1),
    ("Общий прогресс", "Мой прогресс", "Тренировки · №1–25",
     ("12 Решено самостоятельно", "5 С помощью", "3 В работе", "60% Самостоятельно"),
     "tablet-focused", "Показатели в двух колонках", "Сводка рядом с персонажем",
     "header", 2, "rail", 1),
    ("Детализация номера и типов", "№11 · Прогресс", "Графики функций",
     ("Линейная функция · 2/3", "График квадратичной функции · 1/3",
      "Соответствие между графиками и формулами · 0/3"),
     "tablet-focused", "Типы во всю ширину", "Типы в двух колонках", "header", 1, "header", 2),
    ("История и ошибки", "История и ошибки", "Последние задания",
     ("№1–5 Тарифы · 28.11 · Решено", "№11 Линейная функция · 27.11 · С помощью",
      "№16 Окружность · 26.11 · Без решения"),
     "thinking", "Хронологический список", "Записи в сетке", "header", 1, "header", 2),
)

INK = "#222526"
MUTED = "#515a53"
SURFACE = "#faf4e8"
GREEN = "#e6ede1"
ORANGE = "#ffc04c"


@lru_cache(maxsize=12)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return card_font(size, bold).font_variant(size=size)


def wrap(text: str, width: int) -> list[str]:
    body = font(17)
    lines = [""]
    for word in text.split():
        next_line = " ".join((lines[-1], word)).strip()
        if lines[-1] and body.getlength(next_line) > width:
            lines.append(word)
        else:
            lines[-1] = next_line
    return lines


def sketch(
    title: str, subtitle: str, entries: tuple[str, ...], pose: str, layout: str, columns: int,
) -> Image.Image:
    if layout == "hero":
        content_width, header = 494, 192
    elif layout == "rail":
        content_width, header = 344, 122
    else:
        content_width, header = 494, 92
    column_width = (content_width - 6 * max(0, columns - 1)) // max(1, columns)
    rows = [
        [wrap(entry, column_width - 22) for entry in entries[index:index + columns]]
        for index in range(0, len(entries), columns)
    ] if columns else []
    heights = [max(map(len, row)) * 22 + 12 for row in rows]
    canvas = Image.new("RGBA", (530, header + sum(heights) + 6 * len(rows) + 12), SURFACE)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((18, 13, 48, 17), fill=ORANGE)
    draw.text((18, 25), title, fill=INK, font=font(27, True))
    draw.text((18, 58), subtitle, fill=MUTED, font=font(16))
    with Image.open(POSES / (pose + ".png")) as original:
        sprite = original.copy()
    sprite.thumbnail((156, 131) if layout != "header" else (135, 88), Image.Resampling.LANCZOS)
    x = canvas.width - sprite.width - (0 if pose.startswith("peek-right") else 12)
    y = canvas.height - sprite.height if layout in {"hero", "rail"} else header - sprite.height - 4
    if layout == "hero":
        x = (canvas.width - sprite.width) // 2
    canvas.alpha_composite(sprite, (x, y))
    y = header
    for row, height in zip(rows, heights, strict=True):
        for index, lines in enumerate(row):
            x = 18 + index * (column_width + 6)
            draw.rounded_rectangle((x, y, x + column_width, y + height), radius=5, fill=GREEN)
            for line_number, line in enumerate(lines):
                draw.text((x + 11, y + 5 + line_number * 22), line, fill=INK, font=font(17))
        y += height + 6
    return canvas


def main() -> None:
    pairs = []
    for family, title, subtitle, entries, pose, label_a, label_b, a, cols_a, b, cols_b in CASES:
        shown_entries = () if a == "hero" else entries
        left = sketch(title, subtitle, shown_entries, pose, a, cols_a)
        right = sketch(title, subtitle, shown_entries, pose, b, cols_b)
        pairs.append((family, label_a, label_b, left, right))
    height = 66 + sum(max(left.height, right.height) + 86 for _, _, _, left, right in pairs)
    sheet = Image.new("RGB", (1120, height), "#f4efe2")
    draw = ImageDraw.Draw(sheet)
    draw.text((24, 18), "bop Math · сравнение композиций", fill=INK, font=font(28, True))
    y = 64
    for family, label_a, label_b, left, right in pairs:
        draw.text((24, y), family, fill=INK, font=font(22, True))
        for x, card, label in ((24, left, label_a), (566, right, label_b)):
            draw.text((x, y + 29), label, fill=MUTED, font=font(16))
            sheet.paste(card, (x, y + 54), card)
        y += max(left.height, right.height) + 86
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUTPUT, optimize=True)


if __name__ == "__main__":
    main()
