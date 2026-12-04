"""Select fact-gated comments and compatible poses for optional visual cards."""

from collections import OrderedDict, deque
from dataclasses import dataclass
from hashlib import blake2b

from app.bot.visual_models import VisualCard

_GOOD = ("phone-happy", "arms-crossed-confident", "coffee-right", "coffee-left")
_PERFECT = (*_GOOD, "victory-fist")
_CALM = ("tablet-focused", "thinking")
_RARE_IDS = frozenset(f"BOP-{number}" for number in range(231, 238))


@dataclass(frozen=True)
class VoiceSelection:
    id: str
    text: str
    asset: str

    @property
    def rare(self) -> bool:
        return self.id in _RARE_IDS

    @property
    def is_recommendation(self) -> bool:
        return self.id in {"BOP-077", "BOP-085"}


@dataclass(frozen=True)
class _Phrase:
    text: str
    poses: tuple[str, ...]


_PHRASES = {
    "BOP-001": _Phrase("Пять из пяти. Без подсказок. Сильно.", _PERFECT),
    "BOP-006": _Phrase("Вот это я понимаю.", _PERFECT),
    "BOP-007": _Phrase("А вот это красиво.", _PERFECT),
    "BOP-008": _Phrase("Вопросов нет.", _GOOD),
    "BOP-011": _Phrase("GG. Хорошая тренировка.", _GOOD),
    "BOP-012": _Phrase("Ты сегодня в ударе.", _GOOD),
    "BOP-013": _Phrase("Так, неплохо. Даже очень.", _GOOD),
    "BOP-016": _Phrase("Неплохой камбэк.", _GOOD),
    "BOP-021": _Phrase("Сегодня было тяжеловато.", (*_CALM, "hands-on-head-confused")),
    "BOP-022": _Phrase("Ладно, меняем тактику.", _CALM),
    "BOP-026": _Phrase("Тут ещё есть над чем поработать.", (*_CALM, "shrug-skeptical")),
    "BOP-031": _Phrase("GG WP.", _GOOD),
    "BOP-057": _Phrase("Вот сюда стоит вернуться.", ("thinking",)),
    "BOP-077": _Phrase("Я бы пока остался на этом номере.", ("point-left",)),
    "BOP-085": _Phrase("Я бы сегодня добил неравенства.", ("point-left",)),
    "BOP-114": _Phrase("Продолжим с того места, где остановились.",
                       ("peek-right-horizontal", "coffee-left")),
    "BOP-116": _Phrase("Продолжаем?", ("peek-right-horizontal", "coffee-left")),
    "BOP-120": _Phrase("Ну что, погнали?", ("peek-bottom-up",)),
    "BOP-146": _Phrase("А вот теперь сошлось.", _GOOD),
    "BOP-147": _Phrase("Ага, теперь верно.", _GOOD),
    "BOP-148": _Phrase("Вот, теперь порядок.", _GOOD),
    "BOP-231": _Phrase("Так, кто тут вышел в прайм?", _PERFECT),
    "BOP-232": _Phrase("Имба.", _PERFECT),
    "BOP-233": _Phrase("Плюс аура.", _PERFECT),
    "BOP-234": _Phrase("Абсолют синема.", _PERFECT),
    "BOP-235": _Phrase("Плюс реп.", _PERFECT),
    "BOP-236": _Phrase("Так, это уже подозрительно хорошо.", _GOOD),
    "BOP-237": _Phrase("Математика вышла из чата.", _PERFECT),
}
_LEGACY_POSES = {
    "BOP-011": "phone-happy", "BOP-012": "phone-happy", "BOP-013": "phone-happy",
    "BOP-016": "phone-happy", "BOP-021": "tablet-focused", "BOP-022": "tablet-focused",
    "BOP-026": "thinking", "BOP-057": "thinking", "BOP-077": "point-left",
}
_RECENT_WINDOW = 5
_RECOMMENDATION_SCREENS = {"training_result", "numbers", "types", "progress_numbers"}
_V3_SILENT = {
    "numbers": ("point-left", "coffee-right"),
    "number_progress": _CALM,
    "training_result": _CALM,
}
_V3_PAIRS = {
    "BOP-114": "peek-right-horizontal",
    "BOP-116": "coffee-left",
    "BOP-057": "thinking",
    "BOP-001": "victory-fist",
    "BOP-007": "arms-crossed-confident",
    "BOP-021": "tablet-focused",
    "BOP-022": "thinking",
}


def restore_voice(phrase_id: str, pose_id: str | None = None) -> VoiceSelection | None:
    """Resolve a stored pair or an old phrase-only choice."""
    if not phrase_id and pose_id and any(pose_id in pool for pool in _V3_SILENT.values()):
        return VoiceSelection("", "", pose_id)
    phrase = _PHRASES.get(phrase_id)
    pose = _LEGACY_POSES.get(phrase_id) if pose_id is None else pose_id
    if phrase is None or pose is None or pose not in phrase.poses:
        return None
    return VoiceSelection(phrase_id, phrase.text, pose)


def _recommendations(card: VisualCard) -> tuple[str, ...]:
    if (card.screen not in _RECOMMENDATION_SCREENS or not card.recommendation_action
            or not any(section.entries for section in card.sections)):
        return ()
    lines = ("BOP-077",) if card.voice_event == "recommend_same_number" else ()
    if "recommend_inequalities" in card.voice_facts:
        return (*lines, "BOP-085")
    return lines


def _phrases_for(card: VisualCard, *, allow_rare: bool) -> tuple[str, ...]:
    if card.screen == "number_progress" and card.voice_event == "progress_repeat_error":
        return ("BOP-057",)
    if card.screen == "personal_choice" and card.voice_event == "personal_review":
        return ("BOP-057",)
    if (card.screen == "menu" and card.voice_event == "resume_training"
            and card.recommendation_action == "nav:resume"):
        return ("BOP-114", "BOP-116")
    if card.screen == "error_review" and card.voice_event == "error_review_corrected":
        return ("BOP-146", "BOP-147", "BOP-148")
    recommendations = _recommendations(card)
    if card.screen != "training_result":
        return recommendations
    if not card.result_id.endswith(":final"):
        return ()
    counts = card.breakdown
    if counts is None or counts.total == 0:
        return ()
    facts = frozenset(card.voice_facts)
    if "strong_verified" in facts and counts.independent == counts.total:
        if allow_rare and counts.total >= 5:
            return tuple(sorted(_RARE_IDS))
        good = ("BOP-011", "BOP-012", "BOP-013", "BOP-031") if counts.total >= 4 else ()
        perfect = ("BOP-006", "BOP-007", "BOP-008", *good)
        return ("BOP-001", *perfect) if counts.total == 5 else perfect
    if "recovery_verified" in facts:
        return ("BOP-016",)
    if "strong_result" in facts:
        return ("BOP-011", "BOP-012", "BOP-013")
    if facts & {"hard_verified", "significant_help"}:
        return ("BOP-021", "BOP-022")
    if "mixed_verified" in facts:
        return ("BOP-026",)
    return ()


def voice_for_card(card: VisualCard, selection: VoiceSelection | None) -> VoiceSelection | None:
    """Keep accepted outcome pairs stable; hide pointers whose target is no longer shown."""
    if selection is not None and selection.is_recommendation:
        return selection if selection.id in _recommendations(card) else None
    if card.v3 and card.screen == "menu" and selection and selection.id in {"BOP-114", "BOP-116"}:
        return selection if selection.id in _phrases_for(card, allow_rare=False) else None
    return selection


def voice_candidates(card: VisualCard, *, allow_rare: bool = False) -> tuple[VoiceSelection, ...]:
    phrases = _phrases_for(card, allow_rare=allow_rare)
    spoken = tuple(
        VoiceSelection(phrase_id, _PHRASES[phrase_id].text, pose)
        for phrase_id in phrases
        for pose in _PHRASES[phrase_id].poses
    )
    if not card.v3:
        return spoken
    if card.screen == "menu" and card.voice_event != "resume_training" and card.voice:
        return (card.voice,)
    curated = tuple(line for line in spoken if _V3_PAIRS.get(line.id) == line.asset
                    and (line.id != "BOP-007" or "BOP-001" in phrases))
    silent = (() if spoken and card.screen == "training_result"
              else _V3_SILENT.get(card.screen, ()))
    return (*(curated or spoken), *(
        VoiceSelection("", "", pose) for pose in silent
        if not any(line.asset == pose for line in curated)
    ))


def select_voice(
    card: VisualCard,
    recent: tuple[VoiceSelection, ...] = (),
    *,
    allow_rare: bool = False,
) -> VoiceSelection | None:
    """Pick a compatible pair; history is ordered from oldest to newest."""
    candidates = voice_candidates(card, allow_rare=allow_rare)
    if not candidates:
        return None

    window = recent[-_RECENT_WINDOW:]
    phrases = {selection.id: rank for rank, selection in enumerate(window, 1) if selection.id}
    poses = {selection.asset: rank for rank, selection in enumerate(window, 1)}
    pairs = {selection: rank for rank, selection in enumerate(window, 1)}
    latest = recent[-1] if recent else None
    # Rare lines are spaced farther apart than the ordinary rotation window.
    rare_phrases = {
        selection.id: rank for rank, selection in
        enumerate((item for item in recent if item.rare), 1)
    }

    def priority(line: VoiceSelection) -> tuple[int, int, int, int, int, int]:
        phrase_rank = phrases.get(line.id, 0)
        pose_rank = poses.get(line.asset, 0)
        repeats_phrase = int(bool(line.id) and latest is not None and line.id == latest.id)
        repeats_pose = int(latest is not None and line.asset == latest.asset)
        return (
            repeats_phrase + repeats_pose, repeats_phrase,
            int(phrase_rank > 0) + int(pose_rank > 0), phrase_rank + pose_rank,
            pairs.get(line, 0), rare_phrases.get(line.id, 0),
        )

    key = (card.result_id or repr(card)).encode("utf-8")
    offset = int.from_bytes(blake2b(key, digest_size=4).digest(), "big") % len(candidates)
    return min(candidates[offset:] + candidates[:offset], key=priority)


class DeliveryHistory:
    """Bounded process memory for choices without a durable result history."""

    def __init__(self) -> None:
        self._recent: OrderedDict[int, deque[VoiceSelection]] = OrderedDict()
        self._shown_result: OrderedDict[tuple[int, str], VoiceSelection | None] = OrderedDict()
        self._pending_visits: OrderedDict[tuple[int, str], VoiceSelection | None] = OrderedDict()

    def choose(self, user_id: int, card: VisualCard, visit: str = "") -> VoiceSelection | None:
        event = card.result_id or visit
        key = (user_id, event)
        if event and key in self._shown_result:
            return voice_for_card(card, self._shown_result[key])
        if visit and key in self._pending_visits:
            return voice_for_card(card, self._pending_visits[key])
        selected = select_voice(card, tuple(self._recent.get(user_id, ())))
        if visit:
            self._pending_visits[key] = selected
            if len(self._pending_visits) > 1024:
                self._pending_visits.popitem(last=False)
        return selected

    def record(
        self, user_id: int, card: VisualCard, line: VoiceSelection | None, visit: str = "",
    ) -> None:
        event = card.result_id or visit
        if event:
            key = (user_id, event)
            self._pending_visits.pop(key, None)
            if key in self._shown_result:
                return
            self._shown_result[key] = line
            if len(self._shown_result) > 1024:
                self._shown_result.popitem(last=False)
        if line is not None:
            recent = self._recent.setdefault(user_id, deque(maxlen=_RECENT_WINDOW))
            recent.append(line)
            self._recent.move_to_end(user_id)
            if len(self._recent) > 1024:
                self._recent.popitem(last=False)


delivery_history = DeliveryHistory()
