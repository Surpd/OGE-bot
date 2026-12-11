"""Independent exact coordinate oracle, with no generator imports."""

from fractions import Fraction
from math import isqrt

Point = tuple[int, int]
_EXPANDED_GRID_COORDINATE = 26


def answer(points: tuple[Point, ...]) -> Fraction:
    if len(points) not in (3, 4):
        raise ValueError("Wrong polygon")
    if any(type(v) is not int or not 2 <= v <= 17 for p in points for v in p):
        raise ValueError("Non-grid or unsafe vertex")
    edges = [
        (b[0] - a[0], b[1] - a[1]) for a, b in zip(points, (*points[1:], points[0]), strict=True)
    ]
    turns = [u[0] * v[1] - u[1] * v[0] for u, v in zip(edges, (*edges[1:], edges[0]), strict=True)]
    if not (all(t > 0 for t in turns) or all(t < 0 for t in turns)):
        raise ValueError("Nonconvex or intersecting polygon")
    area2 = abs(
        sum(
            a[0] * b[1] - a[1] * b[0] for a, b in zip(points, (*points[1:], points[0]), strict=True)
        )
    )
    if area2 <= 0:
        raise ValueError("Degenerate polygon")
    a, b, c = points[:3]
    if len(points) == 3:
        if a[1] != c[1] or not a[0] < b[0] < c[0] or not 3 <= b[1] - a[1] <= 11:
            raise ValueError("Unsupported triangle")
        base = c[0] - a[0]
        if base not in (4, 6, 8, 10, 12, 14):
            raise ValueError("Unsupported base")
        ends = (a, c)
        mid1 = tuple(Fraction(x + y, 2) for x, y in zip(a, b, strict=True))
        mid2 = tuple(Fraction(x + y, 2) for x, y in zip(b, c, strict=True))
        expected = Fraction(base, 2)
    else:
        d = points[3]
        lower, upper = d[0] - a[0], c[0] - b[0]
        if (
            a[1] != d[1]
            or b[1] != c[1]
            or not 6 <= lower <= 12
            or not 2 <= upper <= lower - 2
            or not a[0] < b[0] < c[0] < d[0]
            or not 3 <= b[1] - a[1] <= 8
        ):
            raise ValueError("Unsupported trapezoid")
        ends = (a, d)
        mid1 = tuple(Fraction(x + y, 2) for x, y in zip(a, b, strict=True))
        mid2 = tuple(Fraction(x + y, 2) for x, y in zip(c, d, strict=True))
        expected = Fraction(lower + upper, 2)
    dx, dy = mid2[0] - mid1[0], mid2[1] - mid1[1]
    base_dx, base_dy = ends[1][0] - ends[0][0], ends[1][1] - ends[0][1]
    if dx * base_dy != dy * base_dx or dx * dx + dy * dy != expected * expected:
        raise ValueError("Midpoint oracle mismatch")
    return expected


def _circle_ratio(points: tuple[Point, ...], *, expanded: bool) -> Fraction:
    a, b, c, d = points
    bounds = _EXPANDED_GRID_COORDINATE if expanded else 17
    if any(type(v) is not int or not 2 <= v <= bounds for p in points for v in p):
        raise ValueError("Invalid grid radius")
    if expanded:
        if a[1] != b[1] and c[1] != d[1]:
            raise ValueError("At least one circle must have a radius along the grid")
    elif not (a[1] == b[1] and b[0] > a[0] and d[0] - c[0] == d[1] - c[1] > 0):
        raise ValueError("Circle radii do not follow the source construction")
    small = sum((x - y) ** 2 for x, y in zip(a, b, strict=True))
    large = sum((x - y) ** 2 for x, y in zip(c, d, strict=True))
    distance = sum((x - y) ** 2 for x, y in zip(a, c, strict=True))
    gap = distance - small - large
    if not 0 < small < large or gap <= 0 or gap**2 <= 4 * small * large:
        raise ValueError("Disks must have different areas and be disjoint")
    return Fraction(large, small)


def answer_family(
    family: str, points: tuple[Point, ...], *, oblique: bool = False, expanded: bool = False,
) -> Fraction:
    """Independent integer-coordinate oracle for audited grid structures."""
    if family == "OGE18-C01":
        return _circle_ratio(points, expanded=expanded)
    bounds = _EXPANDED_GRID_COORDINATE if expanded else 17
    if family == "OGE18-D05":
        if len(points) != 2 or points[0] == points[1]:
            raise ValueError("Distance requires two distinct points")
        if any(
            type(value) is not int or not 2 <= value <= bounds
            for point in points for value in point
        ):
            raise ValueError("Point outside grid bounds")
        square = sum((a - b) ** 2 for a, b in zip(points[0], points[1], strict=True))
        root = isqrt(square)
        if root * root != square:
            raise ValueError("Distance is not an exact integer")
        return Fraction(root)
    if family in {"OGE18-L02", "OGE18-H01"}:
        if len(points) != 3:
            raise ValueError("Right triangle requires three vertices")
        if any(type(v) is not int or not 2 <= v <= bounds for point in points for v in point):
            raise ValueError("Vertex outside grid bounds")
        for i in range(3):
            vertex, a, c = points[i], points[(i + 1) % 3], points[(i + 2) % 3]
            u = (a[0] - vertex[0], a[1] - vertex[1])
            v = (c[0] - vertex[0], c[1] - vertex[1])
            if u[0] * v[0] + u[1] * v[1] == 0:
                aa, bb = u[0] ** 2 + u[1] ** 2, v[0] ** 2 + v[1] ** 2
                hyp = (a[0] - c[0]) ** 2 + (a[1] - c[1]) ** 2
                if family == "OGE18-H01":
                    # Twice the vector from the right vertex to the midpoint.
                    mx, my = u[0] + v[0], u[1] + v[1]
                    square = mx * mx + my * my
                    if not aa or not bb or square != hyp or isqrt(square) ** 2 != square:
                        raise ValueError("Invalid median to hypotenuse")
                    return Fraction(isqrt(square), 2)
                if aa != bb and isqrt(aa) ** 2 == aa and isqrt(bb) ** 2 == bb and hyp == aa + bb:
                    return Fraction(max(isqrt(aa), isqrt(bb)))
        raise ValueError("No unique larger perpendicular integer leg")
    if family in {"OGE18-A06", "OGE18-A07"}:
        if any(type(v) is not int or not 2 <= v <= 17 for p in points for v in p):
            raise ValueError("Off-grid polygon")
        if family == "OGE18-A06":
            a, b, c, d = points
            valid = a[0] == d[0] < b[0] < c[0] and a[1] == b[1] < c[1] < d[1]
        else:
            a, b, c, d, e, f, g, h = points
            valid = (
                a[0] == h[0] < d[0] == e[0] < min(b[0], f[0])
                and a[1] == b[1] < c[1] == d[1] < e[1] == f[1] < g[1] == h[1]
                and b[0] == c[0]
                and f[0] == g[0]
            )
        if not valid:
            raise ValueError("Polygon topology inconsistent with the source structure")
        polygon_edges = zip(points, (*points[1:], points[0]), strict=True)
        return Fraction(abs(sum(x * v - y * u for (x, y), (u, v) in polygon_edges)), 2)
    if family not in {"OGE18-L01", "OGE18-A01", "OGE18-A03", "OGE18-A04", "OGE18-A05"}:
        raise ValueError("Unknown family")
    if len(points) != (3 if family == "OGE18-A03" else 4):
        raise ValueError("Wrong polygon vertex count")
    if any(type(v) is not int or not 2 <= v <= 17 for point in points for v in point):
        raise ValueError("Vertex outside grid bounds")
    edges = [
        (b[0] - a[0], b[1] - a[1]) for a, b in zip(points, (*points[1:], points[0]), strict=True)
    ]
    turns = [u[0] * v[1] - u[1] * v[0] for u, v in zip(edges, (*edges[1:], edges[0]), strict=True)]
    if not (all(turn > 0 for turn in turns) or all(turn < 0 for turn in turns)):
        raise ValueError("Polygon must be strictly convex and correctly ordered")
    area2 = abs(
        sum(
            a[0] * b[1] - a[1] * b[0] for a, b in zip(points, (*points[1:], points[0]), strict=True)
        )
    )
    if area2 == 0:
        raise ValueError("Degenerate polygon")
    if family == "OGE18-A03":
        a, b, c = points
        horizontal = a[1] == c[1] and min(a[0], c[0]) < b[0] < max(a[0], c[0])
        if oblique:
            if len({v[0] for v in points}) != 3 or len({v[1] for v in points}) != 3:
                raise ValueError("Oblique triangle must have no grid-aligned side")
        elif not horizontal or 2 * min(abs(b[0] - a[0]), abs(c[0] - b[0])) < abs(b[1] - a[1]):
            raise ValueError("Triangle angle is below readable-model threshold")
        cross = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
        if cross != area2:
            raise ValueError("Triangle determinant and shoelace disagree")
        return Fraction(area2, 2)
    a, b, c, d = points
    if family == "OGE18-A01":
        if not (a[1] == d[1] and b[1] == c[1] and a[1] != b[1]):
            raise ValueError("Invalid trapezoid bases")
        lower, upper = d[0] - a[0], c[0] - b[0]
        if lower <= 0 or upper <= 0:
            raise ValueError("Invalid base lengths")
        expected = Fraction((lower + upper) * abs(a[1] - b[1]), 2)
        if expected != Fraction(area2, 2):
            raise ValueError("Trapezoid formula and shoelace disagree")
        return expected
    if family == "OGE18-A04":
        if (a[0] + c[0], a[1] + c[1]) != (b[0] + d[0], b[1] + d[1]):
            raise ValueError("Not a parallelogram")
        cross = abs((b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0]))
        if 2 * cross != area2:
            raise ValueError("Parallelogram cross product and shoelace disagree")
        return Fraction(area2, 2)
    sides = [
        (points[(i + 1) % 4][0] - points[i][0]) ** 2 + (points[(i + 1) % 4][1] - points[i][1]) ** 2
        for i in range(4)
    ]
    if len(set(sides)) != 1:
        raise ValueError("Not a rhombus")
    u = (c[0] - a[0], c[1] - a[1])
    v = (d[0] - b[0], d[1] - b[1])
    if (a[0] + c[0], a[1] + c[1]) != (b[0] + d[0], b[1] + d[1]):
        raise ValueError("Rhombus diagonals do not bisect each other")
    if u[0] * v[0] + u[1] * v[1] != 0:
        raise ValueError("Rhombus diagonals are not perpendicular")
    diagonal_product = (u[0] ** 2 + u[1] ** 2) * (v[0] ** 2 + v[1] ** 2)
    if family == "OGE18-L01":
        first, second = sum(k * k for k in u), sum(k * k for k in v)
        largest = max(first, second)
        if first == second or isqrt(largest) ** 2 != largest:
            raise ValueError("No unique integer longer diagonal")
        return Fraction(isqrt(largest))
    if diagonal_product != area2**2:
        raise ValueError("Rhombus diagonal formula and shoelace disagree")
    return Fraction(area2, 2)


def final_grid_answer(
    family: str, points: tuple[Point, ...], *, expanded: bool = False,
) -> Fraction:
    """Recover exact results from the same labelled coordinates the renderer receives."""
    if expanded and family in {"OGE18-D05", "OGE18-H01", "OGE18-L01", "OGE18-C01"}:
        return answer_family(family, points, expanded=True)
    if any(type(n) is not int or not 2 <= n <= 17 for point in points for n in point):
        raise ValueError("Unsafe grid coordinate")
    if len(points) != len(set(points)):
        raise ValueError("Coincident vertices")
    if family == "OGE18-D06":
        a, b, c = points
        dx, dy = c[0] - b[0], c[1] - b[1]
        square = dx * dx + dy * dy
        root = isqrt(square)
        cross = abs(dx * (a[1] - b[1]) - dy * (a[0] - b[0]))
        if not cross or root * root != square:
            raise ValueError("Expected distinct point and exact base length")
        return Fraction(cross, root)
    if family in {"OGE18-A01", "OGE18-A04"}:
        end = points[-1] if family == "OGE18-A01" else points[1]
        if points[0][0] == end[0]:
            points = tuple((y, x) for x, y in points)
        return answer_family(family, points)
    if family == "OGE18-A05":
        return answer_family(family, points)
    if family == "OGE18-A03":
        a, b, c = points
        cross = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
        if not cross:
            raise ValueError("Degenerate triangle")
        return Fraction(cross, 2)
    if family != "OGE18-H02":
        raise ValueError("Unsupported grid exam model")
    edges = [(
        b[0] - a[0], b[1] - a[1],
    ) for a, b in zip(points, (*points[1:], points[0]), strict=True)]
    turns = [a * d - b * c for (a, b), (c, d) in zip(edges, (*edges[1:], edges[0]), strict=True)]
    if not (all(v > 0 for v in turns) or all(v < 0 for v in turns)):
        raise ValueError("Expected a strictly convex polygon")
    area2 = abs(sum(x * v - y * u for (x, y), (u, v) in zip(
        points, (*points[1:], points[0]), strict=True,
    )))
    u, v, w, z = edges
    if u != (-w[0], -w[1]) or v != (-z[0], -z[1]):
        raise ValueError("Expected opposite parallel sides")
    sides = sorted(x * x + y * y for x, y in (u, v))
    root = isqrt(sides[0])
    if sides[0] == sides[1] or root * root != sides[0]:
        raise ValueError("Shorter side must be uniquely measurable")
    return Fraction(area2, 2 * root)
