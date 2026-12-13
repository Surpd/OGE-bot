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
    independent_label: str = "Самостоятельно"

    @property
    def total(self) -> int:
        return self.independent + self.assisted + self.unsolved + self.skipped


@dataclass(frozen=True)
class VisualPractice:
    label: str
    count: int
    target: int
    confirmed: bool = False
    status_override: str = ""

    @property
    def status(self) -> str:
        if self.status_override:
            return self.status_override
        if self.confirmed:
            return "Тип закреплён"
        remaining = self.target - self.count
        if remaining % 10 == 1 and remaining % 100 != 11:
            label = "самостоятельное решение"
        elif 2 <= remaining % 10 <= 4 and not 12 <= remaining % 100 <= 14:
            label = "самостоятельных решения"
        else:
            label = "самостоятельных решений"
        return f"Ещё {remaining} {label} для закрепления"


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


@dataclass(frozen=True)
class VisualTile:
    number: int
    correct: int
    answered: int
    rate: str
    enough: bool
    status: str = ""
    stage: str = ""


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
