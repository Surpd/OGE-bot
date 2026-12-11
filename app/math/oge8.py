"""Exact, deterministic generators and an independent visible-text oracle for OGE task 8."""

from __future__ import annotations

import ast
import hashlib
import random
import re
from dataclasses import dataclass, replace
from fractions import Fraction
from math import gcd, isqrt
from uuid import NAMESPACE_URL, uuid5

from app.math.answer_policy import AnswerFormat, AnswerPolicy

GENERATOR_VERSION = "0.1.0"
BINOMIAL_SQUARE_PRACTICE_VERSION = "0.2.0"
EVEN_POWER_EXAM_VERSION = "0.3.0"
ROOT_SQUARE_QUOTIENT_EXAM_VERSION = "0.4.0"
LITERAL_ROOT_EXAM_VERSION = "0.5.0"
LITERAL_POWERS_EXAM_VERSION = "0.6.0"
PERFECT_SQUARE_EXAM_VERSION = "0.7.0"
RADICAL_DISTRIBUTION_EXAM_VERSION = "0.8.0"
BINOMIAL_SQUARE_EXAM_VERSION = "0.9.0"
POWER_SUBSTITUTION_EXAM_VERSION = "0.10.0"
NESTED_POWER_EXAM_VERSION = "0.11.0"
SEEDS_PER_FAMILY = 4
MAX_GENERATION_ATTEMPTS = 64

R02 = "OGE08-R02"
R03 = "OGE08-R03"
R01 = "OGE08-R01"
R05 = "OGE08-R05"
R06 = "OGE08-R06"
R07 = "OGE08-R07"
R04 = "OGE08-R04"
R08 = "OGE08-R08"
R09 = "OGE08-R09"
R10 = "OGE08-R10"
R11 = "OGE08-R11"
R12 = "OGE08-R12"
R13 = "OGE08-R13"
ENABLED_FAMILIES = (R01, R02, R03, R04, R05, R06, R08, R09, R13)
MAX_CANDIDATES = len(ENABLED_FAMILIES) * SEEDS_PER_FAMILY
ALL_FAMILIES = tuple(f"OGE08-R{i:02d}" for i in range(1, 18))
REFERENCE_IDS = {
    R02: ("355406",), R03: ("FIPI-2027-8",),
    R01: ("460990",), R04: ("137285",), R05: ("406280",),
    R06: ("369495",), R08: ("400942",), R09: ("474136",),
    R13: ("412189", "412252", "412362", "479719", "474151"),
}

POLICY = AnswerPolicy(
    "oge8.numeric-short", "1", AnswerFormat.SINGLE_NUMBER,
    max_decimal_places=0, max_absolute_value=10_000,
)
FINITE_DECIMAL_POLICY = AnswerPolicy(
    POLICY.policy_id, "2", AnswerFormat.SINGLE_NUMBER,
    max_decimal_places=2, max_absolute_value=10_000,
)
POLICIES_BY_SNAPSHOT = {
    (family, POLICY.policy_id, POLICY.version): POLICY for family in ALL_FAMILIES
}
for family in (R02, R09):
    POLICIES_BY_SNAPSHOT[
        (family, FINITE_DECIMAL_POLICY.policy_id, FINITE_DECIMAL_POLICY.version)
    ] = FINITE_DECIMAL_POLICY


@dataclass(frozen=True, slots=True)
class _Surd:
    """Exact sum of rational multiples of square-free square roots."""

    terms: tuple[tuple[int, Fraction], ...]

    @classmethod
    def from_terms(cls, terms: dict[int, Fraction]) -> _Surd:
        return cls(tuple(sorted((key, value) for key, value in terms.items() if value)))

    @classmethod
    def rational(cls, value: Fraction | int) -> _Surd:
        return cls.from_terms({1: Fraction(value)})

    def as_dict(self) -> dict[int, Fraction]:
        return dict(self.terms)

    def __add__(self, other: _Surd) -> _Surd:
        result = self.as_dict()
        for key, value in other.terms:
            result[key] = result.get(key, Fraction()) + value
        return _Surd.from_terms(result)

    def __neg__(self) -> _Surd:
        return _Surd.from_terms({key: -value for key, value in self.terms})

    def __sub__(self, other: _Surd) -> _Surd:
        return self + -other

    def __mul__(self, other: _Surd) -> _Surd:
        result: dict[int, Fraction] = {}
        for left_rad, left_coefficient in self.terms:
            for right_rad, right_coefficient in other.terms:
                coefficient, radicand = _simplify_sqrt(left_rad * right_rad)
                result[radicand] = result.get(radicand, Fraction()) + (
                    left_coefficient * right_coefficient * coefficient
                )
        return _Surd.from_terms(result)

    def __truediv__(self, other: _Surd) -> _Surd:
        if not other.terms:
            raise ZeroDivisionError
        if len(other.terms) == 1:
            radicand, coefficient = other.terms[0]
            if radicand == 1:
                return self * _Surd.rational(1 / coefficient)
            reciprocal = _Surd.from_terms({radicand: 1 / (coefficient * radicand)})
            return self * reciprocal
        raise ValueError("Oracle division requires a rational or single-root denominator")

    def __pow__(self, exponent: int) -> _Surd:
        if abs(exponent) > 26:
            raise ValueError("Exponent exceeds the visible-expression limit")
        if exponent < 0:
            return _Surd.rational(1) / (self ** -exponent)
        result = _Surd.rational(1)
        for _ in range(exponent):
            result = result * self
        return result

    def rational_value(self) -> Fraction:
        if not self.terms:
            return Fraction()
        if len(self.terms) != 1 or self.terms[0][0] != 1:
            raise ValueError("Displayed expression does not simplify to a rational answer")
        return self.terms[0][1]


def _simplify_sqrt(value: int) -> tuple[int, int]:
    if value < 0:
        raise ValueError("Negative radicand")
    if value == 0:
        return 0, 1
    outside = 1
    inside = value
    factor = 2
    while factor * factor <= inside:
        square = factor * factor
        while inside % square == 0:
            outside *= factor
            inside //= square
        factor += 1
    return outside, inside


def _oracle_text(text: str) -> Fraction:
    """Parse and evaluate only the mathematical text shown to the learner."""
    match = re.fullmatch(
        r"Вычислите: (.+)(?:\nПри x = (-?\d+(?:/\d+)?)(?:, y = "
        r"(-?\d+(?:/\d+)?|√\([2-7]\)))?\.)?",
        text.strip(),
    )
    if match is None:
        raise ValueError("Unexpected task-8 condition format")
    expression = match.group(1).replace("√", "sqrt").replace("·", "*").replace("^", "**")
    values = {}
    radical_assignment = False
    for name, raw in zip(("x", "y"), match.groups()[1:], strict=True):
        if raw is None:
            continue
        if raw.startswith("√"):
            outside, radicand = _simplify_sqrt(int(raw[2:-1]))
            values[name] = _Surd.from_terms({radicand: Fraction(outside)})
            radical_assignment = True
        else:
            values[name] = _Surd.rational(Fraction(raw))
    tree = ast.parse(expression, mode="eval")

    def visit(node: ast.AST) -> _Surd:
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return _Surd.rational(node.value)
        if isinstance(node, ast.Name) and node.id in values:
            return values[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "sqrt"
        ):
            if len(node.args) != 1 or node.keywords:
                raise ValueError("Invalid square-root syntax")
            radicand = visit(node.args[0]).rational_value()
            if radicand.denominator != 1:
                if not values or radicand < 0:
                    raise ValueError("Only integer radicands are supported without substitution")
                numerator, denominator = isqrt(radicand.numerator), isqrt(radicand.denominator)
                exact_root = Fraction(numerator, denominator)
                if exact_root**2 != radicand:
                    raise ValueError("Substituted radicand is not a rational square")
                return _Surd.rational(exact_root)
            outside, inside = _simplify_sqrt(radicand.numerator)
            return _Surd.from_terms({inside: Fraction(outside)})
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow):
                exponent = right.rational_value()
                if exponent.denominator != 1:
                    raise ValueError("Non-integer exponent")
                power = exponent.numerator
                if abs(power) > 12 and not radical_assignment:
                    if not isinstance(node.left, ast.Name) or node.left.id not in values:
                        raise ValueError("Exponent exceeds the visible-expression limit")
                    base = left.rational_value()
                    if not (abs(power) <= 26 and 0 < abs(base) <= 7 and base.denominator == 1):
                        raise ValueError("Exponent exceeds the substituted-variable limit")
                return left ** power
        raise ValueError(f"Unsupported visible syntax: {type(node).__name__}")

    return visit(tree.body).rational_value()


def _pretty(expression: str) -> str:
    return expression.replace("sqrt", "√").replace("**", "^").replace("*", "·")


@dataclass(frozen=True, slots=True)
class Oge8Problem:
    problem_id: str
    seed: int
    generator_version: str
    family_id: str
    reference_structure_id: str
    reference_ids: tuple[str, ...]
    subtype: str
    expression: str
    condition: str
    answer_policy: AnswerPolicy
    exact_value: Fraction
    correct_answer: str
    hints: tuple[str, ...]
    solution: tuple[str, ...]
    fingerprint: str
    parameters: tuple[int, ...]

    def to_snapshot(self) -> dict[str, object]:
        return {
            "problem_id": self.problem_id,
            "seed": self.seed,
            "generator_version": self.generator_version,
            "family_id": self.family_id,
            "reference_structure_id": self.reference_structure_id,
            "reference_ids": list(self.reference_ids),
            "subtype": self.subtype,
            "expression": self.expression,
            "expression_ast": ast.dump(
                ast.parse(
                    self.expression.replace("√", "sqrt").replace("·", "*").replace("^", "**"),
                    mode="eval",
                ),
                include_attributes=False,
            ),
            "content_provenance": (
                "authored_practice" if self.generator_version == BINOMIAL_SQUARE_PRACTICE_VERSION
                else "generated_analogue"
            ),
            "condition": self.condition,
            "answer_policy_id": self.answer_policy.policy_id,
            "answer_policy_version": self.answer_policy.version,
            "exact_numerator": self.exact_value.numerator,
            "exact_denominator": self.exact_value.denominator,
            "correct_answer": self.correct_answer,
            "hints": list(self.hints),
            "solution": list(self.solution),
            "fingerprint": self.fingerprint,
            "parameters": list(self.parameters),
        }


def _build(
    family_id: str, seed: int, expression: str, parameters: tuple[int, ...],
    hints: tuple[str, ...], solution: tuple[str, ...], subtype: str,
    expected_value: Fraction,
    *,
    generator_version: str = GENERATOR_VERSION,
    values: tuple[int | Fraction | str, ...] = (),
    reference_ids: tuple[str, ...] | None = None,
    policy: AnswerPolicy = POLICY,
) -> Oge8Problem:
    expression = _pretty(expression)
    condition = f"Вычислите: {expression}"
    if values:
        assignments = ", ".join(
            f"{name} = {value}" for name, value in zip("xy", values, strict=False)
        )
        condition += f"\nПри {assignments}."
    exact = _oracle_text(condition)
    if exact != expected_value:
        raise ArithmeticError("Visible-text oracle differs from the generator's independent model")
    answer = policy.format(exact)
    fingerprint = hashlib.sha256(
        f"{family_id}|{policy.policy_id}|{condition}|{answer}".encode()
    ).hexdigest()
    if reference_ids is None:
        reference_ids = REFERENCE_IDS[family_id] if generator_version == GENERATOR_VERSION else ()
    return Oge8Problem(
        _problem_id(generator_version, family_id, seed),
        seed, generator_version, family_id, family_id, reference_ids,
        subtype, expression, condition, policy, exact, answer, hints, solution,
        fingerprint, parameters,
    )


def _binomial_square(seed: int, generator_version: str) -> Oge8Problem:
    rng = random.Random(f"oge8:{generator_version}:{R08}:{seed}")
    authored = generator_version == BINOMIAL_SQUARE_PRACTICE_VERSION
    radicand = rng.choice([n for n in range(2, 61) if isqrt(n)**2 != n])
    coefficient = rng.randint(1, 7)
    outside = rng.randint(1, 3) if authored else 1
    radical = f"{outside}*sqrt({radicand})" if outside > 1 else f"sqrt({radicand})"
    radical_text = _pretty(radical)
    square = outside**2 * radicand
    rational = square + coefficient**2
    cross = 2 * outside * coefficient
    mode = rng.randrange(3 if authored else 2)
    if mode == 2:
        expression = f"({radical}+{coefficient})**2+({radical}-{coefficient})**2"
        answer = 2 * rational
        subtype = "sum_of_conjugate_squares"
        hints = (
            "Раскройте оба квадрата по формулам квадрата суммы и квадрата разности.",
            "Сложите разложения и упростите два противоположных смешанных члена.",
        )
        solution = (
            f"Квадрат суммы: {square} + {cross}·√({radicand}) + {coefficient**2}.",
            f"Квадрат разности: {square} − {cross}·√({radicand}) + {coefficient**2}.",
            f"Смешанные члены сокращаются. Получаем 2·({square} + {coefficient**2}) = {answer}.",
        )
    else:
        inner_sign, outer_sign = ("+", "-") if mode == 0 else ("-", "+")
        expression = f"({radical}{inner_sign}{coefficient})**2{outer_sign}{cross}*sqrt({radicand})"
        answer = rational
        subtype = "square_sum_cancel_radical" if mode == 0 else "square_difference_cancel_radical"
        name = "суммы" if mode == 0 else "разности"
        hints = (
            f"Раскройте квадрат {name} по формуле сокращённого умножения.",
            "Сравните смешанный член после раскрытия скобок с отдельным слагаемым.",
        )
        solution = (
            f"Квадрат первого слагаемого ({radical_text})² = {square}.",
            f"Раскрываем квадрат: {square} {inner_sign} {cross}·√({radicand}) + {coefficient**2}.",
            f"Смешанные члены сокращаются. Получаем {square} + {coefficient**2} = {answer}.",
        )
    reference_ids = () if authored else (
        ("400942",) if mode == 0 else ("100BALLNIK-2027-08-196",)
    )
    return _build(
        R08, seed, expression, (radicand, coefficient, outside, mode),
        hints, solution, subtype, Fraction(answer),
        generator_version=generator_version, reference_ids=reference_ids,
    )


def _literal_products() -> tuple[tuple[int, int, int, int, int], ...]:
    unique: dict[
        tuple[tuple[tuple[int, int], ...], int], tuple[int, int, int, int, int]
    ] = {}
    for p, q in ((3, 2), (5, 1), (1, 4), (4, 1)):
        for x in range(2, 9):
            for y in range(2, 10):
                left, right = x**p, y**q
                if max(left, right) > 81:
                    continue
                product = left * right
                for divisor in range(2, 10):
                    if product % divisor == 0 and product // divisor <= 400:
                        terms = tuple(sorted(((p, x), (q, y))))
                        unique.setdefault((terms, divisor), (x, y, p, q, divisor))
    return tuple(unique.values())


def _literal_quotients() -> tuple[tuple[int, int, int], ...]:
    variants: list[tuple[int, int, int]] = []
    for x in range(2, 9):
        for y in range(2, 5):
            step = y**3 // gcd(x**2, y**3)
            variants.extend((x, y, coefficient) for coefficient in range(max(step, 2), 10, step))
    return tuple(variants)


_LITERAL_PRODUCTS = _literal_products()
_LITERAL_QUOTIENTS = _literal_quotients()


def _literal_root(seed: int, rng: random.Random) -> Oge8Problem:
    if rng.randrange(5) == 0:
        x, y, coefficient = rng.choice(_LITERAL_QUOTIENTS)
        expression = f"sqrt({coefficient**2}*x**4/y**6)"
        numerator, denominator = coefficient * x**2, y**3
        parameters = (x, y, 2, 3, coefficient)
        subtype = "root_of_literal_quotient"
        simplification = f"Под корнем квадрат дроби, поэтому получаем {coefficient}·x²/y³."
        split = gcd(coefficient, denominator)
        reduced_left = coefficient // split
        reduced_right = x**2 // (denominator // split)
        substitution = (
            f"После подстановки сокращаем {coefficient}·{x}²/{y}³. "
            f"Остаётся {reduced_left}·{reduced_right}."
        )
    else:
        x, y, p, q, divisor = rng.choice(_LITERAL_PRODUCTS)
        expression = f"sqrt(x**{2*p}*y**{2*q}/{divisor**2})"
        numerator, denominator = x**p * y**q, divisor
        parameters = (x, y, p, q, divisor)
        subtype = "root_of_literal_product"
        quantity = "·".join(
            f"{name}^{exp}" if exp > 1 else name for name, exp in (("x", p), ("y", q))
        )
        simplification = f"Под корнем квадрат положительной величины ({quantity})/{divisor}."
        split = gcd(x**p, divisor)
        reduced_left = x**p // split
        reduced_right = y**q // (divisor // split)
        substitution = (
            f"При подстановке сокращаем знаменатель с множителями "
            f"{x**p} и {y**q}. Остаётся {reduced_left}·{reduced_right}."
        )
    value = Fraction(numerator, denominator)
    return _build(
        R13, seed, expression, parameters,
        ("Сначала извлеките корень из квадратов под ним.",
         "Подставьте значения и сократите дробь перед умножением."),
        (simplification, substitution, f"Ответ: {value}."),
        subtype, value, values=(x, y),
    )


def _problem_id(version: str, family_id: str, seed: int) -> str:
    return str(uuid5(NAMESPACE_URL, f"oge8:{version}:{family_id}:{seed}"))


def _even_power_root(seed: int, rng: random.Random) -> Oge8Problem:
    exponent = rng.choice((3, 4, 5, 6))
    references: tuple[str, ...]
    if exponent % 2:
        root = rng.randint(2, 4)
        base = root**2
        step = f"{base} = {root}², поэтому {base}^{exponent} = ({root}^{exponent})²."
        answer = root**exponent
        subtype = "square_root_of_odd_power_of_square"
        references = (f"100BALLNIK-2027-08-{252 if exponent == 3 else 254}",)
    else:
        base = rng.randint(2, 9 if exponent == 6 else 12)
        power = exponent // 2
        step = f"{base}^{exponent} = ({base}^{power})²."
        answer = base**power
        subtype = "square_root_of_even_power"
        references = ("438266", "438315") if exponent == 4 else ("100BALLNIK-2027-08-201",)
    return _build(
        R04, seed, f"sqrt({base}**{exponent})", (base, exponent),
        ("Представьте степень под корнем как квадрат.",
         "Корень из квадрата неотрицательного числа равен этому числу."),
        (step, f"Извлекаем корень: {answer}."),
        subtype, Fraction(answer),
        generator_version=EVEN_POWER_EXAM_VERSION, reference_ids=references,
    )


def _squared_radical_in_numerator(seed: int, rng: random.Random) -> Oge8Problem:
    coefficient, radicand = rng.choice(_SQUARE_NUMERATOR_CASES)
    square = coefficient**2 * radicand
    cases = [
        (divisor, multiplier)
        for divisor in range(1, 21) if square % divisor == 0
        for multiplier in (2, 4, 5, 10, 20, 25)
        if 2 <= square // divisor * multiplier <= 200 and square // divisor * multiplier != square
    ]
    divisor, multiplier = rng.choice(cases)
    denominator = square // divisor * multiplier
    answer = Fraction(divisor, multiplier)
    shown = FINITE_DECIMAL_POLICY.format(answer)
    return _build(
        R09, seed, f"({coefficient}*sqrt({radicand}))**2/{denominator}",
        (coefficient, radicand, denominator),
        ("При возведении произведения в квадрат возведите в квадрат каждый множитель.",
         "Замените квадрат корня подкоренным числом и сократите дробь."),
        (f"Числитель: {coefficient}² · {radicand} = {square}.",
         f"{square}/{denominator} = {answer} = {shown}." if answer.denominator != 1
         else f"{square}/{denominator} = {shown}."),
        "squared_radical_over_constant", answer,
        generator_version=ROOT_SQUARE_QUOTIENT_EXAM_VERSION, reference_ids=("474142",),
        policy=FINITE_DECIMAL_POLICY,
    )


_SQUARE_NUMERATOR_CASES = tuple(
    (coefficient, radicand)
    for coefficient in range(2, 7)
    for radicand in (2, 3, 5, 6, 7)
    if coefficient**2 * radicand <= 120
)


def _literal_power_cancellation(seed: int, rng: random.Random) -> Oge8Problem:
    x, coefficient = rng.randint(2, 3), rng.randint(2, 9)
    power, denominator_power = rng.randint(1, 3), rng.randint(2, 15)
    numerator_power = denominator_power + 2 * power
    answer = coefficient * x**power
    return _build(
        R13, seed, f"sqrt({coefficient**2}*x**{numerator_power}/x**{denominator_power})",
        (x, coefficient, numerator_power, denominator_power),
        ("Сначала разделите степени одного ненулевого основания.",
         "Представьте оставшееся выражение под корнем как квадрат."),
        (f"Под корнем {coefficient**2}·x^({numerator_power} − {denominator_power})"
         f" = ({coefficient}·x^{power})².",
         f"При x = {x} имеем {coefficient}·{x}^{power} = {answer}."),
        "root_of_quotient_same_base", Fraction(answer),
        generator_version=LITERAL_ROOT_EXAM_VERSION, values=(x,), reference_ids=("474145",),
    )


def _radical_distribution(seed: int, rng: random.Random) -> Oge8Problem:
    radicand = rng.choice((2, 3, 5, 6, 7, 10, 11, 13, 14, 15, 17, 19, 21))
    coefficient = rng.randint(2, 9)
    large = radicand * coefficient**2
    sign = rng.choice(("+", "-"))
    simple = radicand * coefficient
    answer = simple + (radicand if sign == "+" else -radicand)
    return _build(
        R07, seed, f"(sqrt({large}){sign}sqrt({radicand}))*sqrt({radicand})",
        (large, radicand, coefficient, 1 if sign == "+" else -1),
        ("Вынесите полный квадрат из большего корня.",
         "В скобках приведите подобные корни и умножьте на оставшийся корень."),
        (f"√({large}) = {coefficient}√({radicand}).",
         f"После умножения получаем {simple} {sign} {radicand} = {answer}."),
        "radical_sum_times_radical" if sign == "+" else "radical_difference_times_radical",
        Fraction(answer), generator_version=RADICAL_DISTRIBUTION_EXAM_VERSION,
        reference_ids=(f"100BALLNIK-2027-08-{245 if sign == '+' else 200}",),
    )


def _literal_powers(seed: int, rng: random.Random) -> Oge8Problem:
    base, power = rng.randint(2, 7), rng.randint(2, 4)
    if base > 5 and power == 4:
        power = 3
    kind = rng.randrange(4)
    if kind == 0:
        first = rng.randint(8, 17)
        second = rng.choice([n for n in range(1, 10) if n != power])
        denominator = first + second - power
        expression = f"x**{first}*x**{second}/x**{denominator}"
        exponent = f"{first} + {second} − {denominator}"
        subtype, source = "multiply_and_divide_literal_powers", "412184"
        parameters = (base, first, second, denominator)
    else:
        inner, outer = rng.randint(3, 7), rng.randint(2, 3)
        if kind == 1:
            denominator = inner * outer - power
            expression = f"(x**{inner})**{outer}/x**{denominator}"
            exponent = f"{inner} · {outer} − {denominator}"
            subtype, source = "divide_nested_literal_power", "474139"
        elif kind == 2:
            denominator = inner * outer + power
            expression = f"(x**{inner})**(-{outer})/x**(-{denominator})"
            exponent = f"{inner} · (−{outer}) − (−{denominator})"
            subtype, source = "divide_negative_nested_literal_power", "479793"
        else:
            denominator = inner * outer - power
            expression = f"x**(-{denominator})*(x**{inner})**{outer}"
            exponent = f"−{denominator} + {inner} · {outer}"
            subtype, source = "multiply_negative_and_nested_literal_power", "100BALLNIK-2027-08-117"
        parameters = (base, inner, outer, denominator)
    answer = base**power
    first_hint = (
        "В выражении степени одного основания." if kind == 0
        else "При возведении степени в степень перемножьте показатели."
    )
    return _build(
        R10, seed, expression, parameters,
        (first_hint, "При умножении степеней складывайте показатели, при делении — вычитайте."),
        (f"Показатель степени x равен {exponent} = {power}.",
         f"После упрощения подставляем x = {base}: {base}^{power} = {answer}."),
        subtype, Fraction(answer),
        generator_version=LITERAL_POWERS_EXAM_VERSION, values=(base,), reference_ids=(source,),
    )


def _radical_power_substitution(seed: int, rng: random.Random) -> Oge8Problem:
    value = rng.choice((2, 3, 5, 6, 7))
    remaining = rng.randrange(2, 5 if value <= 5 else 4)
    inner, outer = rng.randint(2, 5), rng.randint(2, 4)
    common = inner * outer
    exponent = common + remaining
    expression = f"x**{exponent}*(y**{inner})**{outer}/(x*y)**{common}"
    return _build(
        R11, seed, expression, (value, exponent, inner, outer),
        ("Раскройте степень степени и степень произведения.",
         "Сократите степени y до подстановки квадратного корня."),
        (f"Числитель содержит y^{inner} в степени {outer}, то есть y^{common}.",
         f"Знаменатель равен x^{common}·y^{common}. Оба основания ненулевые.",
         f"Сокращаем дробь: x^({exponent}−{common}) = x^{remaining}.",
         f"При x = {value} получаем {value}^{remaining} = {value**remaining}."),
        "two_variable_powers_radical_assignment", Fraction(value**remaining),
        generator_version=POWER_SUBSTITUTION_EXAM_VERSION,
        values=(value, f"√({value})"), reference_ids=("412211",),
    )


def _perfect_square_under_root(seed: int, rng: random.Random) -> Oge8Problem:
    kind = rng.randrange(3)
    coefficient = rng.randint(2, 6)
    if kind == 0:
        denominator = rng.choice((3, 5, 7, 9, 11))
        numerator = rng.randint(1, denominator - 1)
        answer = rng.randint(coefficient + 1, coefficient + 8)
        x, y = Fraction(denominator * answer - coefficient * numerator, denominator), Fraction(
            numerator, denominator
        )
        sign = "+"
        source, subtype = "412188", "root_square_of_sum_fractional_assignments"
    else:
        x = Fraction(rng.randint(1, 2 * coefficient - 1))
        second = Fraction(rng.randint(2, 8))
        y = second if kind == 1 else -second
        answer = int(coefficient * second - x)
        sign = "-" if kind == 1 else "+"
        source, subtype = (
            ("100BALLNIK-2027-08-270", "root_square_of_difference")
            if kind == 1
            else ("100BALLNIK-2027-08-302", "root_square_of_sum_negative_assignment")
        )
    linear = f"x {sign} {coefficient}y"
    substituted = f"{x} {sign} {coefficient}·({y})"
    expression = f"sqrt(x**2{sign}{2*coefficient}*x*y+{coefficient**2}*y**2)"
    return _build(
        R12, seed, expression,
        (x.numerator, x.denominator, y.numerator, y.denominator, coefficient, kind),
        ("Распознайте квадрат суммы или разности под корнем.",
         "Квадратный корень из квадрата числа равен его модулю."),
        (f"Под корнем ({linear})², поэтому получаем |{linear}|.",
         f"Подставляем значения: |{substituted}| = {answer}."),
        subtype, Fraction(answer),
        generator_version=PERFECT_SQUARE_EXAM_VERSION, values=(x, y), reference_ids=(source,),
    )


def _nested_power_variants(seed: int, rng: random.Random) -> Oge8Problem:
    mode = rng.randrange(3)
    base = rng.choice((2, 4, 5, 10))
    remaining = rng.choice((-2, -1, 0, 1, 2, 3))
    if base == 4 and remaining == -2:
        remaining = -1
    inner, outer = rng.randint(2, 3), rng.randint(2, 3)
    if mode == 0:
        exponent = remaining - inner * outer
        expression = f"{base}**({exponent})*({base}**{inner})**{outer}"
        work = f"{exponent} + {inner} · {outer} = {remaining}."
        subtype, source = "nested_power_product", "355406"
    elif mode == 1:
        exponent = inner * outer + remaining
        expression = f"{base}**{exponent}/({base}**{inner})**{outer}"
        work = f"{exponent} − {inner} · {outer} = {remaining}."
        subtype, source = "nested_power_denominator", "474139"
    else:
        outer = -outer
        exponent = inner * outer - remaining
        expression = f"({base}**{inner})**({outer})/{base}**({exponent})"
        work = f"{inner} · ({outer}) − ({exponent}) = {remaining}."
        subtype, source = "nested_power_negative_quotient", "479793"
    answer = Fraction(base) ** remaining
    return _build(
        R02,
        seed,
        expression,
        (mode, base, inner, outer, exponent),
        (
            "Сначала перемножьте показатели вложенной степени.",
            "При умножении степеней складывайте показатели, при делении вычитайте.",
        ),
        (work, f"Ответ: {FINITE_DECIMAL_POLICY.format(answer)}."),
        subtype,
        answer,
        generator_version=NESTED_POWER_EXAM_VERSION,
        reference_ids=(source,),
        policy=FINITE_DECIMAL_POLICY,
    )


_NEW_EXAM_BUILDERS = {
    (R07, RADICAL_DISTRIBUTION_EXAM_VERSION): _radical_distribution,
    (R10, LITERAL_POWERS_EXAM_VERSION): _literal_powers,
    (R11, POWER_SUBSTITUTION_EXAM_VERSION): _radical_power_substitution,
    (R12, PERFECT_SQUARE_EXAM_VERSION): _perfect_square_under_root,
}


EXAM_ONLY_FAMILY_VERSIONS = dict(_NEW_EXAM_BUILDERS.keys())


_EXAM_BUILDERS = {
    (R04, EVEN_POWER_EXAM_VERSION): _even_power_root,
    (R09, ROOT_SQUARE_QUOTIENT_EXAM_VERSION): _squared_radical_in_numerator,
    (R13, LITERAL_ROOT_EXAM_VERSION): _literal_power_cancellation,
}


def generate(family_id: str, seed: int, generator_version: str = GENERATOR_VERSION) -> Oge8Problem:
    if (family_id, generator_version) == (R02, NESTED_POWER_EXAM_VERSION):
        return _nested_power_variants(
            seed, random.Random(f"oge8:{generator_version}:{family_id}:{seed}"),
        )
    new_builder = _NEW_EXAM_BUILDERS.get((family_id, generator_version))
    if new_builder is not None:
        return new_builder(seed, random.Random(f"oge8:{generator_version}:{family_id}:{seed}"))
    builder = _EXAM_BUILDERS.get((family_id, generator_version))
    if builder is not None:
        rng = random.Random(f"oge8:{generator_version}:{family_id}:{seed}")
        if rng.randrange(2):
            return builder(seed, rng)
        original = generate(family_id, seed)
        return replace(
            original,
            generator_version=generator_version,
            problem_id=_problem_id(generator_version, family_id, seed),
        )
    if family_id == R08 and generator_version in {
        BINOMIAL_SQUARE_PRACTICE_VERSION, BINOMIAL_SQUARE_EXAM_VERSION,
    }:
        return _binomial_square(seed, generator_version)
    if generator_version != GENERATOR_VERSION:
        raise ValueError(f"Unsupported OGE-8 generator version: {generator_version}")
    rng = random.Random(f"oge8:{family_id}:{seed}")
    if family_id == R13:
        return _literal_root(seed, rng)
    if family_id == R01:
        base = rng.randint(2, 9)
        negative = rng.randint(1, 5)
        denominator = rng.randint(1, 5)
        exponent = rng.randint(1, min(4, 12 - negative - denominator))
        positive = exponent + negative + denominator
        return _build(
            R01, seed, f"{base}**(-{negative})*{base}**{positive}/{base}**{denominator}",
            (base, negative, positive, denominator),
            ("В числителе сложите показатели степеней с одинаковым основанием.",
             "При делении вычтите из полученного показателя показатель знаменателя."),
            (f"Показатель произведения: −{negative} + {positive} = {positive - negative}.",
             f"При делении: {positive - negative} − {denominator} = {exponent}.",
             f"Получаем {base}^{exponent} = {base**exponent}."),
            "multiply_and_divide_powers", Fraction(base**exponent),
        )
    if family_id == R02:
        base = rng.randint(2, 8)
        inner, outer = rng.randint(2, 4), rng.randint(2, 4)
        exponent = rng.randint(max(1, inner * outer - 12), min(4, inner * outer - 1))
        negative = inner * outer - exponent
        return _build(
            R02, seed, f"{base}**(-{negative})*({base}**{inner})**{outer}",
            (base, negative, inner, outer),
            ("При возведении степени в степень перемножьте показатели.",
             "При умножении степеней одного основания сложите их показатели."),
            (f"Показатель второй степени: {inner} · {outer} = {inner*outer}.",
             f"Общий показатель: −{negative} + {inner*outer} = {exponent}.",
             f"Ответ: {base}^{exponent} = {base**exponent}."),
            "nested_power_product", Fraction(base**exponent),
        )
    if family_id == R03:
        a, b = rng.sample(range(2, 11), 2)
        common, extra = rng.randint(2, 7), rng.randint(1, 3)
        return _build(
            R03, seed, f"{a}**{common+extra}*{b}**{common}/{a*b}**{common}",
            (a, b, common, extra),
            ("Разложите основание степени в знаменателе на множители.",
             "Сократите степени каждого основания отдельно."),
            (f"Знаменатель: ({a}·{b})^{common} = {a}^{common}·{b}^{common}.",
             f"Сокращаем {b}^{common}; остаётся {a}^({common+extra} − {common}).",
             f"Получаем {a}^{extra} = {a**extra}."),
            "composite_denominator", Fraction(a**extra),
        )
    if family_id == R05:
        factor = rng.randint(2, 12)
        left, right = sorted(rng.sample(range(2, 10), 2))
        a, b, c = left * factor, right * factor, left * right
        return _build(
            R05, seed, f"sqrt({a})*sqrt({b})/sqrt({c})", (a, b, c),
            ("Произведение положительных корней можно записать под одним корнем.",
             "Внесите знаменатель под корень и сократите дробь."),
            (f"Получаем √(({a}·{b})/{c}).",
             f"Под корнем {a*b}/{c} = {factor**2}.",
             f"Квадратный корень из {factor**2} равен {factor}."),
            "radical_product_over_root", Fraction(factor),
        )
    if family_id == R06:
        n = rng.choice([x for x in range(2, 81) if isqrt(x)**2 != x])
        k = rng.randint(1, 8)
        return _build(
            R06, seed, f"(sqrt({n})-{k})*(sqrt({n})+{k})", (n, k),
            ("У множителей одинаковые слагаемые, но разные знаки.",
             "Примените формулу (a − b)(a + b) = a² − b²."),
            (f"Получаем (√{n})² − {k}².",
             f"Вычитаем квадраты: {n} − {k*k} = {n-k*k}."),
            "conjugate_radicals", Fraction(n-k*k),
        )
    if family_id == R09:
        coefficient = rng.randint(2, 8)
        radicand = rng.choice((2, 3, 5, 6, 7, 10, 11, 13))
        quotient = rng.randint(2, 9)
        denominator = coefficient**2 * radicand
        numerator = denominator * quotient
        return _build(
            R09, seed, f"{numerator}/({coefficient}*sqrt({radicand}))**2",
            (numerator, coefficient, radicand),
            ("Возведите каждый множитель в знаменателе в квадрат.",
             "Квадрат корня из положительного числа равен этому числу."),
            (f"Знаменатель: {coefficient}² · {radicand} = {denominator}.",
             f"Делим: {numerator}/{denominator} = {quotient}."),
            "quotient_by_squared_radical", Fraction(quotient),
        )
    if family_id == R04:
        left_rad = rng.randint(2, 12)
        right_rad = rng.randint(2, min(12, 100 // left_rad))
        left_coeff, right_coeff = rng.randint(1, 5), rng.randint(1, 5)
        expression = (
            f"{left_coeff}*sqrt({left_rad})*{right_coeff}*sqrt({right_rad})"
            f"*sqrt({left_rad * right_rad})"
        )
        return _build(
            R04, seed, expression, (left_rad, right_rad, left_coeff, right_coeff),
            (
                "Сгруппируйте корни и используйте √a·√b = √(ab) для неотрицательных a и b.",
                (
                    f"Под корнем получится квадрат числа {left_rad * right_rad}: "
                    f"√({left_rad * right_rad}²) = {left_rad * right_rad}."
                ),
            ),
            (
                f"{left_coeff}·{right_coeff}·√({left_rad}·{right_rad}·{left_rad * right_rad})"
                f" = {left_coeff * right_coeff}·{left_rad * right_rad}"
                f" = {left_coeff * right_coeff * left_rad * right_rad}.",
                f"Ответ: {left_coeff * right_coeff * left_rad * right_rad}.",
            ),
            "multiply_three_radicals",
            Fraction(left_coeff * right_coeff * left_rad * right_rad),
        )
    if family_id == R08:
        radicand = rng.randint(2, 80)
        while isqrt(radicand) ** 2 == radicand:
            radicand = rng.randint(2, 80)
        coefficient = rng.randint(1, 7)
        expression = f"(sqrt({radicand})+{coefficient})**2-2*{coefficient}*sqrt({radicand})"
        answer = radicand + coefficient**2
        return _build(
            R08, seed, expression, (radicand, coefficient),
            (
                "Раскройте квадрат суммы; смешанный член сократится с последним слагаемым.",
                f"После сокращения останется {radicand} + {coefficient}².",
            ),
            (f"n + {coefficient}² = {radicand} + {coefficient**2}.", f"Ответ: {answer}."),
            "binomial_square_cancel_radical",
            Fraction(answer),
        )
    raise ValueError(f"OGE-8 family is not enabled: {family_id}")


def policy_for_snapshot(snapshot: dict[str, object]) -> AnswerPolicy | None:
    family = snapshot.get("family_id")
    policy_id = snapshot.get("answer_policy_id")
    version = snapshot.get("answer_policy_version")
    if isinstance(family, str) and isinstance(policy_id, str) and isinstance(version, str):
        return POLICIES_BY_SNAPSHOT.get((family, policy_id, version))
    return None


def verify_problem(problem: Oge8Problem) -> bool:
    family_version = problem.family_id, problem.generator_version
    if problem.family_id not in ENABLED_FAMILIES and family_version not in _NEW_EXAM_BUILDERS:
        return False
    try:
        if (
            problem.family_id == R13
            or family_version == (R08, BINOMIAL_SQUARE_EXAM_VERSION)
            or family_version in _EXAM_BUILDERS
            or family_version in _NEW_EXAM_BUILDERS
            or family_version == (R02, NESTED_POWER_EXAM_VERSION)
        ):
            return problem == generate(problem.family_id, problem.seed, problem.generator_version)
        exact = _oracle_text(problem.condition)
        return (
            exact == problem.exact_value
            and problem.condition == f"Вычислите: {problem.expression}"
            and POLICY.format(exact) == problem.correct_answer
            and problem.fingerprint
            == hashlib.sha256(
                (
                    f"{problem.family_id}|{POLICY.policy_id}|{problem.condition}|"
                    f"{problem.correct_answer}"
                ).encode()
            ).hexdigest()
        )
    except (SyntaxError, TypeError, ValueError, ZeroDivisionError):
        return False
