"""Content-only variation labels for tasks built from lattice coordinates."""

from collections.abc import Mapping
from typing import Any

_TITLES = {
    "OGE18-M01": "средняя линия треугольника",
    "OGE18-M02": "средняя линия трапеции",
    "OGE18-D05": "расстояние между точками",
    "OGE18-D06": "перпендикуляр от точки до прямой",
    "OGE18-L01": "сравнение диагоналей ромба",
    "OGE18-L02": "сравнение катетов",
    "OGE18-H01": "медиана к гипотенузе",
    "OGE18-H02": "сравнение высот параллелограмма",
    "OGE18-A01": "полусумма оснований и высота",
    "OGE18-A03": "половина произведения основания и высоты",
    "OGE18-A04": "произведение основания и высоты",
    "OGE18-A05": "половина произведения диагоналей",
    "OGE18-A06": "вычитание частей достроенной фигуры",
    "OGE18-A07": "разбиение многоугольника с выемкой",
    "OGE18-C01": "отношение площадей кругов",
}

NARROW_FAMILIES = frozenset({
    "OGE18-D05", "OGE18-L01", "OGE18-L02", "OGE18-H01", "OGE18-A04",
    "OGE18-A07", "OGE18-M01", "OGE18-H02",
})


def axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    if family not in _TITLES:
        return {}
    result = {"Математическая конструкция": _TITLES[family]}
    points = snapshot.get("points", [])
    if family == "OGE18-A03" and len(points) == 3:
        a, b, c = points
        if all(len({p[i] for p in points}) == 3 for i in (0, 1)):
            result["Способ вычисления"] = "достроение до прямоугольника"
        else:
            axis = 0 if a[1] == c[1] else 1
            if min(a[axis], c[axis]) < b[axis] < max(a[axis], c[axis]):
                result["Способ вычисления"] = "высота к стороне"
            else:
                result["Способ вычисления"] = "высота к продолжению стороны"
    elif family == "OGE18-A05" and len(points) == 4:
        a, _, c, _ = points
        result["Длины диагоналей"] = (
            "считаются по клеткам" if a[0] == c[0] or a[1] == c[1]
            else "вычисляются по теореме Пифагора"
        )
    elif family == "OGE18-D06" and len(points) == 3:
        _, b, c = points
        result["Как измеряется расстояние"] = (
            "подсчёт клеток по перпендикуляру" if b[0] == c[0] or b[1] == c[1]
            else "высота к наклонной прямой через площадь"
        )
    elif family == "OGE18-C01" and len(points) == 4:
        a, b, c, d = points
        result["Как измеряются радиусы"] = (
            "оба по линиям сетки" if a[1] == b[1] and c[1] == d[1]
            else "квадрат радиуса меньшего по Пифагору" if a[1] != b[1]
            else "квадрат радиуса большего по Пифагору"
        )
    if "." in str(snapshot.get("correct_answer", "")):
        result["Вид ответа"] = "дробный"
    else:
        result["Вид ответа"] = "целый"
    return result
