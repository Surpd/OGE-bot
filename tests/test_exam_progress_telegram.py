from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.adaptive.exam_progress import DAY, ExamProgress, Observation, type_key
from app.adaptive.practice import practice_catalog
from app.bot import adaptive
from app.bot.bop_v3.layout import render
from app.bot.bop_v3.scene import project
from app.bot.exam_progress import type_action, type_status
from app.bot.progress import _include_exam_types, _number_card, progress_keyboard, render_progress
from app.bot.progress_image import overview_card, render_progress_image
from app.bot.visual_cards import render_card
from app.persistence.training_insights import summarize

ADD = "OGE06-F001-ADD"
SUB = "OGE06-F001-SUB"
QUADRATIC = "OGE09-K3"
MIXED = "OGE19-MIXED"
CIRCLES = "OGE19-CIRCLES"


async def test_personal_start_persists_exam_plan_and_resumes_it(monkeypatch):
    now = datetime.now(UTC).timestamp()
    available = {ADD: 6, SUB: 6, QUADRATIC: 9, MIXED: 19, CIRCLES: 19}
    exam = ExamProgress(available, [
        Observation(QUADRATIC, "error-1", now - 60, "wrong"),
        Observation(QUADRATIC, "error-2", now - 30, "wrong"),
    ], now)
    store = SimpleNamespace(
        current=AsyncMock(return_value=None), start=AsyncMock(),
        excluded_for_learner=AsyncMock(return_value=[ADD]),
    )
    repository = SimpleNamespace(_pool=object(), personal_enabled=AsyncMock(return_value=True))
    message = SimpleNamespace(from_user=SimpleNamespace(id=42))
    load = AsyncMock(return_value=exam)
    legacy = AsyncMock(side_effect=AssertionError("legacy planner inputs"))
    settings = SimpleNamespace(oge_adaptive_enabled=True)
    monkeypatch.setattr(adaptive, "get_settings", lambda: settings)
    monkeypatch.setattr(adaptive, "Session", lambda *args: store)
    monkeypatch.setattr(adaptive, "catalog", lambda: available)
    monkeypatch.setattr(adaptive, "practice_catalog", lambda choices: choices)
    monkeypatch.setattr(adaptive, "load_exam_progress", load)
    monkeypatch.setattr(adaptive, "_learner_inputs", legacy)
    monkeypatch.setattr(adaptive, "present", AsyncMock())

    await adaptive.start(message, repository)
    plan = store.start.await_args.args[0]
    assert len(plan) == 5 and plan[0] == QUADRATIC
    assert ADD not in plan and MIXED not in plan and SUB in plan
    assert store.start.await_args.kwargs["scope"]["persisted_plan"]

    store.current.return_value = {"strategy": "personal", "scope": {}}
    await adaptive.start(message, repository)
    load.assert_awaited_once_with(repository, 42, available)
    store.start.assert_awaited_with([])


async def test_progress_uses_exam_numbers_and_grouped_type_actions_without_personal(monkeypatch):
    now = datetime.now(UTC).timestamp()
    available = {ADD: 6, SUB: 6, QUADRATIC: 9}
    exam = ExamProgress(available, [
        Observation(ADD, "won-1", now - 80, "correct"),
        Observation(ADD, "won-2", now - 70, "correct"),
        Observation(ADD, "won-3", now - 60, "correct"),
        Observation(SUB, "won-4", now - 50, "correct"),
        Observation(QUADRATIC, "error-1", now - 40, "wrong"),
        Observation(QUADRATIC, "error-2", now - 30, "wrong"),
    ], now)
    repository = SimpleNamespace(personal_enabled=AsyncMock(return_value=False))
    monkeypatch.setattr(adaptive, "load_exam_progress", AsyncMock(return_value=exam))
    insights = summarize([])

    await adaptive.progress_target(repository, 42, insights)

    overview = render_progress(insights)
    assert "Закреплено · №6" in overview and "Нужно потренировать · №9" in overview
    assert "Начата проверка номеров: 2 из 2" in overview
    assert "personal_tip" not in insights
    card = overview_card(insights)
    assert card.tiles[5].stage == "confirmed" and card.tiles[5].correct == 1
    assert card.tiles[8].stage == "gap"
    assert render_progress_image(insights).startswith(b"\x89PNG")
    dense = {
        **insights,
        "exam_progress": {"numbers": dict.fromkeys(
            map(str, range(1, 20)), {"stage": "practice", "confirmed": 3, "total": 6},
        )},
    }
    assert render(project(overview_card(dense))).startswith(b"\x89PNG")

    _include_exam_types(insights, 6, available)
    body = render_progress(insights, "number:6")
    assert "Сумма и разность дробей · Закреплено" in body
    assert "Закреплено · все типы (1 из 1)" in body
    assert "Навыки" not in body
    markup = progress_keyboard("number:6", number=6, insights=insights)
    actions = [item.callback_data for row in markup.inline_keyboard for item in row]
    callback = type_action(6, type_key(ADD))
    assert callback in actions
    number, choice = adaptive._practice_args(callback.split(":")[2:])
    monkeypatch.setattr(adaptive, "catalog", lambda: available)
    monkeypatch.setattr(adaptive, "practice_catalog", lambda choices, **kwargs: choices)
    scope = adaptive._curriculum_scope(number, choice)
    assert set(scope["eligible_families"]) == {ADD, SUB}


def test_result_shows_type_status_when_target_count_is_met_before_diversity():
    now = datetime.now(UTC).timestamp()
    exam = ExamProgress({ADD: 6, SUB: 6}, [
        Observation(ADD, f"won-{i}", now - 80 + i, "correct") for i in range(4)
    ], now)

    result, = adaptive._exam_practice(exam.changes({"won-3"}))
    assert result.label == "№6 · Сумма и разность дробей"
    assert result.count == result.target
    assert not result.confirmed
    assert "Закрепляется" in result.status
    assert "зачтено 4 из 4" in result.status and "вычитание" in result.status.casefold()
    card = adaptive._result_card(
        "Тренировка завершена", {"issued": 1, "solved": 1, "independent": 1},
        [], exam_types=(result,),
    )
    assert render_card(card).startswith(b"\x89PNG")


def test_type_cards_render_long_names_in_full_number_16():
    now = datetime.now(UTC).timestamp()
    available = practice_catalog(adaptive.catalog())
    exam = ExamProgress(available, [
        Observation(family, f"won-{family}", now - 60, "correct")
        for family, number in available.items() if number == 16
    ], now)
    insights = summarize([])
    insights["exam_progress"] = exam.public()
    _include_exam_types(insights, 16, available)
    types = [item for item in insights["families"] if item["number"] == 16]
    assert len(types) >= 20
    title = "Окружность около равностороннего треугольника"
    for offset in range(0, len(types), 4):
        card = _number_card(insights, 16, families_only=True, offset=offset, limit=4)
        assert render(project(card)).startswith(b"\x89PNG")
        if any(entry.label == title for entry in card.sections[0].entries):
            break
    else:
        raise AssertionError(f"{title} отсутствует в карточках №16")


def test_number_png_keeps_exam_credit_visible_and_omits_legacy_sample_threshold():
    from app.bot.bop_v3.scene import Stats

    now = datetime.now(UTC).timestamp()
    available = {ADD: 6, SUB: 6}
    for families in ((ADD,), (ADD, ADD, ADD, SUB)):
        exam = ExamProgress(available, [
            Observation(family, f"won-{index}", now - 60 + index, "correct")
            for index, family in enumerate(families)
        ], now)
        insights = summarize([])
        insights["exam_progress"] = exam.public()
        _include_exam_types(insights, 6, available)
        card = _number_card(insights, 6)
        scene = project(card)
        visible = [metric for block in scene.blocks if isinstance(block, Stats)
                   for metric in block.metrics]
        state = exam.public()["numbers"]["6"]
        assert any(metric.label == "Типов закреплено" and
                   metric.value == f"{state['confirmed']} из {state['total']}"
                   for metric in visible)
        assert not card.hint
        assert "Данных недостаточно для оценки" not in render_progress(insights, "number:6")
        assert render(scene).startswith(b"\x89PNG")


def test_confirmed_type_explains_the_reason_for_another_check():
    now = datetime.now(UTC).timestamp()
    family = "OGE15-F14"
    wins = [Observation(family, f"won-{i}", now - 60 + i, "correct") for i in range(3)]
    for outcome, expected in (
        ("wrong", "Проверь себя на похожей задаче"),
        ("helped", "Попробуй без подсказки"),
    ):
        exam = ExamProgress({family: 15}, [*wins, Observation(family, "check", now, outcome)], now)
        state = exam.types[type_key(family)]
        assert state["stage"] == "confirmed" and state["review_due"]
        assert type_status(state) == f"Закреплено · {expected}"
        assert "перерыва" not in type_status(state)

    after_break = ExamProgress({family: 15}, wins, now + 15 * DAY)
    assert type_status(after_break.types[type_key(family)]) == "Закреплено · Повтори после перерыва"


def test_old_unverified_answer_does_not_claim_the_pupil_never_practised():
    now = datetime.now(UTC).timestamp()
    family = "OGE15-F14"
    exam = ExamProgress({family: 15}, [
        Observation(family, "old-solved", now - 60, "issued", "correct", "unknown"),
    ], now)
    state = exam.types[type_key(family)]
    assert state["stage"] == "unchecked" and state["practice"] == 0
    assert type_status(state) == "Ещё не проверено"
    assert state["next"] == "Попробуй новую задачу самостоятельно"
    outcome, = exam.outcomes({"old-solved"})
    assert outcome["solved"] and not outcome["credited"]
    assert outcome["reason"] == "unknown"
