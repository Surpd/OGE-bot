"""Render comparison-only number and type pickers from the current training registry."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from functools import cache
from itertools import batched
from pathlib import Path

from matplotlib import get_data_path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.bot import adaptive  # noqa: E402
from app.bot.trainings import PART2_TRAININGS, TRAININGS, Training  # noqa: E402

OUT = Path(__file__).with_name("png")
ART = ROOT / "app" / "bot" / "visual_assets" / "bop"
PAPER = "#F8F6EE"
INK = "#18232B"
TEAL = "#174C45"
MUTED = "#4E615B"
RULE = "#C6CEC1"
PALE = "#E9EFE5"
WARM = "#F1E8D5"
COOL = "#E2EBE8"
WHITE = "#FFFDF7"
WIDE = 1200
MARGIN = 54
RIGHT = WIDE - MARGIN
GUTTER = 22


@cache
def font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(Path(get_data_path()) / "fonts" / "ttf" / name), size)


class Panel:
    def __init__(self, picker_art: Path) -> None:
        self.image = Image.new("RGB", (WIDE, 2100), PAPER)
        self.draw = ImageDraw.Draw(self.image)
        self.picker_art = picker_art

    def text(self, value: str, x: float, y: float, size: int, *,
             bold: bool = False, tone: str = INK, anchor: str = "lt") -> None:
        face = font(size, bold)
        box = self.draw.textbbox((x, y), value, font=face, anchor=anchor)
        if box[0] < 0 or box[1] < 0 or box[2] > WIDE or box[3] > self.image.height:
            raise ValueError(f"Text outside the artwork: {value}")
        self.draw.text((x, y), value, font=face, fill=tone, anchor=anchor)

    def label(self, value: str, width: float, size: int, *, bold: bool = False) -> list[str]:
        face = font(size, bold)
        lines: list[str] = []
        current = ""
        for word in value.split():
            joined = f"{current} {word}" if current else word
            if face.getlength(joined) <= width:
                current = joined
                continue
            if not current or face.getlength(word) > width:
                raise ValueError(f"Label exceeds column width: {word}")
            lines.append(current)
            current = word
        if current:
            lines.append(current)
        return lines

    def box(self, x: float, y: float, w: float, h: float, fill: str, radius: int = 12) -> None:
        self.draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill)

    def line(self, x: float, y: float, right: float, *, color: str = RULE, width: int = 2) -> None:
        self.draw.line((x, y, right, y), fill=color, width=width)

    def artwork(self, source: Path, left: int, top: int, width: int, height: int) -> None:
        with Image.open(source) as original:
            layer = original.convert("RGBA")
        bounds = layer.getchannel("A").getbbox()
        if bounds is None:
            raise ValueError(f"Candidate is fully transparent: {source}")
        layer = layer.crop(bounds)
        layer.thumbnail((width, height), Image.Resampling.LANCZOS)
        self.image.paste(layer, (left + width - layer.width, top + height - layer.height), layer)

    def header(self, title: str, subtitle: str, *, artwork: bool = True) -> int:
        self.text("bop Math", MARGIN, 30, 31, bold=True, tone=TEAL)
        self.text(title, MARGIN, 73, 69, bold=True)
        self.text(subtitle, MARGIN, 153, 38, tone=MUTED)
        if artwork:
            self.artwork(self.picker_art, 960, 29, 186, 160)
        self.line(MARGIN, 202, RIGHT, color=TEAL, width=3)
        return 226

    def save(self, slug: str, height: int) -> None:
        if not 0 < height <= self.image.height:
            raise ValueError(f"Invalid height for {slug}: {height}")
        self.image.crop((0, 0, WIDE, height)).save(OUT / f"{slug}.png", optimize=True)


def practice(panel: Panel, y: int, style: str) -> int:
    if style != "open":
        panel.box(MARGIN, y, RIGHT - MARGIN, 104, WARM if style == "groups" else PALE)
    panel.text("Практические задания", MARGIN + 19, y + 17, 38, bold=True)
    panel.text("Общий сюжет", MARGIN + 20, y + 64, 30, tone=MUTED)
    for n in range(1, 6):
        x = 635 + (n - 1) * 106
        if style == "groups":
            panel.box(x - 30, y + 22, 62, 61, WHITE)
        panel.text(str(n), x, y + 25, 52, bold=True, tone=TEAL, anchor="mt")
    if style == "open":
        panel.line(MARGIN, y + 103, RIGHT)
    return y + 128


def row_grid(panel: Panel, entries: Sequence[Training], y: int, *,
             style: str, tail_full: bool = False) -> int:
    width = (RIGHT - MARGIN - GUTTER) / 2
    title_size = 39 if style == "tile" else 41
    for row in batched(entries, 2):
        use_width = RIGHT - MARGIN if tail_full and len(row) == 1 else width
        labels = [panel.label(entry.title, use_width - 102, title_size, bold=style == "tile")
                  for entry in row]
        height = max(76, 30 + 44 * max(map(len, labels)))
        for col, (entry, lines) in enumerate(zip(row, labels, strict=True)):
            x = MARGIN + col * (width + GUTTER)
            if style == "tile":
                panel.box(x, y, use_width, height, PALE if entry.number <= 14 else COOL)
            else:
                panel.line(x, y, x + use_width)
            panel.text(str(entry.number), x + 12, y + (height - 48) / 2, 48,
                       bold=True, tone=TEAL)
            text_y = y + (height - 42 - 44 * (len(lines) - 1)) / 2
            for line in lines:
                panel.text(line, x + 94, text_y, title_size, bold=style == "tile")
                text_y += 44
        y += height + (10 if style == "tile" else 0)
    return y


def group_heading(panel: Panel, title: str, y: int) -> int:
    panel.text(title, MARGIN, y, 39, bold=True, tone=TEAL)
    return y + 53


def first_part(style: str, slug: str, picker_art: Path) -> None:
    panel = Panel(picker_art)
    y = practice(panel, panel.header("Выбери номер", "Первая часть · №1–19"), style)
    if style == "groups":
        algebra, geometry = TRAININGS[:9], TRAININGS[9:]
        y = row_grid(panel, algebra, group_heading(panel, "Алгебра и вероятность", y),
                     style="open", tail_full=True) + 21
        y = row_grid(panel, geometry, group_heading(panel, "Геометрия", y),
                     style="open", tail_full=True)
    else:
        y = row_grid(panel, TRAININGS, y, style=style)
    panel.line(MARGIN, y + 6, RIGHT, color=TEAL)
    panel.save(slug, y + 39)


def written_grid(panel: Panel, y: int, *, columns: int) -> int:
    width = (RIGHT - MARGIN - GUTTER * (columns - 1)) / columns
    stacked = columns == 3
    title_size = 37 if stacked else 41
    for row in batched(PART2_TRAININGS, columns):
        labels = [panel.label(entry.title, width - (23 if stacked else 101), title_size)
                  for entry in row]
        height = max(95, (85 if stacked else 30) + 44 * max(map(len, labels)))
        for col, (entry, lines) in enumerate(zip(row, labels, strict=True)):
            x = MARGIN + col * (width + GUTTER)
            panel.box(x, y, width, height, COOL)
            panel.text(str(entry.number), x + 12, y + (15 if stacked else (height - 48) / 2),
                       48, bold=True, tone=TEAL)
            tx = x + (12 if stacked else 94)
            ty = y + (72 if stacked else (height - 42 - 44 * (len(lines) - 1)) / 2)
            for line in lines:
                panel.text(line, tx, ty, title_size)
                ty += 44
        y += height + 14
    return y


def written(columns: int, slug: str, picker_art: Path) -> None:
    panel = Panel(picker_art)
    header_bottom = panel.header("Выбери номер", "Вторая часть · №20–25")
    y = group_heading(panel, "Развёрнутые решения", header_bottom)
    y = written_grid(panel, y, columns=columns)
    panel.save(slug, y + 27)


def progress(picker_art: Path) -> None:
    panel = Panel(picker_art)
    y = practice(panel, panel.header("Выбери номер", "Прогресс по номерам"), "open")
    y = row_grid(panel, TRAININGS, y, style="open") + 25
    y = written_grid(panel, group_heading(panel, "Письменные задания", y), columns=2)
    panel.save("PN-A", y + 27)


def type_picker(style: str, slug: str, picker_art: Path) -> None:
    panel = Panel(picker_art)
    card = adaptive.picker_card(18)
    entries = card.sections[0].entries
    y = panel.header(card.title, "№18 · Фигуры на клетчатой сетке", artwork=False)
    if style == "head":
        recommendation_y = y
        target_height = 155
        target_fill = PALE
    else:
        recommendation_y = y + 4
        target_height = 98
        target_fill = PAPER
        panel.line(MARGIN, recommendation_y + target_height, RIGHT)
    panel.box(MARGIN, recommendation_y, RIGHT - MARGIN, target_height, target_fill)
    panel.text("Рекомендованный тип", MARGIN + 15, recommendation_y + 16, 31,
               bold=True, tone=TEAL)
    if style == "head":
        panel.text(entries[0].label, MARGIN + 15, recommendation_y + 56, 44, bold=True)
        speech_y = 108
    else:
        speech_y = 55
    panel.text("Я бы пока остался на этом номере.", MARGIN + 15,
               recommendation_y + speech_y, 35, tone=MUTED)
    panel.artwork(ART / "point-left.png", 945, recommendation_y - 1, 200, target_height)
    y += target_height + 24

    wrapped = [panel.label(entry.label, RIGHT - MARGIN - 132, 44) for entry in entries]
    row_height = max(84, max(map(len, wrapped)) * 47 + 28)
    for index, (entry, lines) in enumerate(zip(entries, wrapped, strict=True), 1):
        marked = index == 1 and style == "inline"
        if marked:
            panel.box(MARGIN, y, RIGHT - MARGIN, row_height, PALE)
        else:
            panel.line(MARGIN, y, RIGHT)
        panel.text(entry.key, MARGIN + 15, y + (row_height - 54) / 2, 54, bold=True, tone=TEAL)
        ty = y + (row_height - 44 - 47 * (len(lines) - 1)) / 2
        for label in lines:
            panel.text(label, MARGIN + 97, ty, 44)
            ty += 47
        y += row_height
    panel.line(MARGIN, y, RIGHT)
    panel.text(card.note, MARGIN, y + 21, 34, tone=MUTED)
    panel.save(slug, y + 80)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--picker-art", type=Path, default=ART / "peek-right-horizontal.png")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    assert [item.number for item in TRAININGS] == list(range(6, 20))
    assert [item.number for item in PART2_TRAININGS] == list(range(20, 26))
    for style, slug in (("tile", "N-A"), ("open", "N-B"), ("groups", "N-C")):
        first_part(style, slug, args.picker_art)
    written(3, "W-A", args.picker_art)
    written(2, "W-B", args.picker_art)
    progress(args.picker_art)
    for style, slug in (("head", "T-A"), ("inline", "T-B")):
        type_picker(style, slug, args.picker_art)


if __name__ == "__main__":
    main()
