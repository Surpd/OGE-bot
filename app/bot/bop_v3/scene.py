"""Projection from learner display models to the typed, visible V3 components."""

from dataclasses import dataclass
from typing import Literal

from app.bot.result_cards import featured_practice, practice_groups, practice_metrics
from app.bot.visual_models import (
    VisualCard,
    VisualEntry,
    VisualMetric,
    VisualPractice,
    VisualTile,
    pose_for_card,
)

type GridStyle = Literal["bars", "marks", "map"]
type ProgressStyle = Literal["a", "b", "c"]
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
class Counters:
    title: str
    metrics: tuple[VisualMetric, ...]


@dataclass(frozen=True)
class PracticeRows:
    title: str
    entries: tuple[VisualPractice, ...]
    grouped: bool = False


@dataclass(frozen=True)
class Score:
    correct: int
    total: int
    label: str


@dataclass(frozen=True)
class ProgressSummary:
    score: Score
    independent: VisualMetric | None
    style: ProgressStyle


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


type Block = Copy | Rows | Stats | Counters | PracticeRows | ProgressSummary | Bands | Grid


@dataclass(frozen=True)
class Scene:
    title: str
    subtitle: str
    hero: Hero
    portrait: Portrait | None
    score: Score | None
    blocks: tuple[Block, ...]


def project(
    card: VisualCard, *, grid_style: GridStyle = "bars", progress_style: ProgressStyle = "b",
) -> Scene:
    pose = pose_for_card(card) or ("peek-bottom-up" if card.pose is None else "")
    portrait = Portrait(pose, card.voice.text if card.voice else "") if pose else None
    score = None
    hero: Hero = "right"
    blocks: list[Block] = []
    if card.screen in {"numbers", "types", "progress_numbers", "progress_journal", "part2",
                       "training_progress"}:
        hero = "compact"
    if pose == "coffee-left":
        hero = "left"
    if card.screen == "progress_summary" and card.tiles:
        hero = "lower" if grid_style == "map" else "overview"
    deferred_note = card.note
    if card.breakdown is not None:
        result = card.breakdown
        score = Score(result.independent + result.assisted, result.total, "решено верно")
        blocks.append(Bands("", result.groups(), results=True))
        if card.note:
            blocks.append(Copy(card.note))
            deferred_note = ""
        if len(card.practice) > 3:
            blocks.append(Counters("По типам за тренировку", practice_metrics(card.practice)))
        if card.practice:
            blocks.append(PracticeRows(
                "По типам за тренировку" if len(card.practice) <= 3 else "",
                featured_practice(card.practice),
            ))
    elif card.screen == "training_progress" and card.practice:
        blocks.append(Copy("Серии самостоятельных решений"))
        blocks.extend(PracticeRows(title, items, grouped=True)
                      for title, items in practice_groups(card.practice))
    elif (progress := card.progress) is not None:
        blocks.append(ProgressSummary(
            Score(progress.correct, progress.answered, "Верно из задач с ответом"),
            card.metrics[2] if len(card.metrics) > 2 else None,
            progress_style,
        ))
        if card.note:
            blocks.append(Copy(card.note))
            deferred_note = ""
        if progress.correct:
            blocks.extend((
                Rows("Верно решённые задачи", ()),
                Bands("С какой попытки", (
                    ("accent", progress.first, "с первой"),
                    ("other", progress.second, "со второй"),
                    ("unsolved", progress.other_attempt, "с другой попытки"),
                    ("skip", progress.unknown_attempt, "неизвестно"),
                )),
                Bands("Подсказки", (
                    ("accent", progress.unassisted, "без подсказки"),
                    ("other", progress.assisted, "с подсказкой"),
                    ("skip", progress.unknown_assistance, "неизвестно"),
                )),
            ))
    elif card.metrics:
        blocks.append(Stats(card.metrics[:3] if card.tiles else card.metrics))

    if card.tiles:
        written = card.metrics[3].value if len(card.metrics) > 3 else ""
        blocks.append(Grid(card.tiles, grid_style, written))
        if grid_style == "bars" and any(not tile.answered for tile in card.tiles):
            blocks.append(Copy("Прочерк — пока нет данных."))
        elif grid_style == "marks":
            blocks.append(Copy("— нет данных · «мало» — недостаточно ответов для оценки."))
        elif grid_style == "map":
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
        if card.breakdown is not None or section.title in {"Что повторить", "Следующий шаг"}:
            blocks.extend(
                Copy("\n".join(filter(None, (row.label, row.detail))), section.title, True)
                for row in section.entries
            )
            continue
        icon = {
            "Практические задания": "practical", "Алгебра и вероятность": "algebra",
            "Геометрия": "geometry",
        }.get(section.title, "")
        blocks.append(Rows(section.title, section.entries, section.layout, icon, actor_row))

    if deferred_note:
        blocks.append(Copy(deferred_note))
    if card.hint:
        blocks.append(Copy(card.hint, accent=True))
    subtitle = f"{card.subtitle} · за всё время" if card.progress is not None else card.subtitle
    return Scene(card.title, subtitle, hero, portrait, score, tuple(blocks))
