"""Approved copy is used only when the card proves its claim."""

import json
from pathlib import Path

from app.bot.bop_voice import DeliveryHistory, VoiceSelection, select_voice
from app.bot.visual_models import VisualBreakdown, VisualCard, VisualEntry, VisualSection


def _result(
    counts: VisualBreakdown, identity: str = "run:final", facts: tuple[str, ...] = (),
) -> VisualCard:
    return VisualCard(
        "training_result", "Итог", breakdown=counts, result_id=identity, voice_facts=facts,
    )


def test_result_voice_gates_and_approved_source() -> None:
    source = Path(__file__).parents[1] / "docs/design/bop-character/voice/bop_mvp_v0.2.json"
    bank = json.loads(source.read_text(encoding="utf-8"))
    approved = {
        row["id"]: row for row in bank["entries"] if row["copy_status"] == "wording_approved"
    }
    for counts, fact, allowed in (
        (VisualBreakdown(5, 0, 0, 0), "strong_verified", {"BOP-011", "BOP-012", "BOP-013"}),
        (VisualBreakdown(3, 0, 2, 0), "recovery_verified", {"BOP-016"}),
        (VisualBreakdown(2, 1, 2, 0), "significant_help", {"BOP-021", "BOP-022"}),
        (VisualBreakdown(2, 1, 2, 0), "hard_verified", {"BOP-021", "BOP-022"}),
        (VisualBreakdown(2, 1, 0, 2), "mixed_verified", {"BOP-026"}),
    ):
        line = select_voice(_result(counts, facts=(fact,)))
        assert line is not None and line.id in allowed
        assert approved[line.id]["text"] == line.text
    assert select_voice(_result(VisualBreakdown(0, 0, 0, 5))) is None
    assert select_voice(_result(VisualBreakdown(1, 0, 0, 0), "run:block:1")) is None
    assert select_voice(_result(VisualBreakdown(5, 0, 0, 0))) is None


def test_recent_deliveries_and_stable_repeat() -> None:
    history = DeliveryHistory()
    first = _result(VisualBreakdown(5, 0, 0, 0), "first:final", ("strong_verified",))
    line = history.choose(42, first)
    assert line is not None
    # Preview and failed sends do not affect the next selection.
    assert history.choose(42, first) == line
    history.record(42, first, line)
    assert history.choose(42, first) == line
    second = _result(VisualBreakdown(5, 0, 0, 0), "second:final", ("strong_verified",))
    assert history.choose(42, second) != line
    assert history.choose(43, second) == select_voice(second)
    history.record(42, first, line)  # Reopening counts as a shown line, but stays pinned.
    assert tuple(history._recent[42]) == (line.id, line.id)


def test_silent_result_stays_silent_and_recent_pool_recovers() -> None:
    history = DeliveryHistory()
    strong = VisualBreakdown(5, 0, 0, 0)
    for index in range(3):
        card = _result(strong, f"prior-{index}:final", ("strong_verified",))
        line = history.choose(42, card)
        assert line is not None
        history.record(42, card, line)
    silent = _result(strong, "silent:final", ("strong_verified",))
    assert history.choose(42, silent) is None
    history.record(42, silent, None)
    for index in range(5):
        history.record(
            42, VisualCard("number_progress", "Прогресс"),
            VoiceSelection(f"other-{index}", "test", "thinking"),
        )
    assert history.choose(42, silent) is None
    assert history.choose(42, _result(strong, "new:final", ("strong_verified",))) is not None


def test_pinned_pointer_requires_current_visible_recommendation() -> None:
    history = DeliveryHistory()
    identified = VisualCard(
        "training_result", "Итог", result_id="run:final",
        voice_event="recommend_same_number", recommendation_action="train:family:x",
        sections=(VisualSection("Что повторить", (VisualEntry("Тип x"),)),),
    )
    chosen = history.choose(42, identified)
    assert chosen is not None and chosen.id == "BOP-077"
    history.record(42, identified, chosen)
    assert history.choose(42, VisualCard(
        "training_result", "Итог", result_id="run:final",
        sections=identified.sections,
    )) is None
    assert history.choose(42, VisualCard(
        "training_result", "Итог", result_id="run:final",
        voice_event="recommend_same_number", sections=identified.sections,
    )) is None
    assert history.choose(42, identified) == chosen


def test_progress_target_and_recommendation_need_explicit_facts() -> None:
    progress = VisualCard("number_progress", "№6", voice_event="progress_repeat_error")
    assert select_voice(progress).id == "BOP-057"
    assert select_voice(VisualCard("number_progress", "№6")) is None
    recommendation = VisualCard(
        "training_result", "Итог", result_id="run:final",
        voice_event="recommend_same_number", recommendation_action="train:family:x",
        sections=(VisualSection("Что повторить", (VisualEntry("№6 · тип"),)),),
    )
    assert select_voice(recommendation).id == "BOP-077"
    assert select_voice(VisualCard(
        "training_result", "Итог", result_id="run:final",
        voice_event="recommend_same_number", sections=recommendation.sections,
    )) is None
