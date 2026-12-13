"""Projection from learner display models to the typed, visible V3 components."""

from dataclasses import dataclass
from typing import Literal

from app.bot.visual_models import VisualCard, VisualEntry, VisualMetric, VisualTile, pose_for_card

type GridStyle = Literal["bars", "marks", "map"]
type Hero = Literal["right", "left", "compact", "overview", "lower", "inline"]


@dataclass(frozen=True)
class Portrait:
    pose: str
    quote: str = ""


@dataclass(frozen=True)
class Copy:
    text: str
    label: str = ""
    accent: bool = False


@dataclass(frozen=True)
class Rows:
    title: str
    entries: tuple[VisualEntry, ...]
    style: str = "list"
    icon: str = ""
    actor_row: int | None = None


@dataclass(frozen=True)
class Stats:
    metrics: tuple[VisualMetric, ...]


@dataclass(frozen=True)
class Score:
    correct: int
    total: int
    label: str
    arc: bool = False


@dataclass(frozen=True)
class Bands:
    label: str
    values: tuple[tuple[str, int, str], ...]
    results: bool = False


@dataclass(frozen=True)
class Grid:
    tiles: tuple[VisualTile, ...]
    design: GridStyle
    written_points: str = ""


type Block = Copy | Rows | Stats | Bands | Grid


@dataclass(frozen=True)
class Scene:
    title: str
    subtitle: str
    hero: Hero
    portrait: Portrait | None
    score: Score | None
    blocks: tuple[Block, ...]


def project(card: VisualCard, *, grid_style: GridStyle = "bars") -> Scene:
    pose = pose_for_card(card) or ("peek-bottom-up" if card.pose is None else "")
    portrait = Portrait(pose, card.voice.text if card.voice else "") if pose else None
    score = None
    hero: Hero = "right"
    blocks: list[Block] = []
    if card.screen in {"numbers", "types", "progress_numbers", "progress_journal", "part2"}:
        hero = "compact"
    if pose == "coffee-left":
        hero = "left"
    if card.screen == "progress_summary" and card.tiles:
        hero = "lower" if grid_style == "map" else "overview"
    deferred_note = card.note
    if card.breakdown is not None:
        result = card.breakdown
        score = Score(result.independent + result.assisted, result.total, "решено верно")
        if card.sections and pose in {"thinking", "arms-crossed-confident", "tablet-focused"}:
            hero = "lower"
        blocks.append(Bands("", (
            ("accent", result.independent, result.independent_label.lower()),
            ("other", result.assisted, "другие верные"),
            ("unsolved", result.unsolved, "не решено"),
            ("hatch", result.skipped, "пропущено"),
        ), results=True))
        if card.note:
            blocks.append(Copy(card.note))
            deferred_note = ""
        if card.practice:
            blocks.append(Rows("Закрепление", tuple(
                VisualEntry(item.label, detail=item.status, value=f"{item.count}/{item.target}",
                            meter=(item.count, item.target), tone="good" if item.confirmed else "")
                for item in card.practice[:3]
            )))
            if len(card.practice) > 3:
                blocks.append(Copy(f"Изменилось типов: {len(card.practice)}"))
    elif (progress := card.progress) is not None:
        score = Score(progress.correct, progress.answered, progress.rate, arc=True)
        if card.note:
            blocks.append(Copy(card.note))
            deferred_note = ""
        if card.metrics[2:]:
            blocks.append(Stats(card.metrics[2:]))
    elif card.metrics:
        blocks.append(Stats(card.metrics[:3] if card.tiles else card.metrics))

    if card.tiles:
        written = card.metrics[3].value if len(card.metrics) > 3 else ""
        blocks.append(Grid(card.tiles, grid_style, written))
        if any(tile.stage for tile in card.tiles):
            blocks.append(Copy("В каждом номере показано, сколько типов закреплено."))
        elif grid_style == "bars":
            blocks.append(Copy("— нет данных · Шкала появляется при достаточной выборке."))
        elif grid_style == "marks":
            blocks.append(Copy("— нет данных · «мало» — недостаточно ответов для оценки."))
        else:
            blocks.append(Copy("— нет данных · Оранжевая линия — данных достаточно."))

    for section in card.sections:
        if card.progress is not None and section.title == "Верные ответы":
            continue
        if not section.entries:
            continue
        actor_row = None
        if portrait and portrait.quote and card.voice_event == "progress_repeat_error":
            targets = [i for i, row in enumerate(section.entries) if row.tone == "warn"]
            if len(targets) == 1 and hero != "inline":
                hero, actor_row = "inline", targets[0]
        if section.title in {"Что повторить", "Следующий шаг"}:
            blocks.extend(Copy(row.label, section.title, True) for row in section.entries)
            continue
        icon = {
            "Практические задания": "practical", "Алгебра и вероятность": "algebra",
            "Геометрия": "geometry",
        }.get(section.title, "")
        blocks.append(Rows(section.title, section.entries, section.layout, icon, actor_row))

    if card.progress is not None and card.progress.answered:
        progress = card.progress
        blocks.extend((
            Bands("Верные ответы по попыткам", (
                ("accent", progress.first, "с первой"), ("other", progress.second, "со второй"),
                ("skip", progress.unknown_attempt, "неизвестно"),
            )),
            Bands("Подсказки в верных ответах", (
                ("accent", progress.unassisted, "без подсказки"),
                ("other", progress.assisted, "с подсказкой"),
                ("skip", progress.unknown_assistance, "неизвестно"),
            )),
        ))
    if deferred_note:
        blocks.append(Copy(deferred_note))
    if card.hint:
        blocks.append(Copy(card.hint, accent=True))
    return Scene(card.title, card.subtitle, hero, portrait, score, tuple(blocks))
