"""Verified, Telegram-independent equation generator for OGE task 9."""

from __future__ import annotations

import hashlib
import math
import random
import re
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from itertools import combinations, permutations, product
from uuid import NAMESPACE_URL, uuid5

from app.math.answer_policy import AnswerFormat, AnswerPolicy, format_decimal

GENERATOR_VERSION = "0.2.0"
K3_SOLUTION_VERSION = "0.2.1"
K3_PRACTICE_VERSION = "0.3.0"
EQUATION_EXAM_VERSION = "0.5.0"
EQUATION_VARIATION_VERSION = "0.6.0"
EQUATION_CANDIDATE_VERSION = "0.7.0"
L4A_EXAM_VERSION = "0.4.0"
_EXPANDED_EXAM_FAMILIES = {"OGE09-L1", "OGE09-K2"}
_L4A_FAMILY = "OGE09-L4A"


@dataclass(frozen=True, slots=True)
class Number:
    value: Fraction


@dataclass(frozen=True, slots=True)
class Variable:
    degree: int = 1

    def __post_init__(self) -> None:
        if self.degree not in {1, 2}:
            raise ValueError("Only linear and quadratic variables are supported")


@dataclass(frozen=True, slots=True)
class Group:
    expression: Expr


@dataclass(frozen=True, slots=True)
class Unary:
    operator: str
    expression: Expr

    def __post_init__(self) -> None:
        if self.operator != "-":
            raise ValueError("Only unary minus is supported")


@dataclass(frozen=True, slots=True)
class Operation:
    operator: str
    left: Expr
    right: Expr

    def __post_init__(self) -> None:
        if self.operator not in {"+", "-", "*", "/"}:
            raise ValueError(f"Unsupported equation operator {self.operator}")


type Expr = Number | Variable | Group | Unary | Operation


@dataclass(frozen=True, slots=True)
class Equation:
    left: Expr
    right: Expr


@dataclass(frozen=True, slots=True)
class EquationProblem:
    problem_id: str
    seed: int
    generator_version: str
    family_id: str
    reference_structure_id: str
    reference_ids: tuple[str, ...]
    condition: str
    equation_text: str
    target_root: Fraction
    roots: tuple[Fraction, ...]
    correct_answer: str
    answer_policy_id: str
    answer_policy_version: str
    answer_target: str
    hints: tuple[str, ...]
    solution: tuple[str, ...]
    fingerprint: str

    def to_snapshot(self) -> dict[str, object]:
        snapshot: dict[str, object] = {
            "problem_id": self.problem_id,
            "seed": self.seed,
            "generator_version": self.generator_version,
            "family_id": self.family_id,
            "reference_structure_id": self.reference_structure_id,
            "reference_ids": list(self.reference_ids),
            "condition": self.condition,
            "equation_text": self.equation_text,
            "target_root": _format_root(self.target_root),
            "roots": [_format_root(root) for root in self.roots],
            "correct_answer": self.correct_answer,
            "answer_policy_id": self.answer_policy_id,
            "answer_policy_version": self.answer_policy_version,
            "answer_target": self.answer_target,
            "hints": list(self.hints),
            "solution": list(self.solution),
            "fingerprint": self.fingerprint,
        }
        if self.generator_version == K3_PRACTICE_VERSION:
            snapshot.update(
                content_mode="extended_practice", content_provenance="authored_practice"
            )
        if self.generator_version in {
            L4A_EXAM_VERSION, EQUATION_EXAM_VERSION, EQUATION_VARIATION_VERSION
        }:
            snapshot.update(content_provenance="generated_analogue")
        if self.generator_version == EQUATION_CANDIDATE_VERSION:
            snapshot.update(
                content_mode="practice" if self.family_id == "OGE09-K1" else "research_only",
                content_provenance="generated_analogue",
            )
        return snapshot


POLICY = AnswerPolicy(
    policy_id="oge9.numeric-single-root",
    version="1",
    answer_format=AnswerFormat.SINGLE_NUMBER,
    max_decimal_places=2,
    max_absolute_value=100,
)
ANSWER_POLICIES_BY_SNAPSHOT = {
    (policy_id, POLICY.version): POLICY
    for policy_id in (
        POLICY.policy_id,
        "oge9.numeric-lesser-root",
        "oge9.numeric-greater-root",
    )
}

_SOURCES: dict[str, tuple[str, ...]] = {
    "OGE09-L1": ("338606", "338658"),
    "OGE09-L2": ("338488", "338557"),
    "OGE09-L3": ("338509",),
    "OGE09-L4A": ("85",),
    "OGE09-L4B": ("338495",),
    "OGE09-K2": ("357568",),
    "OGE09-K3": ("357133", "357135"),
    "OGE09-K5": ("369496",),
    "OGE09-K6": ("357173",),
}
ENABLED_FAMILIES = tuple(_SOURCES)
_CANDIDATE_SOURCES = {
    "OGE09-L5": ("316225", "316278"),
    "OGE09-L6": ("316315",),
    "OGE09-K1": ("448849", "449682"),
}
CANDIDATE_FAMILIES = tuple(_CANDIDATE_SOURCES)
FAMILY_GROUP = {
    family: ("linear" if family.startswith("OGE09-L") else "quadratic")
    for family in (*ENABLED_FAMILIES, *CANDIDATE_FAMILIES)
}
ROOT_SELECTION = {
    family: ("greater" if family == "OGE09-K2" else "lesser")
    for family, group in FAMILY_GROUP.items()
    if group == "quadratic"
}


def _fmt(value: Fraction) -> str:
    return (
        str(value.numerator)
        if value.denominator == 1
        else f"({value.numerator}/{value.denominator})"
    )


def _format_root(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    try:
        return format_decimal(value)
    except ValueError:
        return f"{value.numerator}/{value.denominator}"


def _polynomial_text(constant: Fraction, linear: Fraction, quadratic: Fraction) -> str:
    terms: list[tuple[Fraction, str]] = []
    if quadratic:
        terms.append((quadratic, "x²"))
    if linear:
        terms.append((linear, "x"))
    if constant:
        terms.append((constant, ""))
    if not terms:
        return "0"
    rendered = []
    for index, (coefficient, variable) in enumerate(terms):
        magnitude = abs(coefficient)
        value = variable if variable and magnitude == 1 else f"{_fmt(magnitude)}{variable}"
        if index == 0:
            rendered.append(f"-{value}" if coefficient < 0 else value)
        else:
            rendered.append(f" {'−' if coefficient < 0 else '+'} {value}")
    return "".join(rendered)


def _contains_group(expr: Expr) -> bool:
    if isinstance(expr, Group):
        return True
    if isinstance(expr, Unary):
        return _contains_group(expr.expression)
    if isinstance(expr, Operation):
        return _contains_group(expr.left) or _contains_group(expr.right)
    return False


def render_expr(expr: Expr) -> str:
    if isinstance(expr, Number):
        return _fmt(expr.value)
    if isinstance(expr, Variable):
        return "x²" if expr.degree == 2 else "x"
    if isinstance(expr, Group):
        return f"({render_expr(expr.expression)})"
    if isinstance(expr, Unary):
        child = render_expr(expr.expression)
        return f"-({child})" if isinstance(expr.expression, Operation) else f"-{child}"
    if expr.operator == "*":
        if isinstance(expr.left, Number) and isinstance(expr.right, Variable):
            coefficient = expr.left.value
            if coefficient == 1:
                return render_expr(expr.right)
            if coefficient == -1:
                return f"-{render_expr(expr.right)}"
            return f"{_fmt(coefficient)}{render_expr(expr.right)}"
        if isinstance(expr.left, Number) and isinstance(expr.right, Group):
            return f"{_fmt(expr.left.value)}{render_expr(expr.right)}"
        return f"{render_expr(expr.left)}·{render_expr(expr.right)}"
    if expr.operator == "/":
        numerator, denominator = render_expr(expr.left), render_expr(expr.right)
        if isinstance(expr.right, Number) and expr.right.value > 0 and "/" not in denominator:
            if isinstance(expr.left, Operation):
                numerator = f"({numerator})"
            return f"{numerator}/{denominator}"
        return f"({numerator})/({denominator})"
    left, right = render_expr(expr.left), render_expr(expr.right)
    if expr.operator == "+" and isinstance(expr.right, Number) and expr.right.value < 0:
        return f"{left} - {_fmt(-expr.right.value)}"
    if expr.operator == "+" and isinstance(expr.right, Operation) and expr.right.operator == "*":
        if isinstance(expr.right.left, Number) and expr.right.left.value < 0:
            factor = render_expr(Operation("*", Number(-expr.right.left.value), expr.right.right))
            return f"{left} - {factor}"
    if expr.operator == "+" and isinstance(expr.right, Unary):
        return f"{left} - {render_expr(expr.right.expression)}"
    return f"{left} {expr.operator} {right}"


def render_equation(equation: Equation) -> str:
    return f"{render_expr(equation.left)} = {render_expr(equation.right)}"


Poly = tuple[Fraction, Fraction, Fraction]
OraclePoly = tuple[Fraction, Fraction, Fraction]


def _poly_add(left: Poly, right: Poly, sign: int = 1) -> Poly:
    return tuple(left[index] + sign * right[index] for index in range(3))  # type: ignore[return-value]


def _poly_mul(left: Poly, right: Poly) -> Poly:
    values = [Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(0)]
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            values[i + j] += a * b
    if values[3] or values[4]:
        raise ValueError("Rendered equation has degree above two")
    return values[0], values[1], values[2]


def _oracle_add(left: OraclePoly, right: OraclePoly, subtract: bool = False) -> OraclePoly:
    """Independent coefficient combiner used only by the rendered-text oracle."""
    direction = Fraction(-1 if subtract else 1)
    return (
        left[0] + direction * right[0],
        left[1] + direction * right[1],
        left[2] + direction * right[2],
    )


def _oracle_multiply(left: OraclePoly, right: OraclePoly) -> OraclePoly:
    c0 = left[0] * right[0]
    c1 = left[0] * right[1] + left[1] * right[0]
    c2 = left[0] * right[2] + left[1] * right[1] + left[2] * right[0]
    if left[1] * right[2] + left[2] * right[1] or left[2] * right[2]:
        raise ValueError("Oracle display parser found degree above two")
    return c0, c1, c2


def _poly(expression: Expr) -> Poly:
    zero = Fraction(0)
    if isinstance(expression, Number):
        return expression.value, zero, zero
    if isinstance(expression, Variable):
        return (zero, Fraction(1), zero) if expression.degree == 1 else (zero, zero, Fraction(1))
    if isinstance(expression, Group):
        return _poly(expression.expression)
    if isinstance(expression, Unary):
        return tuple(-item for item in _poly(expression.expression))  # type: ignore[return-value]
    left, right = _poly(expression.left), _poly(expression.right)
    if expression.operator == "+":
        return _poly_add(left, right)
    if expression.operator == "-":
        return _poly_add(left, right, -1)
    if expression.operator == "*":
        return _poly_mul(left, right)
    if right[1] or right[2] or not right[0]:
        raise ValueError("Division by a non-constant expression is unsupported")
    return tuple(item / right[0] for item in left)  # type: ignore[return-value]


def _sqrt_fraction(value: Fraction) -> Fraction | None:
    if value < 0:
        return None
    n, d = math.isqrt(value.numerator), math.isqrt(value.denominator)
    return Fraction(n, d) if n * n == value.numerator and d * d == value.denominator else None


def solve_equation(equation: Equation) -> tuple[Fraction, ...]:
    polynomial = _poly(equation.left)
    polynomial = _poly_add(polynomial, _poly(equation.right), -1)
    c, b, a = polynomial
    if a == 0:
        if b == 0:
            raise ValueError("Equation is degenerate or has infinitely many roots")
        return (-c / b,)
    discriminant = b * b - 4 * a * c
    square_root = _sqrt_fraction(discriminant)
    if square_root is None:
        raise ValueError("Equation does not have rational real roots")
    roots = sorted({(-b - square_root) / (2 * a), (-b + square_root) / (2 * a)})
    if not roots:
        raise ValueError("Equation has no real roots")
    return tuple(roots)


def _n(value: int | Fraction) -> Number:
    return Number(Fraction(value))


def _op(operator: str, left: Expr, right: Expr) -> Operation:
    return Operation(operator, left, right)


def _x() -> Variable:
    return Variable()


def _x2() -> Variable:
    return Variable(2)


def _linear_from_coefficients(a: int, b: int, c: int, d: int) -> Equation:
    return Equation(_op("+", _op("*", _n(a), _x()), _n(b)), _op("+", _op("*", _n(c), _x()), _n(d)))


def _choose_root(rng: random.Random) -> Fraction:
    if rng.randrange(5) == 0:
        return Fraction(rng.choice([-15, -10, -5, 5, 10, 15]), 10)
    return Fraction(rng.randint(-10, 10))


def _build_linear(family: str, rng: random.Random) -> Equation:
    root = _choose_root(rng)
    denominator = root.denominator
    a = rng.choice([denominator, denominator * 2, denominator * 3, denominator * 4])
    b = rng.randint(-15, 15)
    c = a * root.numerator // denominator + b
    if family == "OGE09-L1":
        return Equation(_op("+", _op("*", _n(a), _x()), _n(b)), _n(c))
    if family == "OGE09-L2":
        right_a = a + rng.choice([-2, -1, 1, 2]) * denominator
        right_b = a * root.numerator // denominator + b - right_a * root.numerator // denominator
        return _linear_from_coefficients(a, b, right_a, right_b)
    if family == "OGE09-L3":
        root = Fraction(rng.randint(-12, 12), 2)
        denominator = root.denominator
        a = rng.choice([denominator * value for value in (2, 3, 4)])
        shift = rng.randint(-6, 6)
        right = a * root.numerator // denominator + a * shift
        return Equation(_op("*", _n(a), Group(_op("+", _x(), _n(shift)))), _n(right))
    if family == "OGE09-L4A":
        root = Fraction(rng.choice([value for value in range(-10, 11) if value]), 2)
        grouped_coefficient = rng.randint(2, 4)
        inner_coefficient = rng.randint(2, 3)
        shift, constant = rng.randint(-4, 4), rng.randint(-6, 6)
        compatible_deltas = [
            delta
            for delta in range(-4, 5)
            if delta != 0
            and 2 <= grouped_coefficient * inner_coefficient + delta <= 8
            and (delta * root).denominator == 1
        ]
        delta = rng.choice(compatible_deltas)
        right_coefficient = grouped_coefficient * inner_coefficient + delta
        right_constant = (
            constant
            - grouped_coefficient * shift
            + (right_coefficient - grouped_coefficient * inner_coefficient) * root
        )
        return Equation(
            _op(
                "-",
                _n(constant),
                _op(
                    "*",
                    _n(grouped_coefficient),
                    Group(_op("+", _op("*", _n(inner_coefficient), _x()), _n(shift))),
                ),
            ),
            _op("+", _n(right_constant), _op("*", _n(-right_coefficient), _x())),
        )
    if family == "OGE09-L4B":
        # Preserve the two-sided grouped form observed in #338495:
        # -x + a + b(x+c) = d(e-x) + f.
        root = Fraction(rng.choice([value for value in range(-10, 11) if value]), 2)
        compatible_pairs = [
            (grouped_left, grouped_right)
            for grouped_left in range(2, 5)
            for grouped_right in range(2, 5)
            if ((grouped_left + grouped_right - 1) * root).denominator == 1
        ]
        grouped_left, grouped_right = rng.choice(compatible_pairs)
        for _ in range(32):
            left_constant = rng.randint(-4, 4)
            inner_left = rng.randint(-4, 4)
            inner_right = rng.randint(-4, 4)
            right_constant = (
                left_constant
                + grouped_left * inner_left
                + (grouped_left + grouped_right - 1) * root
                - grouped_right * inner_right
            )
            if abs(right_constant) <= 60:
                break
        else:
            left_constant = inner_left = inner_right = 0
            right_constant = (grouped_left + grouped_right - 1) * root
        left = _op(
            "+",
            _op("+", Unary("-", _x()), _n(left_constant)),
            _op("*", _n(grouped_left), Group(_op("+", _x(), _n(inner_left)))),
        )
        right_expr = _op(
            "+",
            _op("*", _n(grouped_right), Group(_op("+", _n(inner_right), Unary("-", _x())))),
            _n(right_constant),
        )
        return Equation(left, right_expr)
    # Fallback for future explicitly registered linear forms.
    # Two grouped linear expressions, with a nonzero combined x coefficient.
    left_a, right_a = rng.randint(1, 6), rng.randint(1, 6)
    while 2 * left_a == right_a:
        right_a = rng.randint(1, 6)
    left_b, right_b = rng.randint(-8, 8), rng.randint(-8, 8)
    left_const = rng.randint(-10, 10)
    xcoef = 2 * left_a - right_a
    target = xcoef * root + left_a * left_b + left_const - right_a * right_b
    if target.denominator != 1:
        scale = denominator
        left_a *= scale
        right_a *= scale
        xcoef = 2 * left_a - right_a
        target = xcoef * root + left_a * left_b + left_const - right_a * right_b
    return Equation(
        _op(
            "+",
            _n(left_const),
            _op("*", _n(left_a), Group(_op("+", _op("*", _n(2), _x()), _n(left_b)))),
        ),
        _op("+", _n(int(target)), _op("*", _n(right_a), Group(_op("+", _x(), _n(right_b))))),
    )


def _build_exam_l4a(
    rng: random.Random,
) -> tuple[Equation, tuple[str, ...]]:
    two_groups = rng.choice((False, True))
    root = rng.choice(tuple(range(-12, 0)) + tuple(range(1, 13)))
    a = rng.randint(2, 5)
    b = rng.choice([n for n in range(1, 5) if n != a])
    c = rng.choice((-5, -4, -3, -2, -1, 1, 2, 3, 4, 5))
    d = rng.choice([n for n in range(-5, 6) if n and n != c]) if two_groups else 0
    left = _op("*", _n(a), Group(_op("+", _x(), _n(c))))
    right = (
        _op("*", _n(b), Group(_op("+", _x(), _n(d))))
        if two_groups
        else _op("*", _n(b), _x())
    )
    constant = (a - b) * root + a * c - b * d
    return Equation(_op("-", left, right), _n(constant)), (
        "480036" if two_groups else "480035",
    )


def _choose_roots(rng: random.Random) -> tuple[int, int]:
    choices = [value for value in range(-12, 13) if value != 0]
    while True:
        first, second = rng.sample(choices, 2)
        if first + second != 0:
            break
    return min(first, second), max(first, second)


def _choose_rational_roots(
    rng: random.Random, *, practice: bool = False
) -> tuple[Fraction, Fraction]:
    denominators = (1, 2, 4) if practice else (1, 2)
    bound = 10 if practice else 8
    values = {
        Fraction(number, denominator)
        for denominator in denominators
        for number in range(-bound, bound + 1)
        if number != 0
    }
    choices = sorted(values)
    while True:
        first, second = rng.sample(choices, 2)
        if first + second != 0:
            return min(first, second), max(first, second)


def k6_parameter_domain() -> tuple[tuple[int, Fraction], ...]:
    """Return the exact finite parameter domain for the enabled K6 prototype."""
    return tuple(
        (value, coefficient)
        for value in range(1, 13)
        for numerator in range(1, 11)
        for denominator in range(1, 11)
        for coefficient in (Fraction(numerator, denominator),)
        if (coefficient * value * value).denominator == 1
        and coefficient * value * value <= 196
    )


def _build_quadratic(
    family: str, rng: random.Random, *, varied_k3: bool = False
) -> Equation:
    low, high = _choose_roots(rng)
    if family == "OGE09-K2":
        return Equation(
            _op("+", _op("+", _x2(), _op("*", _n(-(low + high)), _x())), _n(low * high)),
            _n(0),
        )
    if family == "OGE09-K3":
        rational_low, rational_high = _choose_rational_roots(rng, practice=varied_k3)
        denominator_scale = math.lcm(rational_low.denominator, rational_high.denominator) ** 2
        leading = rng.randint(2, 3) * denominator_scale
        linear = -leading * (rational_low + rational_high)
        constant = leading * rational_low * rational_high
        divisor = math.gcd(math.gcd(leading, abs(linear.numerator)), abs(constant.numerator))
        leading //= divisor
        linear_int = linear.numerator // divisor
        constant_int = constant.numerator // divisor
        if leading == 1:
            leading *= 2
            linear_int *= 2
            constant_int *= 2
        right_linear = right_constant = 0
        if varied_k3:
            sign = rng.choice((-1, 1))
            leading, linear_int, constant_int = (
                sign * leading, sign * linear_int, sign * constant_int
            )
            transfer = rng.choice(("none", "constant", "linear"))
            if transfer != "none":
                right_constant = rng.choice(tuple(
                    shift for shift in (-6, -4, -2, 2, 4, 6) if shift != -constant_int
                ))
            if transfer == "linear":
                right_linear = rng.choice(tuple(
                    shift for shift in (-4, -3, -1, 1, 3, 4) if shift != -linear_int
                ))
        right: Expr = _n(right_constant)
        if right_linear:
            right = _op("+", _op("*", _n(right_linear), _x()), right)
        return Equation(
            _op(
                "+",
                _op(
                    "+",
                    _op("*", _n(leading), _x2()),
                    _op("*", _n(linear_int + right_linear), _x()),
                ),
                _n(constant_int + right_constant),
            ),
            right,
        )
    if family == "OGE09-K4":
        return Equation(_op("+", _x2(), _op("*", _n(-(low + high)), _x())), _n(-low * high))
    if family == "OGE09-K5":
        denominator = rng.choice((2, 5))
        numerator = rng.choice([n for n in range(-12, 13) if n % denominator])
        integer = rng.choice([v for v in range(-9, 10) if v])
        first = _op("+", _op("*", _n(-denominator), _x()), _n(numerator))
        second = _op("+", _op("*", _n(-1), _x()), _n(integer))
        return Equation(_op("*", Group(first), Group(second)), _n(0))
    # K6: no linear term; preserve the observed ax²-c form, including simple
    # fractional leading coefficients such as the catalog's 4/3 x² - 48 = 0.
    candidates = k6_parameter_domain()
    value, coefficient = rng.choice(candidates)
    constant = coefficient * value * value
    return Equation(_op("-", _op("*", _n(coefficient), _x2()), _n(constant)), _n(0))


_MONIC_ROOT_PAIRS = tuple(
    (lower, upper)
    for lower, upper in combinations((i for i in range(-12, 13) if i), 2)
    if lower + upper
)


def _build_expanded_exam_equation(
    family: str, rng: random.Random, seed: int,
) -> tuple[Equation, tuple[str, ...]]:
    if family == "OGE09-L1":
        if seed % 2 == 0:
            return _build_linear(family, rng), _SOURCES[family]
        denominator = rng.choice((2, 4, 5, 10))
        numerator = rng.choice([
            n for n in range(-2 * denominator, 2 * denominator + 1) if n % denominator
        ])
        constant = Fraction(numerator, denominator)
        equation = Equation(_op("+", _x(), _n(constant)), _n(rng.randint(-9, 9)))
        return equation, ("341490",)
    lower, upper = rng.choice(_MONIC_ROOT_PAIRS)
    terms = _op("+", _x2(), _op("*", _n(-(lower + upper)), _x()))
    product = lower * upper
    if seed % 2:
        return Equation(terms, _n(-product)), ("355407",)
    return Equation(_op("+", terms, _n(product)), _n(0)), _SOURCES[family]


def _varied_equation(
    family: str, rng: random.Random, seed: int,
) -> tuple[Equation, tuple[str, ...]]:
    references = _SOURCES[family]

    def terms(*parts: tuple[Fraction | int, Expr | None]) -> Expr:
        pieces = [
            _n(value) if variable is None else _op("*", _n(value), variable)
            for value, variable in parts if value
        ]
        if not pieces:
            return _n(0)
        result = pieces[0]
        for piece in pieces[1:]:
            result = _op("+", result, piece)
        return result

    if family in {"OGE09-L1", "OGE09-L2"}:
        if family == "OGE09-L1" and seed % 3 == 0:
            return _build_expanded_exam_equation(family, rng, 1)
        root = Fraction(rng.randint(-36, 36), rng.choice((1, 2, 4, 5)))
        choices = [n * root.denominator for n in (-4, -3, -2, -1, 1, 2, 3, 4)]
        left = rng.choice(choices)
        right = rng.choice([n for n in choices if n != left]) if family.endswith("L2") else 0
        b = rng.randint(-12, 12)
        d = (left - right) * root + b
        left_parts: list[tuple[Fraction | int, Expr | None]] = [(left, _x()), (b, None)]
        if rng.choice((False, True)):
            left_parts.reverse()
        return Equation(terms(*left_parts), terms((right, _x()), (d, None))), references
    if family == "OGE09-L3":
        root = _choose_root(rng)
        coefficient = rng.choice((-4, -3, -2, 2, 3, 4)) * root.denominator
        shift = rng.choice((-5, -4, -3, -2, -1, 1, 2, 3, 4, 5))
        group = Group(terms((1, _x()), (shift, None)))
        right_side = _n(coefficient * (root + shift))
        return Equation(_op("*", _n(coefficient), group), right_side), references
    if family == "OGE09-L4A":
        return _build_exam_l4a(rng)
    if family == "OGE09-L4B":
        # The confirmed two-sided form requires both groups to contain two terms.
        root = Fraction(rng.randint(-8, 8), 2)
        a, b = rng.choice(((2, 3), (3, 4), (4, 3), (3, 2)))
        left_shift, right_shift = (rng.choice((-3, -2, -1, 1, 2, 3)) for _ in range(2))
        group_left = Group(terms((1, _x()), (left_shift, None)))
        group_right = Group(terms((right_shift, None), (-1, _x())))
        grouped_left = _op("+", Unary("-", _x()), _op("*", _n(a), group_left))
        offset = (a + b - 1) * root + a * left_shift - b * right_shift
        grouped_right = _op("*", _n(b), group_right)
        return Equation(
            grouped_left, _op("+", grouped_right, _n(offset)) if offset else grouped_right,
        ), references
    if family == "OGE09-K5":
        first, second = _choose_rational_roots(rng)
        factors = []
        for root in (first, second):
            slope = root.denominator * rng.choice((-2, -1, 1, 2))
            factors.append(Group(terms((slope, _x()), (-slope * root, None))))
        return Equation(_op("*", factors[0], factors[1]), _n(0)), references
    if family == "OGE09-K6":
        if rng.randrange(3) == 0:
            radius = Fraction(rng.choice((3, 5, 7, 9)), 2)
            leading: int | Fraction = 4
        else:
            integer_radius, leading = rng.choice(k6_parameter_domain())
            radius = Fraction(integer_radius)
        leading *= rng.choice((-1, 1))
        constant = leading * radius * radius
        return rng.choice((
            Equation(terms((leading, _x2()), (-constant, None)), _n(0)),
            Equation(terms((-constant, None), (leading, _x2())), _n(0)),
            Equation(terms((leading, _x2())), _n(constant)),
        )), references

    if family == "OGE09-K2":
        first, second = map(Fraction, _choose_roots(rng))
        leading = 1
    else:
        first, second = _choose_rational_roots(rng)
        scale = math.lcm((first + second).denominator, (first * second).denominator)
        leading = scale if scale > 1 else rng.choice((2, 3, 4))
        leading *= rng.choice((-1, 1))
    linear, constant = -leading * (first + second), leading * first * second
    if rng.choice((False, True)):
        return Equation(terms((leading, _x2()), (linear, _x())), _n(-constant)), (
            ("355407",) if family == "OGE09-K2" else references
        )
    parts: list[tuple[Fraction | int, Expr | None]] = [
        (leading, _x2()), (linear, _x()), (constant, None),
    ]
    if family == "OGE09-K3" and rng.choice((False, True)):
        parts.reverse()
    return Equation(terms(*parts), _n(0)), references


_EXACT_DECIMAL_DENOMINATORS = {1, 2, 4, 5, 10, 20, 25, 50, 100}


@cache
def _l5_parameters() -> tuple[tuple[int, int, int], ...]:
    parameters = []
    for left_den, right_den in combinations(range(2, 13), 2):
        multiple = math.lcm(left_den, right_den)
        if multiple > 72:
            continue
        for constant in range(-10, 11):
            if not constant or abs(constant * multiple) > 360:
                continue
            root = Fraction(constant * left_den * right_den, left_den + right_den)
            if root.denominator in _EXACT_DECIMAL_DENOMINATORS and abs(root) <= 50:
                parameters.append((left_den, right_den, constant))
    return tuple(parameters)


@cache
def _l6_parameters() -> tuple[tuple[int, int, int, int], ...]:
    parameters = []
    for left_den, right_den in permutations(range(2, 10), 2):
        multiple = math.lcm(left_den, right_den)
        if multiple > 40:
            continue
        for shift, constant in product(range(-8, 9), repeat=2):
            numerator = shift + left_den * constant
            scaled_constant = numerator * (multiple // left_den)
            if not shift or not constant or not 0 < abs(scaled_constant) <= 350:
                continue
            root = Fraction(numerator * right_den, left_den - right_den)
            if root.denominator in _EXACT_DECIMAL_DENOMINATORS and abs(root) <= 50:
                parameters.append((left_den, right_den, shift, constant))
    return tuple(parameters)


@cache
def _k1_parameters() -> tuple[tuple[int, int], ...]:
    return tuple(
        (leading, slope)
        for leading in sorted(_EXACT_DECIMAL_DENOMINATORS)
        if leading <= 20
        for slope in range(-120, 121)
        if 0 < abs(slope) <= 16 * leading and math.gcd(leading, slope) == 1
    )


def _build_candidate_equation(family: str, rng: random.Random) -> Equation:
    if family == "OGE09-L5":
        left_den, right_den, constant = rng.choice(_l5_parameters())
        return Equation(
            _op("-", _n(constant), _op("/", _x(), _n(left_den))),
            _op("/", _x(), _n(right_den)),
        )
    if family == "OGE09-L6":
        left_den, right_den, shift, constant = rng.choice(_l6_parameters())
        return Equation(
            _op("+", _op("/", _op("+", _x(), _n(shift)), _n(left_den)), _n(constant)),
            _op("/", _x(), _n(right_den)),
        )
    leading, slope = rng.choice(_k1_parameters())
    return Equation(_op("*", _n(leading), _x2()), _op("*", _n(slope), _x()))


def generate_equation(
    family_id: str, seed: int, generator_version: str | None = None
) -> EquationProblem:
    candidate = generator_version == EQUATION_CANDIDATE_VERSION
    if family_id not in (_CANDIDATE_SOURCES if candidate else _SOURCES):
        raise KeyError(f"Equation family {family_id!r} is unavailable for this generator version")
    if not -(2**63) <= seed < 2**63:
        raise ValueError("Seed must fit a signed 64-bit integer")
    if generator_version is None:
        generator_version = K3_SOLUTION_VERSION if family_id == "OGE09-K3" else GENERATOR_VERSION
    varied_k3 = family_id == "OGE09-K3" and generator_version == K3_PRACTICE_VERSION
    varied_l4a = family_id == _L4A_FAMILY and generator_version == L4A_EXAM_VERSION
    expanded_exam = generator_version == EQUATION_EXAM_VERSION
    if expanded_exam and family_id not in _EXPANDED_EXAM_FAMILIES:
        raise ValueError("The expanded exam version applies only to L1 and K2")
    if generator_version == K3_PRACTICE_VERSION and not varied_k3:
        raise ValueError("The task-9 practice version applies only to K3")
    if generator_version == L4A_EXAM_VERSION and not varied_l4a:
        raise ValueError("The task-9 exam version applies only to L4A")
    # Only the written substitution changed in 0.2.1. Keep the original seed stream.
    revised_k3 = family_id == "OGE09-K3" and generator_version == K3_SOLUTION_VERSION
    seed_version = GENERATOR_VERSION if revised_k3 else generator_version
    rng = random.Random(f"{seed_version}:{family_id}:{seed}")
    final_variation = generator_version == EQUATION_VARIATION_VERSION
    if candidate:
        equation = _build_candidate_equation(family_id, rng)
        references = _CANDIDATE_SOURCES[family_id]
    elif final_variation:
        equation, references = _varied_equation(family_id, rng, seed)
    elif expanded_exam:
        equation, references = _build_expanded_exam_equation(family_id, rng, seed)
    elif varied_l4a:
        equation, references = _build_exam_l4a(rng)
    elif FAMILY_GROUP[family_id] == "linear":
        equation = _build_linear(family_id, rng)
        references = _SOURCES[family_id]
    else:
        equation = _build_quadratic(family_id, rng, varied_k3=varied_k3)
        references = () if varied_k3 else _SOURCES[family_id]
    _check_manual_complexity(equation)
    roots = solve_equation(equation)
    if any(abs(root) > 100 for root in roots):
        raise ValueError("Root magnitude exceeds the task-9 manual-answer limit")
    if len(roots) > 1 and FAMILY_GROUP[family_id] == "linear":
        raise ValueError("Linear generator produced multiple roots")
    answer_target = ROOT_SELECTION.get(family_id, "unique")
    if final_variation and len(roots) == 2:
        answer_target = rng.choice(("greater", "lesser"))
    requested = "больший" if answer_target == "greater" else "меньший"
    target = roots[-1] if answer_target == "greater" else roots[0]
    answer = POLICY.format(target)
    equation_text = render_equation(equation)
    statement = (
        f"Решите уравнение: {equation_text}"
        if FAMILY_GROUP[family_id] == "linear"
        else (
            f"Найдите {'больший' if answer_target == 'greater' else 'меньший'} корень "
            f"уравнения {equation_text}"
        )
    )
    polynomial = _poly_add(_poly(equation.left), _poly(equation.right), -1)
    c, b, a = polynomial
    solution: tuple[str, ...]
    if a:
        root_text = " и ".join(_format_root(root) for root in roots)
        if family_id == "OGE09-K5" and isinstance(equation.left, Operation):
            steps_for_factors = []
            for factor in (equation.left.left, equation.left.right):
                constant, slope, _ = _poly(factor)
                root = _format_root(-constant / slope)
                steps_for_factors.append(f"{render_expr(factor)} = 0, откуда x = {root}.")
            solution = (*steps_for_factors, f"{requested.capitalize()} из корней: {answer}.")
            hints = ("Когда произведение равно нулю, хотя бы один множитель равен нулю.",
                     "Решите два линейных уравнения и сравните корни.")
        elif candidate:
            factor_text = _polynomial_text(b, a, Fraction(0))
            nonzero_root = _format_root(-b / a)
            solution = (
                f"Перенесём линейный член влево: {_polynomial_text(c, b, a)} = 0.",
                f"Вынесем x за скобки: x({factor_text}) = 0.",
                f"Получаем x = 0 или {factor_text} = 0. Во втором случае x = {nonzero_root}.",
                f"Меньший из корней: {answer}.",
            )
            hints = (
                "Перенеси всё в левую часть и вынеси x за скобки.",
                "Проверь, при каких x хотя бы один множитель равен нулю.",
            )
        elif b == 0 and (c < 0 or final_variation):
            square = -c / a
            quadratic_term = _polynomial_text(Fraction(0), Fraction(0), a)
            squared_form = _polynomial_text(Fraction(0), Fraction(0), Fraction(1))
            solution = (
                f"Перенесём число: {quadratic_term} = {_fmt(-c)}.",
                (
                    f"x² = {_format_root(square)}."
                    if a == 1
                    else (
                        f"Разделим обе части на {_fmt(a)}: "
                        f"{squared_form} = {_format_root(square)}."
                    )
                ),
                f"Извлечём квадратный корень: x = ±{_format_root(roots[-1])}.",
            f"Корни: {root_text}. Требуется {requested} корень, поэтому ответ: {answer}.",
            )
            hints = (
                "Перенеси число в правую часть и вырази x².",
                "Подели обе части на коэффициент при x², затем найди оба корня.",
            )
        elif family_id == "OGE09-K2" and a == 1 and all(root.denominator == 1 for root in roots):
            normalization = (
                (f"Перенесём число влево: {_polynomial_text(c, b, a)} = 0.",)
                if references == ("355407",) else ()
            )
            solution = (
                *normalization,
                f"По теореме Виета сумма корней равна {_format_root(-b)}, "
                f"а произведение — {_format_root(c)}.",
                f"Подходящие корни: {_format_root(roots[0])} и {_format_root(roots[-1])}.",
                f"Требуется {requested} корень, поэтому ответ: {answer}.",
            )
            hints = (
                "Воспользуйся теоремой Виета: найди два числа с нужными суммой и произведением.",
                (
                    "Сравни найденные корни и выбери больший."
                    if answer_target == "greater"
                    else "Сравни найденные корни и выбери меньший."
                ),
            )
        else:
            disc = b * b - 4 * a * c
            square_root = _sqrt_fraction(disc)
            if square_root is None:
                raise ValueError("Equation has no exact square root for the displayed solution")
            signed_substitution = revised_k3 or varied_k3 or final_variation
            squared_b = f"({_fmt(b)})" if signed_substitution and b < 0 else _fmt(b)
            factor_a = f"({_fmt(a)})" if (varied_k3 or final_variation) and a < 0 else _fmt(a)
            steps: list[str] = []
            steps.extend(
                [
                    f"Перенесём всё в левую часть: {_polynomial_text(c, b, a)} = 0.",
                    f"Коэффициенты: a = {_fmt(a)}, b = {_fmt(b)}, c = {_fmt(c)}.",
                    f"D = b² − 4ac = {squared_b}² − 4·{factor_a}·({_fmt(c)})"
                    f" = {_format_root(disc)}.",
                    "Найдём корни по формуле: "
                    f"x₁,₂ = (−({_fmt(b)}) ± {_format_root(square_root)})/"
                    f"(2·{factor_a}) = {root_text}.",
                    f"Требуется {'больший' if answer_target == 'greater' else 'меньший'} корень, "
                    f"поэтому ответ: {answer}.",
                ]
            )
            solution = tuple(steps)
            hints = (
                "Приведи уравнение к виду ax² + bx + c = 0.",
                (
                    "Сравни два корня и выбери больший."
                    if answer_target == "greater"
                    else "Сравни два корня и выбери меньший."
                ),
            )
    else:
        left, right = _poly(equation.left), _poly(equation.right)
        if candidate:
            multiple = math.lcm(*(value.denominator for value in (*left, *right)))
            left = (left[0] * multiple, left[1] * multiple, left[2] * multiple)
            right = (right[0] * multiple, right[1] * multiple, right[2] * multiple)
            b, c = b * multiple, c * multiple
            expansion = f"Умножим обе части на {multiple} и приведём подобные: "
        else:
            expansion = (
                "Раскроем скобки и приведём подобные: "
                if _contains_group(equation.left) or _contains_group(equation.right)
                else "Запишем уравнение и приведём подобные: "
            )
        solution = (
            f"{expansion}{_polynomial_text(*left)} = {_polynomial_text(*right)}.",
            "Соберём переменные и числа отдельно: "
            f"{_polynomial_text(Fraction(0), b, Fraction(0))} = {_fmt(-c)}.",
        )
        if not candidate or b != 1:
            solution += (f"Разделим обе части на {_fmt(b)}: x = {answer}.",)
        hints = (
            "Умножь обе части на наименьший общий знаменатель."
            if candidate else "Раскрой скобки и собери слагаемые с x отдельно от чисел.",
            "Раздели свободную часть на коэффициент при x.",
        )
    structure_id = family_id.replace("OGE09-", "oge9.").lower().replace("-", ".")
    problem_id = str(uuid5(NAMESPACE_URL, f"oge9:{generator_version}:{family_id}:{seed}"))
    fingerprint = hashlib.sha256(f"{structure_id}|{equation_text}|{answer}".encode()).hexdigest()
    if varied_k3:
        normalized = f"{structure_id}|{b / a}|{c / a}|{answer}"
        fingerprint = hashlib.sha256(normalized.encode()).hexdigest()
    problem = EquationProblem(
        problem_id=problem_id,
        seed=seed,
        generator_version=generator_version,
        family_id=family_id,
        reference_structure_id=structure_id,
        reference_ids=references,
        condition=statement,
        equation_text=equation_text,
        target_root=target,
        roots=roots,
        correct_answer=answer,
        answer_policy_id=(
            f"oge9.numeric-{answer_target}-root"
            if answer_target in {"greater", "lesser"}
            else POLICY.policy_id
        ),
        answer_policy_version=POLICY.version,
        answer_target=answer_target,
        hints=hints,
        solution=solution,
        fingerprint=fingerprint,
    )
    if candidate:
        _validate_candidate_equation_model(equation, equation_text)
    if candidate or varied_k3 or varied_l4a or expanded_exam or final_variation:
        validate_rendered_problem(problem)
    return problem


def _check_manual_complexity(equation: Equation) -> None:
    """Fail closed on oversized visible operands or expanded coefficients."""
    visible_values: list[Fraction] = []
    operations = 0

    def visit(expr: Expr) -> None:
        nonlocal operations
        if isinstance(expr, Number):
            visible_values.append(expr.value)
        elif isinstance(expr, Variable):
            return
        elif isinstance(expr, Group | Unary):
            if isinstance(expr, Unary):
                operations += 1
            visit(expr.expression)
        else:
            operations += 1
            visit(expr.left)
            visit(expr.right)

    visit(equation.left)
    visit(equation.right)
    difference = _poly_add(_poly(equation.left), _poly(equation.right), -1)
    if operations > 18 or any(abs(value) > 500 for value in visible_values):
        raise ValueError("Equation exceeds the visible manual-complexity budget")
    if any(abs(value) > 500 for value in difference):
        raise ValueError("Equation exceeds the intermediate-coefficient limit")


class _RenderedParser:
    """Independent parser/oracle for the exact visible equation string."""

    _token = re.compile(r"x²|x|\d+|[()+\-·/=]")

    def __init__(self, text: str) -> None:
        compact = text.replace(" ", "")
        self.tokens = self._token.findall(compact)
        if "".join(self.tokens) != compact:
            raise ValueError("Displayed expression contains an unsupported character")
        self.index = 0

    def parse(self) -> Poly:
        result = self._sum()
        if self.index != len(self.tokens):
            raise ValueError(f"Unexpected token {self.tokens[self.index]}")
        return result

    def _sum(self) -> Poly:
        value = self._product()
        while self._peek() in {"+", "-"}:
            operator = self._pop()
            value = _oracle_add(value, self._product(), operator == "-")
        return value

    def _product(self) -> Poly:
        value = self._unary()
        while self._peek() in {"·", "/", "(", "x", "x²"}:
            operator = self._pop() if self._peek() in {"·", "/"} else "·"
            right = self._unary()
            if operator == "/":
                if right[1] or right[2] or not right[0]:
                    raise ValueError("Display divides by a non-constant or zero")
                value = tuple(item / right[0] for item in value)  # type: ignore[assignment]
            else:
                value = _oracle_multiply(value, right)
        return value

    def _unary(self) -> Poly:
        if self._peek() == "-":
            self._pop()
            return tuple(-item for item in self._unary())  # type: ignore[return-value]
        if self._peek() == "+":
            self._pop()
            return self._unary()
        token = self._pop()
        if token == "(":
            value = self._sum()
            if self._pop() != ")":
                raise ValueError("Unclosed parenthesis")
            return value
        if token == "x":
            return Fraction(0), Fraction(1), Fraction(0)
        if token == "x²":
            return Fraction(0), Fraction(0), Fraction(1)
        if token.isdigit():
            return Fraction(int(token)), Fraction(0), Fraction(0)
        raise ValueError(f"Unexpected token {token}")

    def _peek(self) -> str | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _pop(self) -> str:
        token = self._peek()
        if token is None:
            raise ValueError("Unexpected end of rendered expression")
        self.index += 1
        return token


def solve_rendered_equation(equation_text: str) -> tuple[Fraction, ...]:
    if equation_text.count("=") != 1:
        raise ValueError("Rendered equation must contain exactly one equality sign")
    left, right = equation_text.split("=", maxsplit=1)
    left_poly, right_poly = _RenderedParser(left).parse(), _RenderedParser(right).parse()
    difference = _oracle_add(left_poly, right_poly, True)
    c, b, a = difference
    if a == 0:
        if b == 0:
            raise ValueError("Rendered linear equation is degenerate")
        return (-c / b,)
    discriminant = b * b - 4 * a * c
    if discriminant < 0:
        raise ValueError("Rendered quadratic equation has no exact real roots")
    nroot, droot = math.isqrt(discriminant.numerator), math.isqrt(discriminant.denominator)
    if nroot * nroot != discriminant.numerator or droot * droot != discriminant.denominator:
        raise ValueError("Rendered quadratic equation has irrational roots")
    root = Fraction(nroot, droot)
    return tuple(sorted({(-b - root) / (2 * a), (-b + root) / (2 * a)}))


def validate_rendered_problem(problem: EquationProblem) -> None:
    roots = solve_rendered_equation(problem.equation_text)
    if roots != problem.roots:
        raise ValueError("Rendered equation's full root set differs from the generated model")
    expected_target = roots[-1] if problem.answer_target == "greater" else roots[0]
    if problem.target_root != expected_target or problem.correct_answer != POLICY.format(
        expected_target
    ):
        raise ValueError("Displayed condition and answer policy disagree")
    if problem.generator_version == EQUATION_CANDIDATE_VERSION:
        _validate_candidate_display(problem, roots)
    elif problem.generator_version == EQUATION_VARIATION_VERSION:
        family = problem.family_id
        if FAMILY_GROUP[family] == "linear":
            if len(roots) != 1 or problem.answer_target != "unique":
                raise ValueError("A linear exercise must have exactly one root")
            if problem.condition != f"Решите уравнение: {problem.equation_text}":
                raise ValueError("Displayed prompt and the audited equation disagree")
        else:
            if len(roots) != 2 or problem.answer_target not in {"greater", "lesser"}:
                raise ValueError("A root-comparison exercise must have two distinct roots")
            requested = "больший" if problem.answer_target == "greater" else "меньший"
            if problem.condition != f"Найдите {requested} корень уравнения {problem.equation_text}":
                raise ValueError("Displayed prompt and the audited equation disagree")
        if family in {"OGE09-K5", "OGE09-K6"}:
            left, right = problem.equation_text.split("=")
            if family.endswith("K5") and (")·(" not in left or right.strip() != "0"):
                raise ValueError("K5 must visibly show a product equal to zero")
            if family.endswith("K6") and (left + right).count("x") != (left + right).count("x²"):
                raise ValueError("K6 must have no linear term")
    elif problem.family_id == "OGE09-K3" and problem.generator_version == K3_PRACTICE_VERSION:
        left, right = problem.equation_text.split("=", maxsplit=1)
        c, b, a = _oracle_add(_RenderedParser(left).parse(), _RenderedParser(right).parse(), True)
        if abs(a) <= 1 or not b or not c or len(roots) != 2 or problem.answer_target != "lesser":
            raise ValueError("K3 practice needs a full non-monic quadratic and its lesser root")
        if problem.condition != f"Найдите меньший корень уравнения {problem.equation_text}":
            raise ValueError("Displayed prompt and the audited equation disagree")
    elif problem.family_id == _L4A_FAMILY and problem.generator_version == L4A_EXAM_VERSION:
        two_groups = problem.reference_ids == ("480036",)
        pattern = (
            r"\d+\(x [+-] \d+\) - \d+\(x [+-] \d+\) = -?\d+"
            if two_groups
            else r"\d+\(x [+-] \d+\) - (?:\d+)?x = -?\d+"
        )
        if (
            problem.reference_ids not in {("480035",), ("480036",)}
            or len(roots) != 1
            or not re.fullmatch(pattern, problem.equation_text)
            or problem.condition != f"Решите уравнение: {problem.equation_text}"
        ):
            raise ValueError("L4A must visibly require opening one or two groups on one side")
    elif problem.generator_version == EQUATION_EXAM_VERSION:
        references = problem.reference_ids
        left, right = problem.equation_text.split(" = ")
        if problem.family_id == "OGE09-L1":
            valid = (
                (references == _SOURCES[problem.family_id] and "(" not in left)
                or (references == ("341490",) and re.fullmatch(r"x [+-] \(\d+/\d+\)", left))
            )
            if (
                not valid or len(roots) != 1 or problem.answer_target != "unique"
                or problem.condition != f"Решите уравнение: {problem.equation_text}"
            ):
                raise ValueError("Visible linear equation differs from its source structure")
        elif problem.family_id == "OGE09-K2":
            c, b, a = _oracle_add(
                _RenderedParser(left).parse(), _RenderedParser(right).parse(), True
            )
            valid = (
                (references == _SOURCES[problem.family_id] and right == "0")
                or (references == ("355407",) and right != "0"
                    and re.fullmatch(r"x² [+-] (?:\d+)?x", left))
            )
            if (
                not valid or a != 1 or not b or not c or len(roots) != 2
                or problem.answer_target != "greater" or not re.fullmatch(r"-?\d+", right)
                or problem.condition != f"Найдите больший корень уравнения {problem.equation_text}"
            ):
                raise ValueError("Visible monic equation differs from its source structure")
        else:
            raise ValueError("Unsupported expanded exam family")
    else:
        _validate_visible_shape(problem.family_id, problem.equation_text)
    if len(problem.hints) not in {1, 2} or not problem.solution:
        raise ValueError("Problem must include hints and a worked solution")


def _validate_candidate_equation_model(equation: Equation, equation_text: str) -> None:
    left, right = equation_text.split("=", maxsplit=1)
    if _RenderedParser(left).parse() != _poly(equation.left) or (
        _RenderedParser(right).parse() != _poly(equation.right)
    ):
        raise ValueError("Rendered sides differ from the candidate's equation model")


_CANDIDATE_SHAPES = {
    "OGE09-L5": r"-?[1-9]\d* - x/(?:[2-9]|1[0-2]) = x/(?:[2-9]|1[0-2])",
    "OGE09-L6": r"\(x [+-] [1-9]\d*\)/[2-9] [+-] [1-9]\d* = x/[2-9]",
    "OGE09-K1": r"(?:[1-9]\d*)?x² = -?(?:[1-9]\d*)?x",
}


def _validate_candidate_display(problem: EquationProblem, roots: tuple[Fraction, ...]) -> None:
    family = problem.family_id
    target = ROOT_SELECTION.get(family, "unique")
    prompt = (
        "Найдите меньший корень уравнения " if target == "lesser" else "Решите уравнение: "
    )
    policy_id = "oge9.numeric-lesser-root" if target == "lesser" else POLICY.policy_id
    if (
        family not in _CANDIDATE_SHAPES
        or not re.fullmatch(_CANDIDATE_SHAPES[family], problem.equation_text)
        or problem.condition != prompt + problem.equation_text
        or problem.reference_ids != _CANDIDATE_SOURCES[family]
        or problem.answer_target != target
        or (problem.answer_policy_id, problem.answer_policy_version) != (policy_id, POLICY.version)
        or (target == "lesser" and (len(roots) != 2 or Fraction(0) not in roots))
        or (target == "unique" and len(roots) != 1)
    ):
        raise ValueError("Visible candidate equation or answer target differs from its structure")


def _validate_visible_shape(family_id: str, equation_text: str) -> None:
    left, right = equation_text.split("=", maxsplit=1)

    def variable_count(text: str) -> int:
        return text.count("x") - text.count("x²")

    if family_id == "OGE09-L1" and (
        variable_count(left) != 1 or variable_count(right) or "(" in equation_text
    ):
        raise ValueError("L1 must render one linear term equal to a number")
    if family_id == "OGE09-L2" and (
        not variable_count(left) or not variable_count(right) or "(" in equation_text
    ):
        raise ValueError("L2 must visibly contain x on both sides without grouped terms")
    if family_id == "OGE09-L3" and (
        left.count("(") != 1 or right.count("(") or variable_count(right)
    ):
        raise ValueError("L3 must show one multiplied group and a numeric right side")
    if family_id == "OGE09-L4A" and (
        left.count("(") != 1 or right.count("(") or not variable_count(right)
    ):
        raise ValueError("L4A must show one left group and an ungrouped variable on the right")
    if family_id == "OGE09-L4B" and (left.count("(") < 1 or right.count("(") < 1):
        raise ValueError("L4B must visibly show groups on both sides")
    if family_id == "OGE09-K5" and (
        ")·(" not in left or variable_count(left) != 2 or right.strip() != "0"
    ):
        raise ValueError("K5 requires two visible linear factors and zero on the right")
    if family_id == "OGE09-K2" and (
        not left.startswith("x²") or variable_count(left) != 1 or right.strip() != "0"
    ):
        raise ValueError("K2 must be a monic full quadratic equal to zero")
    if family_id == "OGE09-K3" and (
        not re.match(r"(?:[2-9]|[1-9]\d+)x²", left)
        or not variable_count(left)
        or right.strip() != "0"
    ):
        raise ValueError("K3 must be a non-monic full quadratic equal to zero")
    if family_id == "OGE09-K6" and (
        "x²" not in left or variable_count(left) or right.strip() != "0"
    ):
        raise ValueError("K6 must be incomplete with no visible linear term")
