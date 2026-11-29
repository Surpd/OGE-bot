"""Offline Pillow renderer for the bop Math cards shown above Telegram keyboards."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from itertools import batched
from math import ceil
from pathlib import Path

from matplotlib import get_data_path
from PIL import Image, ImageDraw, ImageFont

from app.bot.visual_models import (
    VisualBreakdown,
    VisualCard,
    VisualEntry,
    VisualMetric,
    VisualPractice,
    VisualSection,
)
from app.bot.visual_static import WELCOME_COVER

_WIDTH = 400
_SCALE = 3
_PAD = 16
_RIGHT = _WIDTH - _PAD
_CONTENT = _RIGHT - _PAD
_MAX_HEIGHT = 900
_MAX_FIELD_LENGTH = 1200
_PROGRESS_SCREENS = {"progress_numbers", "progress_journal", "number_progress"}
_PALETTE = {
    "paper": "#F8F4E9", "ink": "#1F3531", "muted": "#4A6157", "line": "#CBD2C2",
    "orange": "#F15E45", "sage": "#E6EBDF", "sage_deep": "#D9E2D0", "peach": "#F6DDD0",
    "cool": "#E2ECE8", "good": "#256043", "good_bg": "#E3ECDD", "warn": "#795415",
    "warn_bg": "#F8E8C8", "bad": "#903D34", "bad_bg": "#F5DFDA",
    "graphite": "#292A28", "amber": "#EDAA39", "warm": "#F9E8C8",
    "other_correct": "#87A583", "skipped_segment": "#80918A",
}
_TEXT_TONE = {"neutral": "ink", "muted": "muted", "good": "good", "warn": "warn", "bad": "bad"}
_SURFACE = {
    "neutral": "cool", "muted": "sage", "good": "good_bg", "warn": "warn_bg", "bad": "bad_bg",
}
_STORY_SURFACE = {
    "TYRES": "cool", "PAPER": "peach", "STOVE": "peach", "TARIFF": "cool",
    "GARDEN": "sage", "FLAT": "sage",
}
_STORY_DETAILS = {
    "TYRES": "Размеры колёс", "PAPER": "Форматы листов", "STOVE": "Размеры и цены",
    "TARIFF": "Минуты и оплата", "GARDEN": "План участка", "FLAT": "План квартиры",
}
_OUTCOME_ICONS = {
    "independent", "retry", "hint", "correct", "wrong", "skipped", "solution", "pending",
}
_Point = tuple[float, float]
_Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class _TileStyle:
    indent: int
    size: int
    leading: int
    min_height: int
    top: int
    gap: int


_TILE_STYLES = {
    "numbers": _TileStyle(48, 14, 16, 35, 6, 4),
    "part2": _TileStyle(11, 14, 16, 79, 43, 8),
    "stories": _TileStyle(56, 17, 20, 73, 10, 8),
    "progress_numbers": _TileStyle(34, 14, 15, 24, 0, 2),
}


class CardLayoutError(ValueError):
    """Card content cannot be rendered within the supported layout."""


@lru_cache(maxsize=24)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    root = Path(get_data_path()) / "fonts" / "ttf"
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(root / name), size * _SCALE, layout_engine=ImageFont.Layout.BASIC)


def _measure(text: str, font: ImageFont.FreeTypeFont) -> float:
    left, _, right, _ = font.getbbox(text)
    return (right - left) / _SCALE


class _Canvas:
    width = _WIDTH
    padding = _PAD

    def __init__(self) -> None:
        self.image = Image.new("RGB", (_WIDTH * _SCALE, _MAX_HEIGHT * _SCALE), _PALETTE["paper"])
        self.draw = ImageDraw.Draw(self.image)

    def wrap(self, text: str, width: float, size: int, bold: bool = False) -> list[str]:
        if len(text) > _MAX_FIELD_LENGTH:
            raise CardLayoutError("Visual card field exceeds the supported length")
        font = _font(size, bold)
        lines: list[str] = []
        for paragraph in text.splitlines():
            line = ""
            for word in paragraph.split():
                candidate = f"{line} {word}" if line else word
                if _measure(candidate, font) <= width:
                    line = candidate
                    continue
                if _measure(word, font) > width:
                    raise CardLayoutError("Visual card contains a word too wide for its section")
                lines.append(line)
                line = word
            if line:
                lines.append(line)
        return lines

    def fit(self, text: str, width: float, size: int, minimum: int) -> int:
        if len(text) > _MAX_FIELD_LENGTH:
            raise CardLayoutError("Visual card field exceeds the supported length")
        for candidate in range(size, minimum - 1, -1):
            if _measure(text, _font(candidate, True)) <= width:
                return candidate
        return minimum

    def text(
        self, x: float, y: float, text: str, size: int, *, bold: bool = False,
        fill: str = "ink", align: str = "l",
    ) -> None:
        font = _font(size, bold)
        ascent, _ = font.getmetrics()
        position = (round(x * _SCALE), round(y * _SCALE) + int(ascent * 0.82))
        anchor = align + "s"
        left, top, right, bottom = self.draw.textbbox(position, text, font=font, anchor=anchor)
        if left < 0 or right > self.image.width or top < 0 or bottom > self.image.height:
            raise CardLayoutError("Visual card text exceeds the canvas")
        self.draw.text(position, text, font=font, fill=_PALETTE[fill], anchor=anchor)

    def paragraph(
        self, x: float, y: float, lines: list[str], size: int, leading: int, *,
        bold: bool = False, fill: str = "ink",
    ) -> int:
        for index, line in enumerate(lines):
            self.text(x, y + index * leading, line, size, bold=bold, fill=fill)
        return len(lines) * leading

    def rect(
        self, box: _Bounds, fill: str, radius: int = 0, *, outline: str | None = None,
    ) -> None:
        bounds = tuple(round(value * _SCALE) for value in box)
        stroke = _PALETTE[outline] if outline else None
        self.draw.rounded_rectangle(
            bounds, radius=radius * _SCALE, fill=_PALETTE[fill], outline=stroke, width=_SCALE,
        )

    def line(self, points: Iterable[_Point], fill: str = "line", width: float = 1) -> None:
        self.draw.line(
            [(round(x * _SCALE), round(y * _SCALE)) for x, y in points],
            fill=_PALETTE[fill], width=round(width * _SCALE), joint="curve",
        )

    def circle(
        self, x: float, y: float, radius: float, fill: str | None = None, *, outline: str = "ink",
    ) -> None:
        bounds = tuple(round(v * _SCALE) for v in (x - radius, y - radius, x + radius, y + radius))
        self.draw.ellipse(bounds, fill=_PALETTE[fill] if fill else None,
                          outline=_PALETTE[fill or outline], width=round(1.5 * _SCALE))

    def png(self, bottom: int, *, padding: int = _PAD) -> bytes:
        height = (bottom + padding) * _SCALE
        if height > self.image.height:
            raise CardLayoutError("Visual card exceeds the maximum height")
        with BytesIO() as output:
            self.image.crop((0, 0, self.image.width, height)).save(output, format="PNG")
            return output.getvalue()


# Admin summaries use the same image geometry, type and color tokens.
BopCanvas = _Canvas


def _heading(canvas: _Canvas, card: VisualCard) -> int:
    compact = card.screen in _PROGRESS_SCREENS
    canvas.text(_PAD, 13 if compact else 16, "bop Math", 15 if compact else 16, bold=True)
    line_y = 31 if compact else 37
    canvas.rect((_PAD, line_y, _PAD + 30, line_y + 3), "orange", 2)
    size = canvas.fit(card.title, _CONTENT, 28 if compact else 31, 23 if compact else 25)
    title = canvas.wrap(card.title, _CONTENT, size, True)
    title_y = 39 if compact else 51
    y = title_y + canvas.paragraph(_PAD, title_y, title, size, 30 if compact else 37, bold=True)
    subtitle_size = 14 if compact else 15
    return y + canvas.paragraph(_PAD, y, canvas.wrap(card.subtitle, _CONTENT, subtitle_size),
                                subtitle_size, subtitle_size + (3 if compact else 4), fill="muted")


def _practical(
    canvas: _Canvas, y: int, section: VisualSection, *, compact: bool = False,
) -> int:
    names = canvas.wrap(section.title, _CONTENT - 24, 16, True)
    label_step = 16 if compact else 20
    size = 18 if compact else 25
    label_height = len(names) * label_step
    height = (27 if compact else 45) + label_height
    canvas.rect((_PAD, y, _RIGHT, y + height), "peach", 13)
    canvas.paragraph(_PAD + 12, y + (4 if compact else 8), names, 16, label_step, bold=True)
    number_y = y + (5 if compact else 11) + label_height
    width = _CONTENT / len(section.entries)
    for index, entry in enumerate(section.entries):
        x = _PAD + index * width
        number = (entry.key or entry.label).removeprefix("№")
        if len(canvas.wrap(number, width - 8, size, True)) != 1:
            raise CardLayoutError("Visual card practical number must fit on one line")
        canvas.text(x + width / 2, number_y, number, size, bold=True, align="m")
        if index:
            canvas.line(((x, number_y + 2), (x, number_y + size + 1)))
    return y + height


def _number_range(canvas: _Canvas, y: int, section: VisualSection) -> int:
    title = canvas.wrap(section.title, 166, 13, True)
    height = max(29, 7 + len(title) * 15)
    canvas.rect((_PAD, y, _RIGHT, y + height), "cool", 8)
    canvas.paragraph(_PAD + 9, y + (height - len(title) * 15) / 2, title, 13, 15, bold=True)
    start = _PAD + 180
    width = (_RIGHT - 3 - start) / len(section.entries)
    for index, entry in enumerate(section.entries):
        number = entry.key.removeprefix("№")
        if len(canvas.wrap(number, width - 3, 15, True)) != 1:
            raise CardLayoutError("Visual card range number must fit on one line")
        center = start + (index + 0.5) * width
        canvas.text(center, y + (height - 17) / 2, number, 15, bold=True, align="m")
    return y + height


def _miniature(canvas: _Canvas, code: str, x: float, y: float) -> None:
    def stroke(*points: _Point, color: str = "ink", weight: float = 1.5) -> None:
        canvas.line(((x + px, y + py) for px, py in points), color, weight)

    def box(a: int, b: int, c: int, d: int, fill: str) -> None:
        canvas.rect((x + a, y + b, x + c, y + d), fill, outline="ink")

    if code == "TYRES":
        canvas.circle(x + 19, y + 16, 13)
        canvas.circle(x + 19, y + 16, 7)
        stroke((19, 16), (32, 16), color="good")
        stroke((29, 13), (32, 16), (29, 19), color="good")
    elif code == "PAPER":
        box(7, 3, 25, 28, "paper")
        box(17, 9, 33, 31, "cool")
        stroke((20, 15), (29, 15))
        stroke((20, 20), (29, 20))
    elif code == "STOVE":
        box(8, 10, 31, 28, "cool")
        stroke((22, 10), (22, 3), (28, 3), (28, 10))
        box(12, 14, 24, 24, "paper")
        stroke((10, 29), (10, 32))
        stroke((29, 29), (29, 32))
    elif code == "TARIFF":
        stroke((6, 4), (6, 29), (35, 29))
        stroke((10, 25), (16, 25), (16, 18), (24, 18), (24, 10), (33, 10),
               color="good", weight=2)
    elif code == "GARDEN":
        box(5, 5, 34, 29, "paper")
        box(8, 8, 17, 16, "sage_deep")
        box(23, 19, 31, 26, "cool")
        stroke((19, 5), (19, 22), (23, 22), color="good")
    elif code == "FLAT":
        box(5, 6, 34, 29, "paper")
        stroke((17, 6), (17, 15))
        stroke((17, 23), (17, 29))
        stroke((17, 18), (24, 18))
        stroke((29, 18), (34, 18))


def _tiles(
    canvas: _Canvas, y: int, entries: tuple[VisualEntry, ...], screen: str, surface: str,
) -> int:
    style = _TILE_STYLES.get(screen)
    if style is None:
        raise CardLayoutError("Visual card screen does not support tiles")
    picker = screen == "progress_numbers"
    gap = 5 if picker else 7 if screen == "numbers" else 8
    wide_last = screen == "numbers" and entries[-1].key.removeprefix("№") == "19"
    rows = list(batched(entries[:-1] if wide_last else entries, 2))
    if wide_last:
        rows.append(entries[-1:])
    for row in rows:
        keys = tuple(entry.key.removeprefix("№") for entry in row)
        width = (_CONTENT - gap) // 2
        if (screen == "numbers" or picker) and "17" in keys:
            width = 211 if keys[0] == "17" else _CONTENT - gap - 211
        if picker and "19" in keys:
            width = 209 if keys[0] == "19" else _CONTENT - gap - 209
        widths: tuple[int, ...]
        if len(row) == 2:
            widths = (width, _CONTENT - width - gap)
        else:
            widths = (_CONTENT if screen != "numbers" or keys == ("19",) else width,)
        x = _PAD
        blocks = []
        for entry, tile_width in zip(row, widths, strict=True):
            available = tile_width - style.indent - 7
            lines = canvas.wrap(entry.label, available, style.size, True)
            detail = canvas.wrap(entry.detail or _STORY_DETAILS.get(entry.icon, ""), available, 13)
            text_height = len(lines) * style.leading + len(detail) * 17
            blocks.append((entry, x, tile_width, lines, detail, text_height))
            x += tile_width + gap
        height = max(style.min_height, max(block[-1] for block in blocks) + style.top + 6)
        for entry, x, tile_width, lines, detail, text_height in blocks:
            number = entry.key.removeprefix("№")
            fill = _STORY_SURFACE.get(entry.icon, surface)
            if (screen == "part2" and number in {"23", "24", "25"}) or (
                picker and number in {"15", "16", "17", "18", "19"}
            ):
                fill = "cool"
            canvas.rect((x, y, x + tile_width, y + height), fill, 9)
            label_y = y + (height - text_height) / 2
            if screen == "part2":
                canvas.text(x + 11, y + 9, number, 26, bold=True)
                label_y = y + 43
            elif screen == "stories":
                _miniature(canvas, entry.icon, x + 11, y + (height - 36) / 2)
            elif picker:
                canvas.text(x + 27, y + (height - 18) / 2, number, 17, bold=True, align="r")
            else:
                canvas.text(x + 37, y + (height - 24) / 2, number, 22, bold=True, align="r")
            used = canvas.paragraph(x + style.indent, label_y, lines, style.size, style.leading,
                                    bold=True)
            canvas.paragraph(x + style.indent, label_y + used, detail, 13, 17, fill="muted")
        y += height + style.gap
    return y - style.gap


def _metrics(
    canvas: _Canvas, y: int, metrics: tuple[VisualMetric, ...], *,
    compact: bool = False,
) -> int:
    for row in batched(metrics, 3):
        font = _font(13, True)
        for metric in row:
            if len(metric.label) > _MAX_FIELD_LENGTH:
                raise CardLayoutError("Visual card metric label exceeds the supported length")
        minimums = [max(89, 18 + ceil(max((_measure(word, font) for word in metric.label.split()),
                                        default=0))) for metric in row]
        slack = (_CONTENT - sum(minimums)) / len(row)
        if slack < 0:
            raise CardLayoutError("Visual card metric labels exceed the available width")
        widths = [minimum + slack for minimum in minimums]
        sizes = [canvas.fit(metric.value, width - 18, 24 if compact else 30, 20)
                 for metric, width in zip(row, widths, strict=True)]
        values = [canvas.wrap(metric.value, width - 18, size, True)
                  for metric, width, size in zip(row, widths, sizes, strict=True)]
        labels = [canvas.wrap(metric.label, width - 18, 13, True)
                  for metric, width in zip(row, widths, strict=True)]
        inset_y = 5 if compact else 8
        text_top = max(27 if compact else 36, max((size + 3) * len(lines)
                       for size, lines in zip(sizes, values, strict=True))) + inset_y
        label_bottom = text_top + 16 * max(map(len, labels))
        height = max(52, label_bottom + 1) if compact else max(65, label_bottom + 4)
        if compact:
            canvas.line(((_PAD, y), (_RIGHT, y)))
            canvas.line(((_PAD, y + height), (_RIGHT, y + height)))
        else:
            canvas.rect((_PAD, y, _RIGHT, y + height), "sage", 12)
        x: float = _PAD
        columns = zip(row, values, sizes, labels, widths, strict=True)
        for metric, value, size, label, width in columns:
            if x > _PAD:
                canvas.line(((x, y + 10), (x, y + height - 11)))
            canvas.paragraph(x + 9, y + inset_y, value, size, size + 3, bold=True,
                             fill=_TEXT_TONE[metric.tone])
            canvas.paragraph(x + 9, y + text_top, label, 13, 16, bold=True, fill="muted")
            x += width
        y += height + 8
    return y - 8


def _list(canvas: _Canvas, y: int, section: VisualSection, card: VisualCard) -> int:
    screen = card.screen
    compact = screen == "number_progress"
    label_size = 14 if compact else 15
    label_step = 16 if compact else 18
    detail_step = 15 if compact else 17
    inset_y = 4 if compact else 7
    for entry in section.entries:
        if card.voice and (
            entry.icon == "target" or card.voice_event == "progress_repeat_error"
            and entry.tone == "warn"
        ):
            y = _commented_target(canvas, y, entry, card)
            continue
        inset = 10 if screen == "training_result" else 0
        start = _PAD + inset + ((27 if compact else 30) if entry.key else 0)
        values = canvas.wrap(entry.value, 110, 14, True)
        width = _RIGHT - inset - start - (116 if values else 0)
        labels = canvas.wrap(entry.label, width, label_size, True)
        detail = canvas.wrap(entry.detail, _RIGHT - inset - start, 13)
        primary_height = max(len(labels) * label_step, len(values) * 17)
        content_height = primary_height + len(detail) * detail_step
        height = max(24 if compact else 34, 2 * inset_y + content_height)
        if inset:
            canvas.rect((_PAD, y, _RIGHT, y + height), "cool", 8)
        else:
            canvas.line(((_PAD, y), (_RIGHT, y)))
        if entry.key:
            if len(canvas.wrap(entry.key, 24, label_size, True)) != 1:
                raise CardLayoutError("Visual card row number must fit on one line")
            canvas.text(start - 8, y + inset_y, entry.key, label_size, bold=True,
                        fill="muted", align="r")
        canvas.paragraph(start, y + inset_y, labels, label_size, label_step, bold=True)
        canvas.paragraph(start, y + inset_y + primary_height, detail, 13, detail_step,
                         fill=_TEXT_TONE[entry.tone])
        for index, value in enumerate(values):
            canvas.text(_RIGHT - inset, y + inset_y + index * 17, value, 14, bold=True, align="r")
        y += height + (4 if inset else 0)
    return y - (4 if screen == "training_result" else 0)


def _compact_list(canvas: _Canvas, y: int, entries: tuple[VisualEntry, ...]) -> int:
    for entry in entries:
        content = " · ".join(part for part in (entry.label, entry.value, entry.detail) if part)
        lines = canvas.wrap(content, _CONTENT, 13)
        y += canvas.paragraph(_PAD, y, lines, 13, 16, fill=_TEXT_TONE[entry.tone])
    return y


def _journal(canvas: _Canvas, y: int, entries: tuple[VisualEntry, ...]) -> int:
    for entry in entries:
        badge = entry.index
        index_size = 16
        index_width = ceil(_measure(badge, _font(index_size, True))) if badge else 0
        left = _PAD + max(28, index_width + 12) if badge else _PAD + 10
        right = _RIGHT - 8
        heading = " · ".join(part for part in (entry.key, entry.label) if part)
        title = canvas.wrap(heading, right - left, 14, True)
        date = canvas.wrap(entry.detail, right - _PAD - 10, 13)
        date_width = ceil(_measure(date[0], _font(13))) if len(date) == 1 else right - _PAD
        error = entry.icon in {"had_error", "retry"}
        error_label = "Была ошибка"
        error_width = ceil(_measure(error_label, _font(13)))
        status_width = ceil(_measure(entry.value, _font(13)))
        required = date_width + status_width + 18 + (error_width + 6 if error else 0)
        meta_left = left if required <= right - left else _PAD + 10
        inline = date_width + status_width + 18 <= right - meta_left
        status_x = meta_left + date_width + 18 if inline else meta_left + 12
        status = canvas.wrap(entry.value, right - status_x, 13)
        error_end = status_x + status_width + 6 + error_width
        error_row = error and (len(status) != 1 or error_end > right)
        date_height = len(date) * 15
        status_height = len(status) * 15
        meta_height = (max(date_height, status_height) if inline else date_height + status_height)
        height = 9 + len(title) * 16 + meta_height + (15 if error_row else 0)
        canvas.rect((_PAD, y, _RIGHT, y + height), "sage", 8)
        if badge:
            canvas.text(left - 6, y + 4, badge, index_size, bold=True, fill="muted", align="r")
        used = canvas.paragraph(left, y + 4, title, 14, 16, bold=True)
        meta_y = y + 5 + used
        canvas.paragraph(meta_left, meta_y, date, 13, 15, fill="muted")
        status_y = meta_y if inline else meta_y + date_height
        if status:
            icon = entry.icon if entry.icon in _OUTCOME_ICONS else {
                "good": "retry", "bad": "wrong",
            }.get(entry.tone, "")
            if icon:
                _outcome_mark(canvas, status_x - 8, status_y + 6, icon, entry.tone)
            else:
                canvas.circle(status_x - 8, status_y + 6, 2, _TEXT_TONE[entry.tone])
            canvas.paragraph(status_x, status_y, status, 13, 15, fill=_TEXT_TONE[entry.tone])
        if error:
            if error_row:
                canvas.text(status_x, status_y + status_height, error_label, 13, fill="warn")
            else:
                canvas.text(status_x + status_width + 6, status_y, error_label, 13, fill="warn")
        y += height + 3
    return y - 3


def _outcome_mark(canvas: _Canvas, x: float, y: float, icon: str, tone: str) -> None:
    fill = _TEXT_TONE[tone]
    if icon in {"independent", "retry", "hint", "correct"}:
        if icon == "hint":
            canvas.circle(x, y, 8)
        if icon == "correct":
            canvas.line(((x - 2, y - 6), (x + 2, y - 6)), fill)
        for center in (x - 4.5, x + 5.5) if icon == "independent" else (x,):
            canvas.line(((center - 3.5, y), (center - 1, y + 3), (center + 4, y - 3.8)), fill, 1.8)
    elif icon == "wrong":
        canvas.line(((x - 4, y - 4), (x + 4, y + 4)), fill, 1.8)
        canvas.line(((x - 4, y + 4), (x + 4, y - 4)), fill, 1.8)
    elif icon == "skipped":
        canvas.line(((x - 5, y), (x + 5, y)), fill, 1.8)
    elif icon == "solution":
        canvas.line(((x - 5, y - 6), (x + 5, y - 6), (x + 5, y + 6), (x - 5, y + 6),
                     (x - 5, y - 6)), fill, 1.5)
        canvas.line(((x - 2, y - 2), (x + 2, y - 2)), fill)
        canvas.line(((x - 2, y + 2), (x + 2, y + 2)), fill)
    elif icon == "pending":
        for offset in (-4, 0, 4):
            canvas.circle(x + offset, y, 0.8, fill)


def _outcomes(canvas: _Canvas, y: int, entries: tuple[VisualEntry, ...]) -> int:
    if len(entries) <= 5 or any(
        entry.icon not in _OUTCOME_ICONS or entry.detail or entry.value for entry in entries
    ):
        for entry in entries:
            label = canvas.wrap(entry.label, _CONTENT - 87, 14)
            detail = canvas.wrap(" · ".join(filter(None, (entry.detail, entry.value))),
                                 _CONTENT - 87, 13)
            height = max(29, 12 + len(label) * 17 + len(detail) * 16)
            canvas.rect((_PAD, y, _RIGHT, y + height), _SURFACE[entry.tone], 6)
            if entry.key:
                if len(canvas.wrap(entry.key, 41, 15, True)) != 1:
                    raise CardLayoutError("Visual card outcome number must fit on one line")
                canvas.text(_PAD + 9, y + 6, entry.key, 15, bold=True)
            _outcome_mark(canvas, _PAD + 61, y + 15, entry.icon, entry.tone)
            used = canvas.paragraph(_PAD + 76, y + 6, label, 14, 17)
            canvas.paragraph(_PAD + 76, y + 6 + used, detail, 13, 16, fill="muted")
            y += height + 4
        return y - 4

    width = (_CONTENT - 4 * 6) / 5
    legend: dict[str, VisualEntry] = {}
    for row in batched(entries, 5):
        for index, entry in enumerate(row):
            if len(canvas.wrap(entry.key, width - 30, 16, True)) != 1:
                raise CardLayoutError("Visual card outcome number must fit on one line")
            if entry.icon in legend and entry.label != legend[entry.icon].label:
                raise CardLayoutError("Visual card has conflicting labels for an outcome")
            legend[entry.icon] = entry
            x = _PAD + index * (width + 6)
            canvas.rect((x, y, x + width, y + 36), _SURFACE[entry.tone], 7)
            canvas.text(x + 7, y + 9, entry.key, 16, bold=True)
            _outcome_mark(canvas, x + width - 13, y + 18, entry.icon, entry.tone)
        y += 42
    y += 5
    for pair in batched(legend.values(), 2):
        lines_by_entry = [canvas.wrap(entry.label, _CONTENT / 2 - 25, 13) for entry in pair]
        for index, (entry, lines) in enumerate(zip(pair, lines_by_entry, strict=True)):
            x = _PAD + index * (_CONTENT / 2)
            _outcome_mark(canvas, x + 9, y + 7, entry.icon, entry.tone)
            canvas.paragraph(x + 24, y, lines, 13, 16, fill="muted")
        y += 4 + 16 * max(map(len, lines_by_entry))
    return y


_CHARACTERS = Path(__file__).with_name("visual_assets") / "bop"


@dataclass(frozen=True)
class _Pose:
    faces_right: bool
    mouth_x: float
    mouth_y: float


# Mouth positions within the visible cutout, before fitting to the card.
_POSES = {
    "phone-happy": _Pose(True, .57, .35),
    "arms-crossed-confident": _Pose(True, .63, .32),
    "coffee-right": _Pose(True, .61, .29),
    "coffee-left": _Pose(False, .58, .38),
    "victory-fist": _Pose(True, .57, .38),
    "tablet-focused": _Pose(False, .53, .38),
    "thinking": _Pose(False, .46, .42),
    "point-left": _Pose(False, .47, .33),
}


@lru_cache(maxsize=12)
def character_image(asset: str, width: int, height: int) -> Image.Image:
    """Fit a prepared silhouette inside its slot, keeping the original orientation."""
    if asset not in _POSES:
        raise OSError("Unknown character pose")
    with Image.open(_CHARACTERS / f"{asset}.png") as source:
        if source.mode != "RGBA":
            raise OSError("Expected a prepared transparent character")
        bounds = source.getchannel("A").getbbox()
        if bounds is None:
            raise OSError("Empty character silhouette")
        image = source.crop(bounds)
    image.thumbnail((width, height), Image.Resampling.LANCZOS)
    return image


def _brand_rule(canvas: _Canvas) -> None:
    canvas.text(_PAD, 12, "bop Math", 16, bold=True, fill="graphite")
    canvas.line(((_PAD, 36), (_RIGHT, 36)), "graphite")
    canvas.rect((_PAD, 35, _PAD + 34, 37), "amber")


def _editorial_heading(canvas: _Canvas, card: VisualCard) -> int:
    _brand_rule(canvas)
    lines = canvas.wrap(card.title, _CONTENT, 25, True)
    y = 45 + canvas.paragraph(_PAD, 45, lines, 25, 30, bold=True, fill="graphite")
    return y + canvas.paragraph(_PAD, y, canvas.wrap(card.subtitle, _CONTENT, 14),
                                14, 18, fill="muted")


def _speaker(
    canvas: _Canvas, x: int, y: int, right: int, card: VisualCard, *, target: bool = False,
) -> tuple[int, int]:
    """Fit one cutout and a measured bubble beside its face. Return their lower edges."""
    assert card.voice is not None
    voice = card.voice
    portrait_height = 92 if target else 112
    gap, pad, font_size, leading = 5, 8, 15, 18
    longest = max((_measure(word, _font(font_size)) for word in voice.text.split()), default=0)
    max_width = min(100 if target else 111, int(right - x - gap - pad * 2 - ceil(longest)))
    image = character_image(voice.asset, max_width * _SCALE, portrait_height * _SCALE)
    pose = _POSES[voice.asset]
    w, h = image.width / _SCALE, image.height / _SCALE
    left = x if pose.faces_right else right - w
    canvas.image.paste(image, (round(left * _SCALE), y * _SCALE), image)
    if not voice.text:
        return y + ceil(h), y
    mouth = (left + w * pose.mouth_x, y + h * pose.mouth_y)
    # Keep a short tail in the clear space beside the head. The body and
    # gesture may extend well beyond the visor horizontally (notably point-left).
    row = min(image.height - 1, round(image.height * pose.mouth_y))
    band = image.getchannel("A").crop((0, row, image.width, row + 1)).getbbox()
    edge = left + ((band[2] if pose.faces_right else band[0]) / _SCALE if band else w / 2)
    # Reserve the full silhouette for the bubble itself, including raised hands.
    near = left + w + gap if pose.faces_right else left - gap
    available = right - near if pose.faces_right else near - x
    lines = canvas.wrap(voice.text, available - 2 * pad, font_size)
    width = ceil(max(_measure(line, _font(font_size)) for line in lines)) + 2 * pad
    height = len(lines) * leading + 11
    bx = near if pose.faces_right else near - width
    top = max(y, round(mouth[1] - height * .60))
    by = min(top + height - 9, max(top + 10, mouth[1] - 2))
    direction = -1 if pose.faces_right else 1
    tip_x = max(near - 18, edge + 2) if pose.faces_right else min(near + 18, edge - 2)
    canvas.draw.polygon([
        (round((near - direction * 3) * _SCALE), round((by - 6) * _SCALE)),
        (round(tip_x * _SCALE), round(mouth[1] * _SCALE)),
        (round((near - direction * 3) * _SCALE), round((by + 6) * _SCALE)),
    ], fill=_PALETTE["warm"])
    canvas.rect((bx, top, bx + width, top + height), "warm", 11)
    canvas.paragraph(bx + pad, top + 6, lines, font_size, leading, fill="graphite")
    return max(y + ceil(h), top + height), top + height


def _score(canvas: _Canvas, y: int, card: VisualCard, result: VisualBreakdown) -> int:
    with_speaker = card.voice is not None and not card.voice.is_recommendation
    score, denominator = str(result.independent + result.assisted), f"/ {result.total}"
    score_width = ceil(_measure("Решено верно", _font(14, True))) + 7 if with_speaker else _CONTENT
    size = canvas.fit(score, score_width * .63, 55, 24)
    dx = _measure(score, _font(size, True)) + 4
    small = canvas.fit(denominator, score_width - dx, 24, 14)
    canvas.text(_PAD, y + 4, score, size, bold=True, fill="graphite")
    canvas.text(_PAD + dx, y + 4 + round((size - small) * .78), denominator,
                small, bold=True, fill="muted")
    label_y = y + size + 8
    canvas.text(_PAD, label_y, "Решено верно", 14, bold=True, fill="graphite")
    bottom = label_y + 19
    if with_speaker:
        portrait_bottom, _ = _speaker(canvas, _PAD + score_width + 3, y, _RIGHT, card)
        bottom = max(bottom, portrait_bottom)
    return bottom


def _result_breakdown(canvas: _Canvas, y: int, card: VisualCard, result: VisualBreakdown) -> int:
    groups = (
        (result.independent, "Самостоятельно", "good"),
        (result.assisted, "Другие верные", "other_correct"),
        (result.unsolved, "Не решено", "bad"),
        (result.skipped, "Пропущено", "skipped_segment"),
    )
    if any(count < 0 for count, *_ in groups):
        raise CardLayoutError("Visual card result contains a negative count")
    y = _score(canvas, y, card, result) + 6
    canvas.rect((_PAD, y, _RIGHT, y + 7), "line", 2)
    completed = 0
    for count, _, color in groups:
        if count:
            x = _PAD + _CONTENT * completed / result.total
            completed += count
            right = _PAD + _CONTENT * completed / result.total
            canvas.rect((x, y, right, y + 7), color, 2 if right - x >= 5 else 0)
    y += 17
    for pair in batched(groups, 2):
        for index, (count, label, color) in enumerate(pair):
            x = _PAD + index * _CONTENT / 2
            canvas.circle(x + 3, y + 6, 3, color)
            canvas.text(x + 12, y, f"{count} · {label}", 14, fill="graphite")
        y += 19
    return y


def _result_practice(canvas: _Canvas, y: int, skills: tuple[VisualPractice, ...]) -> int:
    canvas.line(((_PAD, y), (_RIGHT, y)))
    canvas.text(_PAD, y + 9, "Изменения по типам", 18, bold=True, fill="graphite")
    y += 37
    for skill in skills[:3]:
        if not (1 <= skill.target <= 16 and 0 <= skill.count <= skill.target
                and skill.confirmed == (skill.count == skill.target)):
            raise CardLayoutError("Visual card practice count conflicts with its target or status")
        label = canvas.wrap(skill.label, _CONTENT - 56, 15, True)
        canvas.text(_RIGHT, y, f"{skill.count}/{skill.target}", 16, bold=True, align="r",
                    fill="good" if skill.count else "muted")
        y += canvas.paragraph(_PAD, y, label, 15, 18, bold=True, fill="graphite")
        status = canvas.wrap(skill.status, _CONTENT, 13)
        y += canvas.paragraph(_PAD, y + 2, status, 13, 16,
                              fill="good" if skill.confirmed else "muted") + 8
    if len(skills) > 3:
        canvas.text(_PAD, y, f"Ещё типов: {len(skills) - 3}", 14, bold=True, fill="muted")
        y += 18
    return y


def _commented_target(canvas: _Canvas, y: int, entry: VisualEntry, card: VisualCard) -> int:
    assert card.voice is not None
    canvas.line(((_PAD, y), (_RIGHT, y)))
    top = y + 5
    bottom, bubble_bottom = _speaker(canvas, _PAD, top, _RIGHT, card, target=True)
    label = f"{entry.key}. {entry.label}" if entry.key else entry.label
    width = _CONTENT - 108
    label_top = bubble_bottom + 5
    label_bottom = label_top + canvas.paragraph(
        _PAD, label_top, canvas.wrap(label, width, 15, True), 15, 18, bold=True, fill="graphite",
    )
    if entry.detail:
        label_bottom += 3 + canvas.paragraph(
            _PAD, label_bottom + 3, canvas.wrap(entry.detail, width, 13), 13, 16, fill="warn",
        )
    return max(label_bottom, bottom) + 5


def _next_step(canvas: _Canvas, y: int, section: VisualSection, card: VisualCard) -> int:
    canvas.line(((_PAD, y), (_RIGHT, y)))
    canvas.text(_PAD, y + 9, section.title, 17, bold=True, fill="graphite")
    y += 36
    for entry in section.entries:
        if card.voice and card.voice.is_recommendation and card.recommendation_action:
            y = _commented_target(canvas, y, entry, card)
            continue
        lines = canvas.wrap(entry.label, _CONTENT - 22, 16, True)
        height = len(lines) * 20 + 14
        canvas.rect((_PAD, y, _RIGHT, y + height), "warm", 7)
        canvas.paragraph(_PAD + 11, y + 7, lines, 16, 20, bold=True, fill="graphite")
        y += height
    return y


def render_card(card: VisualCard) -> bytes:
    """Render a card PNG or return the approved welcome cover."""
    if card.screen == "welcome":
        return WELCOME_COVER.read_bytes()
    canvas = _Canvas()
    editorial = card.screen in {"training_result", "number_progress"} or card.personalized
    y = _editorial_heading(canvas, card) if editorial else _heading(canvas, card)
    compact = card.screen in _PROGRESS_SCREENS
    gap = {"progress_numbers": 6, "progress_journal": 8, "number_progress": 5}.get(card.screen, 12)
    if card.screen == "training_result" and card.breakdown is not None:
        y = _result_breakdown(canvas, y + gap, card, card.breakdown)
    elif card.metrics:
        y = _metrics(canvas, y + gap, card.metrics, compact=compact)
    if card.note:
        y += 5 if compact else 10
        size = 13 if compact else 14
        lines = canvas.wrap(card.note, _CONTENT, size)
        y += canvas.paragraph(_PAD, y, lines, size, size + (3 if compact else 4), fill="muted")
    if card.hint and card.screen == "number_progress":
        y += 6
        lines = canvas.wrap(card.hint, _CONTENT - 20, 13)
        height = len(lines) * 16 + 10
        canvas.rect((_PAD, y, _RIGHT, y + height), "warn_bg", 9)
        canvas.paragraph(_PAD + 10, y + 5, lines, 13, 16, fill="warn")
        y += height
    if card.screen == "training_result" and card.practice:
        y = _result_practice(canvas, y + 12, card.practice)
    tile_surface = "sage"
    for section in card.sections:
        if not section.entries:
            continue
        y += gap
        if card.screen == "training_result" and card.breakdown and section.layout == "list":
            y = _next_step(canvas, y, section, card)
            continue
        if section.layout == "practical":
            y = _practical(canvas, y, section, compact=compact)
            continue
        if section.layout == "range":
            y = _number_range(canvas, y, section)
            continue
        if section.title:
            lines = canvas.wrap(section.title, _CONTENT, 15, True)
            y += canvas.paragraph(_PAD, y, lines, 15, 17 if compact else 19, bold=True)
            if card.screen != "number_progress":
                y += 2 if compact else 5
        if section.layout == "tiles":
            y = _tiles(canvas, y, section.entries, card.screen, tile_surface)
            tile_surface = "cool"
        elif section.layout == "outcomes":
            y = _outcomes(canvas, y, section.entries)
        elif section.layout == "journal":
            y = _journal(canvas, y, section.entries)
        elif section.layout == "compact":
            y = _compact_list(canvas, y, section.entries)
        elif section.layout == "list":
            y = _list(canvas, y, section, card)
        else:
            raise CardLayoutError("Visual card section uses an unsupported layout")
    if card.hint and card.screen != "number_progress":
        y += 6 if compact else 10
        lines = canvas.wrap(card.hint, _CONTENT, 13)
        y += canvas.paragraph(_PAD, y, lines, 13, 16 if compact else 17, fill="muted")
    return canvas.png(y, padding=12 if compact else _PAD)
