"""Deterministic OGE-7 text families with exact rational arithmetic."""

from __future__ import annotations

import hashlib
import math
import random
import re
from dataclasses import dataclass
from fractions import Fraction
from typing import cast
from uuid import NAMESPACE_URL, uuid5

from app.math.answer_policy import AnswerFormat, AnswerPolicy

GENERATOR_VERSION = "0.4.0"
FRAC_INTERVAL_PRACTICE_VERSION = "0.5.0"
ROOT_BOUNDS_EXAM_VERSION = "0.6.0"
FRAC_INTERVAL_EXAM_VERSION = "0.7.0"
ROOT_INTERVAL_VERSION = "0.8.0"
ROOT_BOUNDS_FAMILY = "OGE07-C02"
_ROOT_BOUNDS_RADICANDS = tuple(n for n in range(5, 400) if math.isqrt(n) ** 2 != n)
FRAC_INTERVAL_FAMILY = "OGE07-C04"
ROOT_INTERVAL_FAMILY = "OGE07-C03"
LEGACY_GENERATOR_VERSIONS = frozenset({"0.3.0"})
# Keep numeric parameters stable for this explanation-only revision.
_PARAMETER_STREAM_VERSION = "0.2.0"
FAMILIES = tuple(f"OGE07-C{i:02}" for i in range(1, 7))
ENABLED_FAMILIES: tuple[str, ...] = (
    "OGE07-C01",
    "OGE07-C02",
    "OGE07-C03",
    "OGE07-C04",
    "OGE07-C06",
)
POLICY = AnswerPolicy("oge07.single-choice", "1", AnswerFormat.SINGLE_NUMBER)
SOURCES: dict[str, tuple[str, ...]] = {
    "OGE07-C01": ("317132", "353058"),
    "OGE07-C02": ("317223", "337311", "352483", "425018"),
    "OGE07-C03": ("337389", "406570"),
    "OGE07-C04": ("369728",),
    "OGE07-C05": ("311420",),
    "OGE07-C06": ("461837",),
}
FAMILY_STATUS = {family: "enabled" if family in ENABLED_FAMILIES else "hold" for family in FAMILIES}
FAMILY_STATUS["OGE07-C05"] = "hold_historical_source_structure_mismatch"
_NUM = r"(?:−|-)?\d+(?:,\d+)?(?:/\d+)?"


def _parse_number(raw: str) -> Fraction:
    raw = raw.strip().replace("−", "-").replace(",", ".")
    if "/" in raw:
        a, b = raw.split("/", 1)
        return Fraction(int(a), int(b))
    return Fraction(raw)


def _decimal(value: Fraction) -> str:
    """Render the finite decimals used by the generators without float math."""
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        return f"{value.numerator}/{value.denominator}"
    scale = max(twos, fives)
    multiplier = 2 ** (scale - twos) * 5 ** (scale - fives)
    n = value.numerator * multiplier
    sign = "−" if n < 0 else ""
    digits = str(abs(n)).rjust(scale + 1, "0")
    if not scale:
        return sign + digits
    return sign + digits[:-scale] + "," + digits[-scale:]


@dataclass(frozen=True, slots=True)
class Problem:
    problem_id: str
    family_id: str
    seed: int
    generator_version: str
    reference_ids: tuple[str, ...]
    condition: str
    options: tuple[str, str, str, str]
    correct_option_index: int
    hints: tuple[str, ...]
    solution: tuple[str, ...]
    fingerprint: str

    def to_snapshot(self) -> dict[str, object]:
        return {
            "problem_id": self.problem_id,
            "family_id": self.family_id,
            "seed": self.seed,
            "generator_version": self.generator_version,
            "reference_ids": list(self.reference_ids),
            "content_provenance": (
                "authored_practice" if self.generator_version == FRAC_INTERVAL_PRACTICE_VERSION
                else "generated_analogue"
            ),
            "condition": self.condition,
            "options": list(self.options),
            "correct_option_index": self.correct_option_index,
            "correct_answer": str(self.correct_option_index),
            "answer_policy_id": POLICY.policy_id,
            "answer_policy_version": POLICY.version,
            "hints": list(self.hints),
            "solution": list(self.solution),
            "fingerprint": self.fingerprint,
        }


def _build(
    family: str,
    seed: int,
    condition: str,
    options: list[str],
    correct: int,
    hints: tuple[str, ...],
    solution: tuple[str, ...],
    generator_version: str = GENERATOR_VERSION,
) -> Problem:
    options = options[:]
    correct_text = options[correct]
    random.Random(f"oge07-options:{family}:{seed}").shuffle(options)
    options_tuple = cast(tuple[str, str, str, str], tuple(options))
    index = options.index(correct_text) + 1
    solution = tuple(step.format(answer_index=index) for step in solution)
    fingerprint = hashlib.sha256(
        (family + "|" + condition + "|" + "|".join(sorted(options))).encode()
    ).hexdigest()
    pid = str(uuid5(NAMESPACE_URL, f"oge07:{generator_version}:{family}:{seed}"))
    return Problem(
        pid,
        family,
        seed,
        generator_version,
        () if generator_version == FRAC_INTERVAL_PRACTICE_VERSION else SOURCES[family],
        condition,
        options_tuple,
        index,
        hints,
        solution,
        fingerprint,
    )


def _exam_fraction_interval(seed: int) -> Problem:
    rng = random.Random(f"oge07:C04:{seed}:{FRAC_INTERVAL_EXAM_VERSION}")
    lower, upper = rng.choice(
        ((-7, -6), (-5, -4), (-3, -2), (-2, 1), (-1, 0), (0, 1), (1, 2), (2, 3), (3, 4), (5, 6))
    )
    denominator = rng.randint(7, 20)
    low, high = lower * denominator, upper * denominator
    numerator = rng.choice((low, rng.randrange(low + 1, high), high))
    distractors = rng.sample((low - 2, low - 1, high + 1, high + 2), 3)
    target = f"{numerator}/{denominator}"
    return _build(
        FRAC_INTERVAL_FAMILY,
        seed,
        f"Какая обыкновенная дробь принадлежит отрезку [{lower}; {upper}]?",
        [target, *(f"{value}/{denominator}" for value in distractors)],
        0,
        (
            "Умножьте обе границы на общий положительный знаменатель.",
            f"Подходящий числитель лежит между {low} и {high}, включая границы.",
        ),
        (
            f"{low} ≤ {numerator} ≤ {high}, поэтому {lower} ≤ {target} ≤ {upper}.",
            f"Ответ: {target}.",
        ),
        FRAC_INTERVAL_EXAM_VERSION,
    )


def _practice_fraction_interval(seed: int) -> Problem:
    rng = random.Random(f"oge07:{FRAC_INTERVAL_FAMILY}:{seed}:{FRAC_INTERVAL_PRACTICE_VERSION}")
    lower = rng.randint(-7, 6)
    upper = lower + rng.randint(1, 4)
    left_closed, right_closed = rng.choice(
        ((True, True), (True, False), (False, True), (False, False))
    )
    correct_den, left_den, right_den, fourth_den = rng.sample(range(2, 14), 4)
    interior = rng.randrange(lower * correct_den + 1, upper * correct_den)
    valid = [interior, interior]
    if left_closed:
        valid.append(lower * correct_den)
    if right_closed:
        valid.append(upper * correct_den)
    correct_num = rng.choice(valid)
    left_num = lower * left_den - 1
    right_num = upper * right_den + 1
    excluded_boundaries = ([lower] if not left_closed else []) + (
        [upper] if not right_closed else []
    )
    if excluded_boundaries:
        fourth_num = rng.choice(excluded_boundaries) * fourth_den
    else:
        bound, sign = rng.choice(((lower, -1), (upper, 1)))
        fourth_num = bound * fourth_den + sign
    left_bracket = "[" if left_closed else "("
    right_bracket = "]" if right_closed else ")"
    left_sign = "≤" if left_closed else "<"
    right_sign = "≤" if right_closed else "<"
    return _build(
        FRAC_INTERVAL_FAMILY,
        seed,
        f"Какая обыкновенная дробь принадлежит промежутку "
        f"{left_bracket}{lower}; {upper}{right_bracket}?",
        [
            f"{correct_num}/{correct_den}",
            f"{left_num}/{left_den}",
            f"{right_num}/{right_den}",
            f"{fourth_num}/{fourth_den}",
        ],
        0,
        (
            "Для каждой дроби умножьте обе границы на её положительный знаменатель.",
            f"Для границ проверяйте условие {lower} {left_sign} x {right_sign} {upper}.",
        ),
        (
            f"Для дроби со знаменателем {correct_den} проверяем: "
            f"{lower * correct_den} {left_sign} {correct_num} "
            f"{right_sign} {upper * correct_den}.",
            f"Значит, {lower} {left_sign} {correct_num}/{correct_den} {right_sign} {upper}.",
            "Ответ: вариант {answer_index}.",
        ),
        FRAC_INTERVAL_PRACTICE_VERSION,
    )


def _read_practice_interval(condition: str) -> tuple[Fraction, str, str, Fraction]:
    match = re.fullmatch(
        r"Какая обыкновенная дробь принадлежит промежутку ([\[(])(-?\d+); (-?\d+)([\])])\?",
        condition,
    )
    if match is None:
        raise ValueError("Invalid visible practice interval")
    left_bracket, raw_lower, raw_upper, right_bracket = match.groups()
    lower, upper = Fraction(raw_lower), Fraction(raw_upper)
    if lower >= upper:
        raise ValueError("Practice interval must have two ordered bounds")
    return lower, "≤" if left_bracket == "[" else "<", "≤" if right_bracket == "]" else "<", upper


def _validate_practice_explanation(problem: Problem) -> bool:
    lower, left_sign, right_sign, upper = _read_practice_interval(problem.condition)
    option = problem.options[problem.correct_option_index - 1]
    numerator, denominator = map(int, option.split("/"))
    hint = f"Для границ проверяйте условие {lower} {left_sign} x {right_sign} {upper}."
    proof = re.fullmatch(
        r"Для дроби со знаменателем (\d+) проверяем: "
        r"(-?\d+) (≤|<) (-?\d+) (≤|<) (-?\d+)\.",
        problem.solution[0],
    )
    chain_prefix = "Значит, "
    if not proof or not problem.solution[1].startswith(chain_prefix):
        return False
    chain = _read_chain(problem.solution[1][len(chain_prefix):])
    den, lo, lo_sign, n, hi_sign, hi = proof.groups()
    return (
        problem.hints[1] == hint
        and (int(den), int(lo), int(n), int(hi))
        == (denominator, int(lower) * denominator, numerator, int(upper) * denominator)
        and (lo_sign, hi_sign) == (left_sign, right_sign)
        and chain == (lower, left_sign, Fraction(option), right_sign, upper)
        and problem.solution[2] == f"Ответ: вариант {problem.correct_option_index}."
    )


def _exam_root_bounds(seed: int) -> Problem:
    rng = random.Random(f"oge07:{ROOT_BOUNDS_FAMILY}:{seed}:{ROOT_BOUNDS_EXAM_VERSION}")
    n = rng.choice(_ROOT_BOUNDS_RADICANDS)
    lower = math.isqrt(n)
    upper = lower + 1
    closed = rng.choice((True, False))
    condition = (
        f"Какому промежутку принадлежит число √{n}?"
        if closed
        else f"Между какими двумя последовательными целыми числами заключено число √{n}?"
    )
    starts = [lower, lower - 1, lower + 1, lower - 2]
    opts = [f"[{a}; {a + 1}]" if closed else f"между {a} и {a + 1}" for a in starts]
    problem = _build(
        ROOT_BOUNDS_FAMILY,
        seed,
        condition,
        opts,
        0,
        (
            "Сравните подкоренное число с квадратами соседних целых.",
            f"{lower}²={lower**2} < {n} < {upper}²={upper**2}.",
        ),
        (
            f"{lower**2} < {n} < {upper**2}, поэтому {lower} < √{n} < {upper}.",
            "Ответ: вариант {answer_index}.",
        ),
        ROOT_BOUNDS_EXAM_VERSION,
    )
    if not audit_explanation(problem):
        raise ValueError("Invalid visible OGE07 square-root bounds")
    return problem


def generate(family_id: str, seed: int, generator_version: str = GENERATOR_VERSION) -> Problem:
    if family_id == FRAC_INTERVAL_FAMILY and generator_version == FRAC_INTERVAL_EXAM_VERSION:
        problem = _exam_fraction_interval(seed)
        if not audit_explanation(problem):
            raise RuntimeError("Rendered closed interval failed its audit")
        return problem
    if family_id == ROOT_BOUNDS_FAMILY and generator_version == ROOT_BOUNDS_EXAM_VERSION:
        return _exam_root_bounds(seed)
    if family_id == FRAC_INTERVAL_FAMILY and generator_version == FRAC_INTERVAL_PRACTICE_VERSION:
        problem = _practice_fraction_interval(seed)
        if not audit_explanation(problem):
            raise RuntimeError("Rendered fraction interval practice failed its audit")
        return problem
    if (
        (
            generator_version not in {GENERATOR_VERSION, *LEGACY_GENERATOR_VERSIONS}
            and (family_id, generator_version) != (ROOT_INTERVAL_FAMILY, ROOT_INTERVAL_VERSION)
        )
        or family_id not in FAMILIES
    ):
        raise ValueError("Unsupported OGE07 family or generator version")
    rng = random.Random(f"oge07:{family_id}:{seed}:{_PARAMETER_STREAM_VERSION}")
    if generator_version == "0.3.0" and family_id == "OGE07-C03":
        a = rng.randrange(1, 8)
        b = a + rng.randrange(2, 6)
        target = rng.randrange(a * a, b * b + 1)
        other = [n for n in range(1, 100) if n != target and not (a * a <= n <= b * b)]
        vals = [target, *rng.sample(other, 3)]
        rng.shuffle(vals)
        idx = vals.index(target)
        opts = [f"√{n}" for n in vals]
        return _build(
            family_id,
            seed,
            f"Какое из чисел принадлежит отрезку [{a}; {b}]?",
            opts,
            idx,
            ("Для неотрицательного √n сравните n с квадратами концов.", f"{a * a} ≤ n ≤ {b * b}."),
            (
                f"Только подкоренное выражение {target} удовлетворяет {a * a} ≤ n ≤ {b * b}.",
                f"Ответ: √{target}.",
            ),
            generator_version,
        )
    if generator_version == "0.3.0" and family_id == "OGE07-C04":
        a = rng.randrange(-4, 4)
        b = a + rng.randrange(2, 6)
        den = rng.choice((2, 3, 4, 5, 10))
        p = rng.randrange(a * den, b * den + 1)
        x = Fraction(p, den)
        others = [
            Fraction(n, den)
            for n in range(a * den - 3, b * den + 4)
            if Fraction(n, den) != x and not (a <= Fraction(n, den) <= b)
        ]
        vals_c04 = [x, *rng.sample(others, 3)]
        rng.shuffle(vals_c04)
        idx = vals_c04.index(x)
        opts = [_decimal(v) for v in vals_c04]
        return _build(
            family_id,
            seed,
            f"Какое из чисел принадлежит отрезку [{a}; {b}]?",
            opts,
            idx,
            ("Сравните каждое число с концами отрезка.", f"{a} ≤ число ≤ {b}."),
            (f"Только {_decimal(x)} принадлежит [{a}; {b}].", f"Ответ: {_decimal(x)}."),
            generator_version,
        )
    if family_id == "OGE07-C01":
        q = rng.randrange(2, 101)
        p = rng.randrange(1, q)
        x = Fraction(p, q)
        lo = Fraction(x * 10 // 1, 10)
        if lo == x:
            lo -= Fraction(1, 10)
        hi = lo + Fraction(1, 10)
        if x == lo:
            relation = f"{_decimal(lo)} = {p}/{q} < {_decimal(hi)}."
        elif x == hi:
            relation = f"{_decimal(lo)} < {p}/{q} = {_decimal(hi)}."
        else:
            relation = f"{_decimal(lo)} < {p}/{q} < {_decimal(hi)}."
        bounds = [
            (lo, hi),
            (lo - Fraction(1, 5), lo - Fraction(1, 10)),
            (lo + Fraction(1, 5), lo + Fraction(3, 10)),
            (lo - Fraction(2, 5), lo - Fraction(3, 10)),
        ]
        opts = [f"[{_decimal(a)}; {_decimal(b)}]" for a, b in bounds]
        return _build(
            family_id,
            seed,
            f"Какой из указанных десятичных отрезков содержит число {p}/{q}?",
            opts,
            0,
            (
                "Сравните дробь с границами отрезков.",
                relation,
            ),
            (
                relation,
                "Ответ — единственный содержащий число отрезок.",
            ),
            generator_version,
        )
    if family_id == "OGE07-C02":
        n = rng.choice([v for v in range(5, 10_000) if math.isqrt(v) ** 2 != v])
        k = math.isqrt(n)
        opts = [
            f"между {k} и {k + 1}",
            f"между {k - 1} и {k}",
            f"между {k + 1} и {k + 2}",
            f"между {k - 2} и {k - 1}",
        ]
        return _build(
            family_id,
            seed,
            f"Между какими двумя последовательными целыми числами заключено число √{n}?",
            opts,
            0,
            (
                "Сравните n с квадратами последовательных целых.",
                f"{k}²={k * k} < {n} < {(k + 1) ** 2}={(k + 1) ** 2}.",
            ),
            (
                f"{k * k} < {n} < {(k + 1) ** 2}, поэтому {k} < √{n} < {k + 1}.",
                "Ответ: вариант {answer_index}.",
            ),
            generator_version,
        )
    if family_id == "OGE07-C03":
        a = rng.randrange(2, 10)
        b = a + 1
        targets = [n for n in range(a * a + 1, b * b) if math.isqrt(n) ** 2 != n]
        target = rng.choice(targets)
        lower_distractors = (a * a - 3, a * a - 2, a * a - 1)
        upper_distractors = (b * b + 1, b * b + 2, b * b + 3)
        lower_distractor = rng.choice(lower_distractors)
        upper_distractor = rng.choice(upper_distractors)
        remaining_distractors = tuple(
            value
            for value in (*lower_distractors, *upper_distractors)
            if value not in {lower_distractor, upper_distractor}
        )
        distractors = [lower_distractor, upper_distractor, rng.choice(remaining_distractors)]
        vals = [target, *distractors]
        rng.shuffle(vals)
        idx = vals.index(target)
        opts = [f"√{n}" for n in vals]
        relation = "≤" if generator_version == ROOT_INTERVAL_VERSION else "<"
        return _build(
            family_id,
            seed,
            f"Какое из чисел принадлежит отрезку [{a}; {b}]?",
            opts,
            idx,
            (
                "Для неотрицательного √n сравните подкоренное выражение с квадратами концов.",
                f"{a * a} {relation} n {relation} {b * b}.",
            ),
            (
                f"Только подкоренное выражение {target} удовлетворяет "
                f"{a * a} {relation} n {relation} {b * b}.",
                f"Ответ: √{target}.",
            ),
            generator_version,
        )
    if family_id == "OGE07-C04":
        den = rng.randrange(7, 21)
        numerators = [p for p in range(3 * den + 1, 4 * den) if math.gcd(p, den) == 1]
        numerator = rng.choice(numerators)
        close_distractors = (3 * den - 1, 3 * den - 2, 4 * den + 1, 4 * den + 2)
        values_c04 = [numerator, *rng.sample(close_distractors, 3)]
        rng.shuffle(values_c04)
        idx = values_c04.index(numerator)
        opts = [f"{value}/{den}" for value in values_c04]
        return _build(
            family_id,
            seed,
            "Какая обыкновенная дробь принадлежит отрезку [3; 4]?",
            opts,
            idx,
            (
                f"У всех дробей общий знаменатель {den}.",
                f"Сравните числители с {3 * den} и {4 * den}.",
            ),
            (
                f"{3 * den} < {numerator} < {4 * den}, поэтому 3 < {numerator}/{den} < 4.",
                f"Ответ: {numerator}/{den}.",
            ),
            generator_version,
        )
    if family_id == "OGE07-C05":
        left = rng.randrange(-10, 8)
        width = rng.randrange(3, 8)
        right = left + width
        target_c05 = Fraction(left * 10 + rng.randrange(1, width * 10), 10)
        vals_c05: list[Fraction] = [
            target_c05,
            target_c05 + width + 1,
            target_c05 - width - 1,
            Fraction(left),
            Fraction(right),
        ]
        vals_c05 = list(dict.fromkeys(vals_c05))
        vals_c05.remove(target_c05)
        vals_c05 = rng.sample(vals_c05, 3)
        vals_c05.append(target_c05)
        rng.shuffle(vals_c05)
        idx = vals_c05.index(target_c05)
        opts = [_decimal(v) for v in vals_c05]
        return _build(
            family_id,
            seed,
            f"Какое число лежит между {left} и {right}?",
            opts,
            idx,
            (
                "Для открытого промежутка границы не включаются.",
                f"Проверьте строгое условие {left} < x < {right}.",
            ),
            (
                f"Только {_decimal(target_c05)} удовлетворяет {left} < x < {right}.",
                f"Ответ: {_decimal(target_c05)}.",
            ),
            generator_version,
        )
    # C06: signed rational and its unique pair of consecutive integer bounds.
    den = rng.randrange(2, 12)
    p = rng.choice([v for v in range(-100, 101) if v % den])
    x = Fraction(p, den)
    floor = x.numerator // x.denominator
    opts = [
        f"между {floor} и {floor + 1}",
        f"между {floor - 2} и {floor - 1}",
        f"между {floor + 1} и {floor + 2}",
        f"между {floor - 1} и {floor}",
    ]
    return _build(
        family_id,
        seed,
        f"Между какими двумя последовательными целыми числами заключена дробь {p}/{den}?",
        opts,
        0,
        ("Используйте целую часть с учётом знака дроби.", f"{floor} < {p}/{den} < {floor + 1}."),
        (f"{floor} < {p}/{den} < {floor + 1}.", "Ответ: вариант {answer_index}."),
        generator_version,
    )


def audit_condition(
    family: str,
    condition: str,
    options: tuple[str, ...] | list[str],
    answer: int,
    generator_version: str = GENERATOR_VERSION,
) -> bool:
    """Parse only displayed text/options and independently establish one answer."""
    practice = (
        family == FRAC_INTERVAL_FAMILY and generator_version == FRAC_INTERVAL_PRACTICE_VERSION
    )
    varied_closed = (
        family == FRAC_INTERVAL_FAMILY and generator_version == FRAC_INTERVAL_EXAM_VERSION
    )
    bounded_roots = family == ROOT_BOUNDS_FAMILY and generator_version == ROOT_BOUNDS_EXAM_VERSION
    if (
        family not in FAMILIES
        or (
            not practice
            and not bounded_roots
            and not varied_closed
            and generator_version not in {GENERATOR_VERSION, *LEGACY_GENERATOR_VERSIONS}
            and (family, generator_version) != (ROOT_INTERVAL_FAMILY, ROOT_INTERVAL_VERSION)
        )
        or len(options) != 4
        or answer not in range(1, 5)
    ):
        return False
    if len(set(options)) != 4 or any(not option.strip() for option in options):
        return False
    try:
        if practice:
            lower, left_sign, right_sign, upper = _read_practice_interval(condition)
            if any(not re.fullmatch(r"-?\d+/[1-9]\d*", choice) for choice in options):
                return False
            practice_values = [Fraction(choice) for choice in options]
            if len(set(practice_values)) != 4:
                return False
            truths = [
                _relation_holds(lower, left_sign, value)
                and _relation_holds(value, right_sign, upper)
                for value in practice_values
            ]
        elif family == "OGE07-C01":
            match = re.fullmatch(
                r"Какой из указанных десятичных отрезков содержит число (\d+)/(\d+)\?", condition
            )
            if not match:
                return False
            value = Fraction(int(match[1]), int(match[2]))
            truths = []
            for option in options:
                bounds = re.fullmatch(r"\[([^;]+);\s*([^]]+)\]", option)
                if not bounds:
                    return False
                lo, hi = map(_parse_number, bounds.groups())
                truths.append(lo <= value <= hi)
        elif bounded_roots:
            item = _read_exam_root_bounds(condition)
            if item is None:
                return False
            n, closed = item
            expected_option = r"\[(\d+); (\d+)\]" if closed else r"между (\d+) и (\d+)"
            parsed_bounds = [re.fullmatch(expected_option, option) for option in options]
            if any(match is None for match in parsed_bounds):
                return False
            square_intervals = [
                (int(match[1]), int(match[2])) for match in parsed_bounds if match is not None
            ]
            if any(right != left + 1 for left, right in square_intervals):
                return False
            truths = [left**2 < n < right**2 for left, right in square_intervals]
        elif family == "OGE07-C02":
            match = re.fullmatch(
                r"Между какими двумя последовательными целыми числами заключено число √(\d+)\?",
                condition,
            )
            if not match:
                return False
            n = int(match[1])
            k = math.isqrt(n)
            if k * k == n:
                return False
            truths = [o == f"между {k} и {k + 1}" for o in options]
        elif family == "OGE07-C03":
            match = re.fullmatch(
                r"Какое из чисел принадлежит отрезку \[(\d+); (\d+)\]\?", condition
            )
            if not match:
                return False
            lo_c03, hi_c03 = map(int, match.groups())
            if lo_c03 < 0 or lo_c03 >= hi_c03:
                return False
            values = [re.fullmatch(r"√(\d+)", o) for o in options]
            if any(v is None for v in values):
                return False
            radicands = [int(v[1]) for v in values if v is not None]
            if generator_version in {*LEGACY_GENERATOR_VERSIONS, ROOT_INTERVAL_VERSION}:
                truths = [lo_c03 * lo_c03 <= n <= hi_c03 * hi_c03 for n in radicands]
            else:
                correct_radicand = radicands[answer - 1]
                if (
                    not lo_c03 * lo_c03 < correct_radicand < hi_c03 * hi_c03
                    or math.isqrt(correct_radicand) ** 2 == correct_radicand
                ):
                    return False
                truths = [lo_c03 * lo_c03 <= n <= hi_c03 * hi_c03 for n in radicands]
        elif varied_closed:
            match = re.fullmatch(
                r"Какая обыкновенная дробь принадлежит отрезку \[(-?\d+); (-?\d+)\]\?",
                condition,
            )
            if not match or any(not re.fullmatch(r"-?\d+/[1-9]\d*", o) for o in options):
                return False
            left_c04, right_c04 = map(int, match.groups())
            fractions_c04 = [Fraction(o) for o in options]
            if left_c04 >= right_c04 or len(set(fractions_c04)) != 4:
                return False
            truths = [left_c04 <= item <= right_c04 for item in fractions_c04]
        elif family == "OGE07-C04":
            if generator_version in LEGACY_GENERATOR_VERSIONS:
                match = re.fullmatch(
                    r"Какое из чисел принадлежит отрезку \[(-?\d+); (-?\d+)\]\?", condition
                )
                if not match:
                    return False
                lo_c04, hi_c04 = map(int, match.groups())
                if lo_c04 >= hi_c04:
                    return False
                values_c04 = [_parse_number(o) for o in options]
                truths = [lo_c04 <= x <= hi_c04 for x in values_c04]
            else:
                if condition != "Какая обыкновенная дробь принадлежит отрезку [3; 4]?":
                    return False
                parsed: list[tuple[int, int]] = []
                for option in options:
                    match_fraction = re.fullmatch(r"(\d+)/(\d+)", option)
                    if match_fraction is None:
                        return False
                    parsed.append((int(match_fraction[1]), int(match_fraction[2])))
                denominators = {denominator for _, denominator in parsed}
                if len(denominators) != 1 or not denominators or 0 in denominators:
                    return False
                denominator = next(iter(denominators))
                if denominator not in range(7, 21):
                    return False
                values_c04 = [Fraction(numerator, den) for numerator, den in parsed]
                truths = [3 < value < 4 for value in values_c04]
        elif family == "OGE07-C05":
            match = re.fullmatch(r"Какое число лежит между (-?\d+) и (-?\d+)\?", condition)
            if not match:
                return False
            lo_c05, hi_c05 = map(int, match.groups())
            if lo_c05 >= hi_c05:
                return False
            values_c05 = [_parse_number(o) for o in options]
            truths = [lo_c05 < x < hi_c05 for x in values_c05]
        else:  # OGE07-C06
            match = re.fullmatch(
                r"Между какими двумя последовательными целыми числами "
                r"заключена дробь (-?\d+)/(\d+)\?",
                condition,
            )
            if not match:
                return False
            x = Fraction(int(match[1]), int(match[2]))
            k = x.numerator // x.denominator
            if x == k:
                return False
            truths = [o == f"между {k} и {k + 1}" for o in options]
        return sum(truths) == 1 and truths[answer - 1]
    except (ValueError, ZeroDivisionError):
        return False


def _read_exam_root_bounds(condition: str) -> tuple[int, bool] | None:
    closed = re.fullmatch(r"Какому промежутку принадлежит число √(\d+)\?", condition)
    consecutive = re.fullmatch(
        r"Между какими двумя последовательными целыми числами заключено число √(\d+)\?",
        condition,
    )
    match = closed or consecutive
    if match is None:
        return None
    n = int(match[1])
    return (n, closed is not None) if n in _ROOT_BOUNDS_RADICANDS else None


def _relation_holds(left: Fraction, operator: str, right: Fraction) -> bool:
    if operator == "<":
        return left < right
    if operator == "≤":
        return left <= right
    if operator == "=":
        return left == right
    return False


def _read_chain(statement: str) -> tuple[Fraction, str, Fraction, str, Fraction] | None:
    match = re.fullmatch(
        rf"\s*({_NUM})\s*(≤|<|=)\s*({_NUM})\s*(≤|<|=)\s*({_NUM})\.?\s*",
        statement,
    )
    if not match:
        return None
    left, op_left, middle, op_right, right = match.groups()
    return _parse_number(left), op_left, _parse_number(middle), op_right, _parse_number(right)


def audit_explanation(problem: Problem) -> bool:
    """Independently check the mathematical claims in a visible text explanation."""
    if not audit_condition(
        problem.family_id,
        problem.condition,
        problem.options,
        problem.correct_option_index,
        problem.generator_version,
    ):
        return False
    try:
        family = problem.family_id
        if problem.generator_version == FRAC_INTERVAL_PRACTICE_VERSION:
            return _validate_practice_explanation(problem)
        if (
            family == FRAC_INTERVAL_FAMILY
            and problem.generator_version == FRAC_INTERVAL_EXAM_VERSION
        ):
            return problem == _exam_fraction_interval(problem.seed)
        if family == "OGE07-C01":
            match = re.fullmatch(
                r"Какой из указанных десятичных отрезков содержит число (\d+)/(\d+)\?",
                problem.condition,
            )
            if not match:
                return False
            value = Fraction(int(match[1]), int(match[2]))
            option_match = re.fullmatch(
                r"\[([^;]+);\s*([^]]+)\]", problem.options[problem.correct_option_index - 1]
            )
            if not option_match:
                return False
            expected_left, expected_right = map(_parse_number, option_match.groups())
            for statement in (problem.hints[1], problem.solution[0]):
                chain = _read_chain(statement)
                if chain is None:
                    return False
                left, op_left, middle, op_right, right = chain
                if (
                    (left, right) != (expected_left, expected_right)
                    or middle != value
                    or not _relation_holds(left, op_left, middle)
                    or not _relation_holds(middle, op_right, right)
                ):
                    return False
            return True
        if problem.generator_version == ROOT_BOUNDS_EXAM_VERSION:
            item = _read_exam_root_bounds(problem.condition)
            if item is None:
                return False
            radicand, _ = item
            lower = math.isqrt(radicand)
            upper = lower + 1
            return (
                problem.hints[1] == f"{lower}²={lower**2} < {radicand} < {upper}²={upper**2}."
                and problem.solution
                == (
                    f"{lower**2} < {radicand} < {upper**2}, "
                    f"поэтому {lower} < √{radicand} < {upper}.",
                    f"Ответ: вариант {problem.correct_option_index}.",
                )
            )
        if family == "OGE07-C02":
            match = re.fullmatch(
                r"Между какими двумя последовательными целыми числами заключено число √(\d+)\?",
                problem.condition,
            )
            if not match:
                return False
            radicand = int(match[1])
            lower = math.isqrt(radicand)
            upper = lower + 1
            hint = re.fullmatch(r"(\d+)²=(\d+) < (\d+) < (\d+)=(\d+)\.", problem.hints[1])
            solution = re.fullmatch(
                r"(\d+) < (\d+) < (\d+), поэтому (\d+) < √(\d+) < (\d+)\.",
                problem.solution[0],
            )
            answer_line = re.fullmatch(r"Ответ: вариант (\d+)\.", problem.solution[1])
            return bool(
                hint
                and solution
                and answer_line
                and tuple(map(int, hint.groups()))
                == (lower, lower * lower, radicand, upper * upper, upper * upper)
                and tuple(map(int, solution.groups()))
                == (lower * lower, radicand, upper * upper, lower, radicand, upper)
                and int(answer_line[1]) == problem.correct_option_index
                and problem.options[problem.correct_option_index - 1] == f"между {lower} и {upper}"
            )
        if family == "OGE07-C03":
            match = re.fullmatch(
                r"Какое из чисел принадлежит отрезку \[(\d+); (\d+)\]\?",
                problem.condition,
            )
            if not match:
                return False
            lower, upper = map(int, match.groups())
            closed = problem.generator_version in {
                *LEGACY_GENERATOR_VERSIONS, ROOT_INTERVAL_VERSION,
            }
            relation = "≤" if closed else "<"
            hint = re.fullmatch(rf"(\d+) {relation} n {relation} (\d+)\.", problem.hints[1])
            solution = re.fullmatch(
                rf"Только подкоренное выражение (\d+) удовлетворяет "
                rf"(\d+) {relation} n {relation} (\d+)\.",
                problem.solution[0],
            )
            answer = re.fullmatch(r"Ответ: √(\d+)\.", problem.solution[1])
            return bool(
                hint
                and solution
                and answer
                and tuple(map(int, hint.groups())) == (lower * lower, upper * upper)
                and tuple(map(int, solution.groups()))
                == (int(solution[1]), lower * lower, upper * upper)
                and (
                    lower * lower <= int(solution[1]) <= upper * upper
                    if closed
                    else lower * lower < int(solution[1]) < upper * upper
                )
                and (closed or math.isqrt(int(answer[1])) ** 2 != int(answer[1]))
                and answer[1] == solution[1]
                and problem.options[problem.correct_option_index - 1] == f"√{answer[1]}"
            )
        if family == "OGE07-C04":
            if problem.generator_version in LEGACY_GENERATOR_VERSIONS:
                match = re.fullmatch(
                    r"Какое из чисел принадлежит отрезку \[(-?\d+); (-?\d+)\]\?",
                    problem.condition,
                )
                if not match:
                    return False
                lower, upper = map(int, match.groups())
                hint = re.fullmatch(r"(-?\d+) ≤ число ≤ (-?\d+)\.", problem.hints[1])
                proof = re.fullmatch(
                    r"Только (.+) принадлежит \[(-?\d+); (-?\d+)\]\.",
                    problem.solution[0],
                )
                answer = re.fullmatch(r"Ответ: (.+)\.", problem.solution[1])
                if not hint or not proof or not answer:
                    return False
                value = _parse_number(proof[1])
                return bool(
                    tuple(map(int, hint.groups())) == (lower, upper)
                    and tuple(map(int, proof.groups()[1:])) == (lower, upper)
                    and lower <= value <= upper
                    and problem.options[problem.correct_option_index - 1] == proof[1] == answer[1]
                )
            if problem.condition != "Какая обыкновенная дробь принадлежит отрезку [3; 4]?":
                return False
            common_denominator = re.fullmatch(
                r"У всех дробей общий знаменатель (\d+)\.", problem.hints[0]
            )
            hint = re.fullmatch(r"Сравните числители с (\d+) и (\d+)\.", problem.hints[1])
            proof = re.fullmatch(
                r"(\d+) < (\d+) < (\d+), поэтому 3 < (\d+)/(\d+) < 4\.",
                problem.solution[0],
            )
            answer = re.fullmatch(r"Ответ: (\d+)/(\d+)\.", problem.solution[1])
            correct_option = problem.options[problem.correct_option_index - 1]
            if not common_denominator or not hint or not proof or not answer:
                return False
            den = int(common_denominator[1])
            target, upper = map(int, hint.groups())
            lower, numerator, proof_upper, proof_numerator, proof_den = map(int, proof.groups())
            answer_numerator, answer_den = map(int, answer.groups())
            return bool(
                lower == target == 3 * den
                and upper == proof_upper == 4 * den
                and numerator == proof_numerator == answer_numerator
                and proof_den == answer_den == den
                and 3 * den < numerator < 4 * den
                and correct_option == answer[1] + "/" + answer[2]
            )
        if family == "OGE07-C05":
            match = re.fullmatch(r"Какое число лежит между (-?\d+) и (-?\d+)\?", problem.condition)
            if not match:
                return False
            lower, upper = map(int, match.groups())
            hint = re.fullmatch(
                r"Проверьте строгое условие (-?\d+) < x < (-?\d+)\.", problem.hints[1]
            )
            proof = re.fullmatch(
                r"Только (.+) удовлетворяет (-?\d+) < x < (-?\d+)\.",
                problem.solution[0],
            )
            answer = re.fullmatch(r"Ответ: (.+)\.", problem.solution[1])
            if not hint or not proof or not answer:
                return False
            value = _parse_number(proof[1])
            return bool(
                tuple(map(int, hint.groups())) == (lower, upper)
                and tuple(map(int, proof.groups()[1:])) == (lower, upper)
                and lower < value < upper
                and problem.options[problem.correct_option_index - 1] == proof[1] == answer[1]
            )
        if family == "OGE07-C06":
            match = re.fullmatch(
                "Между какими двумя последовательными целыми числами "
                r"заключена дробь (-?\d+)/(\d+)\?",
                problem.condition,
            )
            if not match:
                return False
            value = Fraction(int(match[1]), int(match[2]))
            lower = value.numerator // value.denominator
            upper = lower + 1
            for statement in (problem.hints[1], problem.solution[0]):
                chain = _read_chain(statement)
                if chain is None:
                    return False
                left, op_left, middle, op_right, right = chain
                if (
                    (left, right, middle) != (Fraction(lower), Fraction(upper), value)
                    or op_left != "<"
                    or op_right != "<"
                    or not _relation_holds(left, op_left, middle)
                    or not _relation_holds(middle, op_right, right)
                ):
                    return False
            answer_line = re.fullmatch(r"Ответ: вариант (\d+)\.", problem.solution[1])
            return bool(
                answer_line
                and int(answer_line[1]) == problem.correct_option_index
                and problem.options[problem.correct_option_index - 1] == f"между {lower} и {upper}"
            )
    except (IndexError, ValueError, ZeroDivisionError):
        return False
    return False
