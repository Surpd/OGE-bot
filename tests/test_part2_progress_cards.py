from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import config
from app.bot import part2_progress
from app.bot.progress import render_progress
from app.bot.visual_cards import render_card
from app.bot.visual_models import pose_for_card


def test_overview_fallback_keeps_written_scores_separate_from_answers():
    insights = {
        "total": {"correct": 3, "answered_tasks": 4, "skipped": 0},
        "written": {
            20: {"first_full": 2, "first_graded": 5, "first_points": 6, "points": 12},
            22: {"first_full": 1, "first_graded": 2, "first_points": 3, "points": 7},
        },
        "numbers": {},
    }
    body = render_progress(insights)
    assert "№1–19 · Верно: 3 из 4. Учтены задачи с ответом." in body
    assert "№20–25 · На 2 балла: 3 из 7. Учтены первые проверенные работы." in body
    assert "Баллы первых проверенных работ: 9 (предварительно)" in body
    assert "Пока нет первых работ с баллами" in render_progress({**insights, "written": {}})


@pytest.mark.parametrize("enabled", [True, False])
async def test_written_number_keeps_scores_and_visible_controls(monkeypatch, enabled):
    values = {
        "issued": 9, "checked": 7, "first_full": 2, "first_graded": 5,
        "first_points": 6, "points": 9,
        "subtypes": [{"title": "Квадратные уравнения", "first_full": 2, "first_graded": 3}],
    }
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(oge_adaptive_enabled=False))
    monkeypatch.setattr(part2_progress, "store", lambda _: SimpleNamespace(pool=None))
    monkeypatch.setattr(part2_progress, "summary", AsyncMock(return_value={20: values}))
    monkeypatch.setattr(part2_progress, "visual_enabled", lambda *args: enabled)
    delivery = AsyncMock()
    monkeypatch.setattr(part2_progress, "send_text", delivery)
    message = SimpleNamespace(chat=SimpleNamespace(type="private"))

    await part2_progress.page(message, object(), 27, ["written", "20"])

    body = delivery.call_args.args[2]
    assert "Первые работы на 2 балла: 2 из 5" in body
    assert "Квадратные уравнения: 2 из 3 на 2 балла" in body
    assert "2/5" not in body and "2/3" not in body
    options = delivery.call_args.kwargs
    assert options["user_id_override"] == 27
    assert [
        button.callback_data for row in options["reply_markup"].inline_keyboard for button in row
    ] == ["progress:works:0", "progress:summary"]
    card = options["visual"]
    if enabled:
        assert card.screen == "number_progress"
        assert pose_for_card(card) == "tablet-focused"
        assert [metric.value for metric in card.metrics] == ["2/5", "6", "9"]
        assert card.sections[3].entries[0].value == "2/3 на 2 балла"
        assert render_card(card).startswith(b"\x89PNG")
    else:
        assert card is None


@pytest.mark.parametrize("count", [0, 7])
async def test_written_history_card_keeps_six_items_and_pagination(monkeypatch, count):
    issues = [{
        "id": index,
        "number": 22,
        "title": "Пересечение графиков функций",
        "issued_at": datetime(2026, 11, 28, tzinfo=UTC),
        "outcome": "2/2",
        "repeat_kind": "repeat",
    } for index in range(1, count + 1)]
    monkeypatch.setattr(part2_progress, "store", lambda _: SimpleNamespace(pool=None))
    query = AsyncMock(return_value=issues)
    monkeypatch.setattr(part2_progress, "history", query)
    monkeypatch.setattr(part2_progress, "visual_enabled", lambda *args: True)
    delivery = AsyncMock()
    monkeypatch.setattr(part2_progress, "send_text", delivery)
    message = SimpleNamespace(chat=SimpleNamespace(type="private"))

    await part2_progress.page(message, object(), 27, ["works", "6"])

    query.assert_awaited_once_with(None, 27, 6)
    options = delivery.call_args.kwargs
    card = options["visual"]
    assert card.screen == "progress_journal"
    assert pose_for_card(card) == "thinking"
    entries = card.sections[0].entries
    payload = [
        button.callback_data for row in options["reply_markup"].inline_keyboard for button in row
    ]
    if count:
        assert "2 из 2 баллов · повтор" in delivery.call_args.args[2]
        assert "2/2" not in delivery.call_args.args[2]
        assert list(entry.index for entry in entries) == list(map(str, range(7, 13)))
        assert entries[0].value == "2/2 · повтор"
        assert payload[:6] == [f"progress:work:{index}:1:6" for index in range(1, 7)]
        assert payload[6:] == ["progress:works:0", "progress:works:12", "progress:summary"]
    else:
        assert not entries and card.note
        assert payload == ["progress:works:0", "progress:summary"]
    assert render_card(card).startswith(b"\x89PNG")


def test_large_written_scores_remain_exact_and_render():
    card = part2_progress._written_number_card(
        20, {"first_full": 900, "first_graded": 9000, "points": 1023456}, (),
    )
    assert not card.metrics
    assert [entry.value for entry in card.sections[0].entries] == ["900/9000", "0", "1023456"]
    assert render_card(card).startswith(b"\x89PNG")
