"""Visible mathematical variants in the confirmed №13–15 bank."""

import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any

_COMPARISON = re.compile(r"(<=|>=|≤|≥|<|>)")
_SQUARE = re.compile(r"(?P<coefficient>[+\-−]?\s*(?:\d+(?:[.,]\d+)?)?)x²")
_TRIG = re.compile(r"\b(sin|cos|tg)\s")

NARROW_FAMILIES = frozenset(
    {
        *(f"OGE14-A{i:02}" for i in (1, 2, 3, 4, 6, 7, 8, 9)),
        "OGE14-G03",
        *(f"OGE15-F{i:02}" for i in (1, 2, 3, 4, 5, 7, 9, 10, 11, 18, 19, 21, 22, 23)),
    }
)


def axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    text = snapshot.get("condition")
    condition = text if isinstance(text, str) else ""
    if family.startswith("OGE13-"):
        return _inequality_axes(family, condition, snapshot)
    code = family.rsplit("-", 1)[-1]
    if family.startswith("OGE14-"):
        return {"Модель": _PROGRESSIONS[code], **_progression_axes(family, snapshot)}
    return {"Модель": _TRIANGLES[code], **_triangle_axes(family, condition)}


def _inequality_axes(
    family: str,
    condition: str,
    snapshot: Mapping[str, Any],
) -> dict[str, str]:
    result: dict[str, str] = {}
    if isinstance(items := snapshot.get("solution_set"), list):
        intervals = [item for item in items if isinstance(item, dict)]
        bounds = [
            item[side]
            for item in intervals
            for side in ("left", "right")
            if item.get(side) is not None
        ]
        if len(intervals) == 1:
            i = intervals[0]
            if not bounds:
                shape = "вся прямая"
            elif i.get("left") == i.get("right"):
                shape = "точка"
            elif i.get("left") is None:
                shape = "левый луч"
            elif i.get("right") is None:
                shape = "правый луч"
            else:
                shape = "интервал"
        else:
            shape = "два луча" if intervals else "пустое множество"
        result["Множество решений"] = shape
        if bounds:
            result["Границы"] = "дробные есть" if any("/" in str(b) for b in bounds) else "целые"
            closed = {
                bool(i.get(f"{side}_closed"))
                for i in intervals
                for side in ("left", "right")
                if i.get(side) is not None
            }
            result["Граничные точки"] = (
                "смешанные" if len(closed) > 1 else "включены" if True in closed else "исключены"
            )
    relation = _COMPARISON.split(condition, maxsplit=1)
    if len(relation) == 3 and not family.startswith("OGE13-S"):
        left, op, right = relation
        result["Знак сравнения"] = {"<=": "≤", ">=": "≥"}.get(op, op)
        if family.startswith("OGE13-Q"):
            lhs = _SQUARE.search(left)
            rhs = _SQUARE.search(right)
            if square := lhs or rhs:
                coefficient = square["coefficient"].strip()
                polynomial = left if lhs else right
                other = right if lhs else left
                result["Старший коэффициент в условии"] = (
                    "отрицательный" if coefficient.startswith(("-", "−")) else "положительный"
                )
                result["Запись"] = (
                    "квадрат с линейным членом в другой части"
                    if "x" in other
                    else "ноль слева"
                    if left.strip() == "0"
                    else "ноль справа"
                    if right.strip() == "0"
                    else "сравнение с константой"
                )
                if family in {"OGE13-Q01", "OGE13-Q02", "OGE13-Q03"}:
                    result["Порядок членов"] = (
                        "линейный член первый"
                        if polynomial[: square.start()].strip()
                        else "квадратный член первый"
                    )
            elif family == "OGE13-Q04":
                result["Знак перед множителями"] = (
                    "минус" if condition.startswith(("-", "−")) else "плюс"
                )
        elif family.startswith("OGE13-L"):
            a, b = (part.strip().startswith(("-", "−")) for part in (left, right))
            result["Знаки первых слагаемых"] = ("−" if a else "+") + " и " + ("−" if b else "+")
    return result


_PROGRESSIONS = {
    "A01": "член по первому члену и разности",
    "A02": "последний член по двум известным членам",
    "A03": "сумма возрастающих членов",
    "A04": "сумма возрастающих членов",
    "A05": "член убывающей последовательности",
    "A06": "сумма до остановки, число членов неизвестно",
    "A07": "сумма заданного числа убывающих членов",
    "A08": "сумма возрастающих членов с дробными данными",
    "A09": "число членов по общей сумме",
    "A10": "член по общей сумме и первому члену",
    "A11": "сумма одинаковых порций",
    "G01": "оставшаяся масса при распаде",
    "G02": "масса после нескольких циклов роста",
    "G03": "масса образовавшегося вещества",
    "G04": "номер первого члена ниже порога",
}


def _progression_axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    params = snapshot.get("parameters")
    if not isinstance(params, dict):
        return {}
    answer = snapshot.get("correct_answer")
    try:
        value = Fraction(str(answer).replace(",", ".").replace("−", "-"))
    except (ValueError, ZeroDivisionError):
        return {}
    if family == "OGE14-A05":
        return {
            "Итоговая температура": "ниже нуля"
            if value < 0
            else "ноль"
            if value == 0
            else "выше нуля"
        }
    if family in {"OGE14-A11", "OGE14-G01"}:
        return {"Результат": "целый" if value.denominator == 1 else "дробный"}
    if family == "OGE14-A10" and isinstance(step := params.get("d"), int):
        return {"Прогрессия": "убывает" if step < 0 else "возрастает"}
    if family == "OGE14-G02" and isinstance(factor := params.get("factor"), int):
        return {"Рост за цикл": "удвоение" if factor == 2 else "утроение"}
    if family == "OGE14-G04":
        result = {
            "Единицы": "перевести метры в сантиметры"
            if params.get("first_height_metres")
            else "только сантиметры"
        }
        threshold, initial, factor = (params.get(k) for k in ("threshold", "h1", "factor"))
        if (
            isinstance(threshold, int)
            and isinstance(initial, int)
            and isinstance(factor, int)
            and factor > 1
            and value >= 2
        ):
            last = Fraction(initial, factor ** (int(value) - 2))
            result["Перед пересечением порога"] = (
                "точно на пороге" if last == threshold else "строго выше порога"
            )
        return result
    return {}


_TRIANGLES = {
    "F01": "сумма углов произвольного треугольника",
    "F02": "деление угла биссектрисой",
    "F03": "смежный угол на продолжении стороны",
    "F04": "угол при проведённой высоте",
    "F05": "внешний угол и равнобедренность",
    "F06": "связь стороны и высоты равностороннего треугольника",
    "F07": "равенство медианы и половины стороны",
    "F08": "медиана, высота и равные стороны",
    "F09": "медиана, высота и равные стороны",
    "F10": "биссектриса и равные стороны",
    "F11": "средняя линия по стороне",
    "F12": "площади при средней линии",
    "F13": "площадь по коэффициенту подобия",
    "F14": "квадраты сторон прямоугольного треугольника",
    "F15": "тригонометрическое отношение по сторонам",
    "F16": "сторона по синусу или косинусу",
    "F17": "катет по тангенсу",
    "F18": "сумма острых углов прямоугольного треугольника",
    "F19": "площадь по катетам",
    "F20": "площадь, основание и высота",
    "F21": "площадь по двум сторонам и синусу угла",
    "F22": "тригонометрическое отношение через подобие",
    "F23": "половина стороны, разделённой медианой",
}


def _triangle_axes(family: str, condition: str) -> dict[str, str]:
    target = condition.rpartition("Найдите ")[2].lower()
    if not target:
        return {}
    if family == "OGE15-F06":
        return {"Искомое": "сторона" if "сторон" in target else "высота или медиана"}
    if family == "OGE15-F08":
        return {"Искомое": "угол" if "угол" in target else "отрезок"}
    if family == "OGE15-F12":
        polygon = "четырёхугольника" if "четыр" in target else "треугольника"
        return {"Чья площадь": polygon}
    if family == "OGE15-F13":
        return {"Чья площадь": "всего треугольника" if "abc" in target else "малого треугольника"}
    if family == "OGE15-F14":
        return {"Искомое": "катет" if "катет" in target else "гипотенуза"}
    if family in {"OGE15-F15", "OGE15-F16"} and (trig := _TRIG.search(condition)):
        result = {"Тригонометрическое отношение": trig[1]}
        if family == "OGE15-F16":
            result["Искомое"] = "катет" if "ab" not in target else "гипотенуза"
        return result
    if family == "OGE15-F17" and (tangent := re.search(r"tg ([AB]) = (\d+/\d+|[\d,]+)", condition)):
        return {
            "Искомый катет": target.rstrip(".").upper(),
            "Тангенс": "обыкновенная дробь" if "/" in tangent[2] else "целый или десятичный",
        }
    if family == "OGE15-F20":
        return {
            "Искомое": "высота"
            if "высот" in target
            else "сторона"
            if "сторон" in target
            else "площадь"
        }
    return {}
