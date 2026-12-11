"""Read the displayed condition and verify the figure of each v2 exam construction."""

from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import Any

from app.math.answer_policy import format_decimal
from app.math.oge17_oracle import angle, close, cross, require, sub


def audit(d: dict[str, Any], points: dict[str, tuple[float, float]]) -> Fraction:
    a, b, c, e = (points[k] for k in "ABCD")
    family = d["family_id"]
    text = d["condition"]
    p = d["exact_model"]["parameters"]
    segments = ["AB", "BC", "CD", "DA"]
    require(set(points) == set("ABCD"), "Extraneous points in quadrilateral")
    require(d["right_angles"] == [] and d["length_labels"] == {}, "Extraneous labels")
    acute = angle(sub(b, a), sub(e, a))
    at_b = angle(sub(a, b), sub(c, b))
    require(close(acute + at_b, 180), "Incorrect adjacent angles")
    if family not in {"OGE17-T01", "OGE17-T07"}:
        require(close(cross(sub(b, a), sub(c, e)), 0), "Opposite sides must be parallel")
    else:
        require(close(math.dist(a, b), math.dist(c, e)), "Isosceles trapezoid required")
        require(not close(math.dist(a, e), math.dist(b, c)), "Bases must differ")
    if family == "OGE17-R03":
        short_form = re.fullmatch(
            r"Острый угол ромба равен (\d+)°. Сколько градусов составляет "
            r"угол между стороной и меньшей диагональю ромба\?",
            text,
        )
        named = re.fullmatch(
            r"В ромбе ABCD угол ABC равен (\d+)°. Найдите угол ACD\. "
            r"Ответ дайте в градусах\.",
            text,
        )
        found = short_form or named
        require(found is not None, "Rhombus diagonal condition")
        assert found is not None
        known = int(found[1])
        require(
            close(math.dist(a, b), math.dist(a, e)) and close(known, at_b),
            "Incorrect rhombus or adjacent angle",
        )
        if short_form:
            require(math.dist(a, c) < math.dist(b, e), "AC must be the shorter diagonal")
        result = Fraction(180 - known, 2)
        require(close(angle(sub(a, c), sub(e, c)), float(result)), "Incorrect half angle")
        require(
            p == {"angle_b": known, "side": 10, "short_diagonal": 2 if short_form else 1},
            "Wrong rhombus parameters",
        )
        segments.append("AC")
        solution = [
            f"Тупой угол равен 180° − {known}° = {180 - known}°.",
            f"Искомый угол = {180 - known}° / 2 = {format_decimal(result)}°.",
        ]
    elif family in {"OGE17-P06", "OGE17-R02", "OGE17-T07"}:
        shape = "ромба" if family == "OGE17-R02" else "параллелограмма"
        pattern = (
            r"Один из углов равнобедренной трапеции равен (\d+)°. "
            r"Найдите (больший|меньший) угол этой трапеции\. Ответ дайте в градусах\."
            if family == "OGE17-T07"
            else rf"Один из углов {shape} равен (\d+)°. Найдите (больший|меньший) угол "
            rf"этого {shape}\. Ответ дайте в градусах\."
        )
        parsed = re.fullmatch(
            pattern,
            text,
        )
        require(parsed is not None, "Adjacent angle prompt structure")
        assert parsed is not None
        known, small = int(parsed[1]), parsed[2] == "меньший"
        require(
            (known > 90) == small and (close(known, acute) or close(known, at_b)),
            "Incorrect given angle",
        )
        require(
            p == {"angle": min(known, 180 - known), "smaller": 2 if small else 1},
            "Wrong adjacent-angle parameters",
        )
        if family == "OGE17-R02":
            require(close(math.dist(a, b), math.dist(a, e)), "Rhombus sides differ")
        result = Fraction(180 - known)
        solution = [f"180° − {known}° = {180 - known}°."]
    elif family == "OGE17-P05":
        parsed = re.fullmatch(
            r"Площадь параллелограмма равна (\d+), а его стороны равны (\d+) и (\d+)\. "
            r"Найдите большую высоту параллелограмма\.",
            text,
        )
        require(parsed is not None, "Parallelogram height prompt structure")
        assert parsed is not None
        area, short, long = map(int, parsed.groups())
        draw_area = abs(cross(sub(b, a), sub(e, a)))
        require(
            short < long and close(math.dist(a, b), short) and close(math.dist(a, e), long),
            "Incorrect parallelogram sides",
        )
        require(close(draw_area, area), "Wrong drawn area")
        require(
            p == {"short": short, "long": long, "height": area // long},
            "Height parameters mismatch",
        )
        result = max(Fraction(area, short), Fraction(area, long))
        require(close(draw_area / math.dist(a, b), float(result)), "Wrong drawn height")
        solution = [
            f"Высота к стороне {long}: {area} / {long} = {format_decimal(Fraction(area, long))}.",
            f"Высота к стороне {short}: {area} / {short} = {format_decimal(result)}. "
            "Это большая высота.",
        ]
    else:
        if family == "OGE17-P02":
            parsed = re.fullmatch(
                r"В параллелограмме ABCD диагональ (AC|BD) образует со сторонами (AD|BA) "
                r"и (AB|BC) углы (\d+)° и (\d+)° соответственно\. Найдите (больший|меньший) "
                r"угол параллелограмма\.",
                text,
            )
            require(parsed is not None, "Diagonal angle prompt structure")
            assert parsed is not None
            diag, base, leg, first, second, target = parsed.groups()
            vertex = diag[0]
            larger = target == "больший"
            require(
                (diag, base, leg) == (("AC", "AD", "AB") if larger else ("BD", "BA", "BC")),
                "Mismatched angle rays",
            )
            result = Fraction(180 - int(first) - int(second))
            expected = max(acute, at_b) if larger else min(acute, at_b)
            first_angle = angle(
                sub(points[diag[1]], points[vertex]), sub(points[base[1]], points[vertex])
            )
            second_angle = angle(
                sub(points[diag[1]], points[vertex]), sub(points[leg[1]], points[vertex])
            )
        else:
            parsed = re.fullmatch(
                r"В равнобедренной трапеции ABCD диагональ AC образует с основанием (AD|BC) "
                r"и стороной AB углы (\d+)° и (\d+)° соответственно\. Найдите "
                r"(больший угол трапеции|угол ADC)\. Ответ дайте в градусах\.",
                text,
            )
            require(parsed is not None, "Isosceles trapezoid prompt structure")
            assert parsed is not None
            base, first, second, target = parsed.groups()
            diag = "AC"
            larger = target == "больший угол трапеции"
            require((base == "AD") == larger, "Unexpected trapezoid base")
            first_angle = angle(sub(c, a), sub(e, a)) if larger else angle(sub(a, c), sub(b, c))
            second_angle = angle(sub(c, a), sub(b, a))
            result = Fraction(
                180 - int(first) - int(second) if larger else int(first) + int(second)
            )
            expected = max(acute, at_b) if larger else angle(sub(a, e), sub(c, e))
        require(
            close(first_angle, int(first)) and close(second_angle, int(second)),
            "Drawn diagonal angle differs",
        )
        require(close(expected, float(result)), "Drawn angle differs from the requested value")
        require(
            p == {"first": int(first), "second": int(second), "mode": 1 if larger else 2},
            "Wrong angle parameters",
        )
        segments.append(diag)
        total = int(first) + int(second)
        solution = [
            f"Угол при вершине диагонали: {first}° + {second}° = {total}°.",
            f"Искомый угол ADC равен {total}°."
            if result == total
            else f"Соседний угол равен 180° − {total}° = {180 - total}°.",
        ]
    require(d["segments"] == segments, "Wrong shown diagonal")
    require(d["correct_answer"] == format_decimal(result), "Wrong answer")
    require(d["solution"] == solution, "Wrong solution")
    return result
