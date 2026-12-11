"""Closed OGE18 M01/M02 implementation; immutable self-contained snapshots."""

from __future__ import annotations

import base64
import hashlib
import json
import random
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import isqrt
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.math import oge18_disks
from app.math.answer_policy import NUMERIC_SHORT_ANSWER, format_decimal
from app.math.oge18_oracle import (
    answer,
    answer_family,
    final_grid_answer,
)
from app.math.oge18_render import VERSION as RENDERER_VERSION
from app.math.oge18_render import (
    VERSION_V2,
    VERSION_V3,
    VERSION_V4,
    Point,
    audit,
    audit_compact_family,
    audit_family,
    render,
    render_compact,
    render_family,
)

POLICY = NUMERIC_SHORT_ANSWER
GENERATOR_VERSION = "oge18-grid-1"
FAMILIES = ("OGE18-M01", "OGE18-M02")
ORIGINAL_V2_FAMILIES = (
    "OGE18-D05",
    "OGE18-L02",
    "OGE18-A01",
    "OGE18-A03",
    "OGE18-A04",
    "OGE18-A05",
)
POLYGON_FAMILIES = ("OGE18-A06", "OGE18-A07")
NEW_FAMILIES = (
    *ORIGINAL_V2_FAMILIES, "OGE18-L01", "OGE18-H01", *POLYGON_FAMILIES, oge18_disks.FAMILY,
)
GENERATOR_VERSION_V2 = "oge18-grid-2"
PRACTICE_GENERATOR_VERSION = "oge18-grid-practice-3"
OBLIQUE_FAMILY = "OGE18-A03"
LEARNER_CONTENT_VERSION = 2
GRID_EXAM_VERSION = "oge18-grid-4"
DISTANCE_TO_LINE = "OGE18-D06"
PARALLELOGRAM_HEIGHT = "OGE18-H02"
GRID_EXAM_ONLY = (DISTANCE_TO_LINE, PARALLELOGRAM_HEIGHT)
GRID_EXAM_FAMILIES = ("OGE18-A01", "OGE18-A03", "OGE18-A04", "OGE18-A05", *GRID_EXAM_ONLY)
GRID_REVIEW_VERSION = "oge18-grid-5"
_PYTHAGOREAN_PAIRS = tuple(
    (a, b) for a, b in combinations(range(3, 25), 2)
    if isqrt(a * a + b * b) ** 2 == a * a + b * b
)
_RHOMBUS_DIAGONALS = tuple(combinations(range(2, 7), 2))
_CIRCLE_RADII = (
    (1, 0, 2, 0), (2, 0, 3, 0), (2, 0, 5, 0), (1, 0, 3, 0), (1, 0, 4, 0),
    (1, 0, 1, 1), (1, 0, 1, 2), (2, 0, 1, 3), (2, 0, 3, 3),
    (1, 2, 3, 0), (1, 3, 4, 0), (2, 4, 5, 0),
)
GRID_REVIEW_CAPACITIES = {
    "OGE18-D05": len(_PYTHAGOREAN_PAIRS),
    "OGE18-H01": len(_PYTHAGOREAN_PAIRS),
    "OGE18-L01": len(_RHOMBUS_DIAGONALS),
    oge18_disks.FAMILY: len(_CIRCLE_RADII),
}
GRID_REVIEW_FAMILIES = (*GRID_REVIEW_CAPACITIES, "OGE18-A03", DISTANCE_TO_LINE)
_GRID_VERSIONS = {GRID_EXAM_VERSION: GRID_EXAM_FAMILIES, GRID_REVIEW_VERSION: GRID_REVIEW_FAMILIES}


ENABLED_FAMILIES: tuple[str, ...] = (*FAMILIES, *NEW_FAMILIES)
SOURCES = {FAMILIES[0]: "348480", FAMILIES[1]: "348638"}
SOURCES.update(
    dict(
        zip(
            ORIGINAL_V2_FAMILIES,
            ("461848", "348467", "348613", "348403", "348499", "356974"),
            strict=True,
        )
    )
)
SOURCES.update({"OGE18-L01": "348446", "OGE18-H01": "311958"})
CONDITIONS = {
    "OGE18-L01": "На клетчатой бумаге с размером клетки 1 × 1 изображён ромб. "
    "Найдите длину его большей диагонали.",
    "OGE18-H01": "На клетчатой бумаге с размером клетки 1 × 1 изображён прямоугольный "
    "треугольник. Найдите длину медианы, проведённой из вершины прямого угла.",
    FAMILIES[0]: "На клетчатой сетке со стороной клетки 1 изображён треугольник ABC. "
    "Найдите длину его средней линии, параллельной AC.",
    FAMILIES[1]: "На клетчатой сетке со стороной клетки 1 изображена трапеция. "
    "Найдите длину её средней линии.",
}
CONDITIONS.update(
    {
        "OGE18-D05": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображены две точки. "
            "Найдите расстояние между ними."
        ),
        "OGE18-L02": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображён прямоугольный "
            "треугольник. Найдите длину его большего катета."
        ),
        "OGE18-A01": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображена трапеция. Найдите её площадь."
        ),
        "OGE18-A03": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображён треугольник. "
            "Найдите его площадь."
        ),
        "OGE18-A04": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображён параллелограмм. "
            "Найдите его площадь."
        ),
        "OGE18-A05": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображён ромб. "
            "Найдите площадь этого ромба."
        ),
    }
)
CONDITIONS_V1 = dict(CONDITIONS)
CONDITIONS_V1.update(
    {
        "OGE18-L02": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображён прямоугольный "
            "треугольник. Найдите больший катет."
        ),
        "OGE18-A01": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображена трапеция. "
            "Найдите её площадь в см²."
        ),
        "OGE18-A05": (
            "На клетчатой бумаге с размером клетки 1 × 1 изображён ромб. Найдите его площадь."
        ),
    }
)
SOURCES.update({"OGE18-A06": "323790", "OGE18-A07": "341675"})
for polygon_family in POLYGON_FAMILIES:
    CONDITIONS[polygon_family] = (
        "На клетчатой бумаге с размером клетки 1 × 1 изображена фигура. Найдите её площадь."
    )
SOURCES[oge18_disks.FAMILY] = oge18_disks.SOURCE
CONDITIONS[oge18_disks.FAMILY] = (
    "На клетчатой бумаге изображены два круга. Найдите, во сколько раз площадь "
    "большего круга больше площади меньшего."
)


SOURCES.update({DISTANCE_TO_LINE: "311762", PARALLELOGRAM_HEIGHT: "311400"})
CONDITIONS.update({
    DISTANCE_TO_LINE: "На сетке с размером клетки 1 × 1 отмечены точки A, B и C. "
    "Найдите расстояние от точки A до прямой BC.",
    PARALLELOGRAM_HEIGHT: "На сетке с размером клетки 1 × 1 изображён параллелограмм. "
    "Найдите длину его большей высоты.",
})


TRIANGLE_OUTSIDE_SOURCE = "YASHCHENKO-2027-18-27"
TRIANGLE_OBLIQUE_SOURCE = "ALGOS-2027-18"
RHOMBUS_OBLIQUE_SOURCE = "YASHCHENKO-2027-18-29"
TRAPEZOID_VERTICAL_SOURCE = "FIPI-839354"
OBLIQUE_DISTANCE_SOURCE = "EGESTO-2027-18-LINE"
DEMO_2027_DISTANCE = "FIPI-2027-DEMO-18"
YASHCHENKO_CIRCLES = "YASHCHENKO-2027-18-13-14"
FIPI_CIRCLE_INVERSE_RADIUS = "FIPI-FC2F4A"
PARALLELOGRAM_VERTICAL_SOURCE = "YASHCHENKO-2027-18-31"
YASHCHENKO_REVIEW = "https://100ballnik.com/" + (
    "задание-18-огэ-2027-по-математике-9-класс-тре/"
)
SUPPLEMENTARY_SOURCE_URLS = {
    DEMO_2027_DISTANCE: "https://examlab.ru/fipi/oge-2027-matematika-demo.pdf#page=7",
    YASHCHENKO_CIRCLES: YASHCHENKO_REVIEW,
    FIPI_CIRCLE_INVERSE_RADIUS: "https://giagid.ru/oge/matematika/zadaniya/18.html",

    OBLIQUE_DISTANCE_SOURCE: "https://egesto.ru/math-oge/zadaniya/18",
    TRIANGLE_OUTSIDE_SOURCE: YASHCHENKO_REVIEW,
    TRIANGLE_OBLIQUE_SOURCE: "https://algos-edu.ru/oge/matematika/zadanie-18/",
    RHOMBUS_OBLIQUE_SOURCE: YASHCHENKO_REVIEW,
    TRAPEZOID_VERTICAL_SOURCE: "https://pifika.ru/oge/zadanie-18/",
    PARALLELOGRAM_VERTICAL_SOURCE: YASHCHENKO_REVIEW,
}


def _exam_source(family: str, points: tuple[Point, ...], version: str) -> str:
    if version == GRID_REVIEW_VERSION and family == "OGE18-D05":
        return DEMO_2027_DISTANCE
    if version == GRID_REVIEW_VERSION and family == oge18_disks.FAMILY:
        a, b, _, _ = points
        return FIPI_CIRCLE_INVERSE_RADIUS if a[1] != b[1] else YASHCHENKO_CIRCLES
    if family == DISTANCE_TO_LINE and all(
        points[1][i] != points[2][i] for i in (0, 1)
    ):
        return OBLIQUE_DISTANCE_SOURCE
    if family == "OGE18-A03":
        a, b, c = points
        if a[0] != c[0] and a[1] != c[1]:
            return TRIANGLE_OBLIQUE_SOURCE
        axis = 0 if a[1] == c[1] else 1
        if not min(a[axis], c[axis]) <= b[axis] <= max(a[axis], c[axis]):
            return TRIANGLE_OUTSIDE_SOURCE
    if family == "OGE18-A05" and points[0][1] != points[2][1]:
        return RHOMBUS_OBLIQUE_SOURCE
    if family == "OGE18-A01" and points[0][0] == points[-1][0]:
        return TRAPEZOID_VERTICAL_SOURCE
    if family == "OGE18-A04" and points[0][0] == points[1][0]:
        return PARALLELOGRAM_VERTICAL_SOURCE
    return SOURCES[family]


def _axis_frame(family: str, points: tuple[Point, ...]) -> tuple[Point, ...]:
    end = points[-1] if family in {"OGE18-A01", "OGE18-A03"} else points[1]
    if points[0][0] == end[0]:
        return tuple((y, x) for x, y in points)
    return points


def _review_model(family: str, seed: int) -> tuple[tuple[Point, ...], Fraction]:
    points: tuple[Point, ...]
    if family not in GRID_REVIEW_CAPACITIES:
        return _exam_model(family, seed, supplementary=False)
    slot = seed % GRID_REVIEW_CAPACITIES[family]
    if family == oge18_disks.FAMILY:
        ax, ay, bx, by = _CIRCLE_RADII[slot]
        small, large = ax * ax + ay * ay, bx * bx + by * by
        reach = isqrt(small) + isqrt(large) + 2
        points = ((2, 2), (2 + ax, 2 + ay), (2 + reach, 2), (2 + reach + bx, 2 + by))
        return points, Fraction(large, small)
    if family == "OGE18-L01":
        p, q = _RHOMBUS_DIAGONALS[slot]
        points = ((8 - p, 8), (8, 8 + q), (8 + p, 8), (8, 8 - q))
        result = Fraction(2 * q)
    else:
        w, h = _PYTHAGOREAN_PAIRS[slot]
        hyp = isqrt(w * w + h * h)
        if family == "OGE18-D05":
            points = ((2, 2), (2 + w, 2 + h))
            result = Fraction(hyp)
        else:
            points = ((2, 2), (2, 2 + h), (2 + w, 2 + h))
            result = Fraction(hyp, 2)
    orientation = seed // GRID_REVIEW_CAPACITIES[family] % 8
    if orientation & 1:
        points = tuple((y, x) for x, y in points)
    if orientation & 2:
        points = tuple((max(x for x, _ in points) + 2 - x, y) for x, y in points)
    if orientation & 4:
        points = tuple((x, max(y for _, y in points) + 2 - y) for x, y in points)
    return points, result


def _exam_model(
    family: str, seed: int, *, supplementary: bool = True,
) -> tuple[tuple[Point, ...], Fraction]:
    points: tuple[Point, ...]
    rng = random.Random(seed)
    if family == DISTANCE_TO_LINE:
        if (rng.randrange(2) if supplementary else True):
            run, gap = rng.randint(4, 10), rng.randint(2, 8)
            offset = rng.randint(1, run - 1)
            points = ((2 + offset, 2 + gap), (2, 2), (2 + run, 2))
            result = Fraction(gap)
        else:
            dx, dy = rng.choice(((3, 4), (4, 3)))
            length = rng.randint(3, 10)
            points = ((2, 2 + length), (2, 2), (2 + dx, 2 + dy))
            result = Fraction(length * dx, 5)
    elif family == PARALLELOGRAM_HEIGHT:
        short = rng.randint(2, 8)
        offset = rng.randint(1, 4)
        height = rng.randint(max(2, isqrt(max(0, short * short - offset * offset)) + 1), 10)
        points = (
            (2, 2), (2 + short, 2), (2 + short + offset, 2 + height), (2 + offset, 2 + height),
        )
        result = Fraction(height)
    elif family in {"OGE18-A01", "OGE18-A04"}:
        points, result = _model_for_seed(family, seed, GENERATOR_VERSION_V2)
    elif family == "OGE18-A03":
        case = rng.randrange(3 if supplementary else 2)
        if case == 0:
            points, result = _model_for_seed(family, seed, GENERATOR_VERSION_V2)
        elif case == 1:
            base, beyond, height = rng.randint(3, 8), rng.randint(1, 4), rng.randint(3, 8)
            points = ((2, 2), (2 + base + beyond, 2 + height), (2 + base, 2))
            result = Fraction(base * height, 2)
        else:
            width, height = rng.randint(6, 12), rng.randint(5, 10)
            shift, rise = rng.randint(2, width - 2), rng.randint(1, height // 3)
            points = ((2, 2), (2 + shift, 2 + height), (2 + width, 2 + rise))
            _, _, parts = _oblique_triangle_parts(points)
            result = Fraction(width * height) - Fraction(sum(parts), 2)
            # Work through the same coordinate form used by the recorded explanation.
            return points, result
    elif family == "OGE18-A05":
        if seed % 2:
            return _model_for_seed(family, seed, GENERATOR_VERSION_V2)
        p, q = sorted(rng.sample(range(1, 6), 2))
        points = ((9 - p, 9 - p), (9 - q, 9 + q), (9 + p, 9 + p), (9 + q, 9 - q))
        return points, Fraction(4 * p * q)
    else:
        raise ValueError("Unsupported grid exam model")
    if seed % 2:
        points = tuple((y, x) for x, y in points)
    return points, result


def _exam_teaching(
    family: str, points: tuple[Point, ...], result: Fraction,
) -> tuple[list[str], list[str]]:
    value = decimal(result).replace(".", ",")
    if family == DISTANCE_TO_LINE:
        a, b, c = points
        if b[0] == c[0] or b[1] == c[1]:
            return (
                ["Мысленно опустите перпендикуляр из A на прямую BC.",
                 "У перпендикуляра одно направление с линиями клеток."],
                [f"По клеткам от A до уровня прямой BC получаем {value}.",
                 f"Расстояние равно {value}."],
            )
        side_index = 0 if a[1] == b[1] else 1
        length = abs(a[side_index] - b[side_index])
        run = abs(c[1 - side_index] - b[1 - side_index])
        cross = length * run
        return (
            ["Искомый перпендикуляр — высота треугольника ABC к стороне BC.",
             "Вычислите ту же площадь, взяв за основание сторону AB по линии сетки."],
            [
                f"Сторона AB равна {length}, а высота к ней равна {run}. "
                f"Удвоенная площадь равна {cross}.",
                "Из клеток по теореме Пифагора: BC = √(3² + 4²) = 5.",
                f"Высота к BC равна {cross} : 5 = {value}.",
            ],
        )
    if family == PARALLELOGRAM_HEIGHT:
        a, b, _, d = points
        side = sum(abs(x - y) for x, y in zip(a, b, strict=True))
        dx, dy = abs(d[0] - a[0]), abs(d[1] - a[1])
        return (
            ["Обе высоты дают одну и ту же площадь параллелограмма.",
             "Большая высота проведена к меньшей стороне."],
            [f"Сторона по сетке равна {side}. Квадрат наклонной стороны "
             f"равен {dx}² + {dy}² = {dx * dx + dy * dy} > {side}².",
             f"Расстояние между прямыми коротких сторон по клеткам равно {value}."],
        )
    if family == "OGE18-A03":
        a, b, c = points
        if a[0] != c[0] and a[1] != c[1]:
            return _oblique_teaching(points, result)
        a, b, c = _axis_frame(family, points)
        base, height = c[0] - a[0], b[1] - a[1]
        if b[0] > c[0]:
            return (
                ["Продлите сторону на линии клеток за её конец.",
                 "Высота проходит вне треугольника, но входит в ту же формулу площади."],
                [f"Основание равно {base}. Высота на продолжение основания равна {height}.",
                 f"S = {base} · {height} : 2 = {value}."],
            )
    if family == "OGE18-A05" and points[0][1] != points[2][1]:
        p = abs(points[0][0] - points[2][0])
        q = abs(points[1][0] - points[3][0])
        return (
            ["Проведите диагонали ромба мысленно.",
             "У каждого конца диагонали равные смещения по обеим осям. Примените Пифагора."],
            [f"Диагонали равны √({p}² + {p}²) = {p}√2 и √({q}² + {q}²) = {q}√2.",
             f"S = ({p}√2 · {q}√2) : 2 = {p} · {q} = {value}."],
        )
    if family in {"OGE18-A01", "OGE18-A03", "OGE18-A04"}:
        return teaching(family, _axis_frame(family, points))
    return teaching(family, points)


def _review_teaching(
    family: str, points: tuple[Point, ...], result: Fraction,
) -> tuple[list[str], list[str]]:
    if family == oge18_disks.FAMILY:
        squared = []
        steps = []
        for label, (a, b) in zip(("меньшего", "большего"), (points[:2], points[2:]), strict=True):
            dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
            square = dx * dx + dy * dy
            squared.append(square)
            if dy:
                steps.append(f"Квадрат радиуса {label} круга равен {dx}² + {dy}² = {square}.")
            else:
                steps.append(f"Радиус {label} круга равен {dx}, его квадрат — {square}.")
        value = decimal(result).replace(".", ",")
        return (
            ["Найдите центры кругов по симметрии на сетке.",
             "Сравните квадраты радиусов. Общий множитель π сократится."],
            [*steps, f"Отношение площадей равно {squared[1]} : {squared[0]} = {value}."],
        )
    if family in {"OGE18-D05", "OGE18-H01"}:
        w = max(x for x, _ in points) - min(x for x, _ in points)
        h = max(y for _, y in points) - min(y for _, y in points)
        if family == "OGE18-D05":
            return (
                ["Измерьте оба смещения по линиям сетки.",
                 "Расстояние между точками — гипотенуза."],
                [f"По клеткам: смещения {w} и {h}.",
                 f"По теореме Пифагора: √({w}² + {h}²) = {decimal(result)}."],
            )
        return (
            ["Сосчитайте клетки вдоль катетов и найдите гипотенузу.",
             "Медиана из прямого угла равна половине гипотенузы."],
            [f"Катеты равны {w} и {h}. Гипотенуза: √({w}² + {h}²) = {decimal(2 * result)}.",
             f"Медиана: {decimal(2 * result)} : 2 = {decimal(result).replace('.', ',')}."],
        )
    return _exam_teaching(family, points, result)


def _grid_metadata(family: str, version: str) -> dict[str, int]:
    if version == GRID_REVIEW_VERSION and family in {"OGE18-D05", "OGE18-H01"}:
        return {"cell_size": 1, "columns": 29, "rows": 29, "step_px": 32}
    return {"cell_size": 1, "columns": 20, "rows": 17, "step_px": 32}


def source_url(source: str) -> str:
    if source == oge18_disks.SOURCE:
        return oge18_disks.URL
    if source in SUPPLEMENTARY_SOURCE_URLS:
        return SUPPLEMENTARY_SOURCE_URLS[source]
    return f"https://math-oge.sdamgia.ru/problem?id={source}"


SOURCES_V1 = dict(SOURCES)
SOURCES_V1["OGE18-A01"] = "311388"


def decimal(value: Fraction) -> str:
    return format_decimal(value).replace(",", ".")


def fingerprint(family: str, points: tuple[Point, ...]) -> str:
    if family in (*NEW_FAMILIES, *GRID_EXAM_ONLY):
        shape: object
        if family == oge18_disks.FAMILY:
            a, b, c, d = points
            if a[1] == b[1] and d[0] - c[0] == d[1] - c[1] > 0:
                shape = (b[0] - a[0], d[0] - c[0])
            else:
                shape = ("squared-radii", *(
                    sum((u - v) ** 2 for u, v in zip(center, edge, strict=True))
                    for center, edge in ((a, b), (c, d))
                ))
        elif family == "OGE18-D05":
            dx = abs(points[1][0] - points[0][0])
            dy = abs(points[1][1] - points[0][1])
            shape = tuple(sorted((dx, dy)))
        elif family == DISTANCE_TO_LINE:
            a, b, c = points
            base, first, second = (
                sum((x - y) ** 2 for x, y in zip(u, v, strict=True))
                for u, v in ((b, c), (a, b), (a, c))
            )
            shape = (base, *sorted((first, second)))
        else:
            variants: list[tuple[Point, ...]] = []
            for swap_axes in (False, True):
                for sign_x, sign_y in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                    transformed = tuple(
                        (
                            sign_x * (point[1] if swap_axes else point[0]),
                            sign_y * (point[0] if swap_axes else point[1]),
                        )
                        for point in points
                    )
                    min_x = min(point[0] for point in transformed)
                    min_y = min(point[1] for point in transformed)
                    normalized = tuple((x - min_x, y - min_y) for x, y in transformed)
                    for sequence in (normalized, tuple(reversed(normalized))):
                        variants.extend(sequence[i:] + sequence[:i] for i in range(len(sequence)))
            shape = min(variants)
        identity = f"{family}:{shape}"
        return hashlib.sha256(identity.encode()).hexdigest()
    a, b, c = points[:3]
    length = points[-1][0] - a[0]
    offset, height = b[0] - a[0], b[1] - a[1]
    upper = 0 if len(points) == 3 else c[0] - b[0]
    # Remove translations and reflection; labels and color never count as novelty.
    offset = min(offset, length - upper - offset)
    identity = f"{family}:{length}:{upper}:{offset}:{height}:midline"
    return hashlib.sha256(identity.encode()).hexdigest()


def _polygon_teaching(
    family: str, points: tuple[Point, ...], value: str
) -> tuple[list[str], list[str]]:
    if family == "OGE18-A06":
        a, b, c, d = points
        width, height = c[0] - a[0], d[1] - a[1]
        gap, rise = c[0] - b[0], c[1] - a[1]
        return (
            [
                "Достройте фигуру до прямоугольника по линиям сетки.",
                "Рассмотрите два прямоугольных треугольника за наклонными сторонами.",
            ],
            [
                f"Достроим прямоугольник шириной {width} и высотой {height}.",
                f"У первого внешнего треугольника катеты {gap} и {rise}, "
                f"у второго — {width} и {height - rise}.",
                f"S = {width} · {height} − {gap} · {rise} / 2 "
                f"− {width} · {height - rise} / 2 = {value}.",
            ],
        )
    else:
        a, b, c, d, e, f, g, h = points
        spine, height = d[0] - a[0], h[1] - a[1]
        bottom, top = b[0] - d[0], g[0] - e[0]
        low, high = c[1] - a[1], h[1] - e[1]
        return (
            [
                "Продлите вертикальную сторону выемки вверх и вниз.",
                "Сложите площади прямоугольников с общей стороной без наложения.",
            ],
            [
                f"Слева от выемки получаем прямоугольник {spine} × {height}.",
                f"Остаются нижний выступ {bottom} × {low} и верхний {top} × {high}.",
                f"S = {spine} · {height} + {bottom} · {low} + {top} · {high} = {value}.",
            ],
        )


def _oblique_triangle_parts(points: tuple[Point, ...]) -> tuple[int, int, tuple[int, ...]]:
    a, b, c = points
    width, height = c[0] - a[0], b[1] - a[1]
    left, rise = b[0] - a[0], c[1] - a[1]
    return width, height, (left * height, (width - left) * (height - rise), width * rise)


def _oblique_teaching(points: tuple[Point, ...], value: Fraction) -> tuple[list[str], list[str]]:
    width, height, parts = _oblique_triangle_parts(points)
    left, upper, bottom = parts
    left_width = points[1][0] - points[0][0]
    rise = points[2][1] - points[0][1]
    return (
        [
            "Достройте треугольник до прямоугольника по линиям сетки.",
            "Вычтите площади трёх прямоугольных треугольников вне фигуры.",
        ],
        [
            f"У охватывающего прямоугольника стороны {width} и {height}.",
            f"У внешних треугольников катеты {left_width} и {height}, "
            f"{width - left_width} и {height - rise}, {width} и {rise}.",
            f"S = {width} · {height} − ({left} + {upper} + {bottom}) / 2 = "
            f"{decimal(value).replace('.', ',')}.",
        ],
    )


def teaching(family: str, points: tuple[Point, ...]) -> tuple[list[str], list[str]]:
    if family in NEW_FAMILIES:
        result = answer_family(family, points)
        value = decimal(result).replace(".", ",")

        if family in POLYGON_FAMILIES:
            return _polygon_teaching(family, points, value)

        def length(first: Point, second: Point) -> int:
            square = (second[0] - first[0]) ** 2 + (second[1] - first[1]) ** 2
            exact = isqrt(square)
            if exact * exact != square:
                raise ValueError("The supported teaching model requires integer lengths")
            return exact

        if family == oge18_disks.FAMILY:
            a, b, c, d = points
            r, k = b[0] - a[0], d[0] - c[0]
            return (
                [
                    "Найдите центры кругов по симметрии сетки.",
                    "Сравните квадраты радиусов: общий множитель π сократится.",
                ],
                [
                    f"Горизонтальный радиус малого круга равен {r}.",
                    f"От центра большого круга до узла на его окружности — "
                    f"{k} по горизонтали и {k} по вертикали. По теореме Пифагора "
                    f"квадрат радиуса равен {k}² + {k}² = {2 * k * k}.",
                    f"Площадь круга равна πr². Отношение площадей равно "
                    f"{2 * k * k} / {r * r} = {value}.",
                ],
            )
        if family == "OGE18-D05":
            dx = abs(points[1][0] - points[0][0])
            dy = abs(points[1][1] - points[0][1])
            return (
                [
                    "Сосчитайте горизонтальное и вертикальное расстояния по клеткам.",
                    "Используйте теорему Пифагора для расстояния между точками.",
                ],
                [
                    f"По клеткам: Δx = {dx}, Δy = {dy}.",
                    f"По теореме Пифагора: d = √({dx}² + {dy}²) = {value}.",
                ],
            )
        if family in {"OGE18-L02", "OGE18-H01"}:
            legs: tuple[int, int] | None = None
            for i in range(3):
                vertex = points[i]
                first, second = points[(i + 1) % 3], points[(i + 2) % 3]
                u = (first[0] - vertex[0], first[1] - vertex[1])
                v = (second[0] - vertex[0], second[1] - vertex[1])
                if u[0] * v[0] + u[1] * v[1] == 0:
                    legs = (length(vertex, first), length(vertex, second))
                    break
            if legs is None:
                raise ValueError("Right angle is missing")
            shorter, longer = sorted(legs)
            if family == "OGE18-H01":
                hyp = isqrt(shorter**2 + longer**2)
                return (
                    [
                        "Сосчитайте клетки вдоль катетов и найдите гипотенузу.",
                        "Медиана из прямого угла равна половине гипотенузы.",
                    ],
                    [
                        f"Катеты равны {shorter} и {longer}. Гипотенуза равна "
                        f"√({shorter}² + {longer}²) = {hyp}.",
                        f"Медиана равна {hyp} : 2 = {value}.",
                    ],
                )
            return (
                [
                    "Найдите вершину прямого угла.",
                    "Сосчитайте клетки вдоль каждого катета и сравните длины.",
                ],
                [
                    f"Длины катетов: {shorter} и {longer}.",
                    f"Больший катет: {longer}.",
                ],
            )
        if family == "OGE18-A01":
            a, b, c, d = points
            lower, upper = length(a, d), length(b, c)
            height = Fraction(
                abs((d[0] - a[0]) * (b[1] - a[1]) - (d[1] - a[1]) * (b[0] - a[0])), lower
            )
            h = decimal(height).replace(".", ",")
            return (
                [
                    "Сосчитайте клетки вдоль оснований и найдите высоту трапеции.",
                    "Подставьте значения в формулу площади трапеции.",
                ],
                [
                    f"Основания: {lower} и {upper}, высота: {h}.",
                    f"S = ({lower} + {upper}) · {h} / 2 = {value}.",
                ],
            )
        if family == "OGE18-A03":
            a, _, c = points
            base = length(a, c)
            cross = abs(
                (points[1][0] - a[0]) * (c[1] - a[1]) - (points[1][1] - a[1]) * (c[0] - a[0])
            )
            height = Fraction(cross, base)
            h = decimal(height).replace(".", ",")
            return (
                [
                    "Сосчитайте клетки вдоль основания и найдите высоту треугольника.",
                    "Площадь треугольника равна половине произведения основания на высоту.",
                ],
                [f"Основание: {base}, высота: {h}.", f"S = {base} · {h} / 2 = {value}."],
            )
        if family == "OGE18-A04":
            a, b, _, d = points
            base = length(a, b)
            cross = abs((b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0]))
            height = Fraction(cross, base)
            h = decimal(height).replace(".", ",")
            return (
                [
                    "Сосчитайте клетки вдоль основания и найдите перпендикулярную высоту.",
                    "Площадь параллелограмма равна произведению основания на высоту.",
                ],
                [f"Основание: {base}, высота: {h}.", f"S = {base} · {h} = {value}."],
            )
        a, b, c, d = points
        first_diagonal, second_diagonal = length(a, c), length(b, d)
        if family == "OGE18-L01":
            return (
                [
                    "Найдите две пары противоположных вершин ромба.",
                    "По клеткам сравните расстояния между вершинами каждой пары.",
                ],
                [
                    f"Диагонали равны {first_diagonal} и {second_diagonal}.",
                    f"Длина большей диагонали равна {value}.",
                ],
            )
        return (
            [
                "Найдите длины диагоналей ромба по клеткам.",
                "Площадь ромба равна половине произведения диагоналей.",
            ],
            [
                f"Диагонали: {first_diagonal} и {second_diagonal}.",
                f"S = {first_diagonal} · {second_diagonal} / 2 = {value}.",
            ],
        )
    if family == FAMILIES[0]:
        base = points[2][0] - points[0][0]
        return (
            [
                "Посчитайте клетки вдоль стороны AC.",
                "Средняя линия треугольника равна половине параллельной стороны.",
            ],
            [
                f"Сторона AC занимает {base} клеток.",
                f"Длина средней линии: {base} : 2 = {base // 2}.",
            ],
        )
    lower, upper = points[3][0] - points[0][0], points[2][0] - points[1][0]
    formatted_result = decimal(Fraction(lower + upper, 2)).replace(".", ",")
    return (
        [
            "Найдите две параллельные стороны и посчитайте клетки вдоль них.",
            "Средняя линия трапеции равна полусумме оснований.",
        ],
        [
            f"Основания занимают {lower} и {upper} клеток.",
            f"Длина средней линии: ({lower} + {upper}) : 2 = {formatted_result}.",
        ],
    )


def _teaching_v1(family: str, points: tuple[Point, ...]) -> tuple[list[str], list[str]]:
    """Restore the initial OGE18-grid-2 learner content for existing snapshots."""
    if family not in NEW_FAMILIES:
        return teaching(family, points)
    value = decimal(answer_family(family, points)).replace(".", ",")
    if family == "OGE18-D05":
        return (
            [
                "Сосчитайте горизонтальное и вертикальное расстояния по клеткам.",
                "Используйте теорему Пифагора для расстояния между точками.",
            ],
            [
                "Квадрат расстояния равен сумме квадратов катетов.",
                f"Расстояние между точками равно {value}.",
            ],
        )
    if family == "OGE18-L02":
        return (
            [
                "Найдите вершину прямого угла.",
                "Сосчитайте клетки вдоль каждого катета и сравните длины.",
            ],
            [
                "Катеты перпендикулярны; равенство длин проверяется по координатам.",
                f"Больший катет равен {value}.",
            ],
        )
    label = {
        "OGE18-A01": "трапеции",
        "OGE18-A03": "треугольника",
        "OGE18-A04": "параллелограмма",
        "OGE18-A05": "ромба",
    }[family]
    unit = " см²" if family == "OGE18-A01" else ""
    return (
        ["Определите размеры фигуры по клеткам.", f"Используйте формулу площади {label}."],
        [f"Площадь по координатам равна {value}{unit}."],
    )


@dataclass(frozen=True, slots=True)
class Oge18Problem:
    serialized: str

    def to_snapshot(self) -> dict[str, Any]:
        return dict(json.loads(self.serialized))

    @property
    def png_bytes(self) -> bytes:
        return base64.b64decode(self.to_snapshot()["png_base64"], validate=True)

    @property
    def fingerprint(self) -> str:
        return str(self.to_snapshot()["fingerprint"])


def _pack(snapshot: dict[str, Any]) -> Oge18Problem:
    return Oge18Problem(json.dumps(snapshot, sort_keys=True, ensure_ascii=False))


def _model_for_seed(
    family_id: str, seed: int, version: str = GENERATOR_VERSION
) -> tuple[tuple[Point, ...], Fraction]:
    if version == GRID_REVIEW_VERSION:
        return _review_model(family_id, seed)
    if version == GRID_EXAM_VERSION:
        return _exam_model(family_id, seed)
    points: tuple[Point, ...]
    rng = random.Random(seed)
    x, y = rng.randint(2, 3), rng.randint(2, 3)
    if family_id == FAMILIES[0]:
        base = rng.choice((4, 6, 8, 10, 12, 14))
        offset, height = rng.randint(1, base - 1), rng.randint(3, 11)
        return ((x, y), (x + offset, y + height), (x + base, y)), Fraction(base, 2)
    if family_id == FAMILIES[1]:
        lower = rng.randint(6, 12)
        upper = rng.randint(2, lower - 2)
        offset, height = rng.randint(1, lower - upper - 1), rng.randint(3, 8)
        points = (
            (x, y),
            (x + offset, y + height),
            (x + offset + upper, y + height),
            (x + lower, y),
        )
        return points, Fraction(lower + upper, 2)
    if version == PRACTICE_GENERATOR_VERSION and family_id == OBLIQUE_FAMILY:
        width, height = rng.randint(6, 14), rng.randint(5, 12)
        left = rng.randint((width + 2) // 3, 2 * width // 3)
        rise = rng.randint(1, height // 3)
        x, y = rng.randint(2, 17 - width), rng.randint(2, 17 - height)
        points = ((x, y), (x + left, y + height), (x + width, y + rise))
        _, _, parts = _oblique_triangle_parts(points)
        return points, Fraction(width * height) - Fraction(sum(parts), 2)
    if version == GENERATOR_VERSION_V2 and family_id in NEW_FAMILIES:
        if family_id == oge18_disks.FAMILY:
            r, k = rng.choice(((1, 1), (1, 2), (2, 2), (2, 3), (3, 3)))
            cx, cy = x + r, y + r
            dx, dy = cx + r + k + 1, cy + k + 1
            return ((cx, cy), (cx + r, cy), (dx, dy), (dx + k, dy + k)), Fraction(2 * k * k, r * r)
        if family_id == "OGE18-A06":
            w, h = rng.randint(3, 11), rng.randint(3, 10)
            u, v = rng.randint(1, w - 1), rng.randint(1, h - 1)
            points = ((x, y), (x + u, y), (x + w, y + v), (x, y + h))
            return points, w * h - Fraction((w - u) * v + w * (h - v), 2)
        if family_id == "OGE18-A07":
            spine, low, high, gap = (rng.randint(1, 4) for _ in range(4))
            bottom, top = rng.sample(range(1, 7), 2)
            mid, h = low + gap, low + gap + high
            points = (
                (x, y),
                (x + spine + bottom, y),
                (x + spine + bottom, y + low),
                (x + spine, y + low),
                (x + spine, y + mid),
                (x + spine + top, y + mid),
                (x + spine + top, y + h),
                (x, y + h),
            )
            return points, Fraction(spine * h + bottom * low + top * high)

        if family_id == "OGE18-D05":
            triples = ((3, 4, 5), (5, 12, 13), (8, 15, 17))
            dx, dy, _ = rng.choice(triples)
            if rng.randrange(2):
                dx, dy = dy, dx
            if rng.randrange(2):
                dx = -dx
            if rng.randrange(2):
                dy = -dy
            x = rng.randint(2 + max(0, -dx), 17 - max(0, dx))
            y = rng.randint(2 + max(0, -dy), 17 - max(0, dy))
            return ((x, y), (x + dx, y + dy)), Fraction(isqrt(dx * dx + dy * dy))
        if family_id == "OGE18-H01":
            w, h, hyp = rng.choice(((3, 4, 5), (5, 12, 13), (6, 8, 10), (8, 15, 17), (9, 12, 15)))
            if rng.randrange(2):
                w, h = h, w
            x, y = rng.randint(2, 17 - w), rng.randint(2, 17 - h)
            return ((x, y), (x, y + h), (x + w, y + h)), Fraction(hyp, 2)
        if family_id == "OGE18-L02":
            w, h = rng.randint(3, 9), rng.randint(3, 9)
            while w == h:
                h = rng.randint(3, 9)
            x, y = rng.randint(2, 17 - w), rng.randint(2, 17 - h)
            return ((x, y), (x, y + h), (x + w, y + h)), Fraction(max(w, h))
        if family_id == "OGE18-A01":
            lower, h = rng.randint(6, 12), rng.randint(3, 8)
            upper = rng.randint(2, min(5, lower - 2))
            shift = rng.randint(1, lower - upper - 1)
            x, y = rng.randint(2, 17 - lower), rng.randint(2, 17 - h)
            points = ((x, y), (x + shift, y + h), (x + shift + upper, y + h), (x + lower, y))
            return points, answer_family(family_id, points)
        if family_id == "OGE18-A03":
            base = rng.randint(5, 12)
            height = rng.randint(2, min(8, 2 * (base // 2)))
            shifts = tuple(
                shift for shift in range(1, base) if 2 * min(shift, base - shift) >= height
            )
            shift = rng.choice(shifts)
            x, y = rng.randint(2, 17 - base), rng.randint(2, 17 - height)
            points = ((x, y), (x + shift, y + height), (x + base, y))
            return points, answer_family(family_id, points)
        if family_id == "OGE18-A04":
            base = rng.randint(5, 9)
            dx = rng.choice((-3, -2, -1, 1, 2, 3))
            height = rng.randint(3, 7)
            x = rng.randint(2 - min(dx, 0), 17 - base - max(0, dx))
            y = rng.randint(2, 17 - height)
            points = ((x, y), (x + base, y), (x + base + dx, y + height), (x + dx, y + height))
            return points, answer_family(family_id, points)
        if family_id in {"OGE18-A05", "OGE18-L01"}:
            p = rng.randint(2, 5)
            q = rng.choice(tuple(v for v in range(2, 6) if v != p))
            cx, cy = rng.randint(7, 12), rng.randint(7, 12)
            points = ((cx - p, cy), (cx, cy + q), (cx + p, cy), (cx, cy - q))
            if family_id == "OGE18-L01":
                return points, Fraction(2 * max(p, q))
            return points, answer_family(family_id, points)
    raise ValueError("Unknown family")


def generate(
    family_id: str,
    seed: int,
    generator_version: str = GENERATOR_VERSION,
    *,
    renderer_version: str | None = None,
) -> Oge18Problem:
    practice = generator_version == PRACTICE_GENERATOR_VERSION and family_id == OBLIQUE_FAMILY
    review = generator_version == GRID_REVIEW_VERSION and family_id in GRID_REVIEW_FAMILIES
    final = family_id in _GRID_VERSIONS.get(generator_version, ())
    if not (practice or final) and generator_version not in (
        GENERATOR_VERSION, GENERATOR_VERSION_V2,
    ):
        raise ValueError("Unknown generator version")
    if family_id in NEW_FAMILIES and not (
        generator_version == GENERATOR_VERSION_V2 or practice or final
    ):
        raise ValueError("New families require generator version 2")
    if family_id in FAMILIES and generator_version != GENERATOR_VERSION:
        raise ValueError("Legacy families require their original generator version")
    if type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError("Seed must be an unsigned signed-bigint-compatible integer")
    points, result = _model_for_seed(family_id, seed, generator_version)
    oracle = (
        final_grid_answer(family_id, points, expanded=review) if final else
        answer(points) if family_id in FAMILIES
        else answer_family(family_id, points, oblique=practice)
    )
    if oracle != result:
        raise ValueError("Coordinate oracle mismatch")
    legacy_renderer = RENDERER_VERSION if family_id in FAMILIES else VERSION_V2
    if final or practice or family_id in (*POLYGON_FAMILIES, oge18_disks.FAMILY):
        legacy_renderer = VERSION_V3
    dense = review and family_id in {"OGE18-D05", "OGE18-H01"}
    supported_renderers = {VERSION_V4} if dense else {legacy_renderer, VERSION_V3}
    selected_renderer = renderer_version or (VERSION_V4 if dense else legacy_renderer)
    if selected_renderer not in supported_renderers:
        raise ValueError("Unsupported renderer version for family")
    if selected_renderer in {VERSION_V3, VERSION_V4}:
        png = render_compact(family_id, points, dense=dense)
    else:
        png = (
            render(points, family_id == FAMILIES[0])
            if family_id in FAMILIES
            else render_family(family_id, points)
        )
    hints, solution = (
        _review_teaching(family_id, points, result) if review
        else _exam_teaching(family_id, points, result) if final
        else _oblique_teaching(points, result) if practice
        else teaching(family_id, points)
    )
    source = _exam_source(family_id, points, generator_version) if final else SOURCES[family_id]
    snapshot = {
        "problem_id": str(uuid5(NAMESPACE_URL, f"{family_id}:{seed}:{generator_version}")),
        "family_id": family_id,
        "seed": seed,
        "generator_version": generator_version,
        "renderer_version": selected_renderer,
        "points": [list(p) for p in points],
        "grid": _grid_metadata(family_id, generator_version),
        "condition": CONDITIONS[family_id],
        "correct_answer": POLICY.format(result).replace(",", ".") if review else decimal(result),
        "answer_policy_id": POLICY.policy_id,
        "answer_policy_version": POLICY.version,
        "provenance": {"kind": "authored_practice"} if practice else {
            "task_id": source,
            "url": source_url(source),
            "kind": "generated_analogue",
        },
        "hints": hints,
        "solution": solution,
        "fingerprint": fingerprint(family_id, points),
        "attempt_index": 0,
        "png_base64": base64.b64encode(png).decode(),
        "image_sha256": hashlib.sha256(png).hexdigest(),
    }
    if final or family_id in NEW_FAMILIES:
        snapshot["geometry_model"] = "oge18-grid-model-2"
        snapshot["learner_content_version"] = LEARNER_CONTENT_VERSION
    # The generator already checked coordinates against its independent oracle.
    # Full snapshot validation belongs at persistence and restore boundaries.
    return _pack(snapshot)


def from_snapshot(snapshot: dict[str, Any], *, audit_pixels: bool = True) -> Oge18Problem:
    try:
        if len(json.dumps(snapshot)) > 250_000:
            raise ValueError("Snapshot too large")
        family = snapshot["family_id"]
        is_legacy = family in FAMILIES
        practice = (
            family == OBLIQUE_FAMILY and snapshot["generator_version"] == PRACTICE_GENERATOR_VERSION
        )
        saved_version = snapshot["generator_version"]
        final = family in _GRID_VERSIONS.get(saved_version, ())
        review = final and saved_version == GRID_REVIEW_VERSION
        expected_gv = GENERATOR_VERSION if is_legacy else GENERATOR_VERSION_V2
        if final:
            expected_gv = saved_version
        if practice:
            expected_gv = PRACTICE_GENERATOR_VERSION
        legacy_renderer = RENDERER_VERSION if is_legacy else VERSION_V2
        if final or practice or family in (*POLYGON_FAMILIES, oge18_disks.FAMILY):
            legacy_renderer = VERSION_V3
        content_version = 1 if is_legacy else snapshot.get("learner_content_version", 1)
        needs_current_content = (
            final or practice
            or family in {"OGE18-L01", "OGE18-H01", *POLYGON_FAMILIES, oge18_disks.FAMILY}
        )
        if needs_current_content and content_version != LEARNER_CONTENT_VERSION:
            raise ValueError("Unknown learner content version")
        if content_version not in (1, LEARNER_CONTENT_VERSION):
            raise ValueError("Unknown learner content version")
        dense = review and family in {"OGE18-D05", "OGE18-H01"}
        supported_renderers = {VERSION_V4} if dense else {legacy_renderer, VERSION_V3}
        if (
            family not in (*ENABLED_FAMILIES, *GRID_EXAM_ONLY)
            or (family in GRID_EXAM_ONLY and not final)
            or snapshot["generator_version"] != expected_gv
            or snapshot["renderer_version"] not in supported_renderers
        ):
            raise ValueError("Unknown snapshot version")
        seed = snapshot["seed"]
        if type(seed) is not int or not 0 <= seed < 2**63:
            raise ValueError("Invalid seed")
        identity = str(uuid5(NAMESPACE_URL, f"{family}:{seed}:{expected_gv}"))
        if snapshot["problem_id"] != identity:
            raise ValueError("Invalid identity")
        raw_points = snapshot["points"]
        if not isinstance(raw_points, list) or any(len(p) != 2 for p in raw_points):
            raise ValueError("Invalid points")
        points = tuple((p[0], p[1]) for p in raw_points)
        if not final and len(points) != (
            8
            if family == "OGE18-A07"
            else 3
            if family == FAMILIES[0]
            else 4
            if family == FAMILIES[1]
            else 2
            if family == "OGE18-D05"
            else 3
            if family in {"OGE18-L02", "OGE18-A03", "OGE18-H01"}
            else 4
        ):
            raise ValueError("Wrong vertex count")
        expected_points, expected_result = _model_for_seed(family, seed, expected_gv)
        if points != expected_points:
            raise ValueError("Coordinates do not match family seed and generator version")
        result = (
            final_grid_answer(family, points, expanded=review) if final else
            answer(points) if is_legacy else answer_family(family, points, oblique=practice)
        )
        if result != expected_result:
            raise ValueError("Seed-derived answer mismatch")
        hints, solution = (
            _review_teaching(family, points, result) if review
            else _exam_teaching(family, points, result) if final
            else _oblique_teaching(points, result) if practice
            else _teaching_v1(family, points) if content_version == 1
            else teaching(family, points)
        )
        conditions = CONDITIONS if content_version == LEARNER_CONTENT_VERSION else CONDITIONS_V1
        if (
            snapshot["condition"] != conditions[family]
            or snapshot["hints"] != hints
            or snapshot["solution"] != solution
            or snapshot["correct_answer"] != decimal(result)
            or snapshot["fingerprint"] != fingerprint(family, points)
            or snapshot["answer_policy_id"] != POLICY.policy_id
            or snapshot["answer_policy_version"] != POLICY.version
            or snapshot["attempt_index"] != 0
            or snapshot["grid"] != _grid_metadata(family, expected_gv)
            or (not is_legacy and snapshot["geometry_model"] != "oge18-grid-model-2")
        ):
            raise ValueError("Corrupted mathematical snapshot")
        source = (
            _exam_source(family, points, expected_gv) if final else
            SOURCES[family] if content_version == LEARNER_CONTENT_VERSION else SOURCES_V1[family]
        )
        provenance = {"kind": "authored_practice"} if practice else {
            "task_id": source,
            "url": source_url(source),
            "kind": "generated_analogue",
        }
        if snapshot["provenance"] != provenance:
            raise ValueError("Invalid provenance")
        png = base64.b64decode(snapshot["png_base64"], validate=True)
        if len(png) > 150_000 or hashlib.sha256(png).hexdigest() != snapshot["image_sha256"]:
            raise ValueError("Invalid PNG hash or size")
        renderer_version = snapshot["renderer_version"]
        if audit_pixels:
            if renderer_version in {VERSION_V3, VERSION_V4}:
                audit_compact_family(png, family, points, dense=dense)
            elif is_legacy:
                audit(png, points, family == FAMILIES[0])
            else:
                audit_family(png, family, points)
        else:
            expected_png = (
                render_compact(family, points, dense=dense)
                if renderer_version in {VERSION_V3, VERSION_V4}
                else render(points, family == FAMILIES[0])
                if is_legacy
                else render_family(family, points)
            )
            if png != expected_png:
                raise ValueError("PNG does not match versioned renderer")
        return _pack(snapshot)
    except (KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Corrupted snapshot") from exc
