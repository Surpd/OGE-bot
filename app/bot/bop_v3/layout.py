"""Flow layout for editorial scenes. Each component returns its occupied height."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from math import hypot
from typing import Concatenate

from app.bot.bop_v3.raster import Canvas, artwork, font, px
from app.bot.bop_v3.scene import (
    Bands,
    Copy,
    Counters,
    Grid,
    Portrait,
    PracticeRows,
    ProgressSummary,
    Rows,
    Scene,
    Score,
    Stats,
)
from app.bot.bop_v3.tokens import BODY, MAX_HEIGHT, PAD, SCALE, ScoreArc
from app.bot.result_cards import practice_note, practice_transition
from app.bot.visual_models import VisualEntry, VisualTile

type Paint = Callable[[Canvas], None]


@lru_cache(maxsize=2048)
def measure(value: str, size: float, weight: int, display: bool = False) -> float:
    return font(display, px(size), weight).getlength(value) / SCALE


@dataclass(frozen=True)
class ScoreGlyph:
    value: str
    size: float
    weight: int
    display: bool
    ink: tuple[float, float, float, float]

    @property
    def width(self) -> float:
        return self.ink[2] - self.ink[0]


@lru_cache(maxsize=256)
def score_glyph(value: str, size: float, weight: int, display: bool) -> ScoreGlyph:
    left, top, right, bottom = font(display, px(size), weight).getbbox(value, anchor="ls")
    return ScoreGlyph(value, size, weight, display,
                      (left / SCALE, top / SCALE, right / SCALE, bottom / SCALE))


_SCORE_SPACING = 7


def ratio_row(score: Score, width: float, arc: ScoreArc | None) -> tuple[ScoreGlyph, ...]:
    """Keep the baseline and ink centered, using the inner circle as the fit contour."""
    for size in (49, 46, 43, 40, 37, 34):
        count = score_glyph(str(score.correct), size, 680, True)
        total = score_glyph(f"из {score.total}", max(15, round(size * .38)), 720, False)
        span = count.width + _SCORE_SPACING + total.width
        if span > width - 2:
            continue
        if arc is not None:
            radius = arc.radius - arc.stroke - 3
            baseline = -3 - max(count.ink[3], total.ink[3])
            start = -span / 2
            for glyph in (count, total):
                # The far top corner of each bounding box is the limiting point.
                edge = max(abs(start), abs(start + glyph.width))
                if hypot(edge, baseline + glyph.ink[1]) > radius:
                    break
                start += glyph.width + _SCORE_SPACING
            else:
                return count, total
        else:
            return count, total
    return ()


def fitted_size(value: str, width: float, size: int, weight: int, display: bool) -> int:
    while size > 9 and measure(value, size, weight, display) > width:
        size -= 1
    return size


def wrap(value: str, width: float, size: float, weight: int, display: bool) -> list[str]:
    if len(value) > 4000:
        raise ValueError("Text exceeds the supported V3 component size")
    result = []
    for line in value.splitlines():
        current = ""
        for word in line.split():
            proposal = f"{current} {word}" if current else word
            if measure(proposal, size, weight, display) <= width:
                current = proposal
                continue
            if current:
                result.append(current)
            current = ""
            for char in word:
                if current and measure(current + char, size, weight, display) > width:
                    result.append(current)
                    current = ""
                current += char
        result.append(current)
    return result


class Layout:
    def __init__(self) -> None:
        self.commands: list[Paint] = []

    def at[**Args](
        self, operation: Callable[Concatenate[Canvas, Args], None], *args: Args.args,
        **kwargs: Args.kwargs,
    ) -> None:
        self.commands.append(lambda canvas: operation(canvas, *args, **kwargs))

    def text(
        self, value: str, x: float, y: float, width: float, size: float = 15, *,
        weight: int = 500, tone: str = "ink", display: bool = False, right: bool = False,
        center: bool = False,
    ) -> float:
        if y >= MAX_HEIGHT:
            raise ValueError("V3 card needs pagination")
        lines = wrap(value, width, size, weight, display)
        for line in lines:
            start = x + (width - measure(line, size, weight, display)) if right else x
            if center:
                start = x + (width - measure(line, size, weight, display)) / 2
            baseline = y + size * (.94 if display else .87)
            self.at(Canvas.text, start, baseline, line, size, weight, tone, display)
            y += size * (1.07 if display else 1.28)
        return y

    def rule(self, y: float, *, x: float = PAD, width: float = BODY, accent: bool = False) -> None:
        self.at(Canvas.rect, x, y, width, 2 if accent else 1, 0, "accent" if accent else "line")

    def actor(
        self, art: Portrait, x: float, y: float, width: float, max_height: float, *,
        side: bool = False,
    ) -> float:
        left, top, right, bottom = artwork()[art.pose]
        intrinsic_w, intrinsic_h = right - left, bottom - top
        picture_width = min(width, 124) if side else width
        scale = min(picture_width / intrinsic_w, max_height / intrinsic_h)
        w, h = intrinsic_w * scale, intrinsic_h * scale
        picture_x = x + (picture_width - w) / 2
        if art.quote:
            bx = x + picture_width + 13 if side else x
            bw = width - picture_width - 13 if side else width
            lines = wrap(art.quote, bw - 20, 13.5, 550, False)
            bh = len(lines) * 17.28 + 13
            by = y + max(0, (h - bh) / 2) if side else y
            self.at(Canvas.bubble, bx, by, bw, bh, side)
            self.text(art.quote, bx + 10, by + 6, bw - 20, 13.5, weight=550)
            if not side:
                y += bh + 7
            else:
                h_row = max(h, bh)
                self.at(Canvas.portrait, art.pose, picture_x, y + h_row - h, w, h)
                return y + h_row
        self.at(Canvas.portrait, art.pose, picture_x, y, w, h)
        return y + h

    def paint_score_row(self, row: tuple[ScoreGlyph, ...], x: float, baseline: float) -> None:
        for glyph in row:
            self.at(Canvas.text, x - glyph.ink[0], baseline, glyph.value, glyph.size, glyph.weight,
                    "ink", glyph.display)
            x += glyph.width + _SCORE_SPACING

    def highlight(
        self, score: Score, x: float, y: float, width: float, *, arc: ScoreArc | None = None,
    ) -> float:
        center = arc is not None
        if not score.total:
            end = self.text("—", x, y, width, 43, weight=680, display=True, center=center)
            return self.text("Пока нет ответов", x, end + 5, width, 14, tone="muted", center=center)
        if not 0 <= score.correct <= score.total:
            raise ValueError("Invalid V3 score")
        if arc is not None:
            self.at(Canvas.arc, x + (width - arc.diameter) / 2, y, arc, score.correct / score.total)
            y += arc.radius
            if inside := ratio_row(score, arc.diameter, arc):
                span = sum(glyph.width for glyph in inside) + _SCORE_SPACING
                baseline = y - 3 - max(glyph.ink[3] for glyph in inside)
                self.paint_score_row(inside, x + (width - span) / 2, baseline)
                return self.text(score.label, x, y + 7, width, 13, tone="muted", center=True)
            y += 7
        if row := ratio_row(score, width, None):
            span = sum(glyph.width for glyph in row) + _SCORE_SPACING
            baseline = y - min(glyph.ink[1] for glyph in row) + 5
            self.paint_score_row(row, x + ((width - span) / 2 if center else 0), baseline)
            end = baseline + max(glyph.ink[3] for glyph in row)
        else:
            value, total = str(score.correct), f"из {score.total}"
            size = fitted_size(value, width, 49, 680, True)
            end = self.text(value, x, y, width, size, weight=680, display=True, center=center)
            size = fitted_size(total, width, 19, 720, False)
            end = self.text(total, x, end, width, size, weight=720, center=center)
        return self.text(score.label, x, end + 7, width, 13, tone="muted", center=center)

    def hero(self, scene: Scene, y: float) -> float:
        actor = scene.portrait if scene.hero not in {"lower", "inline"} else None
        art_width = 132 if scene.hero in {"compact", "left", "overview"} else 150
        left = scene.hero in {"left", "overview"} and actor is not None
        x = PAD + art_width + 12 if left else PAD
        width = BODY - art_width - 12 if actor else BODY
        size = 40
        words = scene.title.split()
        while words and size > 30 and max(measure(word, size, 660, True) for word in words) > width:
            size -= 2
        t = self.text(scene.title, x, y + 6, width, size, weight=660, display=True)
        if scene.subtitle:
            t = self.text(scene.subtitle, x, t + 6, width, 15, tone="muted")
        if scene.score:
            t = self.highlight(scene.score, x, t + 9, width)
        if actor:
            art_x = PAD if left else PAD + BODY - art_width
            max_height = 120 if scene.hero in {"compact", "overview"} else 164
            t = max(t, self.actor(actor, art_x, y, art_width, max_height))
        self.rule(t + 6, accent=True)
        return t + 12

    def progress_header(self, scene: Scene, data: ProgressSummary, y: float) -> float:
        actor = scene.portrait if scene.hero != "inline" else None
        style = data.style
        header_width = BODY if not actor or style == "c" else (216 if style == "a" else 241)
        title_size = fitted_size(scene.title, header_width, 40, 660, True)
        end = self.text(scene.title, PAD, y + 5, header_width, title_size,
                        weight=660, display=True)
        end = self.text(scene.subtitle, PAD, end + 5, header_width, 15, tone="muted")
        art_end = y
        if actor is not None and style != "c":
            w, h = (130, 130) if style == "a" else (112, 98)
            art_end = self.actor(actor, PAD + BODY - w, y, w, h)

        left = 204 if style != "c" else 232
        top = (end if style == "a" else max(end, art_end)) + 11
        if style == "c" and actor is not None:
            art_end = self.actor(actor, PAD + 238, top, BODY - 238, 128)
        if data.independent is None and (style != "c" or actor is None):
            left = BODY
            top = max(end, art_end) + 11
        main = self.highlight(data.score, PAD, top, left,
                              arc=ScoreArc(min(left - 8, 217 if style == "c" else 186)))
        bottom = max(main, art_end)
        if metric := data.independent:
            if style == "c":
                space = fitted_size(metric.value, 120, 31, 680, True)
                label_x = PAD + measure(metric.value, space, 680, True) + 9
                amount = self.text(metric.value, PAD, bottom + 7, 120, space,
                                   weight=680, display=True)
                label = self.text(metric.label, label_x, bottom + 13, PAD + BODY - label_x,
                                  14, tone="muted")
                bottom = max(amount, label)
            else:
                x = PAD + left + 10
                width = PAD + BODY - x
                start = max(top + 13, art_end + 5) if style == "a" else top + 23
                size = fitted_size(metric.value, width, 34, 680, True)
                t = self.text(metric.value, x, start, width, size, weight=680, display=True)
                bottom = max(bottom, self.text(metric.label, x, t + 5, width, 14, tone="muted"))
        self.rule(bottom + 6, accent=True)
        return bottom + 12

    def meter(self, x: float, y: float, width: float, done: int, total: int) -> None:
        if total <= 0 or not 0 <= done <= total:
            return
        if total <= 8:
            gap = 2
            segment = (width - (total - 1) * gap) / total
            for i in range(total):
                self.at(Canvas.rect, x + i * (segment + gap), y, segment, 6, 1.5,
                        "accent" if i < done else "skip")
        else:
            self.at(Canvas.rect, x, y, width, 6, 1.5, "skip")
            self.at(Canvas.rect, x, y, width * done / total, 6, 1.5, "accent")

    def row(self, item: VisualEntry, x: float, y: float, width: float) -> float:
        number = item.index or item.key
        if number:
            col = min(max(26, measure(number, 13, 720) + 8), width * .25)
            self.text(number, x, y + 1, col - 4, 13, weight=720, tone="accent-ink")
            x += col
            width -= col
        badge = item.value or (f"{item.meter[0]}/{item.meter[1]}" if item.meter else "")
        numeric = badge.replace("/", "").isdecimal()
        column_limit = 145.0 if numeric else 110.0
        right = min(column_limit, max(62.0, measure(badge, 12, 690) + 8)) if badge else 0
        left = width - right
        label = f"{item.key} · {item.label}" if item.index and item.key else item.label
        end = self.text(label, x, y, left, 15, weight=680)
        detail = item.detail
        if item.meter and badge and detail.startswith(f"{badge} верно"):
            detail = detail.removeprefix(f"{badge} верно").removeprefix(" · ")
        if item.icon in {"had_error", "retry"} and item.value == "Верно":
            error_status = "Со второй попытки" if item.icon == "retry" else "Была ошибка"
            detail = " · ".join(filter(None, (detail, error_status)))
        if detail:
            tone = "accent-ink" if item.tone == "warn" else "muted"
            end = self.text(detail, x, end + 2, left, 13.5, tone=tone)
        if right:
            badge_size = fitted_size(badge, right - 6, 12, 690, False) if numeric else 12
            if numeric and "/" in badge and measure(badge, badge_size, 690) > right - 6:
                badge = badge.replace("/", "\n/")
                badge_size = min(fitted_size(line, right - 6, 12, 690, False)
                                 for line in badge.splitlines())
            badge_end = self.text(badge, x + left + 6, y + 1, right - 6, badge_size,
                                  weight=690, right=True)
            if item.meter is not None and item.meter[1] > 0:
                self.meter(x + left + 9, badge_end + 3, right - 9, *item.meter)
                badge_end += 9
            end = max(end, badge_end)
        return end

    def rows(self, block: Rows, y: float, actor: Portrait | None) -> float:
        x = PAD
        width = BODY
        if block.icon:
            self.at(Canvas.stamp, block.icon, PAD + 2, y + 4, 38)
            x += 53
            width -= 53
        if block.title:
            y = self.text(block.title, x, y, width, 22, weight=650, display=True) + 8
        entries = block.entries
        if block.style == "practical" and all(e.label in {"Сюжеты", "Практические задания"}
                                              for e in entries):
            keys = [e.key.removeprefix("№") for e in entries]
            if keys == ["1", "2", "3", "4", "5"]:
                entries = (VisualEntry("Общий сюжет", key="№1–5"),)
        for index, row in enumerate(entries):
            if index:
                self.rule(y - 4, x=x, width=width)
            y = self.row(row, x, y, width) + 8
            if actor and index == block.actor_row:
                y = self.actor(actor, x + 6, y + 2, width - 12, 116, side=True) + 9
        return y

    def practice_rows(self, block: PracticeRows, y: float) -> float:
        if block.title:
            self.rule(y)
            y = self.text(block.title, PAD, y + 8, BODY, 21, weight=650, display=True) + 8
        for index, item in enumerate(block.entries):
            if index or not block.title:
                self.rule(y - 4)
            transition = practice_transition(item)
            right = min(147.0, max(79.0, max(
                (measure(line, 13, 690) for line in transition.splitlines()), default=0.0,
            ) + 6)) if transition else 0
            width = BODY - right - 7
            end = self.text(item.label, PAD, y, width, 15, weight=680)
            if note := practice_note(item, grouped=block.grouped):
                end = self.text(note, PAD, end + 2, width, 13.5, tone="muted")
            if right:
                x = PAD + BODY - right
                size = min(fitted_size(line, right, 13, 690, False)
                           for line in transition.splitlines())
                edge = self.text(transition, x, y + 1, right, size, weight=690, right=True)
                if item.before is not None and item.before != item.count and len(item.series) == 1:
                    half = (right - 14) / 2
                    self.meter(x + 5, edge + 3, half, item.before, item.target)
                    self.meter(x + half + 14, edge + 3, half, item.count, item.target)
                else:
                    self.meter(x + right - 54, edge + 3, 54, item.count, item.target)
                end = max(end, edge + 9)
            y = end + 8
        return y

    def metrics(self, block: Stats | Counters, y: float) -> float:
        if isinstance(block, Counters):
            self.rule(y)
            y = self.text(block.title, PAD, y + 9, BODY, 22, weight=650, display=True) + 7
        for index in range(0, len(block.metrics), 3):
            batch = block.metrics[index:index + 3]
            width = BODY / len(batch)
            ends = []
            for n, metric in enumerate(batch):
                x = PAD + n * width
                self.at(Canvas.rect, x, y, width - 6, 2, 0, "line")
                digits = metric.value.replace("/", "").replace("%", "")
                size = fitted_size(metric.value, width - 8, 29, 670, True) if (
                    digits.isdecimal()
                ) else 29
                end = self.text(metric.value, x, y + 7, width - 8, size,
                                weight=670, display=True)
                ends.append(self.text(metric.label, x, end + 2, width - 8, 13, tone="muted"))
            y = max(ends) + 12
        return y

    def band_mark(self, tone: str, x: float, y: float, w: float, h: float) -> None:
        if tone == "hatch":
            self.at(Canvas.hatch, x, y, w, h)
        elif tone == "outline" and w > 2:
            self.at(Canvas.rect, x, y, w, h, 2, "unsolved")
            self.at(Canvas.rect, x + 1, y + 1, w - 2, h - 2, 1, "paper")
        elif tone == "unknown":
            self.at(Canvas.rect, x, y, w, h, 2, "line")
            self.at(Canvas.rect, x, y + h / 2 - 1, w, 2, 0, "muted")
        else:
            self.at(Canvas.rect, x, y, w, h, 2, "unsolved" if tone == "outline" else tone)

    def distribution(self, block: Bands, y: float) -> float:
        total = sum(value for _, value, _ in block.values)
        if any(value < 0 for _, value, _ in block.values):
            raise ValueError("Negative distribution count")
        if block.label:
            y = self.text(block.label, PAD, y, BODY, 15, weight=710) + 5
        if not total:
            return self.text("Нет данных", PAD, y, BODY, 13, tone="muted") + 5
        height = 22 if block.results else 10
        x = PAD * 1.0
        for tone, count, _ in block.values:
            if count:
                width = BODY * count / total
                pieces = count if block.results and total <= 12 else 1
                for piece in range(pieces):
                    start = x + width / pieces * piece
                    span = max(.5, width / pieces - (2 if block.results else .7))
                    self.band_mark(tone, start, y, span, height)
                x += width
        x, y = PAD, y + height + 5
        for tone, count, label in block.values:
            if not count:
                continue
            item = f"{label.capitalize()} · {count}" if block.results else f"{count} {label}"
            width = measure(item, 12.5, 550) + 16
            if x + width > PAD + BODY:
                x, y = PAD, y + 17
            self.band_mark(tone, x, y + 4, 6, 6)
            self.text(item, x + 10, y, width - 9, 12.5, weight=550)
            x += width + 5
        return y + 21

    def tile(self, tile: VisualTile, design: str, x: float, y: float, width: float) -> float:
        self.text(f"№{tile.number}", x + 4, y, width - 8, 20, weight=630, display=True)
        if design == "marks":
            tag = "—" if not tile.answered else "мало" if not tile.enough else tile.rate
            self.at(Canvas.rect, x + 4, y + 29, 6, 6, 1,
                    "accent" if tile.enough and tile.correct else "skip")
            return self.text(tag, x + 14, y + 25, width - 16, 11.5, tone="muted")
        if design == "map":
            tag = f"{tile.correct}/{tile.answered}" if tile.answered else "—"
            self.at(Canvas.rect, x, y + 3, 2, 35, 0,
                    "accent-ink" if tile.enough else "line")
            return self.text(tag, x + 4, y + 25, width - 8, 12, tone="muted")
        tag = f"{tile.correct}/{tile.answered}" if tile.answered else "—"
        if tile.answered and measure(tag, 11, 500) > width - 8:
            tag = f"{tile.correct}\n/{tile.answered}"
        end = self.text(tag, x + 4, y + 25, width - 8, 12, tone="muted")
        bar_y = max(y + 44, end + 2)
        self.at(Canvas.rect, x + 4, bar_y, width - 9, 3, 1, "skip")
        if tile.enough and tile.answered:
            self.at(Canvas.rect, x + 4, bar_y, (width - 9) * tile.correct / tile.answered,
                    3, 1, "accent")
        return bar_y + 3

    def grid(self, block: Grid, y: float) -> float:
        for part, label in ((False, "Первая часть"), (True, "Письменная часть")):
            columns = 5 if block.design == "bars" and not part else 6
            cell = BODY / columns
            tiles = tuple(tile for tile in block.tiles if (tile.number > 19) == part)
            if not tiles:
                continue
            section_start = y
            y = self.text(label, PAD, y, BODY, 22, weight=650, display=True) + 10
            if part and block.written_points:
                y = max(y, self.text(f"Баллы первых проверок: {block.written_points}",
                                     PAD + 188, section_start + 6, BODY - 188,
                                     13, tone="muted", right=True) + 9)
            if block.design == "bars":
                if part:
                    y = self.text("На 2 балла из первых проверок", PAD, y - 4, BODY,
                                  13, tone="muted") + 8
                else:
                    y = max(y, self.text("Верно из задач с ответом", PAD + 148, section_start + 6,
                                         BODY - 148, 13, tone="muted", right=True) + 9)
            for index in range(0, len(tiles), columns):
                self.rule(y - 5)
                y = max(self.tile(tile, block.design, PAD + i * cell, y, cell)
                        for i, tile in enumerate(tiles[index:index + columns])) + 9
        return y

    def render(self, scene: Scene) -> bytes:
        self.at(Canvas.stamp, "wordmark", PAD, 11)
        self.rule(25, x=117, width=234)
        self.rule(25, x=350, width=30, accent=True)
        blocks = scene.blocks
        if blocks and isinstance(blocks[0], ProgressSummary):
            y = self.progress_header(scene, blocks[0], 47)
            blocks = blocks[1:]
        else:
            y = self.hero(scene, 47)
        for block in blocks:
            if isinstance(block, Rows):
                self.rule(y + 2)
                y = self.rows(block, y + 10, scene.portrait)
            elif isinstance(block, PracticeRows):
                y = self.practice_rows(block, y + (3 if block.title else 0))
            elif isinstance(block, Stats | Counters):
                y = self.metrics(block, y + 3)
            elif isinstance(block, Bands):
                y = self.distribution(block, y + 3)
            elif isinstance(block, Grid):
                y = self.grid(block, y + 4)
            elif isinstance(block, Copy):
                x, width = PAD, BODY
                lower = bool(scene.portrait and scene.hero == "lower" and block.label)
                top = y + 8
                if block.label:
                    self.rule(y)
                    self.at(Canvas.stamp, "next", PAD, top + 5, 23)
                    x, width = PAD + 34, BODY - 34 - (153 if lower else 0)
                    top = self.text(block.label, x, top, width, 22,
                                    weight=660, display=True) + 3
                y = self.text(block.text, x, top, width, 14, weight=590 if block.accent else 500,
                              tone="ink" if block.label else "muted") + 3
                if lower and scene.portrait:
                    y = max(y, self.actor(
                        scene.portrait, PAD + BODY - 145, top - 28, 145,
                        100 if any(isinstance(item, Grid) for item in scene.blocks) else 127,
                    ))
        if scene.hero == "lower" and scene.portrait and not any(
            isinstance(block, Copy) and block.label for block in scene.blocks
        ):
            y = self.actor(scene.portrait, PAD + 20, y, BODY - 40, 125, side=True)
        canvas = Canvas(y + 17)
        for paint in self.commands:
            paint(canvas)
        return canvas.png()


def render(scene: Scene) -> bytes:
    return Layout().render(scene)
