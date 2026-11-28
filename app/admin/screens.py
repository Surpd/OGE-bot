"""Telegram copy and navigation for the private analytics desk."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from html import escape
from itertools import batched
from typing import Any
from unicodedata import category, east_asian_width, normalize
from zoneinfo import ZoneInfo

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.admin.queries import MIN_RANK_SAMPLE, report_page_size
from app.persistence.training_insights import family_name

MOSCOW = ZoneInfo("Europe/Moscow")
NUMBER_PAGE_SIZE = 8
MODE_PAGE_SIZE = 4
DAY_PAGE_SIZE = 7

LABELS = {
    "home": "Обзор",
    "usage": "Активность",
    "activity_days": "Активность по дням",
    "retention": "Возвращаемость",
    "modes": "Режимы занятий",
    "learners": "Ученики",
    "learner": "Карточка ученика",
    "tasks": "Задания по номерам",
    "types": "Типы заданий",
    "task": "Результаты",
    "task_help": "Подсказки и помощь",
    "task_errors": "Ошибки и повторы",
    "replays": "Повторы ошибок",
    "written": "Письменные работы",
    "written_scores": "Распределение баллов",
    "system": "Состояние системы",
    "system_details": "Технические сведения",
    "cost": "ИИ и расходы",
    "cost_diagnostics": "Расходы на диагностику",
    "cost_checks": "Расходы на проверку",
    "tools": "Инструменты",
}
WRITTEN_STATUSES = (
    ("graded", "С оценкой"),
    ("unreadable", "Нечитаемые"),
    ("uncertain", "Не удалось оценить"),
    ("error", "Технические ошибки"),
    ("pending", "Ожидают завершения"),
)
SORT_LABELS = {"sample": "Ответы", "success": "Решаемость", "help": "Подсказки"}
PERIOD_LABELS = {"today": "Сегодня", "7": "7 дней", "28": "28 дней"}
NUMBER_SCREENS = {"types", "task", "task_help", "task_errors", "written", "written_scores"}

ButtonRows = list[list[tuple[str, str]]]
Data = Mapping[str, Any]


def count(data: Data, key: str) -> str:
    return f"{int(data.get(key) or 0):,}".replace(",", "\N{NO-BREAK SPACE}")


def money(value: object) -> str:
    try:
        amount = Decimal(str(value))
    except (DecimalException, ValueError):
        return "—"
    if not amount.is_finite():
        return "—"
    if 0 < amount < Decimal("0.0000001"):
        return "<$0,0000001"
    scale = 7 if 0 < amount.copy_abs() < Decimal("0.0001") else 4
    return "$" + f"{amount:.{scale}f}".replace(".", ",")


def moscow_time(value: object) -> str:
    return f"{value.astimezone(MOSCOW):%d.%m %H:%M} МСК" if isinstance(value, datetime) else "—"


def budget_dates(data: Data) -> str:
    return " — ".join(
        value.astimezone(UTC).strftime("%d.%m %H:%M") if isinstance(value, datetime) else "—"
        for value in (data.get("month_start"), data.get("month_end"))
    )


def period_range(window: object) -> str:
    start, end = getattr(window, "start", None), getattr(window, "end", None)
    if isinstance(start, datetime) and isinstance(end, datetime):
        return f"{start:%d.%m %H:%M} — {end:%d.%m %H:%M} МСК"
    return ""


def family_label(value: object) -> str:
    if not isinstance(value, str) or not value:
        return "Тип неизвестен"
    label = family_name(value)
    return value if label == "Тип из прежней версии" else label


def _mode(value: object) -> str:
    name = str(value)
    labels = {
        "unknown": "Режим неизвестен",
        "personal": "Персональная пятёрка",
        "mixed": "Смешанная пятёрка",
        "number": "Практика по номеру",
        "family": "Практика по типу",
        "full_part": "Первая часть целиком",
        "scenario_single": "Один вопрос сюжета",
        "scenario_full": "Сюжетная пятёрка",
        "replay": "Повтор ошибки",
        "written": "Письменная работа",
    }
    if name.startswith("task") and name[4:].isdigit():
        return f"№{name[4:]}"
    return labels.get(name, name)


def _companion(value: str) -> str:
    return {
        "ready": "работает",
        "starting": "запускается",
        "unavailable": "недоступен",
        "disabled": "отключён",
    }.get(value, value)


def page_rows(screen: str, data: Data, page: int) -> Sequence[Data]:
    rows: Sequence[Data]
    if screen == "modes":
        rows = data.get("modes", [])
        return rows[page * MODE_PAGE_SIZE : (page + 1) * MODE_PAGE_SIZE]
    if screen == "activity_days":
        rows = data.get("days", [])
        return rows[page * DAY_PAGE_SIZE : (page + 1) * DAY_PAGE_SIZE]
    rows = data.get("rows", [])
    if screen == "tasks":
        start = page * NUMBER_PAGE_SIZE
        return rows[start : start + NUMBER_PAGE_SIZE]
    return rows[:report_page_size(screen)]


def _bold(value: object) -> str:
    return f"<b>{escape(str(value), quote=False)}</b>"


def _metric(label: str, value: object) -> str:
    return f"{label}  {_bold(value)}"


def _metrics(data: Data, pairs: Sequence[tuple[str, str]]) -> str:
    return "\n".join(_metric(label, count(data, key)) for key, label in pairs)


def _join(*blocks: str) -> str:
    return "\n\n".join(block for block in blocks if block)


def learner_name(data: Data, *, fallback: str = "Ученик без имени") -> str:
    name = " ".join(str(data.get("display_name") or "").split())
    username = str(data.get("username") or "").strip().lstrip("@")
    return name or (f"@{username}" if username else fallback)


def learner_button(data: Data, limit: int = 28) -> str:
    username = str(data.get("username") or "").strip().lstrip("@")
    label = f"@{username}" if username else learner_name(data)
    width = 0
    for index, char in enumerate(label):
        if category(char) not in {"Cf", "Mn", "Me"}:
            width += 2 if east_asian_width(char) in {"W", "F"} else 1
        if index >= limit or width > limit:
            return label[:index].rstrip(" \u200c\u200d").rstrip("…") + "…"
    return label


def unavailable_reason(data: Data) -> str:
    reason = data.get("unavailable")
    if not reason:
        return ""
    return {
        "unconfigured": "Подключение к аналитике отсутствует.",
        "timeout": "Аналитика не ответила вовремя.",
        "error": "Не удалось рассчитать отчёт.",
    }.get(str(reason), "Аналитика временно недоступна.")


def overview_warnings(data: Data, status: str) -> list[str]:
    notes = []
    if data.get("errors"):
        notes.append(f"Ошибок письменных проверок: {count(data, 'errors')}")
    if data.get("unknown_cost"):
        notes.append(f"Запросов с неизвестной стоимостью: {count(data, 'unknown_cost')}")
    if status not in {"ready", "disabled"}:
        notes.append(f"Тестовый бот {_companion(status)}")
    return notes


def day_label(day: object) -> str:
    return day.strftime("%d.%m") if hasattr(day, "strftime") else "—"


def _overview(data: Data, status: str) -> str:
    primary = (
        _metrics(
            data,
            (
                ("active", "Занимались"),
                ("first", "Начали впервые"),
                ("answered", "Задания с ответом"),
                ("graded", "Проверки с оценкой"),
            ),
        )
        if data.get("active") or data.get("answered") or data.get("graded")
        else ("За этот период занятий пока нет.")
    )
    return _join(
        primary,
        "\n".join(
            (
                _metric("Известные расходы на ИИ", money(data.get("known_cost"))),
                _metric("Аккаунтов всего", count(data, "registered")),
            )
        ),
        "\n".join(map(escape, overview_warnings(data, status))),
    )


def _usage(data: Data, period: str) -> str:
    if not data.get("active"):
        return "За этот период занятий пока нет."
    metrics = [("active", "Занимались"), ("first", "Начали впервые")]
    if period != "today":
        metrics.append(("repeat_days", "Занимались в разные дни"))
    return _metrics(data, metrics)


def _retention(data: Data) -> str:
    cohort = data.get("retention") or {}
    eligible = cohort.get("eligible", 0)
    returned = cohort.get("returned", 0)
    result = (
        _metric(
            "Вернулись на второй неделе", f"{returned} из {eligible} · {returned / eligible:.0%}"
        )
        if eligible
        else "Пока нет учеников с полной второй неделей."
    )
    first, last = cohort.get("first_day"), cohort.get("last_day")
    return _join(result, f"Начали с {first:%d.%m} по {last:%d.%m}." if first and last else "")


def _modes(data: Data, page: int) -> str:
    rows = page_rows("modes", data, page)
    if not rows:
        return "За этот период по режимам нет занятий."
    entries = [
        f"{_bold(_mode(row.get('mode', '—')))}  {count(row, 'users')} уч. · "
        + (
            f"{count(row, 'submitted')} отправок"
            if row.get("mode") == "written"
            else f"{count(row, 'answered')} заданий с ответом"
        )
        for row in rows
    ]
    return _join("\n".join(entries), _metric("Попытки ответа за период", count(data, "attempts")))


def _learner(data: Data) -> str:
    if not data.get("found"):
        return "Карточка недоступна. Выберите ученика из списка ещё раз."
    name = learner_name(data)
    username = str(data.get("username") or "").lstrip("@")
    title = "\n".join(
        filter(
            None,
            (_bold(name), _bold(f"@{username}") if username and name != f"@{username}" else ""),
        )
    )
    if not data.get("last_activity"):
        return _join(title, "За выбранный период занятий не было.")
    short = "\n".join(
        (
            _metric("Последнее занятие", moscow_time(data.get("last_activity"))),
            _metric("Дни занятий", count(data, "days")),
            _metric("Решено / с ответом", f"{count(data, 'solved')} / {count(data, 'answered')}"),
        )
    )
    numbers = ", ".join(map(str, data.get("numbers", [])))
    written = ""
    if data.get("submitted"):
        points = count(data, "points") if data.get("points") is not None else "—"
        written = (
            f"{_bold('Письменные работы')}\n"
            f"Отправлено {count(data, 'submitted')} · с оценкой {count(data, 'graded')}"
            f" · баллы {points}"
        )
    return _join(title, short, f"Номера  {_bold(numbers)}" if numbers else "", written)


def _number_list(screen: str, data: Data, page: int, sort: str) -> str:
    rows = page_rows(screen, data, page)
    if not rows or (screen == "tasks" and not any(row.get("answered") for row in rows)):
        return "На этой странице за период нет заданий с ответом."
    items = []
    for index, row in enumerate(rows, 1):
        if screen == "types":
            label = f"{index}. {family_label(row.get('family_id'))}"
        elif screen == "replays":
            label = f"№{row.get('number', '—')} · {family_label(row.get('family_id'))}"
        else:
            label = f"№{row.get('number', '—')}"
        sample = f"Решено  {_bold(count(row, 'solved'))} из {count(row, 'answered')}"
        if screen == "replays":
            other = f"Повторных ошибок  {count(row, 'repeat_errors')}"
        else:
            other = f"Учеников  {count(row, 'users')}"
        if screen == "types" and sort == "help":
            hints = (
                f"{count(row, 'hinted')} из {count(row, 'hint_known')}"
                if row.get("hint_known")
                else "нет сведений"
            )
            other += f" · подсказки {hints}"
        items.append(f"{_bold(label)}\n{sample} · {other}")
    return _join(*items)


def _task(screen: str, data: Data, family_id: str) -> str:
    title = _bold(family_label(family_id)) if family_id else ""
    if screen == "task_help":
        if not any(data.get(key) for key in ("answered", "skipped", "solution_views")):
            return _join(title, "Сведений о помощи за период нет.")
        supported = _metrics(
            data,
            (
                ("unassisted", "Верно без помощи"),
                ("first_unassisted", "С первой попытки без помощи"),
                ("novel_first_unassisted", "Из них новых вариантов"),
                ("solution_views", "Просмотры разбора"),
            ),
        )
        hint_count = (
            f"{count(data, 'hinted')} из {count(data, 'hint_known')} с известными данными"
            if data.get("hint_known")
            else "Нет сведений"
        )
        caveats = [
            _metric(label, count(data, key))
            for key, label in (
                ("assistance_unknown", "Помощь неизвестна"),
                ("novelty_unknown", "Новизна неизвестна"),
            )
            if data.get(key)
        ]
        return _join(title, supported, _metric("Брали подсказку", hint_count), "\n".join(caveats))
    if screen == "task_errors":
        if not any(data.get(key) for key in ("skipped", "repeat_errors", "replay_answered")):
            return _join(title, "За период нет пропусков и повторных ошибок.")
        stats = _metrics(data, (("skipped", "Пропуски"), ("repeat_errors", "Повторные ошибки")))
        replay = (
            _metric(
                "Решено при повторе",
                f"{count(data, 'replay_solved')} из {count(data, 'replay_answered')}",
            )
            if data.get("replay_answered")
            else ""
        )
        return _join(title, stats, replay)
    if not data.get("answered"):
        issued = _metric("Заданий выдано", count(data, "issued")) if data.get("issued") else ""
        return _join(title, "За этот период ответов пока нет.", issued)
    result = _metric("Верно решено", f"{count(data, 'solved')} из {count(data, 'answered')}")
    stats = _metrics(
        data,
        (
            ("users", "Ученики"),
            ("issued", "Заданий выдано"),
            ("first_correct", "Верно с первой попытки"),
        ),
    )
    caution = "Мало ответов для сравнения." if int(data["answered"]) < MIN_RANK_SAMPLE else ""
    return _join(title, result, stats, caution)


def _written(screen: str, data: Data, page: int) -> str:
    if screen == "written_scores":
        rows = page_rows(screen, data, page)
        if not rows or not any(row.get(key) for row in rows for key in ("zero", "one", "two")):
            return "За этот период пока нет выставленных баллов."
        scores = []
        for row in rows:
            label = row.get("title") or row.get("subtype_id") or f"№{row.get('number', '—')}"
            scores.append(
                f"{_bold(label)}\n0 баллов  {count(row, 'zero')} · 1 балл  {count(row, 'one')} "
                f"· 2 балла  {count(row, 'two')}"
            )
        return _join(*scores)
    if not data.get("submitted"):
        issued = _metric("Заданий выдано", count(data, "issued")) if data.get("issued") else ""
        return _join(issued, "За этот период работы на проверку не отправляли.")
    volume = _metrics(
        data,
        (
            ("issued", "Заданий выдано"),
            ("issues_submitted", "Заданий с отправкой"),
            ("submitted", "Всего отправок"),
            ("revisions", "Повторные отправки"),
        ),
    )
    return _join(
        volume,
        _metrics(data, WRITTEN_STATUSES),
        "Текущие статусы проверок, начатых за выбранный период.",
    )


def _cost(screen: str, data: Data) -> str:
    if screen == "cost_diagnostics":
        if not data.get("diagnostics") and not data.get("diagnostic_unknown"):
            return "За этот период диагностических вызовов не было."
        return "\n".join(
            (
                _metric("Вызовы", count(data, "diagnostics")),
                _metric("Известные расходы", money(data.get("diagnostic_cost"))),
                _metric("Стоимость неизвестна", count(data, "diagnostic_unknown")),
            )
        )
    if screen == "cost_checks":
        if not any(data.get(key) for key in ("graded", "written_cost", "unknown_written")):
            return "За этот период нет оценок и сведений о расходах проверок."
        return "\n".join(
            (
                _metric("Проверки с оценкой", count(data, "graded")),
                _metric("Известные расходы", money(data.get("written_cost"))),
                _metric("На одну проверку с оценкой", money(data.get("known_cost_per_result"))),
                _metric("Стоимость неизвестна", count(data, "unknown_written")),
            )
        )
    unknown = _metric("Запросов с неизвестной стоимостью", count(data, "unknown_cost"))
    monthly = [
        _metric("Лимит", money(data.get("budget"))),
        _metric("Потрачено", money(data.get("spent"))),
        _metric("Доступно", money(data.get("available"))),
    ]
    if data.get("held"):
        monthly.append(_metric("В резерве", money(data.get("held"))))
    return _join(
        _metric("Известные расходы за период", money(data.get("known_cost"))),
        unknown if data.get("unknown_cost") else "",
        "\n".join((_bold("Месячный бюджет · UTC"), budget_dates(data), *monthly)),
    )


def _system(screen: str, data: Data, status: str, release: str) -> str:
    reason = unavailable_reason(data)
    if screen == "system_details":
        labels = {
            "ok": "Успешно",
            "retry": "Повтор",
            "processed": "Обработано",
            "processing": "Обрабатывается",
            "error": "Ошибка",
            "failed": "Сбой",
        }
        items = [
            _metric(labels.get(str(row.get("status")), "Другой статус"), count(row, "count"))
            for row in data.get("operations", [])
        ]
        return _join(
            _metric("Версия приложения", release or "—"),
            "\n".join(items) or reason or "Сохранённых операций за период нет.",
        )
    failures = sum(
        int(row.get("count") or 0)
        for row in data.get("operations", [])
        if row.get("status") in {"failed", "error"}
    )
    return _join(
        _metric("База данных", reason or "на связи"),
        _metric("Тестовый бот", _companion(status)),
        _metric("Ошибки проверок за период", "—" if reason else count(data, "errors")),
        _metric("Ошибки операций", failures) if failures else "",
    )


def _keyboard(rows: ButtonRows, revision: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"adm:{revision}:{action}",
                    style="success" if label.startswith("✓ ") else None,
                )
                for label, action in row
            ]
            for row in rows
            if row
        ]
    )


def _nav(screen: str, period: str) -> ButtonRows:
    if screen == "home":
        rows = [
            [("Активность", "usage"), ("Задания", "tasks")],
            [("Работы №20–25", "written"), ("Расходы ИИ", "cost")],
            [("Система", "system"), ("Инструменты", "tools")],
            [("↻ Обновить", "refresh")],
        ]
    else:
        rows = [[("‹ Назад", "back"), ("Главная", "home"), ("↻ Обновить", "refresh")]]
    if screen != "tools":
        rows.append(
            [
                (f"{'✓ ' if key == period else ''}{label}", f"period:{key}")
                for key, label in PERIOD_LABELS.items()
            ]
        )
    return rows


def _paging(page: int, more: bool, prefix: str, suffix: str = "") -> ButtonRows:
    buttons = []
    if page:
        buttons.append(("‹ Предыдущая", f"{prefix}:{page - 1}{suffix}"))
    if more:
        buttons.append(("Следующая ›", f"{prefix}:{page + 1}{suffix}"))
    return [buttons] if buttons else []


def _page_has_more(screen: str, data: Data, page: int) -> bool:
    match screen:
        case "tasks":
            return (page + 1) * NUMBER_PAGE_SIZE < len(data.get("rows", []))
        case "modes":
            return (page + 1) * MODE_PAGE_SIZE < len(data.get("modes", []))
        case "activity_days":
            return (page + 1) * DAY_PAGE_SIZE < len(data.get("days", []))
        case _:
            return bool(data.get("more"))


def _detail_nav(
    screen: str,
    data: Data,
    *,
    page: int,
    number: int,
    sort: str,
    family_id: str,
) -> ButtonRows:
    rows = page_rows(screen, data, page)
    more = _page_has_more(screen, data, page)
    if screen == "usage":
        return [
            [("Ученики", "learners:0"), ("Возвращаемость", "retention")],
            [("Режимы", "modes:0"), ("По дням", "activity_days:0")],
        ]
    if screen in {"modes", "activity_days", "replays"}:
        return _paging(page, more, screen)
    if screen == "learners":
        names = [learner_button(row) for row in rows]
        duplicates = len(set(normalize("NFKC", name).casefold() for name in names)) != len(names)
        return [
            [((f"{i + 1}. {learner_button(row, 23)}" if duplicates else names[i]), f"learner:{i}")]
            for i, row in enumerate(rows)
            if row.get("user_id")
        ] + _paging(page, more, "learners")
    if screen == "tasks":
        links = [
            (f"№{r['number']}", f"types:{r['number']}:0:sample") for r in rows if r.get("number")
        ]
        return (
            [list(g) for g in batched(links, 4)]
            + _paging(page, more, "tasks")
            + [[("Повторы ошибок", "replays:0")]]
        )
    if screen == "types":
        links = [
            (str(i + 1), f"detail:{number}:{i}")
            for i, row in enumerate(rows)
            if row.get("family_id")
        ]
        typed = [links] if links else []
        if number:
            typed.append([(f"Сводка №{number}", f"task:{number}")])
        typed += _paging(page, more, f"types:{number}", f":{sort}")
        typed.append(
            [
                (f"{'✓ ' if key == sort else ''}{label}", f"types:{number}:0:{key}")
                for key, label in SORT_LABELS.items()
            ]
        )
        return typed
    if screen == "task":
        task_links = [[("Подсказки", "task_help"), ("Ошибки и повторы", "task_errors")]]
        return task_links + ([[("Проверить тип", "qa_family")]] if family_id else [])
    if screen == "written":
        links = [(f"№{n}", f"written:{n}") for n in range(20, 26)] if not number else []
        return [[("Распределение баллов", f"written_scores:{number}:0")]] + [
            list(g) for g in batched(links, 3)
        ]
    if screen == "written_scores":
        links = [
            (f"№{r['number']}", f"written_scores:{r['number']}:0")
            for r in rows
            if not number and r.get("number")
        ]
        return [list(g) for g in batched(links, 3)] + _paging(
            page, more, f"written_scores:{number}"
        )
    if screen == "cost":
        return [[("Диагностика", "cost_diagnostics"), ("Письменные проверки", "cost_checks")]]
    if screen == "system":
        return [[("Технические сведения", "system_details")]]
    if screen == "tools":
        return [[("Открыть точные проверки", "tools_open")]]
    return []


@dataclass(frozen=True)
class ScreenCopy:
    text: str
    markup: InlineKeyboardMarkup


def screen_copy(
    screen: str,
    data: Data,
    *,
    revision: str = "preview",
    period: str = "7",
    companion_status: str = "unavailable",
    release: str = "",
    number: int = 0,
    page: int = 0,
    sort: str = "sample",
    family_id: str = "",
    window: object = None,
    updated_at: datetime | None = None,
    **_: Any,
) -> ScreenCopy:
    """Compose the same screen in Telegram HTML for rejected or failed images."""
    screen = screen if screen in LABELS else "home"
    title = LABELS[screen]
    if number and screen in NUMBER_SCREENS:
        title += f" · №{number}"
    date = (period_range(window) or PERIOD_LABELS.get(period, "")) if screen != "tools" else ""
    updated = f"Обновлено {updated_at.astimezone(MOSCOW):%H:%M} МСК" if updated_at else ""
    header = "\n".join(filter(None, (_bold(f"bop Admin · {title}"), date, updated)))
    note = unavailable_reason(data)
    if note and screen not in {"system", "system_details", "tools"}:
        return ScreenCopy(
            _join(header, _bold("Данные недоступны"), note),
            _keyboard(_nav(screen, period), revision),
        )
    match screen:
        case "home":
            body = _overview(data, companion_status)
        case "usage":
            body = _usage(data, period)
        case "activity_days":
            rows = page_rows(screen, data, page)
            body = (
                "\n".join(_metric(day_label(row.get("day")), count(row, "active")) for row in rows)
                or "За этот период нет данных по дням."
            )
        case "retention":
            body = _retention(data)
        case "modes":
            body = _modes(data, page)
        case "learners":
            rows = page_rows(screen, data, page)
            body = (
                f"Учеников на странице  {_bold(len(rows))}"
                if rows
                else "За этот период никто не занимался."
            )
        case "learner":
            body = _learner(data)
        case "tasks" | "types" | "replays":
            body = _number_list(screen, data, page, sort)
        case "task" | "task_help" | "task_errors":
            body = _task(screen, data, family_id)
        case "written" | "written_scores":
            body = _written(screen, data, page)
        case "cost" | "cost_diagnostics" | "cost_checks":
            body = _cost(screen, data)
        case "system" | "system_details":
            body = _system(screen, data, companion_status, release)
        case _:
            body = _join(
                "Номера, типы, варианты по ID и seed, диагностика Rich/PNG.",
                "Режим «Как ученик» с отдельной тестовой историей.",
            )
    detail = _detail_nav(screen, data, page=page, number=number, sort=sort, family_id=family_id)
    return ScreenCopy(
        _join(
            header,
            body,
            f"Страница {page + 1}"
            if page or _page_has_more(screen, data, page) or screen == "learners"
            else "",
        ),
        _keyboard(detail + _nav(screen, period), revision),
    )


def render_screen(
    screen: str,
    data: Data | None = None,
    **context: Any,
) -> tuple[str, InlineKeyboardMarkup]:
    copy = screen_copy(screen, data or {}, **context)
    return copy.text, copy.markup
