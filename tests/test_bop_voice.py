"""Approved copy is used only when the card proves its claim."""

import json
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pytest

from app.bot.bop_voice import DeliveryHistory, VoiceSelection, restore_voice, select_voice
from app.bot.visual_models import VisualBreakdown, VisualCard, VisualEntry, VisualSection


def _result(
    counts: VisualBreakdown, identity: str = "run:final", facts: tuple[str, ...] = (),
) -> VisualCard:
    return VisualCard(
        "training_result", "Итог", breakdown=counts, result_id=identity, voice_facts=facts,
    )


def _perfect(total: int, index: int = 0) -> VisualCard:
    return _result(VisualBreakdown(total, 0, 0, 0), f"run-{index}:final", ("strong_verified",))


def _sample(card: VisualCard, *, allow_rare: bool = False) -> set[VoiceSelection]:
    choices = set()
    for index in range(300):
        trial = replace(card, result_id=f"{index}:final")
        line = select_voice(trial, allow_rare=allow_rare)
        if line is not None:
            choices.add(line)
    return choices


def test_ideal_exact_five_and_rare_use_only_verified_facts() -> None:
    source = Path(__file__).parents[1] / "docs/design/bop-character/voice/bop_mvp_v0.2.json"
    bank = json.loads(source.read_text(encoding="utf-8"))
    approved = {
        row["id"]: row["text"] for row in bank["entries"]
        if row["copy_status"] == "wording_approved"
    }
    expected_perfect = {
        "BOP-006", "BOP-007", "BOP-008", "BOP-011", "BOP-012", "BOP-013", "BOP-031",
    }
    five = _sample(_perfect(5))
    ten = _sample(_perfect(10))
    rare = _sample(_perfect(5), allow_rare=True)
    assert {line.id for line in five} == expected_perfect | {"BOP-001"}
    assert {line.id for line in ten} == expected_perfect
    assert {line.id for line in rare} == {f"BOP-{i}" for i in range(231, 238)}
    assert all(approved[line.id] == line.text for line in five | ten | rare)
    assert not any(line.rare for line in _sample(_perfect(4), allow_rare=True))
    assert {line.asset for line in ten} == {
        "arms-crossed-confident", "phone-happy", "coffee-left", "coffee-right", "victory-fist",
    }
    assert {line.asset for line in ten if line.id == "BOP-011"} == {
        "arms-crossed-confident", "phone-happy", "coffee-left", "coffee-right",
    }
    assert select_voice(replace(_perfect(5), result_id="run:block:5"), allow_rare=True) is None
    assert select_voice(replace(_perfect(5), voice_facts=()), allow_rare=True) is None
    assert select_voice(replace(_perfect(5), breakdown=VisualBreakdown(4, 1, 0, 0))) is None


@pytest.mark.parametrize(("facts", "allowed", "poses"), [
    (("mixed_verified",), {"BOP-026"}, {"tablet-focused", "thinking", "shrug-skeptical"}),
    (("mixed_verified", "significant_help"), {"BOP-021", "BOP-022"},
     {"tablet-focused", "thinking", "hands-on-head-confused"}),
    (("hard_verified",), {"BOP-021", "BOP-022"},
     {"tablet-focused", "thinking", "hands-on-head-confused"}),
    (("hard_verified", "recovery_verified"), {"BOP-016"},
     {"phone-happy", "arms-crossed-confident", "coffee-left", "coffee-right"}),
])
def test_result_voice_priority(
    facts: tuple[str, ...], allowed: set[str], poses: set[str],
) -> None:
    choices = _sample(_result(VisualBreakdown(2, 1, 2, 0), facts=facts), allow_rare=True)
    assert {line.id for line in choices} == allowed
    assert {line.asset for line in choices} == poses
    assert select_voice(_result(VisualBreakdown(0, 0, 0, 5))) is None


def test_rotates_phrase_pose_and_pair_and_preserves_confirmed_pin() -> None:
    history = DeliveryHistory()
    lines = []
    for index in range(12):
        card = _perfect(10, index)
        line = history.choose(42, card)
        assert line is not None
        assert history.choose(42, card) == line  # Preview and failed sends never record.
        assert history.choose(43, card) == select_voice(card)
        history.record(42, card, line)
        assert history.choose(42, card) == line
        history.record(42, card, line)  # Reopen doesn't advance the history.
        lines.append(line)
    assert len(history._recent[42]) == 5
    assert all(a.id != b.id and a.asset != b.asset for a, b in pairwise(lines))
    assert len(set(lines[:5])) == 5
    assert history.choose(42, _perfect(10)) == lines[0]


def test_small_pool_cycles_and_pinned_silence_stays_silent() -> None:
    history = DeliveryHistory()
    choices = []
    for index in range(8):
        card = _result(VisualBreakdown(2, 1, 2, 0), f"recent-{index}:final", ("mixed_verified",))
        line = history.choose(42, card)
        assert line is not None and line.id == "BOP-026"
        choices.append(line.asset)
        history.record(42, card, line)
    assert all(first != second for first, second in pairwise(choices))
    assert len(set(choices)) == 3
    silent = _result(VisualBreakdown(5, 0, 0, 0), "silent:final")
    history.record(42, silent, None)
    assert history.choose(42, replace(silent, voice_facts=("strong_verified",))) is None


def test_restores_old_and_new_pair() -> None:
    assert restore_voice("BOP-013") == restore_voice("BOP-013", "phone-happy")
    assert restore_voice("BOP-026") == restore_voice("BOP-026", "thinking")
    assert restore_voice("BOP-026", "tablet-focused") != restore_voice("BOP-026")
    assert restore_voice("BOP-026", "victory-fist") is None
    assert restore_voice("") is None


def test_pinned_pointer_requires_current_visible_recommendation() -> None:
    history = DeliveryHistory()
    identified = VisualCard(
        "training_result", "Итог", result_id="run:final",
        voice_event="recommend_same_number", recommendation_action="train:family:x",
        sections=(VisualSection("Что повторить", (VisualEntry("Тип x"),)),),
    )
    assert history.choose(42, identified) is None
    chosen = restore_voice("BOP-077")
    assert chosen is not None and chosen.is_recommendation
    history.record(42, identified, chosen)
    assert history.choose(42, replace(identified, voice_event="")) is None
    assert history.choose(42, replace(identified, recommendation_action="")) is None
    assert history.choose(42, replace(identified, sections=())) is None
    assert history.choose(42, identified) == chosen


def test_inequality_recommendation_and_progress_require_facts() -> None:
    progress = VisualCard("number_progress", "№6", voice_event="progress_repeat_error")
    assert (choice := select_voice(progress)) is not None and choice.id == "BOP-057"
    assert select_voice(replace(progress, voice_event="")) is None
    recommendation = VisualCard(
        "training_result", "Итог", result_id="run:final",
        voice_facts=("recommend_inequalities",), recommendation_action="train:number:13",
        sections=(VisualSection("Что повторить", (VisualEntry("№13 · тип"),)),),
    )
    assert select_voice(recommendation) is None
    assert select_voice(replace(recommendation, screen="numbers")).id == "BOP-085"
    assert select_voice(replace(recommendation, voice_facts=())) is None
    assert select_voice(replace(recommendation, recommendation_action="")) is None

def test_visual_menu_and_corrected_replay_require_current_facts() -> None:
    menu = VisualCard("menu", "Главное меню", voice_event="resume_training")
    assert select_voice(menu) is None
    assert select_voice(replace(menu, recommendation_action="nav:resume")).id in {
        "BOP-114", "BOP-116",
    }
    review = VisualCard("error_review", "Итог повтора", voice_event="error_review_solved")
    assert select_voice(review) is None
    corrected = replace(review, voice_event="error_review_corrected")
    assert select_voice(corrected).id in {"BOP-146", "BOP-147", "BOP-148"}
