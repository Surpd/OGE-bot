"""Mathematical forms visible in the persisted №16 conditions."""

import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any

_MODELS = {
    "A01": "Вертикальные углы и радиусы",
    "A02": "Центральный и вписанный углы",
    "A03": "Смежные углы и вписанный угол",
    "A04": "Прямой угол и общая дуга",
    "A05": "Сумма острых углов прямоугольного треугольника",
    "A06": "Катет через диаметр и теорему Пифагора",
    "B01": "Длина касательной через её перпендикулярность радиусу",
    "B02": "Угол из двух касательных",
    "B03": "Хорда и перпендикуляр из центра",
    "B04": "Касательная и секущая",
    "B05": "Угол между касательной и хордой",
    "C01": "Сторона квадрата равна диаметру вписанной окружности",
    "C02": "Высота равна диаметру вписанной окружности",
    "C03": "Площадь через полупериметр и радиус",
    "C04": "Радиус, сторона и высота равностороннего треугольника",
    "C05": "Равенство сумм противоположных сторон",
    "C06": "Радиус через диагональ и тангенс в ромбе",
    "D01": "Сумма противоположных углов",
    "D02": "Сторона и радиус равностороннего треугольника",
    "D03": "Диагональ квадрата как диаметр",
    "D04": "Расширенная теорема синусов",
    "D05": "Расстояние от середины стороны до вершины квадрата",
    "D06": "Площадь прямоугольника через диаметр и синус",
}
_NARROW_SUBTYPES = (
    "A01", "A04", "A05", "A06", "B05", "C03", "C06", "D05", "D06",
)
NARROW_FAMILIES = frozenset(f"OGE16-{key}" for key in _NARROW_SUBTYPES)


def axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    key = family.removeprefix("OGE16-")
    model = _MODELS.get(key)
    if not model:
        return {}
    result = {"Математическая модель": model}
    text = str(snapshot.get("condition", ""))
    if key in {"A02", "B02", "D01", "D04"}:
        angle_text = text.split("°", 1)[0].split()[-1].strip("=,")
        if angle_text.isdecimal():
            deg = int(angle_text)
            result["Данный угол"] = "острый" if deg < 90 else "тупой" if deg > 90 else "прямой"
    if key == "A03":
        result["Искомый угол"] = "центральный" if "Найдите угол AOD" in text else "вписанный"
    elif key == "A06":
        result["Искомый катет"] = "BC" if "Найдите BC" in text else "AC"
    elif key in {"B01", "B03", "B04"}:
        amounts = re.findall(r"\d+(?:,\d+)?", text)
        if len(amounts) == 2:
            first, second = (Fraction(value.replace(",", ".")) for value in amounts)
            if first > 0 and second > 0:
                if key == "B01":
                    result["Внешний отрезок / радиус"] = str(second / first)
                elif key == "B03":
                    result["Расстояние до хорды / радиус"] = str(second / first)
                    half_shorter = 2 * second**2 > first**2
                    result["Положение хорды"] = (
                        "дальняя от центра" if half_shorter else "ближняя к центру"
                    )
                else:
                    result["Внешний отрезок / вся секущая"] = str(first / second)
    elif key == "C01":
        result["Искомая величина"] = (
            "площадь" if "площадь квадрата" in text
            else "диагональ" if "диагональ" in text
            else "радиус"
        )
    elif key == "C02":
        result["Форма трапеции"] = "прямоугольная" if "прямоугольную" in text else "равнобедренная"
    elif key == "C04":
        result["Искомая величина"] = (
            "высота" if "Найдите высоту" in text
            else "радиус" if "Найдите радиус" in text
            else "сторона"
        )
        if "Расстояние от точки O" in text:
            result["Окружность на рисунке"] = "описанная"
    elif key in {"C05", "D01"}:
        result["Фигура"] = "трапеция" if "трапеци" in text.lower() else "четырёхугольник"
    elif key in {"D02", "D03"}:
        result["Искомая величина"] = "радиус" if "Найдите радиус" in text else "сторона"
    return result
