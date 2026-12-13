"""Read-only exam practice projection. The original achievement ledger stays authoritative."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from random import Random
from typing import Any
from uuid import UUID

import asyncpg

from app.adaptive.content_types import TYPES_BY_FAMILY
from app.adaptive.gap_practice import ACTIONS, DIAGONAL_ACTION, MONTHS
from app.adaptive.planner import PlanResult, SelectionReason
from app.adaptive.skills import title
from app.math.oge17_candidates import ANGLES

# Each label describes a distinct question the pupil must have answered.
# Families outside these groups are interchangeable for the purpose of credit.
_ACTIONS = {
    "OGE06": {
        "Сложение": "F001-ADD", "Вычитание": "F001-SUB",
        "Умножение": "F002-MUL", "Деление": "F002-DIV",
        "Сократить дробь": "F008-REDUCED-NUMERATOR",
        "Привести к заданному знаменателю": "F009-PRESCRIBED-NUMERATOR",
        "Умножить десятичные дроби": "F004-DEC-MUL",
        "Разделить десятичные дроби": "F004-DEC-DIV",
    },
    "OGE07": {
        "Подобрать промежуток": "C01", "Выбрать дробь": "C04",
        "Найти точку по числу": "N02 N03", "Прочитать координату": "N05",
        "Найти границы корня": "C02", "Выбрать корень из отрезка": "C03",
        "Найти точку по корню": "N01", "Определить корень по точке": "N04",
    },
    "OGE08": {
        "Общее основание": "R01", "Разложение основания": "R03",
        "Одна переменная": "R10", "Несколько переменных": "R11",
        "Корень из степени": "R04", "Произведение и частное корней": "R05",
        "Сопряжённые множители": "R06", "Квадрат двучлена": "R08",
    },
    "OGE09": {
        "Переменная с одной стороны": "L1", "Перенос слагаемых": "L2",
        "Одни скобки": "L3 L4A", "Скобки в обеих частях": "L4B",
        "Приведённое уравнение": "K2", "Неприведённое уравнение": "K3",
    },
    "OGE10": {
        "Прочитать диаграмму": "F005-EULER-COUNTS F005-EQUAL-POINTS",
        "Непересекающиеся группы": "F007-DISJOINT-UNION-RESIDUAL",
        "Пересечение групп": "F009-OVERLAPPING-GROUPS",
        "Дерево исходов": "F005-TREE", "Повторные испытания": "F003-INDEPENDENT-TRIALS",
    },
    "OGE11": {
        "Различить виды графиков": "F01 F02 F07", "Распознать график корня": "F10",
        "Знаки коэффициентов": "F03", "Выбрать формулу прямой": "F05 F06",
    },
    "OGE13": {
        "Общий множитель": "Q01 Q02 Q03", "Разность квадратов": "Q06",
    },
    "OGE14": {
        "Найти член по шагу": "A01 A05 A11", "Найти шаг по двум членам": "A02",
        "Сумма при росте": "A03 A04 A08", "Сумма при убывании": "A06 A07",
    },
    "OGE15": {
        "Сумма и внешний угол": "F01 F03 F05 F18",
        "Биссектриса": "F02 F10", "Высота": "F04 F09",
        "Середина стороны": "F23", "Свойства медианы": "F06 F07 F08",
        "Длина средней линии": "F11", "Отношение площадей": "F12",
        "Вычислить отношение": "F15 F22", "Найти сторону": "F16 F17",
        "Основание и высота": "F19 F20", "Две стороны и синус": "F21",
    },
    "OGE16": {"Два диаметра": "A01", "Центральный угол": "A03"},
    "OGE17": {
        "Соседние углы": "P06", "Углы с диагональю": "P02",
        "Найти площадь": "P01", "Восстановить высоту": "P05",
        "Углы ромба": "R02", "Диагональ как биссектриса": "R03",
        "Средняя линия": "T05", "Отрезки средней линии": "T04",
    },
    "OGE18": {
        "Треугольник": "M01", "Трапеция": "M02",
        "Параллелограмм": "A04", "Ромб": "A05",
    },
}
ACTION = {
    f"{number}-{family}": label
    for number, groups in _ACTIONS.items()
    for label, families in groups.items()
    for family in families.split()
}

ACTION.update(ACTIONS)

# These links only prompt a diagnostic example. They never share a score.
_RELATED = (
    {"OGE15-F14", "OGE16-A06", "OGE18-D05"},
    {"OGE15-F11", "OGE18-M01"},
    {"OGE17-T05", "OGE18-M02"},
    {"OGE15-F20", "OGE18-A03"},
    {"OGE17-P01", "OGE18-A04"},
)
DAY = 86400


def type_key(family: str) -> str:
    if family in MONTHS.family_ids:
        return MONTHS.id
    choice = TYPES_BY_FAMILY.get(family)
    return choice.id if choice else family


def type_title(family: str) -> str:
    if family in MONTHS.family_ids:
        return MONTHS.title
    choice = TYPES_BY_FAMILY.get(family)
    return choice.title if choice else title(family)


@dataclass(frozen=True)
class Observation:
    family: str
    task: str
    at: float
    outcome: str  # first qualifying attempt, or issued if excluded from the window
    finish: str = ""  # what eventually happened to this card
    excluded: str = ""
    with_hint: bool = False
    source_id: str = ""
    recheck: bool = False
    variant: str = ""
    issued_at: float = 0


def action_for(row: Observation) -> str | None:
    if row.family == "OGE17-T03":
        if row.source_id == "463031":
            return DIAGONAL_ACTION
        if row.source_id != "323796":
            return None
    return ACTION.get(row.family)


def _explain(event: Observation, review: bool, unfinished: bool = False) -> tuple[str, str]:
    solved = event.finish == "correct"
    if unfinished:
        if event.outcome == "wrong":
            return "pending", "Занятие закрыто после ошибки. Первая ошибка учтена."
        return "pending", "Занятие закрыто до завершения задачи. Зачёт не меняется."
    if event.finish == "skip":
        reason, text = "skipped", "Задача пропущена."
    elif event.finish == "solution":
        reason, text = "solution", "Открыт разбор. Самостоятельного решения нет."
    elif not event.finish and event.outcome == "issued":
        return "pending", "Задача ещё не решена."
    elif solved and event.outcome == "wrong":
        how = " с подсказкой" if event.with_hint else ""
        reason = "corrected"
        text = f"Верно со второй попытки{how}. Для закрепления нужна верная первая попытка."
    elif solved and event.with_hint:
        reason, text = "helped", "Верно с подсказкой. Для закрепления нужно решить без помощи."
    elif event.finish == "wrong" or event.outcome == "wrong":
        reason, text = "wrong", "Для закрепления нужна верная первая попытка."
    elif event.outcome == "helped":
        reason, text = "helped", "Решение с помощью не даёт самостоятельного зачёта."
    elif review:
        reason, text = "review", "Верно с первой попытки. Закреплённый тип повторён."
    else:
        reason, text = "correct", "Зачтено для закрепления с первой попытки без подсказки."

    if event.recheck and event.outcome == "correct":
        return "recheck", "Повторная проверка пройдена. Решение зачтено без XP."
    if event.recheck:
        text += " Повторная проверка знакомой задачи, без XP."
    if event.excluded:
        if solved:
            text = "Верно с подсказкой." if event.with_hint else "Задача решена."
        elif reason == "wrong":
            text = "Ответ неверный."
        if event.excluded == "repeat":
            return "repeat", text + " Это знакомое условие. Зачёт не меняется."
        return "unknown", text + " Для зачёта не хватает данных об условии или помощи."
    if event.family == "OGE19-MIXED":
        return "diagnostic", "Смешанная проверка №19. Для закрепления реши задачу по одной теме."
    if reason in {"skipped", "solution"}:
        if event.outcome == "wrong":
            text += " Первая ошибка учтена."
        elif reason == "skipped":
            text += " Зачёт не меняется."
    return reason, text


def _group(items: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(item["stage"] for item in items)
    if counts["gap"]:
        stage = "gap"
    elif counts["check"]:
        stage = "check"
    elif counts["confirmed"] == len(items):
        stage = "confirmed"
    elif counts["unchecked"] == len(items):
        stage = "unchecked"
    else:
        stage = "practice"
    return {"confirmed": counts["confirmed"], "total": len(items), "stage": stage}


class ExamProgress:
    def __init__(
        self, available: Mapping[str, int], observations: Iterable[Observation], now: float,
    ) -> None:
        self.now = now
        self.available = {f: n for f, n in available.items() if f != "OGE19-MIXED"
                          and (1 <= n <= 5 or f in TYPES_BY_FAMILY)}
        self.families: dict[str, list[str]] = defaultdict(list)
        self.records: dict[str, list[Observation]] = defaultdict(list)
        self.last_seen: dict[str, float] = {}
        for family in self.available:
            self.families[type_key(family)].append(family)
        self.events: list[Observation] = []
        self.check_mixed = False
        finite: dict[str, dict[str, float]] = defaultdict(dict)
        for event in observations:
            self.events.append(event)
            if event.family == "OGE19-MIXED" and event.outcome == "wrong":
                self.check_mixed = True
            elif event.family.startswith("OGE19-") and event.outcome == "correct":
                self.check_mixed = False
            if event.family not in self.available:
                continue
            self.last_seen[event.family] = event.at
            if event.family in ANGLES and event.variant:
                seen = finite[event.family]
                seen[event.variant] = max(seen.get(event.variant, 0), event.issued_at)
            if event.outcome != "issued":
                self.records[type_key(event.family)].append(event)
        self.resting = {
            f for f, seen in finite.items()
            if len(seen) >= len(ANGLES[f]) and now - min(seen.values()) < DAY
        }
        self.types = {k: self._status(k, self.records[k]) for k in self.families}
        for state in self.types.values():
            if state["focus"] and self.resting.issuperset(state["focus"]):
                state["next"] = "Все варианты знакомы. Вернись к проверке через сутки"

    def projection_source(self) -> str | None:
        """Freeze the direction named in a T03 recommendation, including a failed attempt."""
        key = type_key("OGE17-T03")
        rows = self.records.get(key)
        if not rows:
            return None
        last = rows[-1]
        if last.outcome != "correct" and action_for(last):
            return last.source_id
        missing = self.types[key]["missing"]
        if not missing:
            return None
        return "463031" if missing[0] == DIAGONAL_ACTION else "323796"

    def _status(
        self, key: str, rows: list[Observation], at: float | None = None,
    ) -> dict[str, Any]:
        now = self.now if at is None else at
        actions = {ACTION[f] for f in self.families[key] if f in ACTION}
        if "OGE17-T03" in self.families[key]:
            actions.add(DIAGONAL_ACTION)
        target = 5 if len(actions) >= 3 or key.startswith("oge19_") else 4 if actions else 3
        recent = rows[-(target + 1):]
        wins = sum(r.outcome == "correct" for r in recent)
        # Repeating a familiar action does not erase another demonstrated action.
        demonstrated: set[str] = set()
        failures: Counter[str] = Counter()
        for row in rows:
            action = action_for(row)
            if not action:
                continue
            if row.outcome == "correct":
                demonstrated.add(action)
                failures[action] = 0
            elif row.outcome == "wrong":
                failures[action] += 1
                if failures[action] >= 2:
                    demonstrated.discard(action)
        missing = sorted(actions - demonstrated)
        errors = [r for r in recent if r.outcome == "wrong" and now - r.at <= 30 * DAY]
        recovered = len(recent) >= 2 and all(r.outcome == "correct" for r in recent[-2:])
        if not rows:
            stage = "unchecked"
        elif len(errors) >= 2 and not recovered:
            stage = "gap"
        elif wins >= target and not missing:
            stage = "confirmed"
        elif recent[-1].outcome != "correct":
            stage = "check"
        else:
            stage = "practice"
        due = stage == "confirmed" and (
            recent[-1].outcome != "correct" or now - recent[-1].at >= 14 * DAY
        )
        last = rows[-1] if rows else None
        focus = self.families[key]
        if last and last.outcome != "correct":
            focus = [last.family]
            step = ("Попробуй решить самостоятельно" if last.finish == "solution"
                    else "Попробуй без подсказки" if last.outcome == "helped"
                    else "Проверь себя на похожей задаче")
            if label := action_for(last):
                step += " · " + label
        elif missing and rows:
            focus = [f for f in focus if ACTION.get(f) == missing[0]
                     or (f == "OGE17-T03" and missing[0] == DIAGONAL_ACTION)]
            step = "Осталось проверить · " + missing[0]
        elif due:
            step = "Повтори после перерыва"
        elif stage == "confirmed":
            step = ""
        elif not rows:
            step = "Попробуй новую задачу самостоятельно"
        else:
            step = "Реши ещё один вариант самостоятельно"
        expanded = False
        if rows and missing and stage == "practice" and any(
            f in ACTIONS and f not in {"OGE09-K5", "OGE17-T01", "OGE17-T03"}
            and ACTIONS[f] in missing for f in self.families[key]
        ):
            # Reconstruct the prior rule, only when the original evidence still suffices.
            old = {ACTION[f] for f in self.families[key] if f in ACTION and f not in ACTIONS}
            old_target = 4 if old else 3
            original = [r for r in rows if r.family not in ACTIONS
                        or r.family in {"OGE09-K5", "OGE17-T01"}]
            expanded = old <= demonstrated and sum(
                r.outcome == "correct" for r in original[-(old_target + 1):]
            ) >= old_target
        return {
            **({"expanded": True} if expanded else {}),
            "stage": stage, "practice": min(wins, target), "target": target,
            "window": target + 1, "missing": missing, "review_due": due,
            "focus": focus, "next": step, "last": last.outcome if last else "",
        }

    def public(self) -> dict[str, Any]:
        numbers: dict[str, list[dict[str, Any]]] = defaultdict(list)
        topics: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for key, families in self.families.items():
            family = families[0]
            numbers[str(self.available[family])].append(self.types[key])
            if choice := TYPES_BY_FAMILY.get(family):
                topics[choice.topic_id].append(self.types[key])
        return {
            "types": self.types,
            "numbers": {k: _group(v) for k, v in numbers.items()},
            "topics": {k: _group(v) for k, v in topics.items()},
        }

    def changes(self, tasks: set[str]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for key, rows in self.records.items():
            first = None
            for index, event in enumerate(rows):
                if event.task not in tasks:
                    continue
                if first is None:
                    first = index
                if index + 1 < len(rows) and rows[index + 1].task in tasks:
                    continue
                result.append({
                    "number": self.available[event.family], "title": type_title(event.family),
                    "type_id": key,
                    "before": self._status(key, rows[:first], rows[first].at),
                    "after": self._status(key, rows[:index + 1], event.at),
                })
                first = None
        return result

    def outcomes(
        self, tasks: set[str], *, unfinished: str | None = None,
    ) -> list[dict[str, Any]]:
        """Describe only this session, using the state immediately before each answer."""
        results = []
        prior: dict[str, list[Observation]] = defaultdict(list)
        for event in self.events:
            key = type_key(event.family)
            if event.task in tasks:
                before = self._status(key, prior[key], event.at) if key in self.families else None
                review = bool(before and before["stage"] == "confirmed")
                reason, text = _explain(event, review, event.task == unfinished)
                if before and event.outcome != "issued":
                    window = before["window"]
                    past = prior[key]
                    if (len(past) >= window and past[-window].outcome == "correct"
                            and before["practice"] < before["target"]):
                        text += f" Прежнее решение вышло из последних {window} задач."
                    if reason in {"wrong", "helped", "corrected", "solution", "skipped", "pending"}:
                        after = self._status(key, past + [event], event.at)
                        if after["stage"] == "confirmed":
                            text += " Тип остаётся закреплённым."
                        elif after["practice"]:
                            text += f" В зачёте осталось {after['practice']} из {after['target']}."
                results.append({
                    "task": event.task, "number": self.available.get(event.family, 19),
                    "type_id": key,
                    "title": type_title(event.family), "reason": reason, "text": text,
                    "credited": reason in {"correct", "review", "recheck"},
                    "solved": event.finish == "correct" or event.outcome == "correct",
                })
            if event.outcome != "issued":
                prior[key].append(event)
        return results

    def continuation(self, outcomes: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Prefer a difficulty from this session, then another type in the same number."""
        numbers = {item["number"] for item in outcomes}
        visited = {item["type_id"] for item in outcomes}
        choices = [
            k for k, fs in self.families.items() if self.available[fs[0]] in numbers
            and self.types[k]["next"] and not self.resting.issuperset(self.types[k]["focus"])
        ]
        if not choices:
            return None

        def rank(k: str) -> tuple[bool, int, int]:
            state = self.types[k]
            urgency = {"gap": 0, "check": 1, "practice": 2, "confirmed": 3, "unchecked": 4}
            return k not in visited, urgency[state["stage"]], -state["practice"]

        key = min(choices, key=rank)
        state = self.types[key]
        family = state["focus"][0]
        return {
            "number": self.available[family], "title": type_title(family), "type_id": key,
            "focus": state["focus"], "next": state["next"],
        }

    def plan(self, eligible: Mapping[str, int], size: int, seed: str) -> PlanResult:
        """Reserve a second, spaced opportunity for a gap, then rotate the remaining work."""
        rng = Random(seed)
        choices = sorted(self.available.keys() & eligible.keys())
        if not choices:
            return PlanResult((), ())
        choices = [f for f in choices if f not in self.resting] or choices
        rng.shuffle(choices)
        gaps = {r.family for k, rows in self.records.items() if self.types[k]["stage"] == "gap"
                for r in rows[-6:] if r.outcome == "wrong"}
        linked = set().union(*(group for group in _RELATED if group & gaps))
        used: Counter[str] = Counter()
        numbers: Counter[int] = Counter()
        selected: list[SelectionReason] = []
        last_type: dict[str, int] = {}
        last_family: dict[str, int] = {}
        by_number = Counter(self.available[f] for f in self.last_seen)
        seen_order = sorted(self.last_seen, key=self.last_seen.__getitem__, reverse=True)
        recent = {f: i for i, f in enumerate(seen_order[:10])}

        def priority(family: str) -> tuple[int, str]:
            key = type_key(family)
            state = self.types[key]
            history = self.records[key]
            stage = state["stage"]
            if stage == "gap" and family in gaps:
                return 100, "Разберём повторяющиеся ошибки"
            if history and history[-1].outcome != "correct" and history[-1].family == family:
                return 90, ("Попробуем самостоятельно" if history[-1].outcome == "helped"
                            else "Проверим после ошибки")
            if self.check_mixed and eligible[family] == 19:
                return 73, "Уточним тему после ошибки в утверждениях"
            if stage == "confirmed":
                if state["review_due"]:
                    return 59, "Пора повторить"
                return 0, "Повторение"
            if history and family == "OGE17-T03" and state["missing"]:
                return 83, "Осталось проверить · " + state["missing"][0]
            if history and ACTION.get(family) in state["missing"]:
                return 83, "Осталось проверить · " + ACTION[family]
            if family in linked and stage == "unchecked":
                return 68, "Проверим тот же приём в другом номере"
            if stage == "unchecked":
                return 50, "Попробуем новый тип"
            return 60, "Закрепим на новой задаче"

        priorities = {f: priority(f) for f in choices}
        for position in range(size):
            def score(family: str, position: int = position) -> float:
                key = type_key(family)
                number = eligible[family]
                base, _ = priorities[family]
                value = float(base - 8 * numbers[number] - 4 * used[key])
                if key in last_type:
                    value -= 28 if base == 100 and used[key] == 1 else 90
                    if position - last_type[key] < 3:
                        value -= 60
                if family in last_family:
                    value -= 2
                if family in recent:
                    value -= (10 - recent[family]) / 2
                if base == 50:
                    value -= min(by_number[number], 10) / 4
                return value

            family = max(choices, key=score)
            key = type_key(family)
            number = eligible[family]
            selected.append(SelectionReason(
                position, family, number, priorities[family][1], score(family),
            ))
            used[key] += 1
            numbers[number] += 1
            last_type[key] = position
            last_family[family] = position
        return PlanResult(tuple(r.family for r in selected), tuple(selected))


# Only the earliest presentation of a known mathematical variant can count.
# Read identifiers from the original question, never guess a family from a v4 skill.
_QUERY = """
WITH issues AS (
    SELECT e.source,e.task,e.number,e.variant,e.occurred,
           row_number() OVER (PARTITION BY e.number,e.variant ORDER BY e.occurred,e.source,e.task)
             AS presentation
    FROM adaptive_evidence e
    WHERE e.owner=$1 AND e.number BETWEEN 1 AND 19 AND e.outcome='issued'
      AND e.source IN ('ordinary','personal','mixed','scenario')
)
SELECT i.task,i.number,coalesce(a.occurred,i.occurred) AS occurred,
       i.variant,i.occurred AS issued_at,
       coalesce(p.snapshot->>'_finite_review'='recheck' AND i.presentation>1
                AND s.state->>'mode' IS DISTINCT FROM 'mistakes',false) AS recheck,
       coalesce(p.snapshot,m.snapshot)#>>'{sources,0,task_id}' AS source_id,
       coalesce(p.family_id,m.family_id,
                sc.snapshot->'questions'->(i.number-1)->>'family_id') AS family,
       CASE WHEN s.state->>'mode'='mistakes'
                 OR ((i.presentation>1 OR sl.selection='repeat')
                     AND p.snapshot->>'_finite_review' IS DISTINCT FROM 'recheck')
                 THEN 'repeat'
            WHEN coalesce(i.variant,'')='' OR (a.outcome='correct' AND a.assisted IS NULL)
                 OR (a.outcome IS NULL AND (final.outcome IN ('correct','wrong')
                     OR coalesce(p.outcome,m.outcome) IN ('solved','failed')))
                 THEN 'unknown'
            ELSE '' END AS excluded,
       CASE WHEN a.outcome='wrong' THEN 'wrong'
            WHEN a.outcome='correct' AND a.assisted=false THEN 'correct'
            WHEN a.outcome='solution' OR a.assisted=true THEN 'helped'
            ELSE 'issued' END AS outcome,
       coalesce(final.outcome,CASE coalesce(p.outcome,m.outcome)
           WHEN 'solved' THEN 'correct' WHEN 'failed' THEN 'wrong' ELSE '' END) AS finish,
       coalesce(final.used_hint,false) AS with_hint
FROM issues i
LEFT JOIN issued_problems p ON p.user_id=$1 AND
    p.id=CASE WHEN i.source IN ('ordinary','personal') THEN i.task::uuid END
LEFT JOIN sessions s ON s.id=p.session_id
LEFT JOIN adaptive_slots sl ON sl.problem=p.id
LEFT JOIN mixed_training_problems m ON
    m.id=CASE WHEN i.source='mixed' THEN i.task::uuid END
LEFT JOIN oge15_sessions os ON os.user_id=$1 AND
    os.id=CASE WHEN i.source='scenario' THEN split_part(i.task,':',1)::uuid END
LEFT JOIN oge15_scenarios sc ON sc.id=os.scenario_id
LEFT JOIN LATERAL (
    SELECT outcome,assisted,occurred FROM adaptive_evidence a
    WHERE a.owner=$1 AND a.source=i.source AND a.task=i.task
      AND ((a.attempt=1 AND a.outcome IN ('correct','wrong')) OR a.outcome='solution')
    ORDER BY a.occurred,a.ordinal LIMIT 1
) a ON true
LEFT JOIN LATERAL (
    SELECT outcome,used_hint FROM adaptive_evidence e
    WHERE e.owner=$1 AND e.source=i.source AND e.task=i.task AND e.ordinal>0
    ORDER BY e.ordinal DESC LIMIT 1
) final ON true
ORDER BY coalesce(a.occurred,i.occurred),i.source,i.task
"""


async def load_progress(
    conn: asyncpg.Connection, owner: UUID, available: dict[str, int], now: datetime,
) -> ExamProgress:
    rows = await conn.fetch(_QUERY, owner)
    events = (
        Observation(
            row["family"], row["task"], row["occurred"].timestamp(),
            "issued" if row["excluded"] else row["outcome"],
            row["finish"], row["excluded"], row["with_hint"], row["source_id"] or "",
            row["recheck"], row["variant"] or "", row["issued_at"].timestamp(),
        )
        for row in rows if available.get(row["family"]) == row["number"]
    )
    return ExamProgress(available, events, now.timestamp())
