import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageReplyMarkup
from aiogram.types import CallbackQuery, Chat, InlineKeyboardMarkup, Message, PhotoSize, User

from app.adaptive.planner import PlanResult, SelectionReason
from app.bot import adaptive, mixed_training, progress
from app.bot.result_cards import result_caption, result_card, result_fallback
from app.bot.visual_models import VisualPractice
from app.config import get_settings
from app.persistence.mixed_training import MixedTrainingRepository
from app.persistence.repository import MemoryRepository
from app.persistence.training_insights import summarize


def _message(message_id, **kwargs):
    return Message(
        message_id=message_id, date=datetime.now(UTC), chat=Chat(id=42, type="private"), **kwargs,
    )


def test_result_overflow_moves_detail_to_action_and_preserves_text_fallback():
    practice = tuple(
        VisualPractice(f"Длинное название типа {i} " + "геометрия " * 5, i % 3, 3)
        for i in range(24)
    )
    card = result_card("Итог", 5, 3, 2, 1, practice=practice)
    caption, needs_details = result_caption(card, "Хочешь продолжить?")
    assert caption == "Хочешь продолжить?" and needs_details
    assert result_caption(card) == (None, True)
    fallback = result_fallback(card)
    assert all(item.label in fallback for item in practice)


def test_result_voice_facts_require_complete_verified_counts():
    totals = {"issued": 5, "completed": 5, "solved": 5, "independent": 5,
              "skipped": 0, "hinted": 0, "reviewed": 0}
    strong = adaptive._result_card("Итог", totals, [], is_final=True)
    assert strong.voice_facts == ("strong_verified",)
    disputed = adaptive._result_card("Итог", {**totals, "wrong_tasks": 1}, [], is_final=True)
    assert "strong_verified" not in disputed.voice_facts
    assert adaptive._result_card("Блок", totals, []).voice_facts == ()
    assert adaptive._result_card("Итог", {**totals, "completed": 4}, [],
                                 is_final=True).voice_facts == ()
    assisted = adaptive._result_card("Итог", {**totals, "independent": 2, "hinted": 2},
                                     [], is_final=True)
    assert assisted.voice_facts == ("significant_help", "mixed_verified")
    hard = adaptive._result_card("Итог", {
        **totals, "solved": 0, "independent": 0, "wrong_tasks": 3,
    }, [], is_final=True)
    assert hard.voice_facts == ("hard_verified",)
    assert hard.note == "Ошибки в заданиях: 3"
    long_session = {**totals, "issued": 100, "completed": 100, "solved": 98,
                    "independent": 98, "wrong_tasks": 2}
    assert adaptive._result_card("Итог", long_session, [], is_final=True).voice_facts == (
        "mixed_verified",
    )
    retry = adaptive._result_card("Итог", {
        **totals, "independent": 4, "wrong_tasks": 1,
    }, [], is_final=True)
    assert retry.voice_facts == ("mixed_verified",)
    skipped = adaptive._result_card("Итог", {
        **totals, "solved": 0, "independent": 0, "skipped": 5, "wrong_tasks": 0,
    }, [], is_final=True)
    assert skipped.voice_facts == ()
    sequence = [
        {"skill": "OGE09-L1", "position": 0, "reason": "gap_opened",
         "before_state": None, "after_state": json.dumps({"practice": 0})},
        {"skill": "OGE09-L1", "position": 3, "reason": "gap_closed",
         "before_state": json.dumps({"practice": 2}),
         "after_state": json.dumps({"practice": 3})},
    ]
    assert "recovery_verified" in adaptive._result_card(
        "Итог", totals, sequence, is_final=True,
    ).voice_facts
    assert "recovery_verified" not in adaptive._result_card(
        "Итог", totals, sequence[1:], is_final=True,
    ).voice_facts


def test_result_keeps_all_changed_families_with_their_own_streaks():
    families = ("OGE09-L1", "OGE13-L01", "OGE19-LINES-ANGLES", "OGE11-F01")
    changes = [
        {"skill": family, "reason": "independent_success", "before_state": None,
         "after_state": json.dumps({"practice": index % 3 + 1, "stage": "practice"})}
        for index, family in enumerate(families)
    ]
    practice = adaptive._practice_changes(changes)
    assert len(practice) == 4
    assert sorted(item.count for item in practice) == [1, 1, 2, 3]
    assert {item.label for item in practice} == {adaptive.title(family) for family in families}
    assert all(item.status for item in practice)


async def test_number_progress_keeps_overview_anchor_and_real_stats(monkeypatch):
    insights = summarize([])
    insights["numbers"][9].update(correct=4, answered_tasks=6, unknown_assistance=2)
    insights.update(independent_count=1)
    monkeypatch.setattr(progress, "visual_enabled", lambda *_: True)
    monkeypatch.setattr(progress, "training_insights", AsyncMock(return_value=insights))
    monkeypatch.setattr(progress, "_include_family_states", AsyncMock())
    capture = AsyncMock(return_value=_message(11))
    monkeypatch.setattr("app.bot.presentation.send_text", capture)
    send_overview = AsyncMock(return_value=True)
    monkeypatch.setattr("app.bot.progress_image.send_progress_image", send_overview)
    delete = AsyncMock()
    monkeypatch.setattr(Message, "delete", delete)
    photo = PhotoSize(file_id="photo", file_unique_id="photo", width=600, height=600)
    overview = _message(9, photo=[photo])
    picker = _message(10, reply_to_message=overview)
    repository = MemoryRepository()

    await progress.progress_navigation(picker, repository, 42, "number:9")
    card = capture.await_args.kwargs["visual"]
    assert [(m.value, m.label) for m in card.metrics] == [
        ("4/6", "Верно"), ("67%", "Успешность"), ("1", "Новых самостоятельно"),
    ]
    assert any(
        entry.label.startswith("Подсказка:") and "неизвестно — 2" in entry.label
        for entry in card.sections[0].entries
    )
    kwargs = capture.await_args.kwargs
    assert kwargs["reply_parameters"].message_id == overview.message_id
    actions = [b.callback_data for row in kwargs["reply_markup"].inline_keyboard for b in row]
    assert "progress:numhist:9:0" in actions and "progress:details" in actions
    assert "Решено правильно: 4 из 6" in capture.await_args.args[2]
    delete.assert_awaited_once()

    detail = _message(11, photo=[photo], reply_to_message=overview)
    await progress.progress_navigation(detail, repository, 42, "summary")
    assert send_overview.await_args.args[0] == overview
    assert send_overview.await_args.kwargs["edit_existing"] is True


async def test_checkpoint_keeps_slot_range_values_and_prompt(monkeypatch):
    monkeypatch.setattr(adaptive, "visual_enabled", lambda *_: True)
    send = AsyncMock(return_value=_message(71))
    monkeypatch.setattr(adaptive, "send_text", send)
    selected = SelectionReason(0, "OGE19-LINES-ANGLES", 19, "Неочевидная причина", 3)
    monkeypatch.setattr(adaptive, "_learner_inputs", AsyncMock(return_value=([], {})))
    monkeypatch.setattr(adaptive, "_select", lambda *args, **kwargs: PlanResult((), (selected,)))
    problem_id = uuid4()
    delta = {
        "skill": "OGE09-L1", "reason": "independent_success", "before_state": None,
        "after_state": json.dumps({"practice": 2, "stage": "practice"}),
    }
    store = SimpleNamespace(
        learner=42,
        summary_deltas=AsyncMock(return_value=[delta]),
        totals=AsyncMock(return_value={
            "solved": 3, "independent": 1, "skipped": 1, "issued": 5, "hinted": 2, "reviewed": 1,
        }),
        excluded_for_learner=AsyncMock(return_value=[]),
        difficulties=AsyncMock(return_value={}),
        set_prompt=AsyncMock(),
    )
    repository = SimpleNamespace(personal_enabled=AsyncMock(return_value=True))
    row = {
        "position": 9, "id": "training", "problem": problem_id, "strategy": "number",
        "scope": json.dumps({"number": 3, "story": "TYRES"}),
    }
    await adaptive.checkpoint(_message(70), repository, store, row)
    store.summary_deltas.assert_awaited_once_with("training", from_position=5)
    store.totals.assert_awaited_once_with("training", from_position=5)
    store.difficulties.assert_awaited_once_with("training", from_position=5)
    card = send.await_args.kwargs["visual"]
    assert card.title == "Результат тренировки"
    assert card.subtitle == "№3 · Шины\nЗадания 6–10"
    assert [m.value for m in card.metrics] == ["3/5", "1/5"]
    assert card.note == "С подсказками: 2 · Открыто разборов: 1"
    assert card.breakdown.total == 5
    assert (card.breakdown.independent, card.breakdown.assisted, card.breakdown.unsolved,
            card.breakdown.skipped) == (1, 2, 1, 1)
    assert card.sections[0].entries[0].label == "№19 · Прямые и углы"
    assert card.result_id == "training:block:10"
    assert card.result_scope == "Задания 6–10"
    assert card.recommendation_action == "train:family:OGE19-LINES-ANGLES"
    assert [(item.count, item.target) for item in card.practice] == [(2, 3)]
    assert "Ещё 1 самостоятельное решение для закрепления" in send.await_args.args[2]
    assert "0/3" not in send.await_args.args[2]
    assert send.await_args.kwargs["visual_caption"] == "Хочешь продолжить?"
    assert send.await_args.args[2].endswith("Хочешь продолжить?")
    markup = send.await_args.kwargs["reply_markup"]
    controls = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert controls == [
        f"ad:continue:{problem_id}", f"ad:finish:{problem_id}",
        "train:family:OGE19-LINES-ANGLES", f"ad:menu:{problem_id}",
    ]
    assert [b.text for row in markup.inline_keyboard for b in row] == [
        "Ещё 5 заданий →", "Завершить", adaptive._recommendation_action(selected)[0], "В меню",
    ]
    store.set_prompt.assert_awaited_once_with(42, str(problem_id), 71)

    store.difficulties.side_effect = RuntimeError("fixture detail")
    await adaptive.checkpoint(_message(70), repository, store, row)
    assert send.await_args.kwargs["visual"].sections == ()
    assert send.await_args.kwargs["visual_caption"] == "Хочешь продолжить?"

    monkeypatch.setattr(adaptive, "visual_enabled", lambda *_: False)
    await adaptive.checkpoint(_message(70), repository, store, row)
    assert send.await_args.kwargs["visual"] is None
    assert send.await_args.kwargs["visual_caption"] is None
    assert "Самостоятельно: 1 из 5" in send.await_args.args[2]
    assert "серия 0 из 3 → 2 из 3" in send.await_args.args[2]


async def test_completion_keeps_recommendation_action_and_uses_short_fallback(monkeypatch):
    family = "OGE19-LINES-ANGLES"
    selected = SelectionReason(0, family, 19, "по №19 верно 3 из 6", 10)
    monkeypatch.setattr(adaptive, "visual_enabled", lambda *_: True)
    monkeypatch.setattr(adaptive, "_learner_inputs", AsyncMock(return_value=([], {})))
    monkeypatch.setattr(adaptive, "_select", lambda *args, **kwargs: PlanResult((), (selected,)))
    send = AsyncMock(return_value=_message(71))
    monkeypatch.setattr(adaptive, "send_text", send)
    repository = SimpleNamespace(
        personal_enabled=AsyncMock(return_value=True), save_user_state=AsyncMock(),
    )
    store = SimpleNamespace(
        learner=42,
        summary_deltas=AsyncMock(return_value=[]),
        totals=AsyncMock(return_value={"solved": 1, "independent": 1, "skipped": 1, "issued": 5}),
        excluded_for_learner=AsyncMock(return_value=[]),
        difficulties=AsyncMock(return_value={}),
    )
    await adaptive.completion(
        _message(70), repository, store, {"id": "done", "strategy": "family"},
        "Тренировка завершена.",
    )
    card = send.await_args.kwargs["visual"]
    assert card.sections[0].entries[0].label == "№19 · Прямые и углы"
    assert card.recommendation_action == f"train:family:{family}"
    assert card.result_id == "done:final"
    assert card.result_scope == "Вся тренировка · всего заданий: 5"
    assert card.practice == ()
    fallback = send.await_args.args[2]
    assert "Что повторить" in fallback and "№19 · Прямые и углы" in fallback
    assert selected.reason not in fallback
    buttons = send.await_args.kwargs["reply_markup"].inline_keyboard
    assert buttons[0][0].callback_data == f"train:family:{family}"
    assert [button.text for row in buttons[1:] for button in row] == [
        "К тренировкам", "Мой прогресс", "В меню",
    ]
    assert send.await_args.kwargs["edit_existing"] is False

    monkeypatch.setattr(adaptive, "_select", lambda *args, **kwargs: (_ for _ in ()).throw(
        RuntimeError("recommendation unavailable"),
    ))
    await adaptive.completion(
        _message(70), repository, store, {"id": "done", "strategy": "family"},
        "Тренировка завершена.",
    )
    assert send.await_args.kwargs["visual"].recommendation_action == ""
    assert send.await_args.kwargs["visual"].sections == ()
    assert all(not button.callback_data.startswith("train:family:")
               for row in send.await_args.kwargs["reply_markup"].inline_keyboard
               for button in row)


async def test_result_details_use_only_saved_deltas_in_requested_block(monkeypatch):
    session_id = uuid4()
    changes = [
        {"position": position, "skill": "OGE09-L1", "reason": "independent_success",
         "before_state": None,
         "after_state": json.dumps({"practice": position, "stage": "practice"})}
        for position in (1, 7)
    ]
    store = SimpleNamespace(summary_deltas=AsyncMock(return_value=changes))
    monkeypatch.setattr(adaptive, "Session", lambda *_: store)
    monkeypatch.setattr(adaptive, "get_settings", lambda: SimpleNamespace(
        oge_adaptive_enabled=True,
    ))
    monkeypatch.setattr(adaptive, "send_text", send := AsyncMock(return_value=_message(72)))
    monkeypatch.setattr(adaptive, "answer_callback", AsyncMock())
    repository = SimpleNamespace(claim_navigation_message=AsyncMock(return_value=True))
    callback = CallbackQuery(
        id="details", from_user=User(id=42, is_bot=False, first_name="Student"),
        chat_instance="details", message=_message(71),
        data=f"train:r:{session_id.hex}:0:5:0~abc123",
    )
    await adaptive.callback(callback, repository)
    store.summary_deltas.assert_awaited_once_with(session_id, from_position=0)
    text = send.await_args.args[2]
    assert "задания 1–5" in text
    assert "Ещё 2 самостоятельных решения" in text
    assert "Ещё -4" not in text


async def test_checkpoint_overflow_keeps_finish_and_scoped_details(monkeypatch):
    from app.adaptive.skills import _STORIES
    from app.bot.navigation import prepare_navigation_markup

    monkeypatch.setattr(adaptive, "visual_enabled", lambda *_: True)
    monkeypatch.setattr(adaptive, "send_text", send := AsyncMock(return_value=_message(72)))
    repository = SimpleNamespace(personal_enabled=AsyncMock(return_value=False))
    session_id, problem_id = uuid4(), uuid4()
    deltas = [
        {"skill": family,
         "reason": "independent_success", "before_state": None,
         "after_state": json.dumps({"practice": 1, "stage": "practice"})}
        for family in list(_STORIES)[:24]
    ]
    store = SimpleNamespace(
        learner=42, summary_deltas=AsyncMock(return_value=deltas),
        totals=AsyncMock(return_value={"issued": 5, "solved": 3, "independent": 2,
                                            "skipped": 1}), set_prompt=AsyncMock(),
    )
    await adaptive.checkpoint(_message(71), repository, store, {
        "id": session_id, "problem": problem_id, "position": 4,
        "strategy": "number", "scope": {"number": 9},
    })
    kwargs = send.await_args.kwargs
    assert kwargs["visual"] is not None
    assert len(kwargs["visual_caption"]) <= 1024
    markup = kwargs["reply_markup"]
    callbacks = [button.callback_data for row in markup.inline_keyboard for button in row]
    details = next(data for data in callbacks if data.startswith("train:r:"))
    assert len(details.encode()) <= 51
    assert f"ad:finish:{problem_id}" in callbacks
    assert adaptive._checkpoint_button(_message(71, reply_markup=prepare_navigation_markup(
        markup,
    )), problem_id) is not None

    repository.save_user_state = AsyncMock()
    store.totals.return_value = {"issued": 30, "solved": 26, "independent": 24, "skipped": 1}
    await adaptive.completion(_message(71), repository, store, {"id": session_id},
                              "Завершено", edit_existing=True)
    fallback = send.await_args.args[2]
    assert len(fallback.encode("utf-16-le")) // 2 <= 1024
    assert "26 из 30" in fallback and "Все типы" in fallback
    assert any(b.callback_data == f"train:r:{session_id.hex}:0:30:0"
               for row in send.await_args.kwargs["reply_markup"].inline_keyboard for b in row)


def _checkpoint_fixture(action, *, checkpoint=True):
    problem = uuid4()
    row = {
        "id": uuid4(), "strategy": "family", "scope": {"family": "OGE09-L1"},
        "plan": json.dumps(["OGE09-L1"] * 10), "position": 9 if checkpoint else 6,
        "problem": problem, "prompt": 100, "outcome": "solved", "revision": 2,
    }
    buttons = [[adaptive.button("Завершить", f"ad:finish:{problem}")]]
    if checkpoint:
        buttons[0].insert(0, adaptive.button("Ещё 5 заданий →", f"ad:continue:{problem}"))
    callback = CallbackQuery(
        id="checkpoint", from_user=User(id=42, is_bot=False, first_name="Student"),
        chat_instance="checkpoint", message=_message(100, reply_markup=InlineKeyboardMarkup(
            inline_keyboard=buttons,
        )), data=f"ad:{action}:{problem}",
    )
    return row, callback


@pytest.mark.parametrize("edit_rejected", [False, True])
async def test_checkpoint_continue_retires_old_keyboard_after_claim(monkeypatch, edit_rejected):
    row, callback = _checkpoint_fixture("continue")
    following = {**row, "problem": uuid4(), "position": 10, "prompt": 101}
    store = SimpleNamespace(current=AsyncMock(side_effect=[row, following]),
                            act=AsyncMock(return_value="next"))
    settings = SimpleNamespace(oge_adaptive_enabled=True)
    monkeypatch.setattr(adaptive, "get_settings", lambda: settings)
    monkeypatch.setattr(adaptive, "visual_enabled", lambda *_: False)
    monkeypatch.setattr(adaptive, "Session", lambda *_: store)
    monkeypatch.setattr(adaptive, "_mode_plan", lambda *_args, **_kwargs: ["OGE09-L1"] * 5)
    present = AsyncMock()
    monkeypatch.setattr(adaptive, "present", present)
    reject = TelegramBadRequest(
        method=EditMessageReplyMarkup(chat_id=42, message_id=100),
        message="message is not editable",
    )
    edit = AsyncMock(side_effect=reject if edit_rejected else None)
    monkeypatch.setattr(Message, "edit_reply_markup", edit)
    answer = AsyncMock()
    monkeypatch.setattr(adaptive, "answer_callback", answer)
    repository = SimpleNamespace(user_state=AsyncMock(return_value="adaptive"))

    await adaptive.callback(callback, repository)
    await adaptive.callback(callback, repository)

    store.act.assert_awaited_once_with(
        row["problem"], 100, "continue", session_id=row["id"],
        position=9, revision=2, next_block=["OGE09-L1"] * 5,
    )
    edit.assert_awaited_once_with(reply_markup=None)
    present.assert_awaited_once_with(callback.message, repository, 42)
    answer.assert_awaited_with(callback, "Это задание уже сменилось.")


@pytest.mark.parametrize(("checkpoint", "enabled"), [(True, True), (True, False), (False, True)])
async def test_finish_edits_only_checkpoint_and_reports_all_issued_slots(
    monkeypatch, checkpoint, enabled,
):
    row, callback = _checkpoint_fixture("finish", checkpoint=checkpoint)
    issued = 10 if checkpoint else 7
    store = SimpleNamespace(
        learner=42, current=AsyncMock(side_effect=[row, None]),
        act=AsyncMock(return_value="finished"),
        totals=AsyncMock(return_value={"issued": issued, "solved": 4, "independent": 2}),
        summary_deltas=AsyncMock(return_value=[]),
    )
    settings = SimpleNamespace(oge_adaptive_enabled=True)
    monkeypatch.setattr(adaptive, "get_settings", lambda: settings)
    monkeypatch.setattr(adaptive, "visual_enabled", lambda *_: enabled)
    monkeypatch.setattr(adaptive, "Session", lambda *_: store)
    monkeypatch.setattr(adaptive, "answer_callback", AsyncMock())
    send = AsyncMock(return_value=callback.message)
    monkeypatch.setattr(adaptive, "send_text", send)
    repository = SimpleNamespace(
        user_state=AsyncMock(return_value="adaptive"), save_user_state=AsyncMock(),
        personal_enabled=AsyncMock(return_value=False),
    )

    await adaptive.callback(callback, repository)
    await adaptive.callback(callback, repository)

    send.assert_awaited_once()
    store.totals.assert_awaited_once_with(row["id"])
    assert send.await_args.args[0] is callback.message
    assert send.await_args.kwargs["edit_existing"] is checkpoint
    expected = "Тренировка завершена\n" if checkpoint else "Тренировка завершена досрочно\n"
    assert send.await_args.args[2].startswith(expected)
    assert f"Решено верно: 4 из {issued}" in send.await_args.args[2]
    if enabled:
        assert send.await_args.kwargs["visual"].breakdown.total == issued
    else:
        assert send.await_args.kwargs["visual"] is None


def test_practice_result_omits_reset_and_prior_review_and_keeps_confirmed_type():
    def change(family, before, before_stage, after, after_stage):
        return {
            "skill": family,
            "before_state": json.dumps({"practice": before, "stage": before_stage}),
            "after_state": json.dumps({"practice": after, "stage": after_stage}),
        }

    changes = [
        change("OGE09-L1", 0, "unchecked", 1, "practice"),
        change("OGE09-L1", 1, "practice", 0, "check"),
        change("OGE19-LINES-ANGLES", 3, "confirmed", 3, "confirmed"),
        change("OGE13-L01", 2, "practice", 3, "confirmed"),
    ]
    (confirmed,) = adaptive._practice_changes(changes)
    assert confirmed.count == confirmed.target == 3
    assert confirmed.status == "Тип закреплён"


async def test_full_first_part_board_counts_one_cycle_and_keeps_next_condition(monkeypatch):
    repository = MemoryRepository()
    store = MixedTrainingRepository(repository)
    await store.start(42, list(range(1, 20)))

    def snapshot(number):
        return {"problem_id": str(uuid4()), "family_id": f"OGE{number:02}-TEST", "hints": ["hint"]}

    problem = await store.issue_current(42, 0, 1, snapshot(1))
    for number in range(1, 20):
        pid = str(problem["problem_id"])
        if number == 1:
            await store.answer(42, pid, "5", True, 100, None)
        elif number == 2:
            await store.action(42, pid, "hint")
            await store.answer(42, pid, "5", True, 101, None)
        elif number == 3:
            await store.answer(42, pid, "1", False, 102, None)
            await store.answer(42, pid, "5", True, 103, None)
        elif number == 4:
            await store.action(42, pid, "hint")
            await store.action(42, pid, "solution")
        else:
            await store.action(42, pid, "skip")
        if number < 19:
            problem = await store.advance(42, pid, snapshot(number + 1), number + 1)

    user = User(id=42, is_bot=False, first_name="Student")
    callback = CallbackQuery(
        id="next", from_user=user, chat_instance="test", message=_message(1000),
        data=f"mixed:next:{pid}",
    )
    report = AsyncMock()
    condition = AsyncMock()
    monkeypatch.setenv("OGE_VISUAL_TRAINING_RESULT_ENABLED", "true")
    monkeypatch.setenv("OGE_VISUAL_COMPANION_ONLY", "false")
    monkeypatch.setenv("OGE_VISUAL_USER_IDS", "42")
    monkeypatch.setattr(mixed_training, "send_text", report)
    monkeypatch.setattr(mixed_training, "_send_problem", condition)
    monkeypatch.setattr(mixed_training, "_scenario", lambda **_: {"cycle": 2})
    monkeypatch.setattr(mixed_training, "_scenario_question", lambda _, number: snapshot(number))
    monkeypatch.setattr(mixed_training, "answer_callback", AsyncMock())
    get_settings.cache_clear()
    try:
        await mixed_training.mixed_callback(callback, repository)
        await mixed_training.mixed_callback(callback, repository)
    finally:
        get_settings.cache_clear()

    report.assert_awaited_once()
    card = report.await_args.kwargs["visual"]
    assert [m.value for m in card.metrics] == ["3/19", "1/19"]
    assert card.note == "С подсказками: 2 · Запрошено разборов: 1"
    assert (card.breakdown.independent, card.breakdown.assisted, card.breakdown.unsolved,
            card.breakdown.skipped) == (1, 2, 1, 15)
    assert card.sections == ()
    assert "Решено верно: 3 из 19" in report.await_args.args[2]
    markup = report.await_args.kwargs["reply_markup"]
    assert [button.callback_data for row in markup.inline_keyboard for button in row] == [
        "nav:trainings", "nav:progress", "nav:main",
    ]
    condition.assert_awaited_once()
    next_state = await store.state(42)
    assert next_state["problem"]["number"] == 1
    assert next_state["problem"]["problem_id"] != pid
