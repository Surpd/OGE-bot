"""Semantic, nonnumeric variation labels for the OGE 6–8 practice families."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any


def _text(snapshot: Mapping[str, Any], key: str) -> str:
    value = snapshot.get(key)
    return value if isinstance(value, str) else ""


def _fraction_tokens(expression: str) -> list[tuple[int, int]]:
    return [
        (int(n.replace("−", "-")), int(d))
        for n, d in re.findall(r"(?<![\w.,])([−-]?\d+)\s*/\s*(\d+)(?![\w.,])", expression)
        if int(d)
    ]


def _result(snapshot: Mapping[str, Any]) -> Fraction | None:
    try:
        numerator = int(snapshot["exact_numerator"])
        denominator = int(snapshot["exact_denominator"])
        if denominator:
            return Fraction(numerator, denominator)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    answer = snapshot.get("correct_answer")
    if isinstance(answer, str):
        try:
            return Fraction(answer.replace("−", "-").replace(",", "."))
        except (ValueError, ZeroDivisionError):
            return None
    return None


def _fraction_axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    expression = _text(snapshot, "expression") or _text(snapshot, "condition")
    expression = (
        expression.split(":", 1)[-1]
        if expression.startswith(("Найдите", "Вычислите"))
        else expression
    )
    tokens = _fraction_tokens(expression.partition(". ")[0])
    fractions = [Fraction(n, d) for n, d in tokens]
    result = _result(snapshot)
    axes: dict[str, str] = {}
    if family in {"OGE06-F001-ADD", "OGE06-F001-SUB"}:
        axes["действие"] = "сложение" if family.endswith("ADD") else "вычитание"
    elif family in {"OGE06-F002-MUL", "OGE06-F002-DIV"}:
        axes["действие"] = "умножение" if family.endswith("MUL") else "деление"
    elif family.startswith("OGE06-F004-DEC-"):
        axes["действие"] = {
            "ADD": "сложение",
            "SUB": "вычитание",
            "MUL": "умножение",
            "DIV": "деление",
        }.get(family.rsplit("-", 1)[-1], "")
    elif family == "OGE06-F003-UNIT-SUM":
        axes["действие под дробной чертой"] = "сумма" if "+" in expression else "разность"
    elif family == "OGE06-F006-MIXED-MINUS-DECIMAL":
        axes["форма записи"] = "смешанное число и десятичная дробь"
    elif family == "OGE06-F010-MIXED-NOTATION":
        axes["форма записи"] = "обыкновенная и десятичная дроби"
    elif family == "OGE06-F008-REDUCED-NUMERATOR":
        axes["требование к ответу"] = "числитель сокращённой дроби"
    elif family == "OGE06-F009-PRESCRIBED-NUMERATOR":
        axes["требование к ответу"] = "числитель при заданном знаменателе"
    elif family == "OGE06-F011-PARENTHESIZED-FRACTIONS":
        axes["вид действия"] = (
            "сумма обыкновенных дробей, затем деление"
            if snapshot.get("subtype") == "divide_sum_of_ordinary_fractions"
            else "сумма смешанных чисел, затем умножение"
        )

    if fractions:
        axes["знаки дробей"] = " и ".join(
            "−" if value < 0 else "+" if value > 0 else "0" for value in fractions
        )
        if len(fractions) >= 2:
            denominators = [d for _, d in tokens]
            if len(set(denominators)) == 1:
                relation = "знаменатели равны"
            elif any(
                a % b == 0 or b % a == 0
                for i, a in enumerate(denominators)
                for b in denominators[i + 1 :]
            ):
                relation = "один знаменатель кратен другому"
            else:
                relation = (
                    "взаимно простые знаменатели"
                    if all(
                        math.gcd(a, b) == 1
                        for i, a in enumerate(denominators)
                        for b in denominators[i + 1 :]
                    )
                    else "есть общий множитель, ни один знаменатель не кратен другому"
                )
            axes["знаменатели"] = relation
            proper = [abs(value.numerator) < value.denominator for value in fractions]
            axes["вид дробей"] = (
                "правильные дроби"
                if all(proper)
                else "неправильные дроби"
                if not any(proper)
                else "правильные и неправильные дроби"
            )
            axes["сокращение дробей"] = (
                "есть дробь, сокращаемая до действия"
                if any(math.gcd(n, d) > 1 for n, d in tokens)
                else "дроби несократимы до действия"
            )
            if family in {"OGE06-F002-MUL", "OGE06-F002-DIV"}:
                first, second = fractions[:2]
                can_cancel = (
                    math.gcd(abs(first.numerator), second.denominator) > 1
                    or math.gcd(abs(second.numerator), first.denominator) > 1
                    if family.endswith("MUL")
                    else math.gcd(abs(first.numerator), abs(second.numerator)) > 1
                    or math.gcd(first.denominator, second.denominator) > 1
                )
                axes["сокращение перед действием"] = (
                    "есть перекрёстное сокращение" if can_cancel else "перекрёстного сокращения нет"
                )
    if "DEC-" in family:
        visible_places = [len(digits) for digits in re.findall(r"\d+,(\d+)", expression)]
        if len(visible_places) == 2:
            axes["разрядность операндов"] = {
                (1, 1): "десятые и десятые",
                (1, 2): "десятые и сотые",
                (2, 1): "сотые и десятые",
                (2, 2): "сотые и сотые",
            }.get((visible_places[0], visible_places[1]), "несколько разрядов")
    if family == "OGE06-F006-MIXED-MINUS-DECIMAL" and tokens:
        n, d = tokens[0]
        axes["дробная часть смешанного числа"] = (
            "сокращается"
            if math.gcd(n, d) > 1
            else "половина"
            if d == 2
            else "четверти"
            if d == 4
            else "другой знаменатель"
        )
    if family in {"OGE06-F004-DEC-ADD", "OGE06-F004-DEC-SUB"}:
        tenths = re.findall(r"\d+,([0-9])\b", expression)
        if len(tenths) == 2:
            left_tenths, right_tenths = map(int, tenths)
            if family.endswith("ADD"):
                axes["Разрядная операция"] = (
                    "перенос в целую часть" if left_tenths + right_tenths >= 10 else "без переноса"
                )
            else:
                if result is not None and result < 0:
                    left_tenths, right_tenths = right_tenths, left_tenths
                axes["Разрядная операция"] = (
                    "заём в десятых" if left_tenths < right_tenths else "без займа"
                )
    if result is not None:
        axes["знак результата"] = (
            "отрицательный" if result < 0 else "нулевой" if result == 0 else "положительный"
        )
        axes["результат"] = (
            "целое число"
            if result.denominator == 1
            else "конечная десятичная дробь"
            if set(_prime_factors(result.denominator)).issubset({2, 5})
            else "обыкновенная дробь"
        )
    return {key: value for key, value in axes.items() if value}


def _prime_factors(value: int) -> set[int]:
    factors: set[int] = set()
    divisor = 2
    while divisor * divisor <= value:
        while value % divisor == 0:
            factors.add(divisor)
            value //= divisor
        divisor += 1
    if value > 1:
        factors.add(value)
    return factors


_GRAPH_FORMS = {
    "OGE07-N01": "сопоставить √n с отмеченной точкой",
    "OGE07-N02": "сопоставить неправильную дробь с точкой",
    "OGE07-N03": "сопоставить десятичную дробь с точкой",
    "OGE07-N04": "прочитать координату отмеченной точки как корень",
    "OGE07-N05": "прочитать рациональную координату отмеченной точки",
}


def _number_line_axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    condition = _text(snapshot, "condition")
    graph = snapshot.get("graph_model")
    graph = graph if isinstance(graph, Mapping) else {}
    axes: dict[str, str] = {}
    if family in _GRAPH_FORMS:
        axes["представление"] = _GRAPH_FORMS[family]
        ticks = graph.get("ticks")
        if isinstance(ticks, list) and ticks:
            first = ticks[0]
            if isinstance(first, Mapping):
                label = first.get("label")
                axes["шкала"] = (
                    "десятичные деления"
                    if isinstance(label, str) and "," in label
                    else "целые деления"
                )
        if family in {"OGE07-N02", "OGE07-N03"}:
            target = condition.rsplit("\n", 1)[-1]
            axes["знак координаты"] = (
                "отрицательная" if re.search(r"[−-]\s*\d", target) else "положительная"
            )
            axes["запись числа"] = "десятичная" if family == "OGE07-N03" else "обыкновенная дробь"
        elif family == "OGE07-N05":
            point = next((p for p in graph.get("points", []) if isinstance(p, Mapping)), {})
            value = point.get("value_exact") if isinstance(point, Mapping) else None
            if isinstance(value, Mapping) and "numerator" in value:
                axes["знак координаты"] = (
                    "есть отрицательные числа"
                    if int(value["numerator"]) < 0
                    else "неотрицательные числа"
                )
    elif family == "OGE07-C01":
        axes["представление"] = "найти десятичный отрезок, содержащий обыкновенную дробь"
        axes["границы"] = "десятые"
        if terms := _fraction_tokens(condition):
            n, d = terms[0]
            axes["предварительное сокращение"] = (
                "возможно" if math.gcd(n, d) > 1 else "не требуется"
            )
    elif family == "OGE07-C02":
        axes["представление"] = "ограничить корень двумя последовательными целыми"
    elif family == "OGE07-C03":
        axes["представление"] = "выбрать корень, попадающий в числовой отрезок"
    elif family == "OGE07-C04":
        axes["представление"] = "выбрать дробь между фиксированными границами"
        if bounds := re.search(
            r"\[\s*([−-]?\d+(?:,\d+)?)\s*;\s*([−-]?\d+(?:,\d+)?)\s*\]", condition
        ):
            low, high = map(
                lambda value: Fraction(value.replace("−", "-").replace(",", ".")), bounds.groups()
            )
            axes["границы отрезка"] = (
                "дробные" if low.denominator > 1 or high.denominator > 1 else "целые"
            )
            axes["знак отрезка"] = (
                "слева от нуля"
                if high <= 0
                else "справа от нуля"
                if low >= 0
                else "пересекает ноль"
            )
    elif family == "OGE07-C05":
        axes["представление"] = "выбрать рациональное число из отрезка"
        bounds = re.search(r"\[\s*([−-]?\d+(?:,\d+)?)\s*;\s*([−-]?\d+(?:,\d+)?)\s*\]", condition)
        if bounds:
            low, high = (
                Fraction(value.replace("−", "-").replace(",", ".")) for value in bounds.groups()
            )
            axes["границы отрезка"] = (
                "отрезок пересекает ноль"
                if low < 0 < high
                else "отрезок касается нуля"
                if low == 0 or high == 0
                else "отрезок одного знака"
            )
    elif family == "OGE07-C06":
        axes["представление"] = "найти соседние целые для рационального числа"
        axes["знак дроби"] = (
            "отрицательная" if re.search(r"[−-]\d+/", condition) else "положительная"
        )
        if "," in condition:
            axes["запись чисел"] = "есть десятичная дробь"
        elif "/" in condition:
            axes["запись чисел"] = "есть обыкновенная дробь"
    if family in {"OGE07-N01", "OGE07-N04", "OGE07-C02", "OGE07-C03"}:
        axes["область значений"] = "корень между последовательными целыми"
    return axes


_R08_SUBTYPES = {
    "square_sum_cancel_radical": "квадрат суммы с сокращением смешанного члена",
    "square_difference_cancel_radical": "квадрат разности с сокращением смешанного члена",
    "sum_of_conjugate_squares": "сумма квадратов сопряжённых выражений",
    "binomial_square_cancel_radical": "квадрат суммы с сокращением смешанного члена",
}
_R04_SUBTYPES = {
    "square_root_of_even_power": "корень из чётной степени",
    "square_root_of_odd_power_of_square": "корень из нечётной степени квадрата",
    "even_power_root": "корень из степени",
}
_R13_SUBTYPES = {
    "root_of_literal_quotient": "корень из частного степеней переменной",
    "root_of_literal_product": "корень из произведения степеней переменных",
    "root_of_quotient_same_base": "сокращение степеней одного основания под корнем",
}


def _powers_roots(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    subtype = _text(snapshot, "subtype")
    expression = _text(snapshot, "expression") or _text(snapshot, "condition")
    axes: dict[str, str] = {}
    if family in {"OGE08-R01", "OGE08-R03"}:
        axes["преобразование"] = (
            "степени одного основания"
            if family == "OGE08-R01"
            else "составное основание в знаменателе"
        )
        axes["знак показателя"] = (
            "есть отрицательный показатель"
            if "-" in expression or "−" in expression
            else "положительные показатели"
        )
    elif family == "OGE08-R02":
        axes["преобразование"] = {
            "nested_power_denominator": "вложенная степень в знаменателе",
            "nested_power_negative_quotient": "частное вложенной и отрицательной степеней",
        }.get(subtype, "произведение степени и вложенной степени")
        if (result := _result(snapshot)) is not None:
            axes["результат"] = (
                "единица" if result == 1 else "дробный" if result.denominator > 1 else "целый"
            )
    elif family in {"OGE08-R10", "OGE08-R11"}:
        axes["подстановка"] = {
            "multiply_and_divide_literal_powers": "произведение и частное степеней переменной",
            "divide_nested_literal_power": "частное с вложенной степенью",
            "divide_negative_nested_literal_power": "частное с отрицательной вложенной степенью",
            "multiply_negative_and_nested_literal_power": "произведение с отрицательной степенью",
            "two_variable_powers_radical_assignment": "две переменные, одна подстановка с корнем",
        }.get(subtype, "степени переменной после подстановки")
    elif family == "OGE08-R12":
        axes["Вид полного квадрата"] = {
            "root_square_of_sum_fractional_assignments": "квадрат суммы, дробные подстановки",
            "root_square_of_difference": "квадрат разности, нужен модуль",
            "root_square_of_sum_negative_assignment": "квадрат суммы с отрицательной подстановкой",
        }.get(subtype, "полный квадрат")
    elif family == "OGE08-R07":
        axes["знаки в скобках"] = (
            "разность корней" if "−" in expression or "-" in expression else "сумма корней"
        )
    elif family in {"OGE08-R04", "OGE08-R05"}:
        axes["вид выражения"] = {
            "multiply_three_radicals": "произведение трёх корней",
            "radical_product_over_root": "произведение корней, делённое на корень",
            "root_of_even_power": "корень из степени",
            "square_root_of_even_power": "корень из степени",
            "square_root_of_odd_power_of_square": "корень из нечётной степени квадрата",
        }.get(subtype, "корень из степени или произведения")
    elif family == "OGE08-R13":
        axes["вид выражения"] = _R13_SUBTYPES.get(subtype, "корень из степеней переменных")
    elif family == "OGE08-R09":
        axes["положение квадратного множителя"] = (
            "квадратный корневой множитель в числителе"
            if subtype == "squared_radical_over_constant"
            else "квадратный корневой множитель в знаменателе"
        )
    elif family == "OGE08-R06":
        axes["преобразование"] = "сопряжённые множители"
    elif family == "OGE08-R08":
        axes["преобразование"] = _R08_SUBTYPES.get(subtype, "квадрат двучлена с радикалом")
    return axes


def axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    """Return visible mathematical variety labels, omitting unavailable signals."""
    if family.startswith("OGE06-"):
        return _fraction_axes(family, snapshot)
    if family.startswith("OGE07-"):
        return _number_line_axes(family, snapshot)
    if family.startswith("OGE08-"):
        return _powers_roots(family, snapshot)
    return {}


NARROW_FAMILIES = frozenset(
    {
        "OGE07-C02",
        "OGE07-C03",
        "OGE07-N01",
        "OGE08-R03",
        "OGE08-R06",
        "OGE08-R11",
    }
)
