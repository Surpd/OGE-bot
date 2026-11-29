"""Compact PNG cards for the owner-only Telegram analytics desk."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from unicodedata import category

from app.admin.queries import MIN_RANK_SAMPLE
from app.admin.screens import (
    MOSCOW,
    WRITTEN_STATUSES,
    Data,
    _companion,
    _mode,
    budget_dates,
    count,
    day_label,
    family_label,
    learner_name,
    money,
    moscow_time,
    overview_warnings,
    page_rows,
    period_range,
    unavailable_reason,
)
from app.bot.visual_cards import BopCanvas, CardLayoutError

LEFT = BopCanvas.padding
RIGHT = BopCanvas.width - LEFT
WIDTH = RIGHT - LEFT
TITLES = {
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
    "task_help": "Помощь",
    "task_errors": "Ошибки и повторы",
    "replays": "Повторы ошибок",
    "written": "Письменные работы",
    "written_scores": "Баллы по работам",
    "cost": "ИИ и расходы",
    "cost_diagnostics": "Диагностика · расходы",
    "cost_checks": "Проверки · расходы",
    "system": "Система",
    "system_details": "Технические сведения",
    "tools": "Инструменты",
}

_TYPE_SORT = {"sample": "по объёму", "success": "по результату", "help": "по подсказкам"}


def _fits(canvas: BopCanvas, text: str, width: float, size: int, bold: bool) -> bool:
    try:
        return len(canvas.wrap(text, width, size, bold)) <= 1
    except CardLayoutError:
        return False


def _wrapped(
    canvas: BopCanvas,
    text: str,
    width: float,
    size: int,
    bold: bool = False,
) -> list[str]:
    """Allow long profile names and imported subtype labels to wrap at a fixed font size."""
    try:
        return canvas.wrap(text, width, size, bold)
    except CardLayoutError:
        # A single overlong token needs breakpoints. Keep combining marks and
        # emoji joiner sequences on the same line as their base.
        lines = []
        for word in text.split():
            if _fits(canvas, word, width, size, bold):
                lines.append(word)
                continue
            clusters: list[str] = []
            for char in word:
                if clusters and (
                    category(char).startswith("M")
                    or char == "\u200d"
                    or clusters[-1].endswith("\u200d")
                    or 0x1F3FB <= ord(char) <= 0x1F3FF
                ):
                    clusters[-1] += char
                else:
                    clusters.append(char)
            piece = ""
            for cluster in clusters:
                if piece and not _fits(canvas, piece + cluster, width, size, bold):
                    lines.append(piece)
                    piece = ""
                # Pathological unsupported joiner runs should never take down a card.
                piece += cluster if _fits(canvas, cluster, width, size, bold) else "�"
            if piece:
                lines.append(piece)
        return canvas.wrap(" ".join(lines), width, size, bold)


def _paragraph(
    canvas: BopCanvas,
    y: int,
    text: str,
    *,
    size: int = 15,
    bold: bool = False,
    fill: str = "muted",
    x: int = LEFT,
    width: int = WIDTH,
) -> int:
    lines = _wrapped(canvas, text, width, size, bold)
    return y + canvas.paragraph(x, y, lines, size, size + 4, bold=bold, fill=fill)


def summary_period_label(window: object, period: str) -> str:
    if timespan := period_range(window):
        end = getattr(window, "end", None)
        if period == "today" and isinstance(end, datetime):
            return f"Сегодня, {end:%d.%m} · до {end:%H:%M} МСК"
        return timespan
    return {"today": "Сегодня", "7": "7 дней", "28": "28 дней"}.get(period, "")


def _header(canvas: BopCanvas, title: str, window: object, period: str) -> int:
    canvas.text(RIGHT, 18, "bop Admin", 12, bold=True, align="r", fill="muted")
    lines = _wrapped(canvas, title, WIDTH - 74, 23, bold=True)
    y = 13 + canvas.paragraph(LEFT, 13, lines, 23, 26, bold=True)
    if label := summary_period_label(window, period):
        y = _paragraph(canvas, y + 1, label, size=13)
    canvas.line(((LEFT, y + 5), (RIGHT, y + 5)))
    return y + 17


def _values(
    canvas: BopCanvas,
    y: int,
    values: Sequence[tuple[str, str]],
    *,
    size: int = 26,
) -> int:
    """Equal columns with one readable size floor, including when data grows."""
    width = WIDTH / len(values)
    value_rows = [
        (canvas.fit(value, width - 8, size, 15), _wrapped(canvas, value, width - 8, 15, True))
        for value, _ in values
    ]
    value_height = max(
        size + 5,
        max(len(lines) * 19 for _, lines in value_rows),
    )
    label_bottom = y + value_height
    for index, ((value, label), (value_size, lines)) in enumerate(
        zip(values, value_rows, strict=True)
    ):
        x = LEFT + index * width
        if _fits(canvas, value, width - 8, value_size, True):
            canvas.text(x, y, value, value_size, bold=True)
        else:
            canvas.paragraph(x, y, lines, 15, 19, bold=True)
        labels = _wrapped(canvas, label, width - 8, 14)
        label_bottom = max(
            label_bottom,
            y + value_height + canvas.paragraph(x, y + value_height, labels, 14, 17, fill="muted"),
        )
    return label_bottom


def _facts(
    canvas: BopCanvas,
    y: int,
    rows: Sequence[tuple[str, str, str]],
    *,
    rule: bool = False,
) -> int:
    """Label and value rows, with a fixed column for wrapped values."""
    value_width = 112
    for label, value, tone in rows:
        if rule:
            canvas.line(((LEFT, y), (RIGHT, y)))
            y += 5
        labels = _wrapped(canvas, label, WIDTH - value_width - 10, 15)
        values = _wrapped(canvas, value, value_width, 15, True)
        left = canvas.paragraph(LEFT, y, labels, 15, 19)
        for segment in values:
            canvas.text(RIGHT, y, segment, 15, bold=True, fill=tone, align="r")
            y += 19
        y += max(0, left - len(values) * 19) + 5
    return y


def _section(canvas: BopCanvas, y: int, label: str) -> int:
    canvas.line(((LEFT, y), (RIGHT, y)))
    return _paragraph(canvas, y + 9, label, size=16, bold=True, fill="ink") + 6


def _notice(canvas: BopCanvas, y: int, messages: Sequence[str]) -> int:
    lines = [
        line for message in messages for line in _wrapped(canvas, message, WIDTH - 20, 14, True)
    ]
    if not lines:
        return y
    canvas.rect((LEFT, y, RIGHT, y + 17 * len(lines) + 14), "warn_bg", 6)
    return y + canvas.paragraph(LEFT + 10, y + 6, lines, 14, 17, bold=True, fill="warn") + 14


def _count_rows(data: Data, labels: Sequence[tuple[str, str]]) -> list[tuple[str, str, str]]:
    return [(label, count(data, key), "ink") for key, label in labels]


def _answer_ratio(data: Data, numerator: str = "solved", denominator: str = "answered") -> str:
    return f"{count(data, numerator)} / {count(data, denominator)}"


def _home(canvas: BopCanvas, y: int, data: Data, status: str) -> int:
    if data.get("active"):
        y = (
            _values(
                canvas,
                y,
                [
                    (count(data, "active"), "Занимались"),
                    (count(data, "first"), "Начали впервые"),
                ],
                size=31,
            )
            + 13
        )
        y = _values(
            canvas,
            y,
            [
                (count(data, "answered"), "Заданий с ответом"),
                (count(data, "graded"), "Проверок с оценкой"),
                (money(data.get("known_cost")), "Известные расходы на ИИ"),
            ],
        )
    else:
        y = _paragraph(canvas, y, "За этот период занятий пока нет.", bold=True, fill="ink")
        if data.get("known_cost"):
            y = _paragraph(canvas, y + 6, f"Известные расходы · {money(data['known_cost'])}")
    y = _paragraph(canvas, y + 10, f"Аккаунтов всего · {count(data, 'registered')}", size=13)
    alerts = overview_warnings(data, status)
    return _notice(canvas, y + 8, alerts) if alerts else y


def _day_bars(canvas: BopCanvas, y: int, days: Sequence[Data]) -> int:
    counts = [int(row.get("active") or 0) for row in days]
    peak = max(counts, default=0)
    if not peak:
        return _paragraph(canvas, y, "Нет данных по дням.")
    chart_left = LEFT + max(27, 8 * len(str(peak)) + 8)
    bottom = y + 86
    step = (RIGHT - chart_left) / len(counts)
    for tick in sorted({0, peak // 2, peak} if peak >= 4 else {0, peak}):
        tick_y = bottom - (bottom - y) * tick / peak
        canvas.line(((chart_left, tick_y), (RIGHT, tick_y)))
        canvas.text(chart_left - 7, tick_y - 7, str(tick), 13, fill="muted", align="r")
    bar = min(34, step * 0.68)
    for index, value in enumerate(counts):
        if value:
            x = chart_left + step * (index + 0.5)
            top = bottom - max(2, (bottom - y) * value / peak)
            canvas.rect((x - bar / 2, top, x + bar / 2, bottom), "good", 2)
    canvas.text(chart_left, bottom + 7, day_label(days[0].get("day")), 13, fill="muted")
    if len(days) > 1:
        canvas.text(RIGHT, bottom + 7, day_label(days[-1].get("day")), 13, align="r", fill="muted")
    return bottom + 22


def _usage(canvas: BopCanvas, y: int, data: Data, period: str) -> int:
    if not data.get("active"):
        return _paragraph(canvas, y, "За этот период занятий пока нет.")
    values = [(count(data, "active"), "Занимались"), (count(data, "first"), "Начали впервые")]
    if period != "today":
        values.append((count(data, "repeat_days"), "В разные дни"))
    y = _values(canvas, y, values, size=29)
    if period == "today":
        return y
    y = _section(canvas, y + 12, "Ученики по дням")
    return _day_bars(canvas, y + 3, data.get("days", [])[:28])


def _activity_days(canvas: BopCanvas, y: int, data: Data, page: int) -> int:
    rows = page_rows("activity_days", data, page)
    if not rows:
        return _paragraph(canvas, y, "Нет данных по дням.")
    y = _paragraph(canvas, y, "Число занимавшихся учеников", size=14) + 5
    y = _facts(
        canvas,
        y,
        [(day_label(row.get("day")), count(row, "active"), "ink") for row in rows],
        rule=True,
    )
    if len(data.get("days", [])) > len(rows):
        y = _paragraph(canvas, y + 3, f"Страница {page + 1}", size=13)
    return y


def _retention(canvas: BopCanvas, y: int, data: Data) -> int:
    cohort = data.get("retention") or {}
    eligible = int(cohort.get("eligible") or 0)
    if not eligible:
        return _paragraph(
            canvas,
            y,
            "Пока мало данных о возвращении на второй неделе.",
        )
    returned = int(cohort.get("returned") or 0)
    y = _values(
        canvas,
        y,
        [
            (f"{count(cohort, 'returned')} из {count(cohort, 'eligible')}", "Вернулись"),
            (f"{returned / eligible:.0%}", "На 2-й неделе"),
        ],
        size=29,
    )
    start, end = cohort.get("first_day"), cohort.get("last_day")
    if start and end:
        y = _paragraph(canvas, y + 10, f"Впервые занимались {day_label(start)}–{day_label(end)}.")
    return y


def _modes(canvas: BopCanvas, y: int, data: Data, page: int) -> int:
    rows = page_rows("modes", data, page)
    if not rows:
        return _paragraph(canvas, y, "Занятий в выбранных режимах пока нет.")
    for row in rows:
        y = _paragraph(canvas, y, _mode(row.get("mode", "—")), bold=True, fill="ink")
        activity = f"{count(row, 'users')} уч."
        if row.get("answered") or not row.get("submitted"):
            activity += f" · с ответом {count(row, 'answered')}"
        if row.get("submitted"):
            activity += f" · {count(row, 'submitted')} отправок"
        y = _paragraph(canvas, y, activity, size=14) + 6
    footer = f"Всего попыток · {count(data, 'attempts')}"
    if len(data.get("modes", [])) > len(rows):
        footer = f"{footer}  ·  Страница {page + 1}"
    return _paragraph(canvas, y + 3, footer, size=13)


def _learners(canvas: BopCanvas, y: int, data: Data, page: int) -> int:
    rows = page_rows("learners", data, page)
    if not rows:
        return _paragraph(
            canvas,
            y,
            "На этой странице нет учеников." if page else "За этот период никто не занимался.",
        )
    caption = (
        f"Занимались · {count(data, 'total')}"
        if data.get("total") is not None
        else f"На странице · {len(rows)}"
    )
    return _paragraph(
        canvas, y, f"{caption}   ·   Страница {page + 1}", size=16, bold=True, fill="ink"
    )


def _learner(canvas: BopCanvas, y: int, data: Data) -> int:
    if not data.get("found"):
        return _paragraph(canvas, y, "Не удалось открыть карточку. Обновите список учеников.")
    name = learner_name(data) if data.get("display_name") else "Ученик без имени"
    y = _paragraph(canvas, y, name, size=20, bold=True, fill="ink")
    if handle := data.get("username"):
        y = _paragraph(canvas, y + 1, f"@{str(handle).lstrip('@')}", size=15)
    last = data.get("last_activity")
    if not last and not data.get("days"):
        return _paragraph(canvas, y + 9, "За этот период занятий не было.")
    y = _paragraph(canvas, y + 8, f"Последнее занятие · {moscow_time(last)}")
    y = _values(
        canvas,
        y + 10,
        [
            (count(data, "days"), "Дней занятий"),
            (_answer_ratio(data), "Решено / с ответом"),
        ],
        size=24,
    )
    if numbers := ", ".join(str(number) for number in data.get("numbers", [])[:25]):
        y = _paragraph(canvas, y + 8, f"Номера · {numbers}")
    if data.get("submitted"):
        y = _section(canvas, y + 12, "Письменные работы")
        points = "—" if data.get("points") is None else count(data, "points")
        y = _paragraph(
            canvas,
            y,
            f"Отправлено {count(data, 'submitted')} · с оценкой "
            f"{count(data, 'graded')} · баллов {points}",
            size=14,
        )
    return y


def _table(
    canvas: BopCanvas,
    y: int,
    first_title: str,
    columns: Sequence[tuple[str, int]],
    rows: Sequence[tuple[str, Sequence[str]]],
    *,
    numbered: bool = False,
) -> int:
    label_width = WIDTH - sum(width for _, width in columns)
    header_lines = 1
    x = LEFT + label_width
    for title, width in columns:
        x += width
        title_lines = _wrapped(canvas, title, width - 5, 13, True)
        header_lines = max(header_lines, len(title_lines))
        for i, line in enumerate(title_lines):
            canvas.text(x, y + 15 * i, line, 13, bold=True, fill="muted", align="r")
    canvas.text(LEFT, y, first_title, 13, bold=True, fill="muted")
    y += header_lines * 15 + 5
    offset = 25 if numbered else 0
    for index, (label, values) in enumerate(rows, start=1):
        canvas.line(((LEFT, y), (RIGHT, y)))
        y += 5
        if numbered:
            canvas.text(LEFT, y, f"{index}.", 14, bold=True, fill="muted")
        label_lines = _wrapped(canvas, label, label_width - offset - 6, 14, True)
        value_y = y
        if len(label_lines) > 2:
            # Allow a long subtype name the full line, with its numbers immediately below.
            label_lines = _wrapped(canvas, label, WIDTH - offset, 14, True)
            value_y += 17 * len(label_lines)
        label_height = canvas.paragraph(LEFT + offset, y, label_lines, 14, 17, bold=True)
        row_bottom = max(y + label_height, value_y)
        x = LEFT + label_width
        for (_, width), value in zip(columns, values, strict=True):
            x += width
            value_lines = _wrapped(canvas, value, width - 5, 14)
            for i, line in enumerate(value_lines):
                canvas.text(x, value_y + 17 * i, line, 14, align="r")
            row_bottom = max(row_bottom, value_y + 17 * len(value_lines))
        y = row_bottom + 5
    return y


def _tasks(canvas: BopCanvas, y: int, data: Data, page: int) -> int:
    rows = page_rows("tasks", data, page)
    if not rows or not any(r.get("answered") for r in rows):
        y = _paragraph(canvas, y, "На этой странице нет заданий с ответом.")
    else:
        y = _table(
            canvas,
            y,
            "Номер",
            (("Решено / с ответом", 150), ("Ученики", 95)),
            [
                (f"№{row.get('number', '—')}", [_answer_ratio(row), count(row, "users")])
                for row in rows
            ],
        )
    return _paragraph(canvas, y + 5, f"Страница {page + 1}", size=13)


def _types(canvas: BopCanvas, y: int, data: Data, page: int, sort: str) -> int:
    rows = page_rows("types", data, page)
    if not rows:
        return _paragraph(canvas, y, "По этим типам за период нет данных.")
    criterion = _TYPE_SORT.get(sort, _TYPE_SORT["sample"])
    y = _paragraph(canvas, y, f"Страница {page + 1} · {criterion}", size=13) + 6
    columns: Sequence[tuple[str, int]]
    if sort == "help":
        columns = (("Решено /\nс ответом", 99), ("Ученики", 75), ("Подсказки¹", 93))
    else:
        columns = (("Решено /\nс ответом", 104), ("Ученики", 75))
    entries = []
    for row in rows:
        values = [_answer_ratio(row), count(row, "users")]
        if sort == "help":
            values.append(
                _answer_ratio(row, "hinted", "hint_known") if row.get("hint_known") else "—"
            )
        entries.append((family_label(row.get("family_id")), values))
    y = _table(canvas, y, "Тип", columns, entries, numbered=True)
    if sort == "help":
        y = _paragraph(canvas, y + 4, "¹ С подсказкой / известно, брали ли её.", size=13)
    if (
        sort == "success"
        and any(int(row.get("answered") or 0) < MIN_RANK_SAMPLE for row in rows)
        or sort == "help"
        and any(int(row.get("hint_known") or 0) < MIN_RANK_SAMPLE for row in rows)
    ):
        y = _paragraph(canvas, y + 3, "Малые выборки в сравнении не ранжируются.", size=13)
    return y


def _task_card(
    canvas: BopCanvas,
    y: int,
    data: Data,
    screen: str,
    family_id: str,
) -> int:
    if family_id:
        y = _paragraph(canvas, y, family_label(family_id), size=16, bold=True, fill="ink") + 8
    if screen == "task_help":
        labels = (
            ("unassisted", "Верно без помощи"),
            ("first_unassisted", "Сразу верно без помощи"),
            ("novel_first_unassisted", "Из них новые варианты"),
            ("solution_views", "Просмотры разбора"),
        )
        if not data.get("answered"):
            if data.get("solution_views"):
                return _facts(canvas, y, _count_rows(data, labels[-1:]))
            return _paragraph(canvas, y, "Нет сведений о помощи за этот период.")
        facts = _count_rows(data, labels)
        hints = _answer_ratio(data, "hinted", "hint_known") if data.get("hint_known") else "—"
        facts.insert(3, ("Брали подсказку / известно", hints, "ink"))
        y = _facts(canvas, y, facts)
        notices = []
        if data.get("assistance_unknown"):
            notices.append(f"Помощь неизвестна · {count(data, 'assistance_unknown')}")
        if data.get("novelty_unknown"):
            notices.append(f"Новизна неизвестна · {count(data, 'novelty_unknown')}")
        return _notice(canvas, y + 4, notices) if notices else y
    if screen == "task_errors":
        if not any(data.get(k) for k in ("answered", "replay_answered", "skipped")):
            return _paragraph(canvas, y, "Ошибок, повторов и пропусков за период не отмечено.")
        return _facts(
            canvas,
            y,
            [
                *_count_rows(
                    data, (("repeat_errors", "Повторные ошибки"), ("skipped", "Пропуски"))
                ),
                (
                    "Решено / с ответом при повторе",
                    _answer_ratio(data, "replay_solved", "replay_answered"),
                    "ink",
                ),
            ],
        )
    if not data.get("answered"):
        y = _paragraph(canvas, y, "За этот период ответов пока нет.")
        if data.get("issued"):
            y = _paragraph(canvas, y + 7, f"Выдано заданий · {count(data, 'issued')}")
        return y
    y = _values(
        canvas,
        y,
        [
            (_answer_ratio(data), "Решено / с ответом"),
            (count(data, "users"), "Ученики"),
        ],
        size=27,
    )
    y = _facts(
        canvas,
        y + 7,
        _count_rows(
            data,
            (
                ("first_correct", "Верно с первой попытки"),
                ("issued", "Заданий выдано"),
            ),
        ),
        rule=True,
    )
    if int(data["answered"]) < MIN_RANK_SAMPLE:
        y = _paragraph(canvas, y + 3, "Мало ответов для устойчивого сравнения.", size=13)
    return y


def _replays(canvas: BopCanvas, y: int, data: Data, page: int) -> int:
    rows = page_rows("replays", data, page)
    if not rows:
        return _paragraph(canvas, y, "Ответов при повторе ошибок пока нет.")
    y = _table(
        canvas,
        y,
        "Тип",
        (("Решено / с ответом", 104), ("Ошибки", 68)),
        [
            (
                f"№{row.get('number', '—')} · {family_label(row.get('family_id'))}",
                [_answer_ratio(row), count(row, "repeat_errors")],
            )
            for row in rows
        ],
    )
    if page or data.get("more"):
        y = _paragraph(canvas, y + 5, f"Страница {page + 1}", size=13)
    return y


def _written(canvas: BopCanvas, y: int, data: Data) -> int:
    if not data.get("submitted"):
        y = _paragraph(canvas, y, "За этот период работы на проверку не отправляли.")
        if data.get("issued"):
            y = _paragraph(canvas, y + 8, f"Выдано заданий · {count(data, 'issued')}")
        return y
    y = _values(
        canvas,
        y,
        [
            (count(data, "issued"), "Заданий выдано"),
            (count(data, "issues_submitted"), "Заданий с отправкой"),
            (count(data, "submitted"), "Отправок всего"),
        ],
        size=25,
    )
    y = _paragraph(canvas, y + 7, f"Повторных отправок · {count(data, 'revisions')}", size=14)
    y = _section(canvas, y + 9, "Статусы проверок")
    tones = ("good", "warn", "warn", "bad", "muted")
    y = _facts(
        canvas,
        y,
        [
            (label, count(data, key), tone if data.get(key) else "muted")
            for (key, label), tone in zip(WRITTEN_STATUSES, tones, strict=True)
        ],
    )
    return _paragraph(canvas, y, "Текущие статусы проверок, начатых за период.", size=13)


def _written_scores(canvas: BopCanvas, y: int, data: Data, number: int, page: int) -> int:
    rows = page_rows("written_scores", data, page)
    if not any(row.get(key) for row in rows for key in ("zero", "one", "two")):
        return _paragraph(canvas, y, "На этой странице ещё нет оценок.")
    y = _table(
        canvas,
        y,
        "Тип" if number else "Номер",
        (("0 баллов", 65), ("1 балл", 55), ("2 балла", 56)),
        [
            (
                str(row.get("title") or row.get("subtype_id") or f"№{row.get('number', '—')}")
                if number
                else f"№{row.get('number', '—')}",
                [count(row, key) for key in ("zero", "one", "two")],
            )
            for row in rows
        ],
    )
    if data.get("more") or page:
        y = _paragraph(canvas, y + 3, f"Страница {page + 1}", size=13)
    return _paragraph(canvas, y + 3, "Показаны оценки проверок, начатых за период.", size=13)


def _cost(canvas: BopCanvas, y: int, data: Data) -> int:
    y = _values(
        canvas, y, [(money(data.get("known_cost")), "Известные расходы за период")], size=31
    )
    if data.get("unknown_cost"):
        y = _notice(
            canvas,
            y + 7,
            [
                f"Стоимость неизвестна · запросов {count(data, 'unknown_cost')}",
            ],
        )
    y = _section(canvas, y + 12, "Месячный бюджет · UTC")
    if data.get("month_start") and data.get("month_end"):
        y = _paragraph(canvas, y - 3, budget_dates(data), size=13) + 6
    rows = [
        ("Лимит", money(data.get("budget")), "ink"),
        ("Потрачено за месяц", money(data.get("spent")), "ink"),
        ("Доступно", money(data.get("available")), "good"),
    ]
    if data.get("held"):
        rows.insert(2, ("В резерве", money(data.get("held")), "ink"))
    return _facts(canvas, y, rows)


def _cost_detail(canvas: BopCanvas, y: int, data: Data, screen: str) -> int:
    if screen == "cost_diagnostics":
        if not any(data.get(k) for k in ("diagnostics", "diagnostic_cost", "diagnostic_unknown")):
            return _paragraph(canvas, y, "Диагностических расходов за период не отмечено.")
        facts = [
            ("Диагностические вызовы", count(data, "diagnostics"), "ink"),
            ("Известные расходы", money(data.get("diagnostic_cost")), "ink"),
        ]
        unknown = "diagnostic_unknown"
    else:
        if not any(data.get(k) for k in ("graded", "written_cost", "unknown_written")):
            return _paragraph(canvas, y, "Данных о расходах на проверки за период пока нет.")
        facts = [
            ("Проверок с оценкой", count(data, "graded"), "ink"),
            ("Известные расходы", money(data.get("written_cost")), "ink"),
            ("На проверку с оценкой", money(data.get("known_cost_per_result")), "ink"),
        ]
        unknown = "unknown_written"
    y = _facts(canvas, y, facts, rule=True)
    if data.get(unknown):
        y = _notice(canvas, y + 4, [f"Стоимость неизвестна · {count(data, unknown)}"])
    return y


def _system(canvas: BopCanvas, y: int, data: Data, status: str) -> int:
    unavailable = data.get("unavailable")
    db_label = {
        "unconfigured": "Не настроена",
        "timeout": "Не ответила",
        "error": "Ошибка расчёта",
    }.get(str(unavailable), "Недоступна" if unavailable else "На связи")
    y = _facts(
        canvas,
        y,
        [
            ("База данных", db_label, "warn" if unavailable else "good"),
            (
                "Тестовый бот",
                _companion(status).capitalize(),
                "good" if status == "ready" else "warn",
            ),
        ],
    )
    if unavailable:
        return _notice(canvas, y + 4, ["Сведения об ошибках за период недоступны."])
    failure_count = sum(
        int(row.get("count") or 0)
        for row in data.get("operations", [])
        if row.get("status") in {"error", "failed"}
    )
    return _facts(
        canvas,
        y + 4,
        [
            (
                "Ошибки письменных проверок",
                count(data, "errors"),
                "bad" if data.get("errors") else "ink",
            ),
            (
                "Ошибки операций",
                count({"errors": failure_count}, "errors"),
                "bad" if failure_count else "ink",
            ),
        ],
        rule=True,
    )


def _system_details(canvas: BopCanvas, y: int, data: Data, release: str) -> int:
    y = _paragraph(canvas, y, "Версия приложения", bold=True, fill="ink")
    y = _paragraph(canvas, y + 1, release or "Неизвестна", size=14)
    y = _section(canvas, y + 8, "Операции основного бота")
    labels = {
        "ok": "Успешно",
        "retry": "Повтор",
        "processed": "Обработано",
        "processing": "Обрабатывается",
        "error": "Ошибка",
        "failed": "Ошибка",
    }
    operations = data.get("operations", [])
    if operations:
        return _facts(
            canvas,
            y,
            [
                (
                    labels.get(str(row.get("status")), str(row.get("status") or "—")),
                    count(row, "count"),
                    "bad" if row.get("status") in {"error", "failed"} else "ink",
                )
                for row in operations
            ],
        )
    return _paragraph(
        canvas,
        y,
        "Сведения об операциях недоступны."
        if data.get("unavailable")
        else "Сохранённых операций за период нет.",
    )


def render_summary(
    screen: str,
    data: Data,
    *,
    period: str = "7",
    window: object = None,
    number: int = 0,
    page: int = 0,
    sort: str = "sample",
    family_id: str = "",
    updated_at: datetime | None = None,
    companion_status: str = "unavailable",
    release: str = "",
    **_: Any,
) -> bytes | None:
    if screen not in TITLES:
        return None
    title = TITLES[screen]
    if number and screen == "written":
        title = f"Письменные · №{number}"
    elif number and screen in {
        "types",
        "task",
        "task_help",
        "task_errors",
        "written_scores",
    }:
        title += f" · №{number}"
    canvas = BopCanvas()
    top = _header(canvas, title, window, period if screen != "tools" else "")
    if data.get("unavailable") and screen not in {"system", "system_details", "tools"}:
        bottom = _notice(canvas, top, [unavailable_reason(data)])
    else:
        match screen:
            case "home":
                bottom = _home(canvas, top, data, companion_status)
            case "usage":
                bottom = _usage(canvas, top, data, period)
            case "activity_days":
                bottom = _activity_days(canvas, top, data, page)
            case "retention":
                bottom = _retention(canvas, top, data)
            case "modes":
                bottom = _modes(canvas, top, data, page)
            case "learners":
                bottom = _learners(canvas, top, data, page)
            case "learner":
                bottom = _learner(canvas, top, data)
            case "tasks":
                bottom = _tasks(canvas, top, data, page)
            case "types":
                bottom = _types(canvas, top, data, page, sort)
            case "task" | "task_help" | "task_errors":
                bottom = _task_card(canvas, top, data, screen, family_id)
            case "replays":
                bottom = _replays(canvas, top, data, page)
            case "written":
                bottom = _written(canvas, top, data)
            case "written_scores":
                bottom = _written_scores(canvas, top, data, number, page)
            case "cost":
                bottom = _cost(canvas, top, data)
            case "cost_diagnostics" | "cost_checks":
                bottom = _cost_detail(canvas, top, data, screen)
            case "system":
                bottom = _system(canvas, top, data, companion_status)
            case "system_details":
                bottom = _system_details(canvas, top, data, release)
            case _:  # tools
                bottom = _paragraph(canvas, top, "Точные проверки", bold=True, fill="ink")
                bottom = _paragraph(canvas, bottom + 4, "Задания по номеру, типу, ID или seed.")
                bottom = _paragraph(canvas, bottom + 7, "«Как ученик» · отдельная история.")
    if updated_at is not None:
        bottom = _paragraph(
            canvas,
            bottom + 8,
            f"Обновлено · {updated_at.astimezone(MOSCOW):%H:%M} МСК",
            size=13,
        )
    return canvas.png(bottom, padding=12)
