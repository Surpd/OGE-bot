from __future__ import annotations

import random
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from math import gcd, lcm
from uuid import NAMESPACE_URL, uuid5

from app.math.analysis import calculation_diagnostics
from app.math.answer_policy import decimal_places, format_decimal
from app.math.ast import (
    Binary,
    Decimal,
    Expr,
    FractionBar,
    FractionLiteral,
    Group,
    Integer,
    MixedNumber,
    evaluate,
    fraction_text,
    render,
)
from app.math.oracle import validate_rendered_problem
from app.math.problem import Problem, create_problem
from app.math.registry import (
    EXAM_SUBTRACTION_SPEC,
    FRACTION_SUBTRACTION_FAMILY,
    GENERATOR_SPECS,
    MIXED_NOTATION_FAMILY,
    PARENTHESIZED_FRACTIONS_FAMILY,
    SPEC_BY_ID,
    VARIED_ARITHMETIC_SPECS,
    GeneratorSpec,
)

GENERATOR_VERSION = "0.2.1"
FRACTION_ADDITION_PRACTICE_VERSION = "0.3.0"
UNIT_SUM_EXAM_VERSION = "0.4.0"
ARITHMETIC_EXAM_CONTENT_VERSION = "0.5.0"
ARITHMETIC_VARIATION_VERSION = "0.6.0"
ARITHMETIC_VARIATION_FAMILIES = tuple(VARIED_ARITHMETIC_SPECS)
_FRACTION_ADDITION_FAMILY = "OGE06-F001-ADD"
_UNIT_SUM_FAMILY = "OGE06-F003-UNIT-SUM"
MAX_CONSTRUCTION_ATTEMPTS = 8
SUPPORTED_FAMILIES = tuple(SPEC_BY_ID)
_FRACTION_DENOMINATORS = (2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 15, 20, 25, 30, 42, 50)
_FINITE_DENOMINATORS = (2, 4, 5, 10, 20, 25, 50, 100)
_FRACTION_ADD_ATOMS = tuple(
    sorted(
        {
            Fraction(numerator, denominator)
            for denominator in (2, 4, 5, 8, 10, 20, 25, 40, 50, 100)
            for numerator in range(1, min(4 * denominator, 50) + 1)
            if Fraction(numerator, denominator).denominator > 1
            and Fraction(numerator, denominator) < 4
        }
    )
)
_FRACTION_ADD_PAIRS = tuple(
    (left, right)
    for index, left in enumerate(_FRACTION_ADD_ATOMS)
    for right in _FRACTION_ADD_ATOMS[index:]
    if Fraction(101, 100) <= left + right <= Fraction(399, 100)
    and (decimal_places(left + right) or 0) <= 2
)
_FRACTION_DIVISORS = tuple(
    sorted(
        Fraction(numerator, denominator)
        for denominator in (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 50)
        for numerator in range(2, 51)
        if Fraction(numerator, denominator) <= 8
    )
)
_FRACTION_DIVISION_PAIRS = tuple(
    (target, divisor, target * divisor)
    for target in (Fraction(numerator, 100) for numerator in range(10, 200) if numerator % 10)
    for divisor in _FRACTION_DIVISORS
    if (target * divisor).denominator > 1
    and (target * divisor).numerator <= 100
    and (target * divisor).denominator <= 50
    and target * divisor <= 5
    and divisor.denominator > 1
)
_MIXED_SUBTRACTION_CASES = tuple(
    (whole, Fraction(numerator, 10))
    for whole in range(4, 16)
    for numerator in range(1, 81)
    if numerator % 10
    and Fraction(numerator, 10) < Fraction(2 * whole + 1, 2)
    and (Fraction(2 * whole + 1, 2) - Fraction(numerator, 10)).denominator == 10
)


# Non-integral operands in the observed range 6.5..9.6 over 1.2..4.1.
DECIMAL_QUOTIENT_PAIRS = tuple(
    (a, b) for a in range(65, 97) for b in range(12, 42)
    if a % 10 and b % 10 and a % b == 0 and 2 <= a // b <= 8
)
# Reversing the summands is the same construction. Include the source pair 30,42.
UNIT_SUM_PAIRS = tuple(
    (a, b) for a in range(2, 42) for b in range(a + 1, 43)
    if Fraction(a * b, a + b).denominator == 2
    and Fraction(5, 2) <= Fraction(a * b, a + b) <= Fraction(39, 2)
)


# Source-shaped sums can yield either an integer or a half-integer. For the
# difference, use smaller denominators than the catalogue specimen to keep the
# reciprocal and the mental arithmetic manageable.
_UNIT_FRACTION_CASES = {
    operator: tuple(
        (a, b)
        for a in range(2, 31)
        for b in range(a + 1, 41)
        if lcm(a, b) <= 120
        and (value := Fraction(a * b, b + (a if operator == "+" else -a))).denominator in {1, 2}
        and Fraction(5, 2) <= value <= 30
    )
    for operator in ("+", "-")
}


def _rng(family_id: str, seed: int) -> random.Random:
    return random.Random(f"{GENERATOR_VERSION}:{family_id}:{seed}")


def _fraction_atom(value: Fraction) -> Expr:
    if value.denominator == 1:
        return Integer(value.numerator)
    return FractionLiteral(value.numerator, value.denominator)


def _decimal_atom(value: Fraction, places: int) -> Decimal:
    scale = 10**places
    scaled = value * scale
    if scaled.denominator != 1:
        raise ValueError("Decimal rendering would lose exact digits")
    return Decimal(scaled.numerator, places)


def _positive_tenths(rng: random.Random, minimum_units: int, maximum_units: int) -> Fraction:
    units = rng.randint(minimum_units, maximum_units)
    return Fraction(units, 10)


def _positive_hundredths(rng: random.Random, minimum_units: int, maximum_units: int) -> Fraction:
    candidates = [n for n in range(minimum_units, maximum_units + 1) if n % 10]
    if not candidates:
        raise ValueError("No two-decimal target fits the requested range")
    return Fraction(rng.choice(candidates), 100)


def _make_problem(
    spec: GeneratorSpec,
    seed: int,
    expression: Expr,
    *,
    hints: tuple[str, ...],
    solution: tuple[str, ...],
    subtype: str,
    answer_value: Fraction | None = None,
    answer_suffix: str = "",
    condition_prefix: str = "Найдите значение выражения: ",
    generator_version: str = GENERATOR_VERSION,
    reference_ids: tuple[str, ...] | None = None,
) -> Problem:
    problem = create_problem(
        problem_id=str(
            uuid5(
                NAMESPACE_URL,
                f"oge-trainer:{spec.family_id}:{seed}:{generator_version}",
            )
        ),
        seed=seed,
        generator_version=generator_version,
        family_id=spec.family_id,
        reference_structure_id=spec.reference_structure_id,
        reference_ids=(
            reference_ids if reference_ids is not None
            else spec.source_ids if generator_version == GENERATOR_VERSION else ()
        ),
        subtype=subtype,
        expression=expression,
        answer_policy=spec.policy,
        hints=hints,
        solution=solution,
        answer_value=answer_value,
        answer_suffix=answer_suffix,
        condition_prefix=condition_prefix,
    )
    validate_rendered_problem(problem)
    return problem


def _fraction_add(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    first, second = rng.choice(_FRACTION_ADD_PAIRS)
    target = first + second
    expression = Binary("+", _fraction_atom(first), _fraction_atom(second))
    common = lcm(first.denominator, second.denominator)
    numerator = first.numerator * (common // first.denominator) + second.numerator * (
        common // second.denominator
    )
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Приведи дроби к общему знаменателю.",
            "Сложи числители, сократи результат и запиши точное конечное десятичное число.",
        ),
        solution=(
            f"Общий знаменатель: {common}.",
            f"{first} + {second} = {numerator}/{common} = {spec.policy.format(target)}.",
        ),
        subtype="ordinary_fraction_addition",
        condition_prefix="Вычислите: ",
    )


def _practice_fraction_add(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    # Each common denominator allows a terminating result even when an addend does not.
    scale = rng.choice((4, 8, 10, 12, 15, 20, 24, 25, 30, 40, 50, 60, 75, 100))
    step = scale // gcd(scale, 100)
    total = rng.choice(range(step, min(4 * scale, 301), step))
    cancellation = rng.choice((True, False))
    options = [
        n
        for n in (range(-min(2 * scale, 60) + 1, 0) if cancellation else range(1, total))
        if n % scale and (total - n) % scale and total - n <= 300
    ]
    if not options:
        raise RuntimeError("No compatible fractional summands")
    left = Fraction(rng.choice(options), scale)
    right = Fraction(total, scale) - left
    if rng.choice((True, False)):
        left, right = right, left

    def displayed(value: Fraction) -> FractionLiteral:
        multipliers = [
            factor for factor in (1, 2, 3, 4)
            if scale % (factor * value.denominator) == 0
            and abs(factor * value.numerator) <= 300
        ]
        factor = rng.choice(multipliers)
        return FractionLiteral(factor * value.numerator, factor * value.denominator)

    first, second = displayed(left), displayed(right)
    expression = Binary("+", first, Group(second) if second.numerator < 0 else second)
    common = lcm(first.denominator, second.denominator)
    converted_left = first.numerator * (common // first.denominator)
    converted_right = second.numerator * (common // second.denominator)
    numerator = converted_left + converted_right
    value = Fraction(numerator, common)
    right_text = f"{converted_right}/{common}"
    if converted_right < 0:
        right_text = f"({right_text})"
    problem = _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Найди общий знаменатель или сначала сократи одну из дробей.",
            "Сложи числители со знаками, затем сократи результат.",
        ),
        solution=(
            f"Общий знаменатель: {common}.",
            f"После приведения: {converted_left}/{common} + {right_text}.",
            f"Сумма числителей равна {numerator}.",
            f"Получаем {numerator}/{common} = {spec.policy.format(value)}.",
        ),
        subtype="ordinary_fraction_addition_practice",
        condition_prefix="Вычислите: ",
        generator_version=FRACTION_ADDITION_PRACTICE_VERSION,
    )
    # Reordering and rescaling equivalent fractions do not create a fresh condition.
    low, high = sorted((left, right))
    canonical = Binary("+", _fraction_atom(low), _fraction_atom(high))
    text = f"Вычислите: {render(canonical)}"
    identity = f"{spec.family_id}|{spec.policy.policy_id}|{text}|{problem.correct_answer}"
    return replace(problem, fingerprint=sha256(identity.encode()).hexdigest())


def _fraction_subtract(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    for _ in range(256):
        magnitude = Fraction(rng.randint(1, 5), 10)
        denominator = rng.choice(_FINITE_DENOMINATORS)
        left = Fraction(rng.randint(1, min(denominator * 2, 50)), denominator)
        right = left + magnitude
        if left.denominator > 1 and right.denominator > 1:
            break
    else:
        raise RuntimeError("Could not construct two non-integer fractional subtrahends")
    expression = Binary("-", _fraction_atom(left), _fraction_atom(right))
    common = lcm(left.denominator, right.denominator)
    left_numerator = left.numerator * (common // left.denominator)
    right_numerator = right.numerator * (common // right.denominator)
    result = left - right
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Приведи дроби к общему знаменателю.",
            "Вычитай из меньшего значения большее; проверь знак результата.",
        ),
        solution=(
            f"Общий знаменатель: {common}.",
            f"{left_numerator}/{common} − {right_numerator}/{common} = "
            f"{fraction_text(result)} = {spec.policy.format(result)}.",
        ),
        subtype="ordinary_fraction_subtraction_negative_result",
        condition_prefix="Вычислите: ",
    )


def _fraction_multiply(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    target = Fraction(rng.choice([n for n in range(1, 51) if n % 10]), 10)
    right_candidates = [
        Fraction(1, 2),
        Fraction(2, 3),
        Fraction(3, 4),
        Fraction(4, 5),
        Fraction(3, 2),
        Fraction(5, 4),
    ]
    right_candidates = [
        value
        for value in right_candidates
        if (target / value).denominator > 1
        and (target / value).numerator <= 100
        and (target / value).denominator <= 50
    ]
    if not right_candidates:
        raise RuntimeError("No source-shaped fraction factors for selected target")
    right = rng.choice(right_candidates)
    left = target / right
    if left.denominator == 1 or right.denominator == 1:
        raise RuntimeError("Multiplication prototype requires two displayed fractions")
    expression = Binary("*", _fraction_atom(left), _fraction_atom(right))
    product = left * right
    cancel_left_numerator = gcd(abs(left.numerator), right.denominator)
    cancel_right_numerator = gcd(abs(right.numerator), left.denominator)
    reduced_left = Fraction(
        left.numerator // cancel_left_numerator,
        left.denominator // cancel_right_numerator,
    )
    reduced_right = Fraction(
        right.numerator // cancel_right_numerator,
        right.denominator // cancel_left_numerator,
    )
    if cancel_left_numerator > 1 or cancel_right_numerator > 1:
        reduction_step = (
            f"Перекрёстно сокращаем: {fraction_text(left)} · {fraction_text(right)} = "
            f"{fraction_text(reduced_left)} · {fraction_text(reduced_right)}."
        )
    else:
        reduction_step = (
            f"Перемножаем числители и знаменатели: "
            f"{left.numerator * right.numerator}/{left.denominator * right.denominator}."
        )
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Перемножь числители и знаменатели; до умножения можно выполнить сокращение.",
            "Сократи полученную дробь и переведи её в конечную десятичную запись.",
        ),
        solution=(
            reduction_step,
            f"Получаем {fraction_text(product)} = {spec.policy.format(target)}.",
        ),
        subtype="ordinary_fraction_multiplication",
    )


def _fraction_divide(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    target, divisor, dividend = rng.choice(_FRACTION_DIVISION_PAIRS)
    expression = Binary("/", Group(_fraction_atom(dividend)), Group(_fraction_atom(divisor)))
    reciprocal = Fraction(divisor.denominator, divisor.numerator)
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Замени деление умножением на дробь, обратную делителю.",
            "Сократи множители и запиши результат конечной десятичной дробью.",
        ),
        solution=(
            f"{fraction_text(dividend)} : {fraction_text(divisor)} = "
            f"{fraction_text(dividend)} · {fraction_text(reciprocal)}.",
            f"Сокращаем и получаем {spec.policy.format(target)}.",
        ),
        subtype="ordinary_fraction_division",
    )


def _reciprocal_sum(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    a, denominator_b = rng.choice(UNIT_SUM_PAIRS)
    target = Fraction(a * denominator_b, a + denominator_b)
    inner = Binary("+", FractionLiteral(1, a), FractionLiteral(1, denominator_b))
    expression = Binary("/", Integer(1), Group(inner))
    product = a * denominator_b
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Сначала вычисли сумму дробей в знаменателе.",
            "Разделить 1 на полученную дробь — значит умножить на обратную дробь.",
        ),
        solution=(
            f"В знаменателе: 1/{a} + 1/{denominator_b} = {a + denominator_b}/{product}.",
            f"Обращаем дробь: {product}/{a + denominator_b} = {spec.policy.format(target)}.",
        ),
        subtype="reciprocal_of_sum_of_two_unit_fractions",
    )


def _exam_reciprocal_of_unit_fractions(
    seed: int, rng: random.Random, spec: GeneratorSpec,
) -> Problem:
    operator = rng.choice(("+", "-"))
    a, b = rng.choice(_UNIT_FRACTION_CASES[operator])
    left, right = Fraction(1, a), Fraction(1, b)
    denominator = left + right if operator == "+" else left - right
    common = lcm(a, b)
    numerator = (denominator * common).numerator
    reciprocal = 1 / denominator
    inner = Binary(operator, FractionLiteral(1, a), FractionLiteral(1, b))
    operation = "сумму" if operator == "+" else "разность"
    mark = "+" if operator == "+" else "−"
    return _make_problem(
        spec,
        seed,
        Binary("/", Integer(1), Group(inner)),
        hints=(
            f"Сначала вычисли {operation} дробей в знаменателе.",
            "Разделить 1 на полученную дробь значит умножить на обратную дробь.",
        ),
        solution=(
            f"Общий знаменатель {common}: 1/{a} {mark} 1/{b} = {numerator}/{common}.",
            f"Обращаем дробь: {common}/{numerator} = {spec.policy.format(reciprocal)}.",
        ),
        subtype=(
            "reciprocal_of_sum_of_two_unit_fractions"
            if operator == "+"
            else "reciprocal_of_difference_of_two_unit_fractions"
        ),
        generator_version=UNIT_SUM_EXAM_VERSION,
        reference_ids=("463020",) if operator == "+" else ("341664", "316709"),
    )


def _decimal_add(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    target_units = rng.choice([n for n in range(67, 172) if n % 10])
    valid_splits = [
        first
        for first in range(29, 94)
        if first < target_units
        and 29 <= target_units - first <= 93
        and first % 10 != 0
        and (target_units - first) % 10 != 0
    ]
    if not valid_splits:
        raise RuntimeError("No decimal addends satisfy the source-shaped answer policy")
    first_units = rng.choice(valid_splits)
    second_units = target_units - first_units
    first = Fraction(first_units, 10)
    second = Fraction(second_units, 10)
    target = Fraction(target_units, 10)
    expression = Binary("+", _decimal_atom(first, 1), _decimal_atom(second, 1))
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Сложи десятичные дроби, совместив запятые.",
            "Сохрани один знак после запятой; округление не требуется.",
        ),
        solution=(
            f"{render(expression)} = {spec.policy.format(target)}.",
            "Складываем десятые и единицы отдельно.",
        ),
        subtype="decimal_addition_single_operation",
    )


def _decimal_subtract(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    negative = rng.randrange(5) < 4
    magnitude_units = rng.choice(
        [n for n in range(5, 46) if n % 10] if negative else [n for n in range(1, 46) if n % 10]
    )
    magnitude = Fraction(magnitude_units, 10)
    base_candidates = [
        units
        for units in range(17, 95 - magnitude_units)
        if units % 10 != 0 and (units + magnitude_units) % 10 != 0
    ]
    if not base_candidates:
        raise RuntimeError("No source-shaped decimal minuends are available")
    base_units = rng.choice(base_candidates)
    base = Fraction(base_units, 10)
    first, second = (base, base + magnitude) if negative else (base + magnitude, base)
    target = first - second
    expression = Binary("-", _decimal_atom(first, 1), _decimal_atom(second, 1))
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Вычитай по разрядам, совместив запятые.",
            "Если вычитаемое больше уменьшаемого, ответ будет отрицательным.",
        ),
        solution=(
            f"{render(expression)} = {spec.policy.format(target)}.",
            "Выполняем вычитание точно, без округления.",
        ),
        subtype="decimal_subtraction_one_decimal_place",
    )


def _decimal_multiply(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    for _ in range(128):
        left_units = rng.choice([n for n in range(16, 97) if n % 10 != 0])
        right_units = rng.choice([n for n in range(16, 97) if n % 10 != 0])
        product_units = left_units * right_units
        if 816 <= product_units <= 2016 and product_units % 10 != 0:
            break
    else:
        raise RuntimeError("Could not construct a two-place decimal product")
    left = Fraction(left_units, 10)
    right = Fraction(right_units, 10)
    target = Fraction(product_units, 100)
    expression = Binary("*", _decimal_atom(left, 1), _decimal_atom(right, 1))
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Умножь числа без запятых.",
            "В произведении отдели две цифры после запятой — по одной от каждого множителя.",
        ),
        solution=(
            f"{left_units} · {right_units} = {product_units}.",
            f"В двух множителях всего два десятичных знака: ответ {spec.policy.format(target)}.",
        ),
        subtype="decimal_multiplication_two_one_decimal_operands",
    )


def _mixed_number_subtract(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    whole, target = rng.choice(_MIXED_SUBTRACTION_CASES)
    numerator, denominator = 1, 2
    mixed_value = Fraction(whole * denominator + numerator, denominator)
    decimal_value = mixed_value - target
    expression = Binary(
        "-", MixedNumber(whole, numerator, denominator), _decimal_atom(decimal_value, 1)
    )
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            f"Преобразуй смешанное число {whole} 1/2 в неправильную дробь.",
            "Запиши десятичную дробь как обыкновенную и выполни вычитание точно.",
        ),
        solution=(
            f"{whole} 1/2 = {mixed_value}.",
            f"{fraction_text(mixed_value)} − {format_decimal(decimal_value)} = "
            f"{spec.policy.format(target)}.",
        ),
        subtype="mixed_number_minus_decimal",
    )


def _reduced_numerator(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    for _ in range(256):
        d1 = rng.choice(tuple(d for d in _FRACTION_DENOMINATORS if d <= 14))
        d2 = rng.choice(tuple(d for d in _FRACTION_DENOMINATORS if d <= 14))
        n1 = rng.randint(1, d1 - 1)
        n2 = rng.randint(1, d2 - 1)
        value = Fraction(n1, d1) - Fraction(n2, d2)
        if 0 < value < 1 and value.numerator <= 20 and value.denominator > 1:
            break
    else:
        raise RuntimeError("Could not construct a positive reduced fraction")
    expression = Binary("-", FractionLiteral(n1, d1), FractionLiteral(n2, d2))
    suffix = (
        ". Представьте результат в виде несократимой обыкновенной дроби. "
        "В ответ запишите числитель этой дроби"
    )
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Сначала выполни вычитание как обыкновенных дробей.",
            "Сократи результат до несократимой дроби; в ответе требуется только числитель.",
        ),
        solution=(
            f"Значение выражения: {fraction_text(value)}.",
            f"Дробь несократима; её числитель — {value.numerator}.",
        ),
        subtype="reduced_fraction_numerator",
        answer_value=Fraction(value.numerator),
        answer_suffix=suffix,
    )


def _prescribed_denominator_numerator(
    seed: int, rng: random.Random, spec: GeneratorSpec
) -> Problem:
    for _ in range(256):
        d1 = rng.choice((4, 5, 6, 7, 8, 9, 10, 12, 14))
        d2 = rng.choice((4, 5, 6, 7, 8, 9, 10, 12, 14))
        common = lcm(d1, d2)
        denominator = common * rng.choice((2, 3))
        if denominator > 140:
            continue
        n1 = rng.randint(1, d1 - 1)
        n2 = rng.randint(1, d2 - 1)
        answer_numerator = n1 * (denominator // d1) - n2 * (denominator // d2)
        if 1 <= answer_numerator <= 40 and denominator <= 100:
            break
    else:
        raise RuntimeError("Could not construct the prescribed-denominator task")
    expression = Binary("-", FractionLiteral(n1, d1), FractionLiteral(n2, d2))
    suffix = (
        f". Запишите выражение в виде дроби со знаменателем {denominator}. "
        "В ответ запишите числитель полученной дроби"
    )
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Приведи обе дроби к указанному знаменателю.",
            "Вычти полученные числители; эту дробь сокращать не нужно.",
        ),
        solution=(
            f"Числители после приведения: {n1 * (denominator // d1)} и {n2 * (denominator // d2)}.",
            f"Разность равна {answer_numerator}/{denominator}; ответ — {answer_numerator}.",
        ),
        subtype="fraction_numerator_with_prescribed_denominator",
        answer_value=Fraction(answer_numerator),
        answer_suffix=suffix,
    )


def _decimal_quotient_bar(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    numerator_units, denominator_units = rng.choice(DECIMAL_QUOTIENT_PAIRS)
    quotient = numerator_units // denominator_units
    numerator = Fraction(numerator_units, 10)
    denominator = Fraction(denominator_units, 10)
    expression = FractionBar(_decimal_atom(numerator, 1), _decimal_atom(denominator, 1))
    exact = Fraction(quotient)
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(
            "Умножь числитель и знаменатель на 10, чтобы убрать запятые.",
            "Раздели полученные целые числа.",
        ),
        solution=(
            f"{format_decimal(numerator)} / {format_decimal(denominator)} = "
            f"{numerator_units} / {denominator_units}.",
            f"Выполняем деление: {spec.policy.format(exact)}.",
        ),
        subtype="decimal_division_written_as_fraction_bar",
    )


def _mixed_notation(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    denominator = rng.choice((2, 4, 5, 10, 20, 25, 50))
    numerator = rng.choice([n for n in range(1, denominator) if gcd(n, denominator) == 1])
    fraction = Fraction(numerator, denominator)
    decimal = _positive_tenths(rng, 1, 49)
    answer = fraction + decimal
    return _make_problem(
        spec, seed, Binary("+", _fraction_atom(fraction), _decimal_atom(decimal, 1)),
        hints=("Запишите обыкновенную дробь десятичной.",
               "При сложении располагайте запятые друг под другом."),
        solution=(f"{fraction} = {format_decimal(fraction)}.",
                  f"{format_decimal(fraction)} + {format_decimal(decimal)} = "
                  f"{spec.policy.format(answer)}."),
        subtype="add_ordinary_and_decimal",
        generator_version=ARITHMETIC_EXAM_CONTENT_VERSION,
        reference_ids=("343109",),
    )


def _parenthesized_fractions(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    if rng.randrange(2):
        denominator = rng.choice((6, 8, 12, 15, 20, 24, 30))
        d1, d2 = rng.sample([d for d in range(2, denominator + 1) if denominator % d == 0], 2)
        left = Fraction(rng.randrange(1, 2 * d1), d1)
        right = Fraction(rng.randrange(1, 2 * d2), d2)
        total = left + right
        # Make the divisor's numerator a factor of the sum's numerator to allow cancellation.
        candidates = [
            (n, k)
            for n in range(1, 8) if total.numerator % n == 0
            for k in range(2, min(9, 90 // total.denominator, 120 * n // total.numerator) + 1)
            if gcd(n, total.denominator * k) == 1 and n < total.denominator * k
        ]
        if not candidates:
            raise RuntimeError("Divisor or answer exceeds the manual budget")
        divisor_numerator, factor = rng.choice(candidates)
        divisor = Fraction(divisor_numerator, total.denominator * factor)
        expression = Binary("/", Group(Binary("+", _fraction_atom(left), _fraction_atom(right))),
                            Group(_fraction_atom(divisor)))
        answer = Fraction(total.numerator, divisor_numerator) * factor
        subtype = "divide_sum_of_ordinary_fractions"
        source = "314288"
        final_hint = "Чтобы разделить на дробь, умножьте на обратную ей дробь."
        last_step = (
            f"{fraction_text(total)} · ({fraction_text(1 / divisor)}) "
            f"= {spec.policy.format(answer)}."
        )
    else:
        d1, d2 = rng.choice(((2, 4), (2, 5), (4, 5), (2, 10), (4, 10)))
        a, b = rng.randint(1, 4), rng.randint(1, 4)
        n1, n2 = rng.randrange(1, d1), rng.randrange(1, d2)
        left, right = Fraction(a * d1 + n1, d1), Fraction(b * d2 + n2, d2)
        total = left + right
        factor = rng.randint(2, min(16, 120 // total))
        expression = Binary("*", Group(Binary("+", MixedNumber(a, n1, d1), MixedNumber(b, n2, d2))),
                            Integer(factor))
        answer = total * factor
        subtype = "multiply_sum_of_mixed_numbers"
        source = "337385"
        final_hint = "Умножайте число на результат в скобках. Перед умножением можно сократить."
        last_step = f"{fraction_text(total)} · {factor} = {spec.policy.format(answer)}."
    common = lcm(left.denominator, right.denominator)
    numerator_left, numerator_right = int(left * common), int(right * common)
    return _make_problem(
        spec, seed, expression,
        hints=("Сначала выполните сложение в скобках, приведя дроби к общему знаменателю.",
               final_hint),
        solution=(f"Сумма в скобках: {numerator_left}/{common} + {numerator_right}/{common} "
                  f"= {fraction_text(total)}.", last_step),
        subtype=subtype,
        generator_version=ARITHMETIC_EXAM_CONTENT_VERSION,
        reference_ids=(source,),
    )


def _exam_fraction_subtract(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    left_d, right_d = rng.sample((2, 4, 5, 10, 20, 25, 50), 2)
    left_n = rng.choice([n for n in range(1, 2 * left_d) if gcd(n, left_d) == 1])
    right_n = rng.choice([n for n in range(1, 2 * right_d) if gcd(n, right_d) == 1])
    left, right = Fraction(left_n, left_d), Fraction(right_n, right_d)
    denominator = lcm(left_d, right_d)
    a, b = int(left * denominator), int(right * denominator)
    result = left - right
    return _make_problem(
        spec, seed, Binary("-", _fraction_atom(left), _fraction_atom(right)),
        hints=("Приведите дроби к наименьшему общему знаменателю.",
               "Вычтите числители в исходном порядке и запишите точное значение."),
        solution=(f"Получаем {a}/{denominator} − {b}/{denominator} = "
                  f"{(a-b)}/{denominator}.", f"Ответ {spec.policy.format(result)}."),
        subtype="fraction_difference_positive_or_negative",
        generator_version=ARITHMETIC_EXAM_CONTENT_VERSION,
        reference_ids=("314265", "480286", "100BALLNIK-2027-06-57"),
    )


_EXAM_BUILDERS = {
    FRACTION_SUBTRACTION_FAMILY: _exam_fraction_subtract,
    MIXED_NOTATION_FAMILY: _mixed_notation,
    PARENTHESIZED_FRACTIONS_FAMILY: _parenthesized_fractions,
}


_BUILDERS = {
    "OGE06-F003-UNIT-SUM": _reciprocal_sum,
    "OGE06-F004-DEC-DIV": _decimal_quotient_bar,
    "OGE06-F001-ADD": _fraction_add,
    "OGE06-F001-SUB": _fraction_subtract,
    "OGE06-F002-MUL": _fraction_multiply,
    "OGE06-F002-DIV": _fraction_divide,
    "OGE06-F004-DEC-ADD": _decimal_add,
    "OGE06-F004-DEC-SUB": _decimal_subtract,
    "OGE06-F004-DEC-MUL": _decimal_multiply,
    "OGE06-F006-MIXED-MINUS-DECIMAL": _mixed_number_subtract,
    "OGE06-F008-REDUCED-NUMERATOR": _reduced_numerator,
    "OGE06-F009-PRESCRIBED-NUMERATOR": _prescribed_denominator_numerator,
}


def _varied_fraction(family: str, rng: random.Random) -> tuple[Expr, str]:
    operation = _VARIED_OPERATIONS[family.rsplit("-", 1)[-1]]
    denominators = (2, 4, 5, 8, 10, 12, 16, 20, 25)
    first, second = rng.choices(denominators, k=2)
    left = FractionLiteral(rng.randint(1, min(2 * first, 24)), first)
    right = FractionLiteral(rng.randint(1, min(2 * second, 24)), second)
    if operation == "/":
        return Binary(operation, Group(left), Group(right)), "ordinary_fraction_division"
    return Binary(operation, left, right), "ordinary_fraction_calculation"


def _varied_decimal(family: str, rng: random.Random) -> tuple[Expr, str]:
    operation = _VARIED_OPERATIONS[family.rsplit("-", 1)[-1]]
    first, second = rng.choices((1, 2), k=2)
    if operation == "*":
        left = Decimal(rng.choice((4, 5, 6, 8, 12, 15, 16, 20, 24)), first)
        right = Decimal(rng.choice((5, 10, 15, 20, 25, 30, 40, 50, 75)), second)
    elif operation == "/":
        right = Decimal(rng.choice((5, 8, 12, 15, 16, 20, 24)), second)
        quotient = Fraction(rng.randint(2, 32), rng.choice((1, 4, 5, 10)))
        value = right.value * quotient
        places = decimal_places(value)
        if places is None or places > 2:
            raise RuntimeError("Quotient construction exceeds two operand places")
        left = _decimal_atom(value, max(first, places))
        return FractionBar(left, right), "decimal_division_written_as_fraction_bar"
    else:
        left = Decimal(rng.randint(12, 82), first)
        right = Decimal(rng.randint(12, 82), second)
    return Binary(operation, left, right), "decimal_calculation"


_VARIED_OPERATIONS = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/"}


def _varied_arithmetic(seed: int, rng: random.Random, spec: GeneratorSpec) -> Problem:
    family = spec.family_id
    if "MIXED-MINUS" in family:
        whole = rng.randint(2, 8)
        numerator, denominator = rng.choice(
            ((1, 2), (1, 4), (2, 4), (3, 5), (3, 4), (2, 5), (1, 8), (2, 8), (7, 10), (6, 10))
        )
        mixed = MixedNumber(whole, numerator, denominator)
        places = rng.choice((1, 2))
        expression: Expr = Binary("-", mixed, Decimal(rng.randint(11, 99), places))
        subtype = "mixed_number_minus_decimal"
    elif "DEC-" in family:
        expression, subtype = _varied_decimal(family, rng)
    else:
        expression, subtype = _varied_fraction(family, rng)
    operands = (
        (expression.left, expression.right) if isinstance(expression, Binary)
        else (expression.numerator, expression.denominator) if isinstance(expression, FractionBar)
        else ()
    )
    if any(isinstance(atom, Decimal) and atom.value.denominator == 1 for atom in operands):
        raise RuntimeError("The visible decimal operands must retain a nonzero fractional part")
    exact = evaluate(expression)
    try:
        shown = spec.policy.format(exact)
    except ValueError as exc:
        raise RuntimeError("Candidate does not fit the exact answer policy") from exc
    if "DEC-" in family:
        hint = "Представьте десятичные числа как дроби со знаменателями 10 или 100."
    elif "MIXED-MINUS" in family:
        hint = "Преобразуйте смешанное число в неправильную дробь."
    else:
        hint = "Выполняйте действие с точными дробями и сокращайте, где это возможно."
    if isinstance(expression, Binary):
        left, right = evaluate(expression.left), evaluate(expression.right)
        op = expression.operator
    elif isinstance(expression, FractionBar):
        left, right = evaluate(expression.numerator), evaluate(expression.denominator)
        op = "/"
    else:
        raise AssertionError("Expected a binary calculation")
    symbol = {"*": "·", "/": ":", "+": "+", "-": "−"}[op]
    work = f"({fraction_text(left)}) {symbol} ({fraction_text(right)}) = {fraction_text(exact)}."
    return _make_problem(
        spec,
        seed,
        expression,
        hints=(hint,),
        solution=(work, f"Ответ: {shown}."),
        subtype=subtype,
        generator_version=ARITHMETIC_VARIATION_VERSION,
        reference_ids=spec.source_ids,
    )


def generate(family_id: str, seed: int, generator_version: str = GENERATOR_VERSION) -> Problem:
    if family_id not in SPEC_BY_ID:
        raise ValueError(f"Unknown or disabled OGE task-6 family: {family_id}")
    practice = (
        generator_version == FRACTION_ADDITION_PRACTICE_VERSION
        and family_id == _FRACTION_ADDITION_FAMILY
    )
    varied_unit_fractions = (
        generator_version == UNIT_SUM_EXAM_VERSION and family_id == _UNIT_SUM_FAMILY
    )
    exam_builder = (
        _EXAM_BUILDERS.get(family_id)
        if generator_version == ARITHMETIC_EXAM_CONTENT_VERSION
        else None
    )
    varied = (
        generator_version == ARITHMETIC_VARIATION_VERSION and family_id in VARIED_ARITHMETIC_SPECS
    )
    if generator_version == GENERATOR_VERSION:
        if family_id not in _BUILDERS:
            raise ValueError(f"Unsupported generator version: {generator_version} for {family_id}")
    elif not (practice or varied_unit_fractions or exam_builder or varied):
        raise ValueError(f"Unsupported generator version: {generator_version}")
    if type(seed) is not int or seed < 0 or seed >= 2**63:
        raise ValueError("seed must be an integer in [0, 2**63)")
    spec = (
        EXAM_SUBTRACTION_SPEC
        if exam_builder and family_id == FRACTION_SUBTRACTION_FAMILY
        else SPEC_BY_ID[family_id]
    )
    if varied:
        spec = VARIED_ARITHMETIC_SPECS[family_id]
    retry_rng = random.Random(f"{generator_version}:{family_id}:{seed}:manual-retry")
    attempts = 3 * MAX_CONSTRUCTION_ATTEMPTS if varied else MAX_CONSTRUCTION_ATTEMPTS
    attempted_seeds = [seed]
    attempted_seeds.extend(retry_rng.randrange(2**63) for _ in range(attempts - 1))
    last_diagnostics: dict[str, int] = {}
    for attempt, construction_seed in enumerate(attempted_seeds, start=1):
        try:
            if varied:
                rng = random.Random(f"{generator_version}:{family_id}:{construction_seed}")
                problem = _varied_arithmetic(construction_seed, rng, spec)
            elif exam_builder:
                rng = random.Random(f"{generator_version}:{family_id}:{construction_seed}")
                problem = exam_builder(construction_seed, rng, spec)
            elif practice or varied_unit_fractions:
                rng = random.Random(f"{generator_version}:{family_id}:{construction_seed}")
                builder = _practice_fraction_add if practice else _exam_reciprocal_of_unit_fractions
                problem = builder(construction_seed, rng, spec)
            else:
                problem = _BUILDERS[family_id](
                    construction_seed, _rng(family_id, construction_seed), spec
                )
        except RuntimeError:
            continue
        if problem.exact_value != evaluate(problem.expression):
            raise AssertionError("Stored exact value differs from the AST")
        last_diagnostics = calculation_diagnostics(problem.expression)
        limits = spec.manual_limits
        if (
            last_diagnostics["max_intermediate_numerator"] > limits.max_intermediate_numerator
            or last_diagnostics["max_intermediate_denominator"]
            > limits.max_intermediate_denominator
            or last_diagnostics["max_common_denominator"] > limits.max_common_denominator
            or last_diagnostics["max_integer_factor"] > limits.max_integer_factor
            or last_diagnostics["estimated_manual_steps"] > limits.max_estimated_steps
        ):
            continue
        validate_rendered_problem(problem)
        return replace(problem, generation_attempts=attempt)
    raise RuntimeError(
        f"Could not construct a manually bounded task for {family_id} "
        f"after {attempts} attempts; last diagnostics={last_diagnostics}"
    )


def choose_family(seed: int) -> str:
    if type(seed) is not int or seed < 0 or seed >= 2**63:
        raise ValueError("seed must be an integer in [0, 2**63)")
    rng = random.Random(f"{GENERATOR_VERSION}:catalog-weighted-selection:{seed}")
    choice = rng.randrange(sum(spec.selection_weight for spec in GENERATOR_SPECS))
    for spec in GENERATOR_SPECS:
        if choice < spec.selection_weight:
            return spec.family_id
        choice -= spec.selection_weight
    raise AssertionError("Weighted family selection fell through")


def generate_random(seed: int, generator_version: str = GENERATOR_VERSION) -> Problem:
    family_id = choose_family(seed)
    return generate(family_id, seed, generator_version)


def training_rejection(problem: Problem) -> str | None:
    """Filter new issues only. Historical seeds still reproduce their original problems."""
    if problem.generator_version == ARITHMETIC_VARIATION_VERSION:
        return None
    if problem.family_id in {"OGE06-F001-SUB", "OGE06-F009-PRESCRIBED-NUMERATOR"}:
        expr = problem.expression
        if (
            isinstance(expr, Binary)
            and isinstance(expr.left, FractionLiteral)
            and isinstance(expr.right, FractionLiteral)
        ):
            if expr.left.denominator == expr.right.denominator:
                return "same_denominator"
    return None
