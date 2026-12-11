"""Exam variants of quadrilateral problems, isolated from the saved v1 generators."""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Any

from app.math.answer_policy import format_decimal

NEW_SOURCES = {
    "OGE17-P02": ("315031", "315038"),
    "OGE17-P05": ("356767",),
    "OGE17-T01": ("315099", "193"),
}
ANGLE_REVERSE_SOURCES = {"OGE17-P06": "356891", "OGE17-R02": "356900", "OGE17-T07": "401081"}
VARIED_FAMILIES = (*NEW_SOURCES, *ANGLE_REVERSE_SOURCES, "OGE17-R03")


def parameters(family: str, rng: random.Random) -> dict[str, int]:
    if family == "OGE17-R03":
        mode = rng.randint(1, 2)
        return {
            "angle_b": rng.randint(40, 85 if mode == 2 else 140),
            "side": 10,
            "short_diagonal": mode,
        }
    if family in ANGLE_REVERSE_SOURCES:
        return {"angle": rng.randint(30, 85), "smaller": rng.randint(1, 2)}
    if family == "OGE17-P05":
        short = rng.randint(4, 26)
        long = short * rng.randint(2, 3)
        return {
            "short": short,
            "long": long,
            "height": rng.randint((3 * short + 3) // 4, short - 1),
        }
    if family == "OGE17-P02":
        mode = rng.randint(1, 2)
        first = rng.randint(31, 52) if mode == 1 else rng.randint(42, 63)
        full = rng.randint(first + 18, 83) if mode == 1 else rng.randint(97, 122)
        return {"first": first, "second": full - first, "mode": mode}
    first = rng.randint(23, 36)
    return {"first": first, "second": rng.randint(16, 44), "mode": rng.randint(1, 2)}


def build(family: str, p: dict[str, int]) -> dict[str, Any]:
    answer: int | Fraction
    segments = ["AB", "BC", "CD", "DA"]
    if family == "OGE17-R03":
        alpha = p["angle_b"]
        dx, dy = -10 * math.cos(math.radians(alpha)), 10 * math.sin(math.radians(alpha))
        points = {"A": (0, 0), "B": (dx, dy), "C": (dx + 10, dy), "D": (10, 0)}
        segments.append("AC")
        if p["short_diagonal"] == 2:
            condition = (
                f"Острый угол ромба равен {alpha}°. Сколько градусов составляет "
                "угол между стороной и меньшей диагональю ромба?"
            )
        else:
            condition = (
                f"В ромбе ABCD угол ABC равен {alpha}°. Найдите угол ACD. Ответ дайте в градусах."
            )
        answer = Fraction(180 - alpha, 2)
        hints = ["Диагональ делит угол ромба при своей вершине пополам."]
        solution = [
            f"Тупой угол равен 180° − {alpha}° = {180 - alpha}°.",
            f"Искомый угол = {180 - alpha}° / 2 = {format_decimal(answer)}°.",
        ]
    elif family in ANGLE_REVERSE_SOURCES:
        alpha = p["angle"]
        small = p["smaller"] == 2
        rhombus = family == "OGE17-R02"
        trapezoid = family == "OGE17-T07"
        width = 10 if rhombus else 16
        shape = "ромба" if rhombus else "параллелограмма"
        dx = 10 * math.cos(math.radians(alpha))
        dy = 10 * math.sin(math.radians(alpha))
        points = {"A": (0, 0), "B": (dx, dy), "C": (dx + width, dy), "D": (width, 0)}
        known, answer = (180 - alpha, alpha) if small else (alpha, 180 - alpha)
        target = "меньший" if small else "больший"
        condition = (
            f"Один из углов {shape} равен {known}°. "
            f"Найдите {target} угол этого {shape}. Ответ дайте в градусах."
        )
        if trapezoid:
            dx = 10 / math.tan(math.radians(alpha))
            points = {"A": (0, 0), "B": (dx, 10), "C": (dx + 10, 10), "D": (2 * dx + 10, 0)}
            condition = (
                f"Один из углов равнобедренной трапеции равен {known}°. "
                f"Найдите {target} угол этой трапеции. Ответ дайте в градусах."
            )
        hints = [
            "Углы при одной боковой стороне дают в сумме 180°."
            if trapezoid
            else "Соседние углы параллелограмма дополняют друг друга до 180°."
        ]
        solution = [f"180° − {known}° = {answer}°."]
    elif family == "OGE17-P05":
        short, long, height = (p[k] for k in ("short", "long", "height"))
        dx = math.sqrt(short**2 - height**2)
        points = {"A": (0, 0), "B": (dx, height), "C": (dx + long, height), "D": (long, 0)}
        area = long * height
        answer = area // short
        condition = (
            f"Площадь параллелограмма равна {area}, а его стороны равны {short} и {long}. "
            "Найдите большую высоту параллелограмма."
        )
        hints = ["При одной и той же площади большей высоте соответствует меньшая сторона."]
        solution = [
            f"Высота к стороне {long}: {area} / {long} = {height}.",
            f"Высота к стороне {short}: {area} / {short} = {answer}. Это большая высота.",
        ]
    else:
        first, second, mode = (p[k] for k in ("first", "second", "mode"))
        total = first + second
        h = 10
        x = h / math.tan(math.radians(total))
        projection = h / math.tan(math.radians(first))
        points = {"A": (0, 0), "B": (x, h), "C": (projection, h)}
        ask_larger = mode == 1
        if family == "OGE17-P02":
            points["D"] = (projection - x, 0)
            diagonal, base, leg = "AC", "AD", "AB"
            if not ask_larger:
                # A,B,C,D -> B,C,D,A. The same geometry puts the two angles at B.
                points = dict(zip("ABCD", (points[k] for k in "DABC"), strict=True))
                diagonal, base, leg = "BD", "BA", "BC"
            result_side = "больший" if ask_larger else "меньший"
            condition = (
                f"В параллелограмме ABCD диагональ {diagonal} образует со сторонами "
                f"{base} и {leg} углы {first}° и {second}° соответственно. "
                f"Найдите {result_side} угол параллелограмма."
            )
        else:
            points["D"] = (projection + x, 0)
            diagonal = "AC"
            base = "AD" if ask_larger else "BC"
            request = "больший угол трапеции" if ask_larger else "угол ADC"
            condition = (
                f"В равнобедренной трапеции ABCD диагональ AC образует с основанием "
                f"{base} и стороной AB углы {first}° и {second}° соответственно. "
                f"Найдите {request}. Ответ дайте в градусах."
            )
        segments.append(diagonal)
        answer = 180 - total if (ask_larger or family == "OGE17-P02") else total
        adjacent = f"Соседний угол равен 180° − {total}° = {180 - total}°."
        hints = ["Сложите части угла при вершине и используйте параллельность оснований."]
        solution = [f"Угол при вершине диагонали: {first}° + {second}° = {total}°."]
        solution.append(adjacent if answer != total else f"Искомый угол ADC равен {total}°.")
    return {
        "exact_model": {"construction": family, "parameters": p},
        "points": points,
        "segments": segments,
        "right_angles": [],
        "length_labels": {},
        "condition": condition,
        "hints": hints,
        "solution": solution,
        "correct_answer": format_decimal(Fraction(answer)),
    }


def sources(family: str, p: dict[str, int], legacy: tuple[str, ...]) -> tuple[str, ...]:
    if family == "OGE17-R03":
        return ("472369",) if p["short_diagonal"] == 2 else legacy
    if family in ANGLE_REVERSE_SOURCES:
        return (ANGLE_REVERSE_SOURCES[family],) if p["smaller"] == 2 else legacy
    if family == "OGE17-P05":
        return NEW_SOURCES[family]
    return (NEW_SOURCES[family][p["mode"] - 1],)
