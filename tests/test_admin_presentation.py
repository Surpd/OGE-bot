from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from app.admin.presentation import render_admin_view
from app.admin.service import ReportWindow
from app.bot.visual_cards import BopCanvas

NOW = datetime(2026, 11, 28, 12, 45, tzinfo=ZoneInfo("Europe/Moscow"))


def _buttons(view):
    return [button for row in view.markup.inline_keyboard for button in row]


@pytest.fixture
def drawn(monkeypatch):
    labels = []
    draw = BopCanvas.text

    def capture(canvas, x, y, text, size, **kwargs):
        labels.append(text)
        return draw(canvas, x, y, text, size, **kwargs)

    monkeypatch.setattr(BopCanvas, "text", capture)
    return labels


def test_admin_overview_draws_warnings_and_uses_no_caption(drawn):
    data = {
        "active": 34,
        "answered": 428,
        "known_cost": Decimal("0.0184"),
        "errors": 2,
        "unknown_cost": 3,
    }
    ctx = {"window": ReportWindow.at("7", NOW), "updated_at": NOW, "revision": "check"}
    view = render_admin_view("home", data, companion_status="ready", **ctx)
    assert view.photo and view.caption is None
    with Image.open(BytesIO(view.photo)) as image:
        assert image.format == "PNG" and image.width == 1200 and image.height < 1300
        image.verify()
    content = " ".join(drawn)
    assert "Ошибок письменных проверок" in content
    assert "неизвестной стоимостью" in content
    assert content.count("12:45") == 1
    assert any(b.callback_data == "adm:check:tools" for b in _buttons(view))
    changed = render_admin_view("home", {**data, "active": 89}, **ctx)
    assert changed.photo and changed.photo != view.photo


def test_exact_activity_and_modes_are_paginated_cards():
    beginning = date(2026, 10, 31)
    days = [{"day": beginning + timedelta(days=i), "active": i + 10} for i in range(28)]
    modes = [
        {"mode": m, "users": n + 12, "answered": n + 34, "submitted": 0}
        for n, m in enumerate(("personal", "mixed", "number", "family", "full_part", "replay"))
    ]
    data = {"active": 37, "days": days, "modes": modes}
    summary = render_admin_view("usage", data, period="28")
    assert summary.photo and summary.caption is None
    assert {"Ученики", "Возвращаемость", "Режимы", "По дням"} <= {b.text for b in _buttons(summary)}
    for screen in ("activity_days", "modes"):
        first = render_admin_view(screen, data, period="28", page=0)
        second = render_admin_view(screen, data, period="28", page=1)
        assert first.photo and second.photo and first.photo != second.photo
        assert first.caption is None and second.caption is None
        assert any(b.callback_data.endswith(f"{screen}:1") for b in _buttons(first))
    assert "06.11  <b>16</b>" in render_admin_view("activity_days", data).text
    assert "07.11  <b>17</b>" in render_admin_view("activity_days", data, page=1).text


def test_empty_insufficient_unavailable_and_calculation_error_use_distinct_cards(drawn):
    cases = [
        render_admin_view("written", {"issued": 2, "submitted": 0}, number=21),
        render_admin_view("retention", {"retention": {"eligible": 0, "returned": 0}}),
        render_admin_view("written", {"unavailable": "timeout"}, number=21),
        render_admin_view("written", {"unavailable": "error"}, number=21),
    ]
    assert all(view.photo and view.caption is None for view in cases)
    assert len({view.photo for view in cases}) == 4
    assert "работы на проверку не отправляли" in cases[0].text
    assert "0%" not in " ".join(drawn)
    assert "не ответила вовремя" in cases[2].text
    assert "Не удалось рассчитать" in cases[3].text
    assert "Заданий выдано" not in cases[2].text


def test_type_page_escapes_fallback_and_keeps_selected_filter():
    view = render_admin_view(
        "types",
        {"rows": [{"family_id": "old <type> & id", "answered": 4}], "more": True},
        number=7,
        page=1,
        sort="help",
    )
    assert view.photo and view.caption is None
    assert "old &lt;type&gt; &amp; id" in view.text
    assert "Страница 2" in view.text
    assert any(b.callback_data == "adm:preview:types:7:2:help" for b in _buttons(view))
    assert any(b.text == "✓ Подсказки" and b.style == "success" for b in _buttons(view))


def test_render_failure_preserves_requested_topic_and_keyboard(monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("synthetic renderer failure")

    monkeypatch.setattr("app.admin.presentation.render_summary", fail)
    view = render_admin_view("task_help", {"answered": 2, "hinted": 1, "hint_known": 2}, number=7)
    assert not view.photo and view.caption is None
    assert "Брали подсказку  <b>1 из 2 с известными данными</b>" in view.text
    assert "synthetic renderer failure" not in view.text
    assert any(b.callback_data == "adm:preview:back" for b in _buttons(view))


def test_learner_labels_are_unique_and_identifiers_remain_internal():
    identity = "17a8f719-f34a-4aa3-8e94-bd7f4d77eb01"
    second = "17a8f719-f34a-4aa3-8e94-bd7f4d77eb02"
    name = "Демо <ученик> & друг"
    profile = {"user_id": identity, "display_name": name}
    listing = render_admin_view(
        "learners", {"rows": [profile, {"user_id": second, "display_name": name}]}
    )
    assert listing.photo and listing.caption is None and name not in listing.text
    assert "Последнее занятие" not in listing.text
    first, next_button = _buttons(listing)[:2]
    assert first.text != next_button.text
    assert first.callback_data == "adm:preview:learner:0"
    assert next_button.callback_data == "adm:preview:learner:1"
    card_data = {
        **profile,
        "found": True,
        "username": "demo_user",
        "days": 1,
        "answered": 2,
        "solved": 1,
        "numbers": [8],
        "last_activity": NOW,
    }
    card = render_admin_view("learner", card_data)
    assert card.photo and card.caption is None
    assert "Демо &lt;ученик&gt; &amp; друг" in card.text
    assert identity not in card.text and "@demo_user" in card.text
    assert "Письменные работы" not in card.text
    unnamed = render_admin_view("learners", {"rows": [{"user_id": identity}]}, page=1)
    assert _buttons(unnamed)[0].text == "Ученик без имени"
    long_name = render_admin_view("learner", {**card_data, "display_name": "Ж" * 120})
    assert long_name.photo and long_name.caption is None


def test_cost_warning_and_tiny_positive_charge_are_drawn_on_card(drawn):
    data = {
        "known_cost": Decimal("0.00000001"),
        "budget": 5,
        "spent": Decimal("0.0191"),
        "held": 0,
        "unknown_cost": 3,
    }
    view = render_admin_view("cost", data)
    assert view.photo and view.caption is None
    assert "Стоимость неизвестна" in " ".join(drawn)
    assert "&lt;$0,0000001" in view.text
    assert "<$0,0000001" in drawn
    assert "В резерве" not in drawn
    assert {"Диагностика", "Письменные проверки"} <= {button.text for button in _buttons(view)}


def test_system_summary_keeps_live_errors_and_moves_release_to_details(drawn):
    sha = "a" * 40
    data = {
        "errors": 0,
        "operations": [{"status": "failed", "count": 2}, {"status": "processed", "count": 90}],
    }
    main = render_admin_view("system", data, companion_status="ready", release=sha)
    assert main.photo and main.caption is None and sha not in "".join(drawn)
    assert "Ошибки операций" in " ".join(drawn)
    drawn.clear()
    details = render_admin_view("system_details", data, companion_status="ready", release=sha)
    assert details.photo and details.caption is None and sha in "".join(drawn)
