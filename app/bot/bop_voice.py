"""Fact-gated, approved bop comments for optional visual cards.

The voice bank is an editorial source, not a runtime rule engine. Keep this
small allowlist in sync with its approved wording and conditions.
"""

from collections import OrderedDict, deque
from dataclasses import dataclass
from hashlib import blake2b
from typing import Any
from uuid import UUID

from app.adaptive.session import Session
from app.bot.visual_models import VisualCard


@dataclass(frozen=True)
class VoiceSelection:
    id: str
    text: str
    asset: str


_LINES = {
    "BOP-011": VoiceSelection("BOP-011", "GG. Хорошая тренировка.", "phone-happy"),
    "BOP-012": VoiceSelection("BOP-012", "Ты сегодня в ударе.", "phone-happy"),
    "BOP-013": VoiceSelection("BOP-013", "Так, неплохо. Даже очень.", "phone-happy"),
    "BOP-016": VoiceSelection("BOP-016", "Неплохой камбэк.", "phone-happy"),
    "BOP-021": VoiceSelection("BOP-021", "Сегодня было тяжеловато.", "tablet-focused"),
    "BOP-022": VoiceSelection("BOP-022", "Ладно, меняем тактику.", "tablet-focused"),
    "BOP-026": VoiceSelection("BOP-026", "Тут ещё есть над чем поработать.", "thinking"),
    "BOP-057": VoiceSelection("BOP-057", "Вот сюда стоит вернуться.", "thinking"),
    "BOP-077": VoiceSelection("BOP-077", "Я бы пока остался на этом номере.", "point-left"),
}

NO_PIN = object()


def _result_key(result_id: str) -> tuple[UUID, str] | None:
    session, separator, part = result_id.partition(":")
    if not separator or not (part == "final" or
                             part.startswith("block:") and part[6:].isascii()
                             and part[6:].isdigit() and len(part[6:]) <= 9):
        return None
    try:
        return UUID(session), part
    except ValueError:
        return None


async def load_pinned_voice(repository: Any, user_id: int, result_id: str) -> object:
    """Read an owner-scoped accepted choice, including accepted silence."""
    key = _result_key(result_id)
    pool = getattr(repository, "_pool", None)
    if key is None or pool is None:
        return NO_PIN
    pinned, voice_id = await Session(repository, user_id).pinned_voice(*key)
    if not pinned:
        return NO_PIN
    return _LINES.get(voice_id) if voice_id else None


async def save_pinned_voice(
    repository: Any, user_id: int, result_id: str, line: VoiceSelection | None,
) -> None:
    """Atomically pin the first accepted rendering without replacing other scope keys."""
    key = _result_key(result_id)
    pool = getattr(repository, "_pool", None)
    if key is None or pool is None:
        return
    await Session(repository, user_id).save_voice_pin(
        *key, line.id if line is not None else "",
    )


def _candidates(card: VisualCard) -> tuple[VoiceSelection, ...]:
    """Select only events whose whole claim follows from delivered result facts."""
    if card.screen == "number_progress" and card.voice_event == "progress_repeat_error":
        return (_LINES["BOP-057"],)
    if (card.screen in {"training_result", "numbers", "types", "progress_numbers"}
            and card.voice_event == "recommend_same_number"
            and card.recommendation_action and card.sections):
        return (_LINES["BOP-077"],)
    if card.screen != "training_result" or not card.result_id.endswith(":final"):
        return ()
    counts = card.breakdown
    if counts is None or counts.total == 0:
        return ()
    facts = frozenset(card.voice_facts)
    if "strong_verified" in facts and counts.independent >= 4:
        return tuple(_LINES[key] for key in ("BOP-011", "BOP-012", "BOP-013"))
    if "recovery_verified" in facts:
        return (_LINES["BOP-016"],)
    if "hard_verified" in facts or "significant_help" in facts:
        return tuple(_LINES[key] for key in ("BOP-021", "BOP-022"))
    if "mixed_verified" in facts:
        return (_LINES["BOP-026"],)
    return ()


def select_voice(card: VisualCard, recent_ids: tuple[str, ...] = ()) -> VoiceSelection | None:
    """Deterministic choice for a result; avoid the last five actual deliveries."""
    candidates = _candidates(card)
    if not candidates:
        return None
    key = (card.result_id or repr(card)).encode("utf-8")
    offset = int.from_bytes(blake2b(key, digest_size=4).digest(), "big") % len(candidates)
    ordered = candidates[offset:] + candidates[:offset]
    return next((line for line in ordered if line.id not in recent_ids), None)


class DeliveryHistory:
    """In-process memory; only record after Telegram confirms a delivery."""

    def __init__(self) -> None:
        self._recent: OrderedDict[int, deque[str]] = OrderedDict()
        self._shown_result: OrderedDict[tuple[int, str], VoiceSelection | None] = OrderedDict()

    def choose(self, user_id: int, card: VisualCard) -> VoiceSelection | None:
        key = (user_id, card.result_id)
        if card.result_id and key in self._shown_result:
            pinned = self._shown_result[key]
            return pinned if pinned in _candidates(card) else None
        return select_voice(card, tuple(self._recent.get(user_id, ())))

    def pinned(self, user_id: int, result_id: str) -> object:
        if not result_id:
            return NO_PIN
        return self._shown_result.get((user_id, result_id), NO_PIN)

    def remember_pin(self, user_id: int, result_id: str, line: VoiceSelection | None) -> None:
        key = (user_id, result_id)
        self._shown_result[key] = line
        self._shown_result.move_to_end(key)
        if len(self._shown_result) > 1024:
            self._shown_result.popitem(last=False)

    def record(self, user_id: int, card: VisualCard, line: VoiceSelection | None) -> None:
        if line is not None:
            recent = self._recent.setdefault(user_id, deque(maxlen=5))
            recent.append(line.id)
            self._recent.move_to_end(user_id)
            if len(self._recent) > 1024:
                self._recent.popitem(last=False)
        if card.result_id:
            key = (user_id, card.result_id)
            if key not in self._shown_result:
                self.remember_pin(user_id, card.result_id, line)


delivery_history = DeliveryHistory()
