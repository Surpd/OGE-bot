"""Immutable display data for optional PNG cards."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.bot.bop_voice import VoiceSelection


@dataclass(frozen=True)
class VisualEntry:
    label: str
    key: str = ""
    detail: str = ""
    value: str = ""
    tone: str = "neutral"
    icon: str = ""
    index: str = ""
    meter: tuple[int, int] | None = field(default=None, repr=False)


@dataclass(frozen=True)
class VisualSection:
    title: str
    entries: tuple[VisualEntry, ...]
    layout: str = "list"


@dataclass(frozen=True)
class VisualMetric:
    value: str
    label: str
    tone: str = "neutral"


@dataclass(frozen=True)
class VisualBreakdown:
    independent: int
    assisted: int  # All remaining verified answers, including repeats or unknown assistance.
    unsolved: int
    skipped: int

    retry_only: int = 0
    hint_only: int = 0
    retry_and_hint: int = 0
    reviewed: int = 0
    unfinished: int = 0
    first_pass_only: bool = False
    known_repeat: int = 0

    @property
    def total(self) -> int:
        return self.independent + self.assisted + self.unsolved + self.skipped

    def groups(self) -> tuple[tuple[str, int, str], ...]:
        """One outcome per issued task, with help and a retry counted together."""
        supported = self.retry_only + self.hint_only + self.retry_and_hint
        help_label = "С подсказкой или после ошибки"
        if self.retry_only == supported:
            help_label = "После ошибки"
        elif self.hint_only == supported:
            help_label = "С подсказкой"
        elif self.retry_and_hint == supported:
            help_label = "С подсказкой и после ошибки"
        groups = (
            ("accent", self.independent,
             "С первой без подсказки" if self.first_pass_only else "Самостоятельно"),
            ("other", supported, help_label),
            ("warm", self.known_repeat, "Верно при повторении"),
            ("unknown", self.assisted - supported - self.known_repeat, "Верно, без деталей"),
            ("unsolved", self.unsolved - self.reviewed - self.unfinished, "Не решено"),
            ("skip", self.reviewed, "Открыт разбор"),
            ("outline", self.unfinished, "Не завершено"),
            ("hatch", self.skipped, "Пропущено"),
        )
        if min(self.retry_only, self.hint_only, self.retry_and_hint, self.known_repeat,
               *(count for _, count, _ in groups)) < 0:
            raise ValueError("Result counters must partition the issued tasks")
        return tuple(group for group in groups if group[1])


def remaining_practice(remaining: int) -> str:
    noun = "решение" if remaining == 1 else "решения" if remaining < 5 else "решений"
    adjective = "самостоятельное" if remaining == 1 else "самостоятельных"
    return f"Ещё {remaining} {adjective} {noun} подряд"


@dataclass(frozen=True)
class VisualPractice:
    label: str
    count: int
    target: int
    confirmed: bool = False
    status_override: str = ""
    change: str = ""
    # Each path contains contiguous states observed around this session's own events.
    series: tuple[tuple[int, ...], ...] = ()
    interruptions: int = 0
    earlier_milestone: str = ""

    @property
    def before(self) -> int | None:
        return self.series[0][0] if self.series else None

    @property
    def short_status(self) -> str:
        status = self.status.split(". ", 1)[0]
        if self.interruptions and self.change not in {"interrupted", "restarted"}:
            status += " · серия прерывалась"
        if self.earlier_milestone:
            status += " · " + self.earlier_milestone
        return status

    @property
    def show_meter(self) -> bool:
        return self.change not in {"interrupted", "difficulty", "check"}

    @property
    def status(self) -> str:
        if self.status_override:
            return self.status_override
        if self.confirmed:
            return "Тип закреплён"
        return remaining_practice(self.target - self.count)


@dataclass(frozen=True)
class VisualProgress:
    correct: int
    answered: int
    rate: str
    first: int = 0
    second: int = 0
    unknown_attempt: int = 0
    unassisted: int = 0
    assisted: int = 0
    unknown_assistance: int = 0
    issued: int = 0
    unanswered_skipped: int = 0
    unanswered_reviewed: int = 0
    unanswered_active: int = 0
    other_attempt: int = 0

    @property
    def activity(self) -> str:
        rest = self.issued - self.answered
        counts = (self.unanswered_skipped, self.unanswered_reviewed, self.unanswered_active)
        if rest < sum(counts) or min(counts) < 0:
            return f"Выдано: {self.issued}\nРаспределение задач недоступно"
        if rest == 0:
            return ""
        labels = ("Пропущено", "С разбором", "В работе", "Без сведений о статусе")
        details = " · ".join(f"{label}: {count}" for label, count in zip(
            labels, (*counts, rest - sum(counts)), strict=True,
        ) if count)
        return f"Выдано: {self.issued}\nБез ответа · {details}"


@dataclass(frozen=True)
class VisualTile:
    number: int
    correct: int
    answered: int
    rate: str
    enough: bool


@dataclass(frozen=True)
class VisualCard:
    screen: str
    title: str
    subtitle: str = ""
    sections: tuple[VisualSection, ...] = ()
    metrics: tuple[VisualMetric, ...] = ()
    note: str = ""
    hint: str = ""
    breakdown: VisualBreakdown | None = None
    practice: tuple[VisualPractice, ...] = ()
    personalized: bool = False
    result_id: str = ""
    result_scope: str = ""
    recommendation_action: str = ""
    voice: VoiceSelection | None = None
    voice_event: str = ""
    voice_facts: tuple[str, ...] = ()

    pose: str | None = None
    v3: bool = field(default=False, repr=False)
    progress: VisualProgress | None = field(default=None, repr=False)
    tiles: tuple[VisualTile, ...] = field(default=(), repr=False)


_SCREEN_POSES = {
    "menu": "peek-bottom-up",
    "trainings": "peek-bottom-up",
    "numbers": "peek-right-down",
    "part2": "peek-right-horizontal",
    "stories": "peek-right-horizontal",
    "types": "peek-right-down",
    "personal_choice": "peek-right-horizontal",
    "progress_numbers": "peek-right-down",
    "number_progress": "tablet-focused",
    "progress_journal": "thinking",
    "training_progress": "tablet-focused",
    "error_review": "thinking",
}


def pose_for_card(card: VisualCard) -> str:
    """Resolve the picture independently from whether the character speaks."""
    if card.pose is not None:
        return card.pose
    if card.voice is not None:
        return card.voice.asset
    if card.screen == "error_review":
        if card.voice_event in {"error_review_solved", "error_review_corrected"}:
            return "phone-happy"
        if card.voice_event == "error_review_solution_viewed":
            return "tablet-focused"
    if card.screen == "training_result":
        counts = card.breakdown
        if counts is not None and counts.independent > 0:
            if counts.independent == counts.total:
                return "phone-happy"
            return "tablet-focused"
        return "thinking"
    return _SCREEN_POSES.get(card.screen, "")
