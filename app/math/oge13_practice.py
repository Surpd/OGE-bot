"""Versioned author-written practice for OGE 13, with an independent rendered-text audit."""

from __future__ import annotations

import ast
import hashlib
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import gcd, isqrt
from typing import cast
from uuid import NAMESPACE_URL, uuid5

from app.math.inequalities import (
    EXAM_BANK_REFERENCES,
    EXAM_BANK_VERSION,
    EXAM_DIFFERENCE_HINT_REFERENCES,
    EXAM_DIFFERENCE_HINT_VERSION,
    EXAM_PRACTICE_REFERENCES,
    EXAM_VERSIONS,
    LINEAR_VARIATION_REFERENCES,
    LINEAR_VARIATION_VERSION,
    NO_SOLUTIONS_TEXT,
    POLICY,
    PRACTICE_GENERATOR_VERSION,
    InequalityProblem,
    Interval,
    IntervalSet,
    _display,
    _format_ax_plus_b,
    _intersect,
    _is_canonical_interval_set,
    _snapshot_interval_set,
    _svg,
    exam_practice_layout,
    format_set,
)

RELATIONS = ("<", "<=", ">", ">=")
REVERSE = "OGE13-Q05"
DISJOINT = "OGE13-S04"
REVERSE_PROMPT = "Какое неравенство имеет множество решений, изображённое на рисунке?"
EXAM_REVERSE_PROMPT = "Укажите неравенство, решение которого изображено на рисунке."
REVERSED = dict(zip(RELATIONS, (">", ">=", "<", "<="), strict=True))
Polynomial = tuple[Fraction, Fraction, Fraction]


@dataclass(frozen=True)
class Quadratic:
    left: str
    right: str
    relation: str
    leading: int
    roots: tuple[Fraction, ...]
    structure: str

    @property
    def text(self) -> str:
        return f"{self.left} {self.relation} {self.right}"


def _poly_text(a: int, b: int, c: int) -> str:
    pieces: list[str] = []
    for coefficient, variable in ((a, "x²"), (b, "x"), (c, "")):
        if not coefficient:
            continue
        magnitude = "" if variable and abs(coefficient) == 1 else str(abs(coefficient))
        term = magnitude + variable
        if not pieces:
            pieces.append(("-" if coefficient < 0 else "") + term)
        else:
            pieces.append((" - " if coefficient < 0 else " + ") + term)
    return "".join(pieces) or "0"


def _quadratic(family: str, rng: random.Random) -> Quadratic:
    relation = rng.choice(RELATIONS)
    leading = rng.choice((-3, -2, -1, 1, 2, 3))
    nonzero = tuple(i for i in range(-10, 11) if i)
    first = rng.choice(nonzero)
    second = rng.choice(tuple(i for i in nonzero if i not in (first, -first)))
    r, s = sorted(map(Fraction, (first, second)))
    structure = "expanded"
    right = "0"
    if family in {"Q01", "Q02", "Q03"}:
        denominator = rng.choice((1, 1, 2, 4))
        numerator = rng.choice(
            tuple(
                n
                for n in range(-12 * denominator, 12 * denominator + 1)
                if n and gcd(n, denominator) == 1
            )
        )
        r, s = sorted((Fraction(), Fraction(numerator, denominator)))
        leading = rng.choice((-2, -1, 1, 2)) * denominator
        structure = "common_factor"
    elif family == "Q06":
        radius = Fraction(rng.randint(1, 24), 2)
        r, s = -radius, radius
        if radius.denominator == 2:
            leading = rng.choice((-4, 4))
        left = _poly_text(leading, 0, 0)
        right = str(leading * radius**2)
        return Quadratic(
            left, right, relation, leading, (Fraction(r), Fraction(s)), "difference_of_squares"
        )
    elif family == "Q09":
        vertex = rng.choice(nonzero)
        r = Fraction(vertex)
        if rng.choice((True, False)):
            # Shift the vertex strictly above/below the axis in its opening direction.
            b = -2 * leading * vertex
            c = leading * vertex**2 + (1 if leading > 0 else -1) * rng.randint(1, 9)
            return Quadratic(
                _poly_text(leading, b, c), right, relation, leading, (), "negative_discriminant"
            )
        s = r
        structure = "double_root"
    elif family == "Q07":
        leading = rng.choice((-1, 1))
        structure = "monic_up_to_sign"
    elif family == "Q08":
        # At least one half-integer root keeps the polynomial primitive after expansion.
        r = Fraction(rng.choice(nonzero))
        denominator = rng.choice((2, 4))
        s = Fraction(rng.choice(tuple(range(-15, 16, 2))), denominator)
        leading = rng.choice((-denominator, denominator))
        structure = "nonmonic"
    elif family == "Q04":
        # Generate primitive linear factors with compatible numerators.
        a, c = rng.choice(((1, 1), (2, 1), (1, 2), (2, 2)))
        b = rng.choice(tuple(i for i in nonzero if gcd(i, a) == 1))
        d = rng.choice(
            tuple(i for i in nonzero if gcd(i, c) == 1 and Fraction(i, c) != Fraction(b, a))
        )
        sign = rng.choice((-1, 1))
        left = f"{'-' if sign < 0 else ''}({_poly_text(0, a, b)})({_poly_text(0, c, d)})"
        roots = tuple(sorted((Fraction(-b, a), Fraction(-d, c))))
        return Quadratic(left, right, relation, sign * a * c, roots, "linear_factors")
    elif family == "Q10":
        shift = rng.choice(nonzero)
        b = int(-leading * (r + s))
        c = int(leading * r * s)
        transfer = rng.choice((-4, -2, -1, 1, 2, 4))
        left = _poly_text(leading, b + transfer, c + shift)
        right = _poly_text(0, transfer, shift)
        return Quadratic(left, right, relation, leading, (Fraction(r), Fraction(s)), "move_terms")
    b = int(-leading * (r + s))
    c = int(leading * r * s)
    return Quadratic(
        _poly_text(leading, b, c),
        right,
        relation,
        leading,
        tuple(sorted({Fraction(r), Fraction(s)})),
        structure,
    )


def _exam_quadratic(family: str, rng: random.Random) -> Quadratic:
    if family == "Q04":
        return _quadratic(family, rng)

    relation = rng.choice(RELATIONS)
    roots: tuple[Fraction, ...]
    if family == "Q06":
        radius = rng.choice(_EXAM_RADII)
        leading = radius.denominator**2
        constant = radius.numerator**2
        if rng.choice((False, True)):
            left, right = _poly_text(leading, 0, -constant), "0"
        else:
            left, right = _poly_text(leading, 0, 0), str(constant)
        roots = (-radius, radius)
        structure = "exam_difference_of_squares"
    else:
        denominator = rng.choice((1, 1, 2, 3, 4))
        numerator = rng.choice(tuple(n for n in range(1, 13) if gcd(n, denominator) == 1))
        root = Fraction(rng.choice((-1, 1)) * numerator, denominator)
        leading = rng.choice((-2, -1, 1, 2)) * denominator
        linear = -int(leading * root)
        left, right = _poly_text(leading, linear, 0), "0"
        if rng.choice((False, True)):
            left = _poly_text(0, linear, 0) + (" + " if leading > 0 else " - ")
            left += _poly_text(abs(leading), 0, 0)
        roots = tuple(sorted((Fraction(), root)))
        structure = "common_factor"
    if rng.choice((False, True)):
        left, right = right, left
        relation = REVERSED[relation]
        leading = -leading
    return Quadratic(left, right, relation, leading, roots, structure)


_EXAM_RADII = tuple(
    Fraction(numerator, denominator)
    for denominator in (1, 2, 3, 4, 5, 6, 7, 8, 9)
    for numerator in range(1, 13)
    if gcd(numerator, denominator) == 1
)


def _exam_reverse(rng: random.Random) -> tuple[Quadratic, list[Quadratic]]:
    radius = rng.randint(1, 16)
    root = rng.choice((-radius, radius))
    common = Quadratic(
        _poly_text(1, -root, 0), "0", "<", 1, tuple(sorted((Fraction(), Fraction(root)))),
        "common_factor",
    )
    symmetric = Quadratic(
        _poly_text(1, 0, -radius**2), "0", "<", 1, (Fraction(-radius), Fraction(radius)),
        "exam_difference_of_squares",
    )
    positive = Quadratic(
        _poly_text(1, 0, radius**2), "0", "<", 1, (), "negative_discriminant",
    )
    first, second = rng.choice(((common, symmetric), (symmetric, common), (symmetric, positive)))
    relation = rng.choice(RELATIONS)
    opposite = (">" if relation.startswith("<") else "<") + relation[1:]
    correct = Quadratic(first.left, "0", relation, 1, first.roots, first.structure)
    choices = [
        correct,
        Quadratic(first.left, "0", opposite, 1, first.roots, first.structure),
        Quadratic(second.left, "0", relation, 1, second.roots, second.structure),
        Quadratic(second.left, "0", opposite, 1, second.roots, second.structure),
    ]
    rng.shuffle(choices)
    return correct, choices


def _audit_exam_reverse(texts: list[str], correct: str, structure: str) -> None:
    polynomial, relation = _parse_row(correct)
    a, b, c = polynomial
    radius = abs(b) if b else Fraction(isqrt(int(abs(c))))
    if (
        a != 1 or radius.denominator != 1 or not 1 <= radius <= 16
        or (bool(b) and (c or structure != "common_factor"))
        or (not b and (c != -radius**2 or structure != "exam_difference_of_squares"))
    ):
        raise ValueError("Invalid reference-scoped reverse target")

    rows = tuple(_parse_row(text) for text in texts)
    opposite = (">" if relation.startswith("<") else "<") + relation[1:]
    if {op for _, op in rows} != {relation, opposite}:
        raise ValueError("Reverse choices must preserve boundary strictness")
    alternate = {coefficients for coefficients, _ in rows if coefficients != polynomial}
    if len(alternate) != 1:
        raise ValueError("Reverse choices need two candidate polynomials")
    other_a, other_b, other_c = alternate.pop()
    if other_a != 1 or (
        (bool(b) and (other_b != 0 or other_c != -radius**2))
        or (not b and not (
            (abs(other_b) == radius and other_c == 0)
            or (other_b == 0 and other_c == radius**2)
        ))
    ):
        raise ValueError("Invalid reference-scoped reverse distractor")


def _audit_exam_complexity(condition: str, family: str, structure: str) -> None:
    coefficients, _ = _parse_row(condition)
    a, b, c = coefficients
    roots = _real_roots(coefficients)
    if family == "OGE13-Q06":
        valid = (
            structure == "exam_difference_of_squares" and not b and len(roots) == 2
            and roots[1] in _EXAM_RADII and abs(a) == roots[1].denominator**2
            and abs(c) == roots[1].numerator**2
        )
    elif family == "OGE13-Q04":
        valid = (
            structure == "linear_factors" and len(roots) == 2 and abs(a) <= 4
            and all(abs(root.numerator) <= 10 and root.denominator <= 2 for root in roots)
        )
    else:
        valid = (
            structure == "common_factor" and not c and len(roots) == 2 and 0 in roots
            and 0 < abs(a) <= 8 and 0 < abs(b) <= 24
            and all(abs(root.numerator) <= 12 and root.denominator <= 4 for root in roots)
        )
    if not valid:
        raise ValueError("OGE13 condition exceeds its exam practice bounds")


def _quadratic_set(model: Quadratic) -> IntervalSet:
    outside = (model.relation[0] == ">") == (model.leading > 0)
    closed = model.relation.endswith("=")
    if not model.roots:
        return (Interval(None, None),) if outside else ()
    root = model.roots[0]
    if len(model.roots) == 1:
        if outside:
            if closed:
                return (Interval(None, None),)
            return (Interval(None, root), Interval(root, None))
        return (Interval(root, root, True, True),) if closed else ()
    second = model.roots[1]
    if outside:
        return (Interval(None, root, False, closed), Interval(second, None, closed, False))
    return (Interval(root, second, closed, closed),)


def _ray(root: Fraction, relation: str) -> Interval:
    if relation[0] == "<":
        return Interval(None, root, False, relation.endswith("="))
    return Interval(root, None, relation.endswith("="), False)


def _line(rng: random.Random, root: Fraction, normalized: str, *, parentheses: bool) -> str:
    coefficient = rng.choice((-5, -4, -3, -2, -1, 1, 2, 3, 4, 5))
    relation = REVERSED[normalized] if coefficient < 0 else normalized
    right_coefficient = rng.randint(-4, 4)
    if coefficient + right_coefficient == 0:
        right_coefficient = 0
    left_coefficient = coefficient + right_coefficient
    if parentheses:
        multiplier = rng.choice((-3, -2, 2, 3))
        inner_coefficient = rng.choice((-2, -1, 1, 2))
        inner_constant = Fraction(rng.choice((-4, -3, -2, -1, 1, 2, 3, 4)))
        left = f"{multiplier}({_format_ax_plus_b(inner_coefficient, inner_constant)})"
        right_coefficient = multiplier * inner_coefficient - coefficient
        right_constant = multiplier * inner_constant + coefficient * root
    else:
        left_constant = Fraction(rng.randint(-9, 9))
        left = _format_ax_plus_b(left_coefficient, left_constant)
        right_constant = left_constant + coefficient * root
    right = (
        _format_ax_plus_b(right_coefficient, right_constant)
        if right_coefficient
        else _display(right_constant)
    )
    return f"{left} {relation} {right}"


def _linear_design(
    family: str, rng: random.Random
) -> tuple[str, IntervalSet, tuple[Fraction, ...], str]:
    if family.startswith("L"):
        step = rng.choice(RELATIONS)
        root = Fraction(rng.randint(-48, 48), 4)
        parentheses = family == "L02"
        return (
            _line(rng, root, step, parentheses=parentheses),
            (_ray(root, step),),
            (root,),
            ("expand_parentheses" if parentheses else "move_terms"),
        )
    a = Fraction(rng.randint(-24, 24), 2)
    b = Fraction(rng.choice(tuple(i for i in range(-24, 25) if abs(Fraction(i, 2) - a) >= 1)), 2)
    a, b = sorted((a, b))
    if family == "S02":
        first, second = rng.choice((("<", "<="), (">=", ">"), (">", ">="), ("<=", "<")))
        structure = "parallel_rays"
    elif family == "S03":
        structure = rng.choice(("bounded", "disjoint", "single_point", "open_touch"))
        if structure == "single_point":
            b = a
            first, second = ">=", "<="
        elif structure == "open_touch":
            b = a
            first, second = rng.choice(((">", "<="), (">=", "<"), (">", "<")))
        elif structure == "disjoint":
            first, second = rng.choice(("<", "<=")), rng.choice((">", ">="))
        else:
            first, second = rng.choice((">", ">=")), rng.choice(("<", "<="))
    else:
        structure = "bounded"
        first, second = rng.choice((">", ">=")), rng.choice(("<", "<="))
    rows = [
        _line(rng, a, first, parentheses=rng.choice((True, False))),
        _line(rng, b, second, parentheses=rng.choice((True, False))),
    ]
    rng.shuffle(rows)
    return "\n".join(rows), _intersect(_ray(a, first), _ray(b, second)), (a, b), structure


def _exam_linear(
    family: str, rng: random.Random,
) -> tuple[str, IntervalSet, tuple[Fraction, ...], str]:
    if family == "OGE13-S02":
        relation = rng.choice(("<=", ">="))
        roots = tuple(Fraction(value, 10) for value in rng.sample(range(-40, 41), 2))
        rows = []
        for root in roots:
            slope = rng.randint(1, 4)
            constant = Fraction(rng.randint(-20, 20), 10)
            right = _display(slope * root + constant)
            rows.append(f"{_format_ax_plus_b(slope, constant)} {relation} {right}")
        return (
            "\n".join(rows),
            _intersect(_ray(roots[0], relation), _ray(roots[1], relation)),
            roots,
            "parallel_rays",
        )

    root = Fraction(rng.randint(-32, 32), rng.choice((1, 2, 4)))
    relation = rng.choice(("<", ">")) if family.endswith("L01") else rng.choice(RELATIONS)
    a, b = rng.sample((-4, -3, -2, -1, 1, 2, 3, 4), 2)
    left_constant = Fraction(rng.randint(-8, 8))
    right_constant = left_constant + (a - b) * root
    left = _format_ax_plus_b(a, left_constant)
    right = _format_ax_plus_b(b, right_constant)
    normalized = REVERSED[relation] if a < b else relation
    if rng.choice((False, True)):
        left, right, relation = right, left, REVERSED[relation]
    return f"{left} {relation} {right}", (_ray(root, normalized),), (root,), "move_terms"


def _audit_exam_linear(condition: str, family: str, structure: str) -> None:
    system = family == "OGE13-S02"
    expected_structure = "parallel_rays" if system else "move_terms"
    rows = condition.splitlines()
    if structure != expected_structure or len(rows) != (2 if system else 1):
        raise ValueError("Invalid source-scoped linear inequality shape")
    directions = set()
    for row in rows:
        coefficients, relation = _parse_row(row)
        a, b, c = coefficients
        root = -c / b if b else Fraction()
        if a or not 0 < abs(b) <= 8 or abs(root) > (4 if system else 32):
            raise ValueError("Linear inequality exceeds its manual bounds")
        if root.denominator not in ((1, 2, 5, 10) if system else (1, 2, 4)):
            raise ValueError("Unsupported boundary denominator")
        directions.add(relation if b > 0 else REVERSED[relation])
    if system and (len(directions) != 1 or not next(iter(directions)).endswith("=")):
        raise ValueError("Expected two closed rays in the same direction")


def _exam_disjoint_system(rng: random.Random) -> tuple[str, tuple[IntervalSet, ...]]:
    pair = rng.sample(range(-10, 11), 2)
    left, right = sorted(map(Fraction, pair))
    rays = (_ray(left, "<"), _ray(right, ">"))
    rows = []
    orientation = rng.choice((-1, 1))
    for root, relation, sign in ((left, "<", orientation), (right, ">", -orientation)):
        coefficient = sign * rng.randint(2, 6)
        constant = Fraction(rng.randint(-12, 12))
        symbol = REVERSED[relation] if coefficient < 0 else relation
        rhs = coefficient * root + constant
        rows.append(f"{_format_ax_plus_b(coefficient, constant)} {symbol} {_display(rhs)}")
    rng.shuffle(rows)
    mistaken_merge = rng.choice(((Interval(left, right),), rays))
    return "\n".join(rows), ((), (rays[0],), (rays[1],), mistaken_merge)


def _audit_exam_disjoint(
    condition: str, structure: str, options: tuple[IntervalSet, ...],
) -> None:
    rows = tuple(_parse_row(row) for row in condition.splitlines())
    if structure != "disjoint" or len(rows) != 2:
        raise ValueError("Invalid source-scoped system structure")

    rays = []
    for (a, b, c), relation in rows:
        if a or b.denominator != 1 or not 2 <= abs(b) <= 6 or relation not in {"<", ">"}:
            raise ValueError("Expected bounded linear coefficients and strict comparison")
        root = -c / b
        if root.denominator != 1 or not -10 <= root <= 10:
            raise ValueError("Expected integer bounds within manual limits")
        rays.append(_ray(root, relation if b > 0 else REVERSED[relation]))
    left, right = sorted(rays, key=lambda ray: ray.left is not None)
    if left.right is None or right.left is None or left.right >= right.left:
        raise ValueError("Expected two disjoint opposite rays")
    interval_between = (Interval(left.right, right.left),)
    common = {(), (left,), (right,)}
    if set(options) not in (common | {interval_between}, common | {(left, right)}):
        raise ValueError("Disjoint-system distractors differ from the visible bounds")


def _option_text(option: IntervalSet, family: str, *, exam: bool) -> str:
    if not option and family == DISJOINT:
        return NO_SOLUTIONS_TEXT
    return format_set(option, exact=exam)


def independent_solve(condition: str) -> IntervalSet:
    return _oracle(condition)


def _polynomial(expression: str) -> Polynomial:
    """Parse the visible formula independently from the construction model."""
    expression = expression.replace("²", "**2").replace(",", ".").replace(" ", "")
    if not re.fullmatch(r"[0-9.x()+*\-]+", expression):
        raise ValueError("Unsupported inequality expression")
    expression = re.sub(r"(?<=[0-9x)])(?=[x(])", "*", expression)
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Invalid visible formula") from exc

    def evaluate(node: ast.AST) -> dict[int, Fraction]:
        if isinstance(node, ast.Name) and node.id == "x":
            return {1: Fraction(1)}
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            literal = ast.get_source_segment(expression, node)
            if literal is None:
                raise ValueError("Coefficient is unavailable")
            return {0: Fraction(literal)}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd | ast.USub):
            sign = -1 if isinstance(node.op, ast.USub) else 1
            return {degree: sign * value for degree, value in evaluate(node.operand).items()}
        if isinstance(node, ast.BinOp):
            left = evaluate(node.left)
            if isinstance(node.op, ast.Pow):
                if not isinstance(node.right, ast.Constant) or node.right.value != 2:
                    raise ValueError("Only squares are allowed")
                right = left.copy()
            else:
                right = evaluate(node.right)
            if isinstance(node.op, ast.Add | ast.Sub):
                sign = -1 if isinstance(node.op, ast.Sub) else 1
                for degree, value in right.items():
                    left[degree] = left.get(degree, Fraction()) + sign * value
                return left
            if isinstance(node.op, ast.Mult | ast.Pow):
                result: dict[int, Fraction] = {}
                for power_l, value_l in left.items():
                    for power_r, value_r in right.items():
                        degree = power_l + power_r
                        if degree > 2:
                            raise ValueError("Visible polynomial degree exceeds two")
                        result[degree] = result.get(degree, Fraction()) + value_l * value_r
                return result
        raise ValueError("Unsupported visible expression")

    coefficients = evaluate(tree.body)
    return (
        coefficients.get(2, Fraction()),
        coefficients.get(1, Fraction()),
        coefficients.get(0, Fraction()),
    )


def _parse_row(row: str) -> tuple[Polynomial, str]:
    parts = re.split(r"(<=|>=|<|>)", row)
    if len(parts) != 3:
        raise ValueError("Expected one visible comparison")
    left, relation, right = parts
    a, b, c = _polynomial(left)
    p, q, r = _polynomial(right)
    return (a - p, b - q, c - r), relation


def _real_roots(polynomial: Polynomial) -> tuple[Fraction, ...]:
    a, b, c = polynomial
    if not a:
        if not b:
            raise ValueError("Degenerate inequality condition")
        return (-c / b,)
    discriminant = b**2 - 4 * a * c
    if discriminant < 0:
        return ()
    numerator = isqrt(discriminant.numerator)
    denominator = isqrt(discriminant.denominator)
    if Fraction(numerator, denominator) ** 2 != discriminant:
        raise ValueError("Roots exceed manual practice bounds")
    delta = Fraction(numerator, denominator)
    return tuple(sorted({(-b - delta) / (2 * a), (-b + delta) / (2 * a)}))


def _holds(value: Fraction, relation: str) -> bool:
    return {"<": value < 0, "<=": value <= 0, ">": value > 0, ">=": value >= 0}[relation]


def _at(polynomial: Polynomial, x: Fraction) -> Fraction:
    a, b, c = polynomial
    return (a * x + b) * x + c


def _oracle(condition: str, *, exam: bool = False) -> IntervalSet:
    """Evaluate every sign cell and boundary of the parsed visible condition."""
    rows = tuple(_parse_row(row) for row in condition.splitlines())
    if not 1 <= len(rows) <= 2:
        raise ValueError("Expected one inequality or a two-row system")
    roots = sorted({root for coefficients, _ in rows for root in _real_roots(coefficients)})
    if not exam:
        if any(abs(root) > 14 or root.denominator not in (1, 2, 4) for root in roots):
            raise ValueError("Boundary outside manual practice bounds")
        if any(max(map(abs, coefficients)) > 600 for coefficients, _ in rows):
            raise ValueError("Coefficient outside manual practice bounds")

    def satisfies(x: Fraction) -> bool:
        return all(_holds(_at(coefficients, x), relation) for coefficients, relation in rows)

    cells: list[Interval] = []
    points: list[Fraction | None] = [None, *roots, None]
    for index, (left, right) in enumerate(zip(points, points[1:], strict=False)):
        if left is None:
            sample = right - 1 if right is not None else Fraction()
        elif right is None:
            sample = left + 1
        else:
            sample = (left + right) / 2
        if index and left is not None and satisfies(left):
            cells.append(Interval(left, left, True, True))
        if satisfies(sample):
            cells.append(Interval(left, right))
    result: list[Interval] = []
    for interval in cells:
        if (
            result
            and result[-1].right == interval.left
            and (result[-1].right_closed or interval.left_closed)
        ):
            previous = result.pop()
            result.append(
                Interval(previous.left, interval.right, previous.left_closed, interval.right_closed)
            )
        else:
            result.append(interval)
    return tuple(result)


def _quadratic_choices(roots: tuple[Fraction, ...]) -> tuple[IntervalSet, ...]:
    if not roots:
        return ((), (Interval(None, None),))
    if len(roots) == 1:
        x = roots[0]
        return (
            (),
            (Interval(None, None),),
            (Interval(x, x, True, True),),
            (Interval(None, x), Interval(x, None)),
        )
    left, right = roots
    return (
        (Interval(left, right),),
        (Interval(left, right, True, True),),
        (Interval(None, left), Interval(right, None)),
        (Interval(None, left, False, True), Interval(right, None, True, False)),
    )


def _choices(
    solution: IntervalSet,
    roots: tuple[Fraction, ...],
    quadratic: bool,
    rng: random.Random,
    *,
    vertex: Fraction = Fraction(),
) -> tuple[IntervalSet, ...]:
    if quadratic:
        candidates = list(_quadratic_choices(roots))
        if not roots:
            # Mistaking the vertex for a root produces a plausible false exclusion or point.
            x = vertex
            candidates.extend(
                ((Interval(x, x, True, True),), (Interval(None, x), Interval(x, None)))
            )
    else:
        candidates = [(_ray(root, relation),) for root in roots for relation in RELATIONS]
        if len(roots) > 1:
            a, b = roots
            candidates.extend(
                (
                    (Interval(a, b, lc, rc),)
                    for lc, rc in ((True, True), (False, True), (True, False), (False, False))
                )
            )
            candidates.append(())
    distractors = list(
        dict.fromkeys(
            option
            for option in candidates
            if option != solution and _is_canonical_interval_set(option)
        )
    )
    return (solution, *rng.sample(distractors, 3))


def _signed(value: Fraction) -> str:
    return "+" if value > 0 else "−" if value < 0 else "0"


def _explain_row(row: str, structure: str, *, exam: bool = False) -> tuple[str, ...]:
    coefficients, relation = _parse_row(row)
    a, b, c = coefficients
    roots = _real_roots(coefficients)
    if not a:
        boundary = roots[0]
        normalized = relation if b > 0 else REVERSED[relation]
        rule = "сохраняем знак" if b > 0 else "меняем знак на противоположный"
        return (
            f"Раскрываем скобки, если они есть, и переносим слагаемые: "
            f"{_format_ax_plus_b(int(b), Fraction())} {relation} {_display(-c)}.",
            f"Делим на {_display(b)}, {rule}: x {normalized} {_display(boundary)}.",
        )

    standard = _poly_text(int(a), int(b), int(c))
    discriminant = b**2 - 4 * a * c
    steps = (
        [f"Приводим к стандартному виду: {standard} {relation} 0."]
        if row != f"{standard} {relation} 0"
        else []
    )
    if structure == "common_factor":
        factor = _poly_text(0, int(a), int(b))
        steps.append(f"Выносим общий множитель: {standard} = x({factor}).")
    elif structure == "exam_difference_of_squares":
        p, q = isqrt(int(abs(a))), isqrt(int(abs(c)))
        sign = "-" if a < 0 else ""
        first = _poly_text(0, q, -p)
        second = _poly_text(0, q, p)
        steps.append(f"Раскладываем разность квадратов: {standard} = {sign}({first})({second}).")
    elif structure == "difference_of_squares":
        r = _display(roots[1])
        factor = "" if a == 1 else "-" if a == -1 else str(a)
        steps.append(f"Раскладываем разность квадратов: {standard} = {factor}(x - {r})(x + {r}).")
    elif structure == "linear_factors":
        steps.append("Приравниваем каждый из видимых линейных множителей к нулю.")
    else:
        steps.append(f"D = ({b})² − 4 · ({a}) · ({c}) = {discriminant}.")
        if roots:
            steps.append(
                f"Корни вычисляем по формуле x = (−({b}) ± √{discriminant}) / (2 · ({a}))."
            )
    if roots:
        steps.append("Корни: " + ", ".join(
            f"x = {_display(root, exact=exam)}" for root in roots
        ) + ".")
    else:
        steps.append("D < 0, действительных корней нет.")
    steps.append("Ветви параболы направлены " + ("вверх." if a > 0 else "вниз."))
    points: list[Fraction | None] = [None, *roots, None]
    signs = []
    for left, right in zip(points, points[1:], strict=False):
        sample = (
            (left + right) / 2
            if left is not None and right is not None
            else left + 1
            if left is not None
            else right - 1
            if right is not None
            else Fraction()
        )
        signs.append(
            f"{format_set((Interval(left, right),), exact=exam)}: "
            f"{_signed(_at(coefficients, sample))}"
        )
    steps.append("Знаки выражения на промежутках: " + ", ".join(signs) + ".")
    steps.append(
        f"Выбираем промежутки, где выражение {relation} 0."
        + (
            " Корни включаем."
            if roots and relation.endswith("=")
            else " Корни исключаем."
            if roots
            else ""
        )
    )
    return tuple(steps)


def _steps(
    condition: str, structure: str, solution: IntervalSet, choice: str | None, *,
    exam: bool = False,
) -> tuple[str, ...]:
    if choice is not None:
        return (
            f"Считываем множество решений с числовой прямой: {format_set(solution)}.",
            "Границы рисунка соответствуют корням. Закрашенные точки включаем.",
            f"Проверяем подходящее неравенство: {choice}.",
            *_explain_row(choice, structure, exam=exam),
            f"Получаем множество {format_set(solution)}, совпадающее с рисунком.",
        )
    rows = condition.splitlines()
    if len(rows) == 2:
        steps = tuple(
            step
            for n, row in enumerate(rows, 1)
            for step in (f"{n}) {row}.", *_explain_row(row, structure))
        )
        return (*steps, f"Пересекаем полученные множества. Ответ: {format_set(solution)}.")
    return (
        *_explain_row(condition, structure, exam=exam),
        f"Ответ: {format_set(solution, exact=exam)}.",
    )


def _hints(
    family: str, structure: str, generator_version: str,
) -> tuple[str, ...]:
    if family == REVERSE:
        return (
            "Считайте с рисунка границы и определите, входят ли они в множество.",
            "Проверьте знак трёхчлена на закрашенных промежутках.",
        )
    if family.startswith("OGE13-Q"):
        if (
            generator_version == EXAM_DIFFERENCE_HINT_VERSION
            and structure == "exam_difference_of_squares"
        ):
            return (
                "Разложите разность квадратов на множители и определите знаки на промежутках.",
                "Используйте направление ветвей и проверьте, включает ли знак равенство.",
            )
        # Keep snapshots generated under 0.3.0/0.4.0 byte-for-byte auditable.
        structures = {
            "common_factor": "Вынесите общий множитель x и приравняйте множители к нулю.",
            "difference_of_squares": "Перенесите число влево и разложите разность квадратов.",
            "linear_factors": "Приравняйте каждый линейный множитель к нулю.",
            "move_terms": "Перенесите всё влево и вычислите дискриминант.",
        }
        entry = structures.get(
            structure, "Вычислите дискриминант, чтобы определить число корней."
        )
        return (entry, "Используйте направление ветвей и проверьте, включает ли знак равенство.")
    entry = (
        "Раскройте скобки и соберите слагаемые с x в одной части. "
        "При делении на отрицательное число переверните знак."
    )
    if family.startswith("OGE13-S"):
        return (entry, "Оставьте только числа, которые принадлежат обоим множествам решений.")
    return (entry, "При строгом знаке граничная точка не входит в ответ.")


def _normalized_key(condition: str) -> tuple[tuple[str, ...], ...]:
    rows = []
    for row in condition.splitlines():
        coefficients, relation = _parse_row(row)
        factor = next(value for value in coefficients if value)
        if factor < 0:
            relation = REVERSED[relation]
        rows.append((relation, *map(str, (value / factor for value in coefficients))))
    return tuple(sorted(rows))


def condition_fingerprint(condition: str) -> str:
    """Identify a visible, forward OGE13 problem across generator versions."""
    if len(condition.splitlines()) not in {1, 2}:
        raise ValueError("Expected one inequality or a two-row system")
    try:
        key = _normalized_key(condition)
    except StopIteration as exc:
        raise ValueError("Degenerate inequality condition") from exc
    return hashlib.sha256(f"OGE13|{key!r}".encode()).hexdigest()


def _fingerprint(family_id: str, condition: str, solution: IntervalSet) -> str:
    if family_id != REVERSE:
        return condition_fingerprint(condition)
    return hashlib.sha256(f"OGE13|{format_set(solution)}".encode()).hexdigest()


def generate_practice(
    family_id: str, seed: int, generator_version: str = PRACTICE_GENERATOR_VERSION,
) -> InequalityProblem:
    exam = generator_version in EXAM_VERSIONS
    bank = generator_version == EXAM_BANK_VERSION
    linear = generator_version == LINEAR_VARIATION_VERSION
    references = (
        LINEAR_VARIATION_REFERENCES if linear else
        EXAM_BANK_REFERENCES if bank else
        EXAM_DIFFERENCE_HINT_REFERENCES
        if generator_version == EXAM_DIFFERENCE_HINT_VERSION else
        EXAM_PRACTICE_REFERENCES
    )
    if exam and family_id not in references:
        raise ValueError(f"Unsupported OGE13 exam practice family: {family_id}")
    rng = random.Random(f"oge13:{family_id}:{seed}:{generator_version}")
    family = family_id.rsplit("-", 1)[-1]
    if bank and family_id == REVERSE:
        model, models = _exam_reverse(rng)
        condition, solution, roots, structure = (
            EXAM_REVERSE_PROMPT, _quadratic_set(model), model.roots, model.structure,
        )
        choice_texts = [choice.text for choice in models]
        options = tuple(map(_quadratic_set, models))
        correct_choice: str | None = model.text
    elif bank:
        condition, options = _exam_disjoint_system(rng)
        solution, roots, structure = (), (), "disjoint"
        choice_texts = []
        correct_choice = None
    elif family.startswith("Q"):
        model = (
            _exam_quadratic(family, rng) if exam
            else _quadratic("Q07" if family_id == REVERSE else family, rng)
        )
        condition, solution, roots, structure = (
            model.text,
            _quadratic_set(model),
            model.roots,
            model.structure,
        )
        if family_id == REVERSE:
            relations = list(RELATIONS)
            rng.shuffle(relations)
            choice_texts = [f"{model.left} {relation} 0" for relation in relations]
            options = tuple(
                _quadratic_set(
                    Quadratic(model.left, "0", relation, model.leading, model.roots, structure)
                )
                for relation in relations
            )
            condition = REVERSE_PROMPT
            correct_choice = model.text
        else:
            choice_texts = []
            correct_choice = None
    else:
        condition, solution, roots, structure = (
            _exam_linear(family_id, rng) if linear else _linear_design(family, rng)
        )
        choice_texts = []
        correct_choice = None
    if family_id != REVERSE:
        vertex = Fraction()
        if structure == "negative_discriminant":
            (a, b, _), _ = _parse_row(condition)
            vertex = -b / (2 * a)
        if family_id == DISJOINT:
            shuffled = list(options)
        else:
            shuffled = list(_choices(solution, roots, family.startswith("Q"), rng, vertex=vertex))
        rng.shuffle(shuffled)
        options = tuple(shuffled)
        choice_texts = [_option_text(option, family_id, exam=exam) for option in options]
    if len(options) != 4 or len(set(options)) != 4:
        raise RuntimeError("Practice options are not mathematically distinct")
    correct = options.index(solution) + 1
    order = iter((1, 2, 3))
    display_order = tuple(0 if idx == correct else next(order) for idx in range(1, 5))
    flags = (structure, "exam_practice" if exam else "extended_practice")
    problem = InequalityProblem(
        str(uuid5(NAMESPACE_URL, f"oge13:{family_id}:{seed}:{generator_version}")),
        seed,
        generator_version,
        family_id,
        references[family_id] if exam else (),
        condition,
        solution,
        options,
        cast(tuple[str, str, str, str], tuple(choice_texts)),
        cast(
            tuple[str, str, str, str],
            tuple(
                _svg(option, i, exact=exam, empty_label=family_id == DISJOINT)
                for i, option in enumerate(options, 1)
            ),
        ),
        cast(tuple[int, int, int, int], display_order),
        correct,
        str(correct),
        POLICY.policy_id,
        POLICY.version,
        "Independent visible polynomial parsing and exact sign-cell evaluation.",
        flags,
        _hints(family_id, structure, generator_version),
        _steps(condition, structure, solution, correct_choice, exam=exam),
        _fingerprint(family_id, condition, solution),
    )
    try:
        audit_practice_snapshot(problem.to_snapshot())
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        raise RuntimeError("OGE13 rendered practice failed its independent audit") from exc
    return problem


def audit_practice_snapshot(snapshot: Mapping[str, object]) -> tuple[IntervalSet, ...]:
    from app.math.inequalities import PRACTICE_FAMILIES

    family, condition = snapshot.get("family_id"), snapshot.get("condition")
    version = snapshot.get("generator_version")
    exam = version in EXAM_VERSIONS
    bank = version == EXAM_BANK_VERSION
    linear = version == LINEAR_VARIATION_VERSION
    references = (
        LINEAR_VARIATION_REFERENCES if linear else
        EXAM_BANK_REFERENCES if bank else
        EXAM_DIFFERENCE_HINT_REFERENCES
        if version == EXAM_DIFFERENCE_HINT_VERSION else
        EXAM_PRACTICE_REFERENCES
    )
    if (
        family not in (EXAM_BANK_REFERENCES if bank else references if exam else PRACTICE_FAMILIES)
        or not isinstance(family, str)
        or not isinstance(condition, str)
    ):
        raise ValueError("Unsupported practice condition or family")
    raw_options = snapshot.get("options")
    if not isinstance(raw_options, list) or len(raw_options) != 4:
        raise ValueError("Practice snapshot needs four saved choices")
    options = tuple(_snapshot_interval_set(option) for option in raw_options)
    solution = _snapshot_interval_set(snapshot.get("solution_set"))
    correct = snapshot.get("correct_option_number")
    if (
        type(correct) is not int
        or not 1 <= correct <= 4
        or options[correct - 1] != solution
        or len(set(options)) != 4
    ):
        raise ValueError("Invalid practice answer number or choice sets")
    texts = snapshot.get("option_texts")
    if not isinstance(texts, list) or len(texts) != 4 or not all(isinstance(s, str) for s in texts):
        raise ValueError("Practice choices must be visible text")
    choice = None
    if exam:
        seed = snapshot.get("seed")
        if (
            family not in references or type(seed) is not int
            or snapshot.get("content_provenance") != "generated_analogue"
            or snapshot.get("choice_layout") != exam_practice_layout(family, seed)
            or snapshot.get("rendering_version") != "svg-line-3"
            or snapshot.get("reference_ids") != list(references[family])
        ):
            raise ValueError("Invalid exam practice provenance or visual layout")
    elif (
        snapshot.get("content_mode") != "extended_practice"
        or snapshot.get("content_provenance") != "authored_practice"
        or snapshot.get("choice_layout") != ("reverse_graph" if family == REVERSE else "text")
        or snapshot.get("rendering_version") != "svg-line-2"
        or snapshot.get("reference_ids") != []
    ):
        raise ValueError("Invalid practice provenance or visual layout")
    if family == REVERSE:
        prompt = EXAM_REVERSE_PROMPT if bank else REVERSE_PROMPT
        if condition != prompt or tuple(_oracle(text, exam=exam) for text in texts) != options:
            raise ValueError("Reverse choices do not agree with the visible equations")
        choice = texts[correct - 1]
    elif (
        _oracle(condition, exam=exam) != solution
        or texts != [_option_text(option, family, exam=exam) for option in options]
    ):
        raise ValueError("Practice answer does not match the visible condition")
    flags = snapshot.get("special_cases")
    if (
        not isinstance(flags, list)
        or len(flags) != 2
        or not isinstance(flags[0], str)
        or flags[1] != ("exam_practice" if exam else "extended_practice")
    ):
        raise ValueError("Missing practice structure")
    structure = flags[0]
    if bank and choice is not None:
        _audit_exam_reverse(texts, choice, structure)
    elif bank:
        _audit_exam_disjoint(condition, structure, options)
    elif linear:
        _audit_exam_linear(condition, family, structure)
    elif exam:
        _audit_exam_complexity(condition, family, structure)
    order = snapshot.get("display_order")
    if not isinstance(order, list) or sorted(order) != [0, 1, 2, 3] or order[correct - 1] != 0:
        raise ValueError("Invalid practice display order")
    steps = _steps(condition, structure, solution, choice, exam=exam)
    if (
        snapshot.get("correct_answer") != str(correct)
        or snapshot.get("answer_policy_id") != POLICY.policy_id
        or snapshot.get("answer_policy_version") != POLICY.version
        or snapshot.get("option_svgs") != [
            _svg(option, i, exact=exam, empty_label=family == DISJOINT)
            for i, option in enumerate(options, 1)
        ]
        or snapshot.get("solution") != list(steps)
        or snapshot.get("hints") != list(_hints(family, structure, cast(str, version)))
        or snapshot.get("fingerprint") != _fingerprint(family, condition, solution)
    ):
        raise ValueError("Practice snapshot rendering or explanations were changed")
    return options
