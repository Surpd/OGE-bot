"""Semantic variation labels for the OGE 9–12 confirmed snapshots."""

from __future__ import annotations

import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any

from app.math.probability import (
    COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX,
    GRAPH_FAMILIES,
    event_questions,
    snapshot_event_mask,
)

# These families currently generate one confirmed formula and one operation
# shape. Additional seeds mainly change values, so they do not justify larger
# candidate batches solely for semantic balancing.
NARROW_FAMILIES: frozenset[str] = frozenset(
    {
        "OGE12-R011",  # P=mgh, solve for m
        "OGE12-R012",  # F=rho*g*V, direct product
        "OGE12-R014",  # Same affine formula for both tariffs
    }
)


def _text(snapshot: Mapping[str, Any], key: str = "condition") -> str:
    value = snapshot.get(key)
    return value if isinstance(value, str) else ""


def _fraction(value: Any) -> Fraction | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Fraction):
        return value
    if isinstance(value, str):
        try:
            return Fraction(value.replace(",", "."))
        except (ValueError, ZeroDivisionError):
            return None
    return None


def _values(snapshot: Mapping[str, Any]) -> dict[str, Fraction]:
    raw = snapshot.get("variables")
    if not isinstance(raw, Mapping):
        raw = snapshot.get("parameters")
    if not isinstance(raw, Mapping):
        return {}
    result: dict[str, Fraction] = {}
    for key, value in raw.items():
        parsed = _fraction(value)
        if isinstance(key, str) and parsed is not None:
            result[key] = parsed
    return result


def _sign(value: Fraction) -> str:
    return "отрицательное" if value < 0 else "нулевое" if value == 0 else "положительное"


def _number_form(value: Fraction) -> str:
    return "целое значение" if value.denominator == 1 else "дробное значение"


def _eq9(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    condition = _text(snapshot, "equation_text") or _text(snapshot)
    left, _, right = condition.partition("=")
    left, right = left.strip(), right.strip()
    result: dict[str, str] = {}

    def coefficient_sign(expression: str, degree: str = "x") -> str | None:
        match = re.search(
            rf"([+−-]?) *(?:\(\d+/\d+\)|\d+)?{degree}(?!²)",
            expression,
        )
        return ("−" if match[1] in ("−", "-") else "+") if match else None

    if family in {"OGE09-L1", "OGE09-L2"}:
        signs = [sign for part in (left, right) if (sign := coefficient_sign(part))]
        if signs:
            result["знаки коэффициентов при x"] = " и ".join(signs)
        result["расположение переменной"] = (
            "в обеих частях" if family == "OGE09-L2" else "в одной части"
        )
        result["форма чисел в условии"] = "есть дробь" if "/" in condition else "целые"
        if re.search(r"^[-−]?\d+ +[+−-]", left):
            result["порядок членов слева"] = "число перед членом с x"
        else:
            result["порядок членов слева"] = "член с x первый"
    elif family in {"OGE09-L3", "OGE09-L4A", "OGE09-L4B"}:
        groups_left, groups_right = left.count("("), right.count("(")
        result["расположение скобок"] = (
            "в обеих частях" if groups_left and groups_right
            else "слева" if groups_left else "справа"
        )
        result["форма скобок"] = (
            "несколько групп" if groups_left + groups_right > 1 else "одна группа"
        )
        result["знаки множителей скобок"] = (
            "есть отрицательный" if re.search(r"[−-] *\d+\(", condition) else "положительные"
        )
    elif family == "OGE09-K5":
        result["форма записи"] = "произведение двух линейных множителей"
        signs = [sign for part in left.split(")·(") if (sign := coefficient_sign(part))]
        if len(signs) == 2:
            result["знаки коэффициентов двух множителей"] = " и ".join(signs)
        result["коэффициенты при x"] = (
            "оба по модулю единица" if not re.search(r"\d+x", left)
            else "оба с явным модулем" if len(re.findall(r"\d+x", left)) == 2
            else "модуль указан в одном множителе"
        )
    elif family in {"OGE09-K2", "OGE09-K3", "OGE09-K6"}:
        result["форма квадратного уравнения"] = {
            "OGE09-K2": "приведённое",
            "OGE09-K3": "неприведённое",
            "OGE09-K6": "нет линейного члена",
        }[family]
        result["правая часть"] = (
            "ноль" if right == "0" else "содержит переменную" if "x" in right else "число"
        )
        match = re.search(r"[+−-]? *(?:\(\d+/\d+\)|\d+)?x²", left)
        if match:
            result["порядок членов слева"] = (
                "квадрат первым" if not left[:match.start()].strip() else "квадрат не первый"
            )
            result["коэффициент при квадрате"] = "дробный" if "/" in match[0] else "целый"
            if sign := coefficient_sign(left, "x²"):
                result["знак коэффициента при квадрате"] = sign
    target = snapshot.get("answer_target")
    if target in ("greater", "lesser"):
        result["выбор корня"] = "больший корень" if target == "greater" else "меньший корень"
    raw_roots = snapshot.get("roots")
    if isinstance(raw_roots, list) and len(raw_roots) == 2:
        first, second = map(_fraction, raw_roots)
        if first is not None and second is not None:
            result["знаки корней"] = (
                "разных знаков" if first * second < 0
                else "оба отрицательные" if second < 0
                else "оба положительные" if first > 0 else "есть ноль"
            )
            result["форма корней"] = (
                "оба целые" if first.denominator == second.denominator == 1
                else "есть дробный корень"
            )
    if (answer := _fraction(snapshot.get("correct_answer"))) is not None:
        result["Знак искомого корня"] = _sign(answer)
        result["Вид искомого корня"] = _number_form(answer)
    return result

_P10 = {
    "OGE10-F001-DRAW-CATEGORY": "выбор одной группы из известного состава",
    "OGE10-F002-COMPLEMENT": "противоположное событие",
    "OGE10-F006-EMPIRICAL-FREQUENCY": "оценка по наблюдаемой частоте",
    "OGE10-F007-DISJOINT-UNION-RESIDUAL": "остаток и объединение непересекающихся групп",
    "OGE10-F008-REMAINDER-CATEGORY": "восстановление остатка состава",
    "OGE10-F009-OVERLAPPING-GROUPS": "пересекающиеся признаки",
    "OGE10-F005-EULER-COUNTS": "подсчёт областей диаграммы",
    "OGE10-F005-EULER-MASSES": "сумма вероятностных масс областей",
    "OGE10-F005-TREE": "вероятности по дереву испытаний",
    "OGE10-F005-WEIGHTED-POINTS": "взвешенные точки",
    "OGE10-F005-EQUAL-POINTS": "равновозможные точки",
    "OGE10-F003-INDEPENDENT-TRIALS": "независимые испытания",
}


def _event_labels(value: Any) -> list[str]:
    if not isinstance(value, Mapping):
        return []
    if isinstance(label := value.get("label"), str):
        return [label]
    children = value.get("events")
    return (
        [label for child in children for label in _event_labels(child)]
        if isinstance(children, list)
        else []
    )


_TRIAL_TARGETS = {
    "heads": "ровно заданное число орлов",
    "sum": "сумма очков двух бросков",
    "parity": "чётность суммы очков",
    "min": "заданный минимум двух результатов",
    "max": "порог для наибольшего результата",
}


def _p10(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    label = _P10.get(family)
    result = {"Математическая конструкция": label} if label else {}
    if family in GRAPH_FAMILIES:
        mask = snapshot_event_mask(snapshot)
        question = next((q for q in event_questions(family) if q.mask == mask), None)
        if question:
            result["Цель события"] = question.words
    elif family == "OGE10-F002-COMPLEMENT":
        result["Форма данных"] = (
            "дана вероятность неблагоприятного события"
            if str(snapshot.get("fingerprint", "")).startswith(
                COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX
            )
            else "дано число неблагоприятных исходов"
        )
    elif family == "OGE10-F006-EMPIRICAL-FREQUENCY":
        labels = _event_labels(snapshot.get("event"))
        if "working" in labels:
            result["Переход к искомому событию"] = "от неисправных к исправным"
        elif "defective" in labels:
            result["Переход к искомому событию"] = "от исправных к неисправным"
    elif family == "OGE10-F003-INDEPENDENT-TRIALS":
        keys = _event_labels(snapshot.get("event"))
        if keys and (target := _TRIAL_TARGETS.get(keys[0].partition(":")[0])):
            result["Условие на результат"] = target
        if throws := re.search(r"бросают (2|3) раза?", _text(snapshot)):
            result["Модель испытаний"] = (
                f"{throws[1]} броска монеты" if "монет" in _text(snapshot) else "два броска кости"
            )
    if family in (
        "OGE10-F001-DRAW-CATEGORY", "OGE10-F002-COMPLEMENT", "OGE10-F006-EMPIRICAL-FREQUENCY"
    ):
        condition = _text(snapshot)
        result["Представление исходов"] = (
            "жеребьёвка стартовых мест" if "жребием" in condition else
            "выбор по цвету" if "фиш" in condition else
            "частота брака лампочек" if "лампочек" in condition else
            "проверка фонариков" if "фонарик" in condition else
            "качество ручки" if "ручк" in condition else "экзаменационные билеты"
        )
    return result


_P11 = {
    "OGE11-F01": "формулы сопоставляются с графиками",
    "OGE11-F02": "графики сопоставляются со списком формул",
    "OGE11-F03": "знаки коэффициентов прямой",
    "OGE11-F04": "знаки коэффициентов параболы",
    "OGE11-F05": "формула линейной функции и график",
    "OGE11-F06": "отношение или направление прямых",
    "OGE11-F07": "сопоставление корней и графиков",
    "OGE11-F08": "коэффициент обратной пропорциональности",
    "OGE11-F10": "сопоставление квадратного корня, прямой и параболы",
}


def _11(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    if family in _P11:
        result["математическая конструкция"] = _P11[family]
    graphs = snapshot.get("graphs")
    rows = [g for g in graphs if isinstance(g, Mapping)] if isinstance(graphs, list) else []
    coefficients = [
        tuple(map(_fraction, v)) for g in rows if isinstance(v := g.get("coefficients"), list)
    ]
    if family in {"OGE11-F03", "OGE11-F04", "OGE11-F06"}:
        pairs = sorted(
            {
                ("−" if c[0] < 0 else "+") + ("−" if c[-1] < 0 else "0" if c[-1] == 0 else "+")
                for c in coefficients
                if len(c) >= 2 and c[0] is not None and c[-1] is not None
            }
        )
        if pairs:
            result["Наборы знаков коэффициентов"] = ", ".join(pairs)
        if family == "OGE11-F06":
            result["Направление задания"] = (
                "от формул к графикам"
                if _text(snapshot).startswith("Соотнесите формулы")
                else "от графиков к формулам"
            )
    elif family in {"OGE11-F01", "OGE11-F02", "OGE11-F05", "OGE11-F07", "OGE11-F08", "OGE11-F10"}:
        values = [c[0] for c in coefficients if c and c[0] is not None]
        if values:
            result["Знаки старших коэффициентов"] = (
                "оба знака"
                if any(k < 0 for k in values) and any(k > 0 for k in values)
                else "отрицательные"
                if min(values) < 0
                else "неотрицательные"
            )
            result["Вид коэффициентов"] = (
                "есть дробный" if any(k.denominator > 1 for k in values) else "целые"
            )
        if family == "OGE11-F08" and values:
            result["Расположение ветвей"] = (
                "больше графиков в I и III четвертях"
                if sum(k > 0 for k in values) >= 2
                else "больше графиков во II и IV четвертях"
            )

    return result


_P12 = {
    "OGE12-R001": ("неизвестный множитель при квадрате", "сопротивление через P и I²"),
    "OGE12-R002": ("неизвестный множитель при квадрате", "радиус через ускорение и ω²"),
    "OGE12-R003": ("перевод в градусы Фаренгейта", "подстановка в формулу"),
    "OGE12-R004": ("перевод в градусы Цельсия", "подстановка в формулу"),
    "OGE12-R005": ("площадь через диагонали и угол", "выражение множителя"),
    "OGE12-R010": ("скорость через квадратный корень", "неотрицательный корень"),
    "OGE12-R011": ("масса из произведения величин", "обратное деление на gh"),
    "OGE12-R012": ("сила Архимеда", "прямое произведение величин"),
    "OGE12-R014": ("фиксированная и переменная стоимость", "линейная формула стоимости"),
}


def _12(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    structure = _P12.get(family)
    if structure:
        result["математическая конструкция"], result["операция"] = structure
    values = _values(snapshot)
    if family == "OGE12-R004" and "C = 5" not in _text(snapshot):
        result["операция"] = "выражение неизвестной величины"
    if family in {"OGE12-R003", "OGE12-R004"}:
        key = "C" if family == "OGE12-R003" else "F"
        value = values.get(key)
        if value is None:
            match = re.search(r"(-?\d+(?:[,.]\d+)?)\s*°[CF]", _text(snapshot))
            value = _fraction(match.group(1)) if match else None
        if value is not None:
            result["температурный диапазон"] = _sign(value)
        converted = _fraction(snapshot.get("correct_answer"))
        if converted is not None:
            result["Температура после перевода"] = _sign(converted)
    elif family in {"OGE12-R001", "OGE12-R002"}:
        source = values.get("I_A") if family == "OGE12-R001" else values.get("omega")
        if source is not None:
            result["форма заданной величины"] = _number_form(source)
    elif family == "OGE12-R005":
        target = snapshot.get("target")
        if isinstance(target, str) and target in {"sin_alpha", "d1", "d2"}:
            result["искомая величина"] = {
                "sin_alpha": "синус угла", "d1": "первая диагональ", "d2": "вторая диагональ",
            }[target]
        if isinstance(target, str) and target in {"d1", "d2"}:
            known = values.get("d2" if target == "d1" else "d1")
            sine = values.get("sin_alpha")
            if known is not None and sine is not None:
                result["Что получается под дробной чертой"] = (
                    "целый делитель" if (known * sine).denominator == 1 else "дробный делитель"
                )
            visible_sine = re.search(r"sin\(α\)\s*=\s*(\d+(?:,\d+|/\d+)?)", _text(snapshot))
            if visible_sine:
                result["Запись синуса"] = (
                    "обыкновенная дробь" if "/" in visible_sine[1] else "десятичная дробь"
                )
    elif family in {"OGE12-R010", "OGE12-R011", "OGE12-R012"}:
        result["формат условия"] = (
            "десятичное значение" if re.search(r"\d+[,.]\d+", _text(snapshot)) else "целые значения"
        )
    return result


def axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    """Return visible, non-numeric semantic strata from a persisted task snapshot."""
    if not isinstance(snapshot, Mapping):
        return {}
    if family.startswith("OGE09-"):
        return _eq9(family, snapshot)
    if family.startswith("OGE10-"):
        return _p10(family, snapshot)
    if family.startswith("OGE11-"):
        return _11(family, snapshot)
    if family.startswith("OGE12-"):
        return _12(family, snapshot)
    return {}
