"""Verify the prompt against Euclidean measurements, then recover the exact short answer."""

import math
import re
from fractions import Fraction
from typing import Any

from app.math.answer_policy import format_decimal
from app.math.oge17_models import Point
from app.math.oge17_oracle import angle, close, cross, dot, require, sub


def audit(d: dict[str, Any], points: dict[str, Point]) -> Fraction:
    family = d["family_id"]
    text = d["condition"]
    model = d["exact_model"]
    require(model["construction"] == family, "Different construction")
    a, b, c, e = (points[k] for k in "ABCD")
    ab, bc, dc, ad, ac = sub(b, a), sub(c, b), sub(c, e), sub(e, a), sub(c, a)
    length = math.hypot
    require(close(length(*ab), length(*dc)), "Unequal lateral sides")
    base = length(*ad)
    upper = length(*bc)
    at_d = angle(dc, sub(a, e))
    at_a = angle(ad, ab)
    segments = ["AB", "BC", "CD", "DA"]
    marks: list[list[str]] = []
    labels = "ABCD"
    expected: dict[str, int]
    answer: Fraction
    if family in ("OGE17-T03", "OGE17-T09", "OGE17-T10"):
        require(base > upper and close(at_a, at_d), "Isosceles trapezoid bases")
    else:
        require(close(base, upper), "Parallelogram")
        if family in ("OGE17-R05", "OGE17-R06"):
            require(close(length(*ab), base), "Rhombus sides")

    def read(pattern: str) -> tuple[int, ...]:
        match = re.fullmatch(pattern, text)
        if not match:
            raise ValueError("Wrong displayed №17 construction or target")
        return tuple(int(item) for item in match.groups())

    def foot(key: str) -> None:
        ah = sub(points["H"], a)
        require(close(cross(ah, ad), 0) and 0 < dot(ad, ah) < base**2, "Foot outside AD")
        require(close(dot(ad, sub(points[key], points["H"])), 0), "Not perpendicular")

    if family == "OGE17-T03" and "BH" in text:
        h, u = read(
            r"В равнобедренной трапеции ABCD с основаниями AD и BC угол BAD равен 45°\. "
            r"Высота BH равна (\d+), а меньшее основание BC равно (\d+)\. Найдите AD\."
        )
        expected = {"height": h, "upper": u}
        require(4 <= h <= 25 and 3 <= u <= 2*h, "Base exercise bounds")
        labels += "H"
        segments.append("BH")
        marks = [["A", "H", "B"]]
        foot("B")
        require(close(at_a, 45) and close(upper, u), "Given base or angle")
        require(close(math.dist(b, points["H"]), h), "Given height")
        answer = Fraction(u + 2*h)
        measured = base
        steps = [
            "У прямоугольного треугольника ABH угол A равен 45°, поэтому AH = BH.",
            "У равнобедренной трапеции проекции боковых сторон на AD равны.",
            f"AD = BC + 2 · BH = {u} + 2 · {h} = {answer}.",
        ]
    elif family == "OGE17-T03":
        lwr, u = read(
            r"Основания равнобедренной трапеции ABCD равны AD = (\d+) и BC = (\d+)\. "
            r"Угол CAD между диагональю и основанием равен 45°\. Найдите высоту трапеции\."
        )
        expected = {"lower": lwr, "upper": u}
        require(2 <= u <= 24 and 3 <= lwr-u <= 30, "Diagonal exercise bounds")
        segments.append("AC")
        require(close(base, lwr) and close(upper, u), "Measured bases")
        require(close(angle(ad, ac), 45), "Wrong diagonal angle")
        answer = Fraction(lwr+u, 2)
        measured = abs(cross(ad, ac)) / base
        steps = [
            "Опустим высоту CK. Проекции боковых сторон равны, KD = (AD − BC) / 2.",
            "AK = AD − KD = (AD + BC) / 2. При угле CAD в 45° катеты AK и CK равны.",
            f"CK = ({lwr} + {u}) / 2 = {format_decimal(answer)}.",
        ]
    elif family == "OGE17-T09":
        (v,) = read(
            r"В равнобедренной трапеции ABCD с основаниями AD и BC угол ADC равен (\d+)°\. "
            r"Диагональ AC делит угол BAD пополам\. Найдите угол ACD\. Ответ дайте в градусах\."
        )
        expected = {"angle": v}
        require(40 <= v <= 84 and close(at_d, v), "Given trapezoid angle")
        require(close(angle(ab, ac), angle(ad, ac)), "Not an angle bisector")
        segments.append("AC")
        measured = angle(sub(a, c), sub(e, c))
        answer = Fraction(360 - 3*v, 2)
        half = format_decimal(Fraction(v, 2))
        steps = [
            f"∠BAD = ∠ADC = {v}°. По свойству биссектрисы ∠CAD = {half}°.",
            f"∠ACD = 180° − {v}° − {half}° = {format_decimal(answer)}°.",
        ]
    elif family == "OGE17-T10":
        v, split = read(
            r"В равнобедренной трапеции ABCD с основаниями AD и BC угол ADC равен (\d+)°, "
            r"а угол BAC равен (\d+)°\. Найдите угол между диагональю AC и меньшим "
            r"основанием BC\. Ответ дайте в градусах\."
        )
        expected = {"angle": v, "split": split}
        require(54 <= v <= 82 and 14 <= split <= v-25, "Split angle bounds")
        require(close(at_d, v) and close(angle(ab, ac), split), "Given angles")
        segments.append("AC")
        measured = angle(sub(b, c), sub(a, c))
        answer = Fraction(v-split)
        steps = [
            f"∠BAD = ∠ADC = {v}°, поэтому ∠CAD = {v}° − {split}° = {answer}°.",
            f"∠BCA и ∠CAD накрест лежащие при BC ∥ AD, значит, ∠BCA = {answer}°.",
        ]
    elif family == "OGE17-R05":
        (v,) = read(
            r"В ромбе ABCD диагонали пересекаются в точке O\. Из O на сторону AD опущен "
            r"перпендикуляр OH\. Угол AOH равен (\d+)°\. Найдите острый угол ромба в градусах\."
        )
        expected = {"angle": v}
        require(23 <= v <= 40, "Central angle bounds")
        labels += "OH"
        segments.extend(["AC", "BD", "OH"])
        marks = [["A", "H", "O"]]
        o = points["O"]
        for pair in ((a, c), (b, e)):
            require(all(close(i+j, 2*k) for i, j, k in zip(*pair, o, strict=True)), "Not center")
        foot("O")
        require(close(angle(sub(a, o), sub(points["H"], o)), v), "Angle at center")
        measured = min(at_a, at_d)
        answer = Fraction(180 - 2*(90-v))
        steps = [
            f"∠OAH = 90° − {v}° = {90-v}°. Диагональ AC делит угол A пополам.",
            f"∠BAD = 2 · {90-v}° = {180-2*v}°. Острый угол равен 180° − {180-2*v}° = {answer}°.",
        ]
    elif family == "OGE17-R06":
        (v,) = read(
            r"В ромбе ABCD угол ADC равен (\d+)°\. На сторону AD опущена высота BH\. "
            r"Найдите угол между BH и большей диагональю ромба\. Ответ дайте в градусах\."
        )
        expected = {"angle": v}
        require(112 <= v <= 146 and close(at_d, v), "Given obtuse angle")
        require(math.dist(b, e) < length(*ac), "Wrong longer diagonal")
        labels += "H"
        segments.extend(["AC", "BH"])
        marks = [["B", "H", "D"]]
        foot("B")
        measured = angle(ac, sub(b, points["H"]))
        half_angle = Fraction(180-v, 2)
        answer = 90 - half_angle
        steps = [
            f"∠BAD = 180° − {v}° = {180-v}°. Большая диагональ AC делит его пополам.",
            f"∠CAD = {format_decimal(half_angle)}°. Так как BH ⟂ AD, искомый угол равен "
            f"90° − {format_decimal(half_angle)}° = {format_decimal(answer)}°.",
        ]
    elif family == "OGE17-P04":
        (v,) = read(
            r"Биссектриса угла BAD параллелограмма ABCD пересекает сторону BC в точке E\. "
            r"Угол BEA равен (\d+)°\. Найдите острый угол параллелограмма в градусах\."
        )
        expected = {"angle": v}
        labels += "E"
        segments.append("AE")
        k = points["E"]
        require(15 <= v <= 40 and close(angle(sub(b, k), sub(a, k)), v), "Given angle")
        require(close(math.dist(b, k)+math.dist(k, c), upper), "E outside BC")
        require(close(angle(ab, sub(k, a)), angle(ad, sub(k, a))), "Not an angle bisector")
        measured = min(at_a, at_d)
        answer = Fraction(2*v)
        steps = [
            f"∠EAD = ∠BEA = {v}° как накрест лежащие углы при BC ∥ AD.",
            f"AE делит угол BAD пополам, поэтому ∠BAD = 2 · {v}° = {answer}°.",
        ]
    else:
        raise ValueError("Unknown №17 trial family")
    require(model["parameters"] == expected, "Wrong exact parameters")
    require(set(points) == set(labels) and not d["length_labels"], "Unexpected labels")
    require(d["right_angles"] == marks and d["segments"] == segments, "Different diagram")
    require(close(measured, float(answer)), "Drawn target disagrees with exact answer")
    require(d["correct_answer"] == format_decimal(answer), "Different answer")
    require(d["solution"] == steps, "Wrong displayed solution")
    return answer
