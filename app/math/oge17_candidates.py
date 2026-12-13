"""Reviewed №17 practice families. Explicit versioning keeps older snapshots reproducible."""

from __future__ import annotations

import math
import random
from fractions import Fraction
from functools import lru_cache
from typing import Any

from app.math.answer_policy import format_decimal

VERSION = "oge17-quadrilaterals-trial-1"
SOURCES = {
    "OGE17-R05": ("472355",),
    "OGE17-R06": ("472365",),
    "OGE17-P04": ("340156",),
    "OGE17-T03": ("323796", "463031"),
    "OGE17-T09": ("472260",),
    "OGE17-T10": ("472266",),
}
# Small integer angles stay finite. A change of scale is not a new problem.
ANGLES = {
    "OGE17-R05": range(23, 41),
    "OGE17-R06": range(112, 147),
    "OGE17-P04": range(15, 41),
    "OGE17-T09": range(40, 85),
}


def _parameters(family: str) -> list[dict[str, int]]:
    if family in ANGLES:
        return [{"angle": a} for a in ANGLES[family]]
    if family == "OGE17-T03":
        return [
            {"height": h, "upper": u} for h in range(4, 26) for u in range(3, 2 * h + 1)
        ] + [
            {"upper": u, "lower": u + delta} for u in range(2, 25) for delta in range(3, 31)
        ]
    if family == "OGE17-T10":
        return [
            {"angle": a, "split": b} for a in range(54, 83) for b in range(14, a - 24)
        ]
    raise ValueError("Unsupported №17 trial family")


@lru_cache(maxsize=len(SOURCES))
def domain(family: str) -> tuple[dict[str, int], ...]:
    # The queue walks this fixed permutation, so the final unseen task is reachable.
    values = _parameters(family)
    random.Random(f"{VERSION}:{family}").shuffle(values)
    return tuple(values)


def source(family: str, p: dict[str, int]) -> str:
    return SOURCES[family][int(family == "OGE17-T03" and "lower" in p)]


def build(family: str, p: dict[str, int]) -> dict[str, Any]:
    from app.math.oge17_models import Point

    points: dict[str, Point] = {"A": (0, 0)}
    segments = ["AB", "BC", "CD", "DA"]
    marks: list[list[str]] = []
    a = p.get("angle", 0)
    answer: Fraction
    if family == "OGE17-T03":
        upper = p["upper"]
        if "height" in p:
            height = Fraction(p["height"])
            lower = upper + 2 * p["height"]
            answer = Fraction(lower)
            text = (
                f"В равнобедренной трапеции ABCD с основаниями AD и BC угол BAD равен 45°. "
                f"Высота BH равна {height}, а меньшее основание BC равно {upper}. Найдите AD."
            )
            hint = "Проведите из C ещё одну высоту. Сравните два крайних треугольника."
            solution = [
                "У прямоугольного треугольника ABH угол A равен 45°, поэтому AH = BH.",
                "У равнобедренной трапеции проекции боковых сторон на AD равны.",
                f"AD = BC + 2 · BH = {upper} + 2 · {height} = {lower}.",
            ]
            points["H"] = (float(height), 0)
            segments.append("BH")
            marks.append(["A", "H", "B"])
        else:
            lower = p["lower"]
            height = answer = Fraction(upper + lower, 2)
            text = (
                f"Основания равнобедренной трапеции ABCD равны AD = {lower} и BC = {upper}. "
                "Угол CAD между диагональю и основанием равен 45°. Найдите высоту трапеции."
            )
            hint = "Опустите из C на AD высоту CK. Как связаны катеты треугольника ACK?"
            solution = [
                "Опустим высоту CK. Проекции боковых сторон равны, KD = (AD − BC) / 2.",
                "AK = AD − KD = (AD + BC) / 2. При угле CAD в 45° катеты AK и CK равны.",
                f"CK = ({lower} + {upper}) / 2 = {format_decimal(height)}.",
            ]
            segments.append("AC")
        offset = (lower - upper) / 2
        points.update(B=(offset, float(height)), C=(lower - offset, float(height)), D=(lower, 0))
    elif family in ("OGE17-T09", "OGE17-T10"):
        if family == "OGE17-T09":
            diagonal = Fraction(a, 2)
            answer = 180 - a - diagonal
            text = (
                f"В равнобедренной трапеции ABCD с основаниями AD и BC угол ADC равен {a}°. "
                "Диагональ AC делит угол BAD пополам. Найдите угол ACD. Ответ дайте в градусах."
            )
            hint = "Сравните углы при основании AD и рассмотрите треугольник ACD."
            solution = [
                f"∠BAD = ∠ADC = {a}°. По свойству биссектрисы ∠CAD = {format_decimal(diagonal)}°.",
                f"∠ACD = 180° − {a}° − {format_decimal(diagonal)}° = {format_decimal(answer)}°.",
            ]
        else:
            split = p["split"]
            diagonal = answer = Fraction(a - split)
            text = (
                f"В равнобедренной трапеции ABCD с основаниями AD и BC угол ADC равен {a}°, "
                f"а угол BAC равен {split}°. Найдите угол между диагональю AC и меньшим "
                "основанием BC. Ответ дайте в градусах."
            )
            hint = "Найдите угол CAD и используйте параллельность оснований."
            solution = [
                f"∠BAD = ∠ADC = {a}°, поэтому ∠CAD = {a}° − {split}° = {answer}°.",
                f"∠BCA и ∠CAD накрест лежащие при BC ∥ AD, значит, ∠BCA = {answer}°.",
            ]
        x = 10 / math.tan(math.radians(a))
        run = 10 / math.tan(math.radians(float(diagonal)))
        points.update(B=(x, 10), C=(run, 10), D=(run + x, 0))
        segments.append("AC")
    elif family in ("OGE17-R05", "OGE17-R06", "OGE17-P04"):
        at_a = {"OGE17-R05": 180 - 2 * a, "OGE17-R06": 180 - a, "OGE17-P04": 2 * a}[family]
        x, y = 10 * math.cos(math.radians(at_a)), 10 * math.sin(math.radians(at_a))
        base = 14 if family == "OGE17-P04" else 10
        points.update(B=(x, y), C=(x + base, y), D=(base, 0))
        if family == "OGE17-R05":
            points.update(O=((x + base) / 2, y / 2), H=((x + base) / 2, 0))
            segments.extend(["AC", "BD", "OH"])
            marks.append(["A", "H", "O"])
            answer = Fraction(2 * a)
            text = (
                "В ромбе ABCD диагонали пересекаются в точке O. Из O на сторону AD опущен "
                f"перпендикуляр OH. Угол AOH равен {a}°. Найдите острый угол ромба в градусах."
            )
            hint = "В треугольнике AOH найдите угол при A. Что делит пополам диагональ AC?"
            solution = [
                f"∠OAH = 90° − {a}° = {90-a}°. Диагональ AC делит угол A пополам.",
                f"∠BAD = 2 · {90-a}° = {180-2*a}°. Острый угол равен 180° − {180-2*a}° = {2*a}°.",
            ]
        elif family == "OGE17-R06":
            points["H"] = (x, 0)
            segments.extend(["AC", "BH"])
            marks.append(["B", "H", "D"])
            answer = Fraction(a, 2)
            text = (
                f"В ромбе ABCD угол ADC равен {a}°. На сторону AD опущена высота BH. "
                "Найдите угол между BH и большей диагональю ромба. Ответ дайте в градусах."
            )
            hint = "Большая диагональ соединяет вершины острых углов. Какой угол она делит?"
            half = format_decimal(Fraction(180 - a, 2))
            solution = [
                f"∠BAD = 180° − {a}° = {180-a}°. Большая диагональ AC делит его пополам.",
                f"∠CAD = {half}°. Так как BH ⟂ AD, искомый угол равен 90° − {half}° "
                f"= {format_decimal(answer)}°.",
            ]
        else:
            points["E"] = (x + 10, y)
            segments.append("AE")
            answer = Fraction(2 * a)
            text = (
                "Биссектриса угла BAD параллелограмма ABCD пересекает сторону BC в точке E. "
                f"Угол BEA равен {a}°. Найдите острый угол параллелограмма в градусах."
            )
            hint = "Какие углы образует секущая AE с параллельными прямыми BC и AD?"
            solution = [
                f"∠EAD = ∠BEA = {a}° как накрест лежащие углы при BC ∥ AD.",
                f"AE делит угол BAD пополам, поэтому ∠BAD = 2 · {a}° = {2*a}°.",
            ]
    else:
        raise ValueError("Unknown №17 trial family")
    return {
        "exact_model": {"construction": family, "parameters": p},
        "points": points, "segments": segments, "right_angles": marks, "length_labels": {},
        "condition": text, "hints": [hint], "solution": solution,
        "correct_answer": format_decimal(answer),
    }
