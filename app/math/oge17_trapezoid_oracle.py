"""Trapezoid oracle reads the stated values and measures the actual configuration."""

import math
import re
from fractions import Fraction
from typing import Any

from app.math.answer_policy import format_decimal
from app.math.oge17_models import PRACTICE_GENERATOR_VERSION
from app.math.oge17_trapezoids import MIDLINE_FAMILY


def _inverse_midline(d: dict[str, Any], points: dict[str, tuple[float, float]]) -> Fraction:
    from app.math.oge17_oracle import close, require

    shown = re.fullmatch(
        r"Средняя линия MN трапеции ABCD равна (\d+(?:,5)?), "
        r"основание (AD|BC) равно (\d+)\. Найдите основание (AD|BC)\.",
        d["condition"],
    )
    require(shown is not None, "Missing visible inverse midline data")
    assert shown is not None
    midline = Fraction(shown[1].replace(",", "."))
    known_side, known, sought = shown[2], int(shown[3]), shown[4]
    require(sought != known_side, "Requested base must be the unknown side")
    result = midline * 2 - known
    require(result > 0 and result.denominator == 1, "Invalid base from visible figures")
    low, high = (known, int(result)) if known_side == "BC" else (int(result), known)

    a, b, c, e, m, n = (points[k] for k in "ABCDMN")
    p = d["exact_model"]["parameters"]
    require(
        p == {"upper": low, "lower": high, "height": p["height"], "known": known}
        and 3 <= low <= 20 and 4 <= high - low <= 20 and 8 <= p["height"] <= 20,
        "Wrong parameters for the inverse trapezoid",
    )
    require(
        close(math.dist(b, c), low) and close(math.dist(a, e), high)
        and close(abs(b[1] - a[1]), p["height"]),
        "Wrong drawn bases or height",
    )
    require(
        all(close(2 * m[i], a[i] + b[i]) and close(2 * n[i], c[i] + e[i]) for i in (0, 1))
        and close(math.dist(m, n), float(midline)),
        "Wrong drawn midline",
    )
    require(set(points) == set("ABCDMN") and d["segments"] == ["AB", "BC", "CD", "DA", "MN"],
            "Unexpected inverse trapezoid geometry")
    require(d["right_angles"] == [] and d["length_labels"] == {}, "Extraneous annotations")
    require(
        d["correct_answer"] == format_decimal(result)
        and d["solution"] == [f"{sought} = 2 · {shown[1]} − {known} = {format_decimal(result)}."],
        "Wrong inverse trapezoid answer/solution",
    )
    return result


def audit(d: dict[str, Any], points: dict[str, tuple[float, float]]) -> Fraction:
    from app.math.oge17_oracle import angle, close, cross, dot, require, sub

    a, b, c, e = (points[k] for k in "ABCD")
    family, text, p = d["family_id"], d["condition"], d["exact_model"]["parameters"]
    segments = ["AB", "BC", "CD", "DA"]
    expected_points = set("ABCD")
    marks: list[list[str]] = []
    if family == MIDLINE_FAMILY and d.get("generator_version") == PRACTICE_GENERATOR_VERSION:
        return _inverse_midline(d, points)
    if family == MIDLINE_FAMILY:
        m = re.fullmatch(
            r"Основания трапеции ABCD равны (\d+) и (\d+), а высота равна (\d+)\."
            r" Найдите среднюю линию MN этой трапеции\.",
            text,
        )
        require(m is not None, "Midline question structure")
        assert m is not None
        upper, lower, height = (int(m[i]) for i in (1, 2, 3))
        require(p == {"upper": upper, "lower": lower, "height": height}, "Visible trapezoid data")
        require(
            3 <= upper <= 20 and 4 <= lower - upper <= 20 and 5 <= height <= 20, "Midline domain"
        )
        require(close(math.dist(b, c), upper) and close(math.dist(a, e), lower), "Wrong bases")
        require(close(abs(b[1] - a[1]), height), "Wrong height")
        mid, end = points["M"], points["N"]
        require(
            all(close(2 * mid[i], a[i] + b[i]) and close(2 * end[i], c[i] + e[i]) for i in (0, 1)),
            "Wrong side midpoints",
        )
        result = Fraction(upper + lower, 2)
        require(close(math.dist(mid, end), float(result)), "Incorrect midline length")
        solution = [f"MN = ({upper} + {lower}) / 2 = {format_decimal(result)}."]
        foot = points["H"]
        require(
            close(cross(sub(foot, a), sub(e, a)), 0)
            and close(dot(sub(b, foot), sub(e, a)), 0)
            and close(math.dist(b, foot), height),
            "Wrong drawn height",
        )
        segments += ["MN", "BH"]
        expected_points.update("MNH")
        marks = [["B", "H", "D"]]
    else:
        if family == "OGE17-T02":
            m = re.fullmatch(
                r"Сумма двух углов равнобедренной трапеции равна (\d+)°\."
                r" Найдите больший угол трапеции\. Ответ дайте в градусах\.",
                text,
            )
            require(m is not None, "Angle sum question")
            assert m is not None
            total = int(m[1])
            require(total % 2 == 0 and total != 180, "Ambiguous angle sum")
            alpha = total // 2
        else:
            shape = "прямоугольной" if family == "OGE17-T08" else "равнобедренной"
            m = re.fullmatch(
                rf"Один из углов {shape} трапеции равен (\d+)°\."
                rf" Найдите больший угол этой трапеции\. Ответ дайте в градусах\.",
                text,
            )
            require(m is not None, "Trapezoid larger angle question")
            assert m is not None
            alpha = int(m[1])
        require(p == {"angle": alpha} and 35 <= alpha <= 80, "Trapezoid angle bounds")
        vertices = [a, b, c, e]
        angles = [
            angle(sub(vertices[(i - 1) % 4], v), sub(vertices[(i + 1) % 4], v))
            for i, v in enumerate(vertices)
        ]
        if family == "OGE17-T08":
            require(sum(close(x, 90) for x in angles) == 2, "Not a right trapezoid")
        else:
            require(
                close(math.dist(a, b), math.dist(c, e))
                and close(angles[0], angles[3])
                and close(angles[1], angles[2]),
                "Not isosceles trapezoid",
            )
        require(close(min(angles), alpha), "Wrong drawn acute angle")
        result = Fraction(180 - alpha)
        require(close(max(angles), float(result)), "Wrong drawn larger angle")
        solution = (
            [f"Меньший угол равен {2 * alpha}° / 2 = {alpha}°."] if family == "OGE17-T02" else []
        ) + [f"Больший угол: 180° − {alpha}° = {180 - alpha}°."]
    require(
        set(points) == expected_points and d["segments"] == segments, "Wrong trapezoid construction"
    )
    require(d["right_angles"] == marks and d["length_labels"] == {}, "Unjustified annotations")
    require(
        d["correct_answer"] == format_decimal(result) and d["solution"] == solution,
        "Wrong trapezoid answer/solution",
    )
    return result
