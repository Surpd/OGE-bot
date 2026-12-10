"""Exact, Telegram-independent generators for verified OGE task 10 structures."""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations, product
from math import comb
from typing import cast
from uuid import NAMESPACE_URL, uuid5

from app.math.answer_policy import AnswerFormat, AnswerPolicy, decimal_places
from app.math.probability_events import (
    DIAGRAM_QUESTIONS,
    REGION_NAMES,
    REGIONS,
    TREE_QUESTIONS,
    EventQuestion,
    rendered_event_matches,
)

GENERATOR_VERSION = "0.1.0"
DIAGRAM_GENERATOR_VERSION = "0.2.0"
COMPLEMENT_PRACTICE_VERSION = "0.3.0"
INDEPENDENT_TRIALS_VERSION = "0.4.0"
CONTEXT_VERSION = "0.5.0"
ANSWER_POLICY = AnswerPolicy(
    "oge10.probability-decimal",
    "1",
    AnswerFormat.SINGLE_NUMBER,
    max_decimal_places=3,
    max_absolute_value=1,
)

DRAW_CATEGORY = "OGE10-F001-DRAW-CATEGORY"
COMPLEMENT = "OGE10-F002-COMPLEMENT"
COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX = f"{COMPLEMENT}:probability:"
_COMPLEMENT_PROBABILITY_SOURCES = ("325457", "325502")
_COMPLEMENT_PROBABILITY_STATEMENT = re.compile(
    r"Вероятность, что новая ручка пишет плохо или не пишет, равна (0,\d{2})\. "
    r"Покупатель выбирает одну такую ручку\. "
    r"Найдите вероятность того, что ручка пишет хорошо\."
)
INDEPENDENT_TRIALS = "OGE10-F003-INDEPENDENT-TRIALS"
INDEPENDENT_TRIAL_FINGERPRINT_PREFIX = f"{INDEPENDENT_TRIALS}:"
EMPIRICAL = "OGE10-F006-EMPIRICAL-FREQUENCY"
DISJOINT_UNION = "OGE10-F007-DISJOINT-UNION-RESIDUAL"
REMAINDER_CATEGORY = "OGE10-F008-REMAINDER-CATEGORY"
OVERLAPPING_GROUP = "OGE10-F009-OVERLAPPING-GROUPS"

EULER_COUNTS = "OGE10-F005-EULER-COUNTS"
EULER_MASSES = "OGE10-F005-EULER-MASSES"
PROBABILITY_TREE = "OGE10-F005-TREE"
WEIGHTED_POINTS = "OGE10-F005-WEIGHTED-POINTS"
EQUAL_POINTS = "OGE10-F005-EQUAL-POINTS"
GRAPH_FAMILIES = (EULER_COUNTS, EULER_MASSES, PROBABILITY_TREE, WEIGHTED_POINTS, EQUAL_POINTS)

ENABLED_FAMILIES = (
    DRAW_CATEGORY,
    COMPLEMENT,
    REMAINDER_CATEGORY,
    DISJOINT_UNION,
    OVERLAPPING_GROUP,
    EMPIRICAL,
    *GRAPH_FAMILIES,
)

EXAM_FAMILIES = (*ENABLED_FAMILIES, INDEPENDENT_TRIALS)

SOURCE_IDS: dict[str, tuple[str, ...]] = {
    EQUAL_POINTS: ("472222", "472238", "472239"),
    WEIGHTED_POINTS: ("472255", "472259"),
    EULER_COUNTS: ("472228", "472237"),
    EULER_MASSES: ("472253", "472258"),
    PROBABILITY_TREE: ("472226", "472232", "472234"),
    DRAW_CATEGORY: ("132732", "311525"),
    COMPLEMENT: ("149", "132730"),
    REMAINDER_CATEGORY: ("132738",),
    DISJOINT_UNION: ("325580",),
    OVERLAPPING_GROUP: ("311512",),
    EMPIRICAL: ("132746", "132748"),
    INDEPENDENT_TRIALS: ("325486", "341364", "325498", "325492", "325496", "325494", "325490"),
}

CountForms = tuple[str, str, str]

_CHIPS: CountForms = ("фишка", "фишки", "фишек")
_TICKETS: CountForms = ("билет", "билета", "билетов")
_FLASHLIGHTS: CountForms = ("фонарик", "фонарика", "фонариков")
_CABINS: CountForms = ("кабинка", "кабинки", "кабинок")
_MARKERS: CountForms = ("маркер", "маркера", "маркеров")
_PEOPLE: CountForms = ("человек", "человека", "человек")


def counted_phrase(
    count: int,
    noun_forms: CountForms,
    adjective_forms: CountForms | None = None,
) -> str:
    """Render a numeric noun phrase with Russian 1 / 2–4 / 5+ agreement."""
    if count < 0:
        raise ValueError("Count cannot be negative")
    last_two = count % 100
    last = count % 10
    if last == 1 and last_two != 11:
        form_index = 0
    elif 2 <= last <= 4 and not 12 <= last_two <= 14:
        form_index = 1
    else:
        form_index = 2
    pieces = [str(count)]
    if adjective_forms is not None:
        pieces.append(adjective_forms[form_index])
    pieces.append(noun_forms[form_index])
    return " ".join(pieces)


@dataclass(frozen=True, slots=True)
class ProbabilityProblem:
    problem_id: str
    seed: int
    generator_version: str
    family_id: str
    reference_ids: tuple[str, ...]
    condition: str
    answer: Fraction
    correct_answer: str
    answer_policy_id: str
    answer_policy_version: str
    sample_space: tuple[frozenset[str], ...]
    event: dict[str, object]
    hints: tuple[str, str]
    solution: tuple[str, ...]
    fingerprint: str

    diagram: tuple[int, ...] = ()

    def to_snapshot(self) -> dict[str, object]:
        return {
            "problem_id": self.problem_id,
            "seed": self.seed,
            "generator_version": self.generator_version,
            "family_id": self.family_id,
            "reference_ids": list(self.reference_ids),
            "condition": self.condition,
            "correct_answer": self.correct_answer,
            "answer_policy_id": self.answer_policy_id,
            "answer_policy_version": self.answer_policy_version,
            **({"diagram_version": 1, "diagram": list(self.diagram)} if self.diagram else {}),
            "sample_space": [sorted(outcome) for outcome in self.sample_space],
            "event": self.event,
            "hints": list(self.hints),
            "solution": list(self.solution),
            "fingerprint": self.fingerprint,
        }


def _exact_answer(value: Fraction) -> str:
    places = decimal_places(value)
    if not 0 <= value <= 1 or places is None or places > ANSWER_POLICY.max_decimal_places:
        raise ValueError("Probability is outside the confirmed exact decimal answer policy")
    return ANSWER_POLICY.format(value)


def enumerate_probability(
    sample_space: tuple[frozenset[str], ...], event: dict[str, object]
) -> Fraction:
    """Independent oracle: enumerate equally likely records and evaluate a small event AST."""

    if not sample_space:
        raise ValueError("The outcome space must not be empty")

    def matches(outcome: frozenset[str], predicate: dict[str, object]) -> bool:
        kind = predicate.get("kind")
        if kind == "has":
            label = predicate.get("label")
            return isinstance(label, str) and label in outcome
        if kind == "not":
            inner = predicate.get("event")
            return isinstance(inner, dict) and not matches(outcome, cast(dict[str, object], inner))
        if kind == "or":
            terms = predicate.get("events")
            return isinstance(terms, list) and any(
                isinstance(term, dict) and matches(outcome, cast(dict[str, object], term))
                for term in terms
            )
        raise ValueError("Unsupported probability event AST")

    favorable = sum(matches(outcome, event) for outcome in sample_space)
    return Fraction(favorable, len(sample_space))


def _fingerprint(family_id: str, semantic_values: tuple[int, ...]) -> str:
    canonical = json.dumps([family_id, semantic_values], separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _problem(
    family_id: str,
    seed: int,
    condition: str,
    sample_space: tuple[frozenset[str], ...],
    event: Mapping[str, object],
    semantic_values: tuple[int, ...],
    hints: tuple[str, str],
    solution: tuple[str, ...],
    *,
    generator_version: str = GENERATOR_VERSION,
) -> ProbabilityProblem:
    event_value = dict(event)
    answer = enumerate_probability(sample_space, event_value)
    rendered_answer = _exact_answer(answer)
    fingerprint = _fingerprint(family_id, semantic_values)
    return ProbabilityProblem(
        problem_id=str(uuid5(NAMESPACE_URL, f"oge10:{generator_version}:{family_id}:{seed}")),
        seed=seed,
        generator_version=generator_version,
        family_id=family_id,
        reference_ids=SOURCE_IDS[family_id],
        condition=condition,
        answer=answer,
        correct_answer=rendered_answer,
        answer_policy_id=ANSWER_POLICY.policy_id,
        answer_policy_version=ANSWER_POLICY.version,
        sample_space=sample_space,
        event=event_value,
        hints=hints,
        solution=solution,
        fingerprint=fingerprint,
    )


_COIN = "Симметричную монету бросают {} раза. Какова вероятность выпадения орла ровно {}?"
_DICE = "Правильную игральную кость бросают дважды. Найдите вероятность того, что "
_TRIAL_FORMS = (
    _COIN,
    _DICE + "сумма очков равна {} или {}.",
    _DICE + "сумма очков {}.",
    _DICE + "меньшее из двух выпавших чисел равно {}.",
    _DICE + "хотя бы один раз выпадет больше {} очков.",
)
_TRIAL_PATTERNS = tuple(
    re.compile(re.escape(form).replace(r"\{\}", r"([^.?]+)"))
    for form in _TRIAL_FORMS
)
_COIN_WORDS = ("0 раз", "1 раз", "2 раза", "3 раза")
_PARITY_WORDS = ("чётная", "нечётная")
_TRIAL_TARGETS = (
    *((0, n, k) for n in (2, 3) for k in range(n + 1)),
    *((1, a, b) for a, b in combinations(range(2, 13), 2)
      if 12 - abs(7 - a) - abs(7 - b) == 9),
    (2, 0), (2, 1), (3, 2), (4, 3),
)
INDEPENDENT_TRIAL_VARIANT_COUNT = len(_TRIAL_TARGETS)


def _parsed_trial(statement: str) -> tuple[int, ...] | None:
    target: tuple[int, ...]
    for kind, pattern in enumerate(_TRIAL_PATTERNS):
        match = pattern.fullmatch(statement)
        if match is None:
            continue
        try:
            if kind == 0:
                target = kind, int(match[1]), _COIN_WORDS.index(match[2])
            elif kind == 2:
                target = kind, _PARITY_WORDS.index(match[1])
            else:
                target = (kind, *(int(value) for value in match.groups()))
        except ValueError:
            return None
        return target if target in _TRIAL_TARGETS else None
    return None


def _trial_ratio(target: tuple[int, ...]) -> tuple[int, int]:
    kind, first, *rest = target
    if kind == 0:
        return comb(first, rest[0]), 2**first
    if kind == 1:
        return (6 - abs(7 - first)) + (6 - abs(7 - rest[0])), 36
    if kind == 2:
        return 2 * 3 * 3, 36
    if kind == 3:
        return (7 - first) ** 2 - (6 - first) ** 2, 36
    return 36 - first ** 2, 36


def _independent_trials(seed: int) -> ProbabilityProblem:
    target = _TRIAL_TARGETS[seed % INDEPENDENT_TRIAL_VARIANT_COUNT]
    kind, first, *rest = target
    form = _TRIAL_FORMS[kind]
    sources: tuple[str, ...]
    if kind == 0:
        condition = form.format(first, _COIN_WORDS[rest[0]])
        space = tuple(
            frozenset({f"heads:{sum(throws)}"}) for throws in product((0, 1), repeat=first)
        )
        event: dict[str, object] = {"kind": "has", "label": f"heads:{rest[0]}"}
        sources = ("325486",)
        hint = "Перечислите возможные позиции орлов среди всех бросков."
        method = "Выбираем позиции, на которых выпадет орёл. Остальные занимает решка."
    else:
        space = tuple(
            frozenset({
                f"sum:{a + b}", f"parity:{(a + b) % 2}", f"min:{min(a, b)}", f"max:{max(a, b)}"
            })
            for a, b in product(range(1, 7), repeat=2)
        )
        if kind == 1:
            condition = form.format(first, rest[0])
            event = {"kind": "or", "events": [
                {"kind": "has", "label": f"sum:{first}"},
                {"kind": "has", "label": f"sum:{rest[0]}"},
            ]}
            sources = ("341364", "325498")
            hint = "Считайте пары для каждой суммы отдельно."
            method = (
                f"Сумму {first} дают {6 - abs(7 - first)} пар, "
                f"сумму {rest[0]} — {6 - abs(7 - rest[0])}. Складываем числа пар."
            )
        elif kind == 2:
            condition = form.format(_PARITY_WORDS[first])
            event = {"kind": "has", "label": f"parity:{first}"}
            sources = ("325496",) if first else ("325492",)
            hint = "У кости по три грани каждой чётности."
            method = (
                f"Чётности двух результатов {'разные' if first else 'одинаковые'}. "
                "Два порядка чётностей дают по 3 · 3 исходов."
            )
        elif kind == 3:
            condition = form.format(first)
            event = {"kind": "has", "label": f"min:{first}"}
            sources = ("325494",)
            hint = f"Уберите пары, в которых оба числа строго больше {first}."
            method = f"Считаем пары, в которых минимум {first}: {7 - first}² − {6 - first}²."
        else:
            condition = form.format(first)
            event = {"kind": "or", "events": [
                {"kind": "has", "label": f"max:{value}"} for value in range(first + 1, 7)
            ]}
            sources = ("325490",)
            hint = "Найдите вероятность противоположного события."
            method = (
                f"Противоположное событие — оба результата не превышают {first}. "
                f"Оно содержит {first} · {first} исходов, вычитаем их из всех 36."
            )
    favorable, total = _trial_ratio(target)
    solution = (
        method,
        f"Подходящих исходов {favorable} из {total}. "
        f"Искомая вероятность — {_exact_answer(Fraction(favorable, total))}.",
    )
    return replace(
        _problem(
            INDEPENDENT_TRIALS, seed, condition, space, event, target,
            ("Учитывайте порядок результатов бросков.", hint), solution,
            generator_version=INDEPENDENT_TRIALS_VERSION,
        ),
        reference_ids=sources,
        fingerprint=INDEPENDENT_TRIAL_FINGERPRINT_PREFIX + _fingerprint(INDEPENDENT_TRIALS, target),
    )


def _draw_category(seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    total = rng.randint(12, 100)
    first = rng.randint(1, total - 2)
    second = rng.randint(1, total - first - 1)
    third = total - first - second
    counts = {"red": first, "blue": second, "green": third}
    target = rng.choice(tuple(counts))
    space = tuple(frozenset({label}) for label, count in counts.items() for _ in range(count))
    event = {"kind": "has", "label": target}
    color_forms = {
        "red": ("красная", "красные", "красных"),
        "blue": ("синяя", "синие", "синих"),
        "green": ("зелёная", "зелёные", "зелёных"),
    }
    color_accusative = {"red": "красную", "blue": "синюю", "green": "зелёную"}[target]
    condition = (
        f"В наборе {counted_phrase(total, _CHIPS)}: "
        f"{counted_phrase(first, _CHIPS, color_forms['red'])}, "
        f"{counted_phrase(second, _CHIPS, color_forms['blue'])} и "
        f"{counted_phrase(third, _CHIPS, color_forms['green'])}. "
        "Наугад выбирают одну фишку. Найдите вероятность выбрать "
        f"{color_accusative} фишку."
    )
    value = Fraction(counts[target], total)
    return _problem(
        DRAW_CATEGORY,
        seed,
        condition,
        space,
        event,
        (total, first, second, third, counts[target]),
        (
            "Определите число всех фишек и число фишек нужного цвета.",
            "Событию благоприятствуют только фишки выбранного цвета.",
        ),
        (
            f"Всего равновозможных исходов: {total}.",
            f"Подходящих исходов: {counted_phrase(counts[target], _CHIPS, color_forms[target])}.",
            f"Вероятность равна {counts[target]}/{total} = {_exact_answer(value)}.",
        ),
    )


def _complement(seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    total = rng.randint(15, 100)
    unknown = rng.randint(1, total - 1)
    prepared = total - unknown
    space = tuple(frozenset({"prepared"}) for _ in range(prepared)) + tuple(
        frozenset({"unprepared"}) for _ in range(unknown)
    )
    event = {"kind": "not", "event": {"kind": "has", "label": "unprepared"}}
    condition = (
        f"На экзамене {counted_phrase(total, _TICKETS)}; ученик не выучил {unknown} из них. "
        "Билет выбирают наугад. Найдите вероятность того, что билет выучен."
    )
    value = Fraction(prepared, total)
    return _problem(
        COMPLEMENT,
        seed,
        condition,
        space,
        event,
        (total, unknown),
        (
            "Событие «билет выучен» противоположно событию «билет не выучен».",
            "Сначала найдите число выученных билетов как дополнение до общего количества.",
        ),
        (
            f"Всего {counted_phrase(total, _TICKETS)}; не выучено {unknown}.",
            f"Выучено {total} − {unknown} = {counted_phrase(prepared, _TICKETS)}.",
            f"Вероятность равна {prepared}/{total} = {_exact_answer(value)}.",
        ),
    )


def _complement_from_probability(seed: int) -> ProbabilityProblem:
    rng = random.Random(f"oge10:complement:{seed}")
    poor = rng.randint(1, 99)
    working = 100 - poor
    known = f"0,{poor:02d}"
    space = (frozenset({"poor"}),) * poor + (frozenset({"working"}),) * working
    problem = _problem(
        COMPLEMENT,
        seed,
        "Вероятность, что новая ручка пишет плохо или не пишет, равна "
        f"{known}. Покупатель выбирает одну такую ручку. "
        "Найдите вероятность того, что ручка пишет хорошо.",
        space,
        {"kind": "not", "event": {"kind": "has", "label": "poor"}},
        (100, poor, -1),
        (
            "Хорошо пишущая ручка и ручка, которая пишет плохо или не пишет, — "
            "два противоположных события.",
            "Вычтите данную вероятность из единицы.",
        ),
        (
            "Сумма вероятностей противоположных событий равна 1.",
            f"Вероятность получить хорошо пишущую ручку: "
            f"1 − {known} = {school_decimal(Fraction(working, 100))}.",
        ),
    )
    return replace(
        problem,
        reference_ids=_COMPLEMENT_PROBABILITY_SOURCES,
        fingerprint=COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX + problem.fingerprint,
    )


def _empirical_frequency(seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    total = rng.choice((20, 25, 40, 50, 80, 100, 200))
    defective = rng.randint(1, total - 1)
    working = total - defective
    known_label = rng.choice(("working", "defective"))
    target = "defective" if known_label == "working" else "working"
    known_count = working if known_label == "working" else defective
    known_adjective = "исправных" if known_label == "working" else "неисправных"
    target_adjective = "неисправный" if target == "defective" else "исправный"
    space = tuple(frozenset({"working"}) for _ in range(working)) + tuple(
        frozenset({"defective"}) for _ in range(defective)
    )
    event = {"kind": "has", "label": target}
    condition = (
        f"В партии {counted_phrase(total, _FLASHLIGHTS)}. "
        f"Количество {known_adjective} фонариков — {known_count}. "
        "Оцените по относительной частоте вероятность выбрать "
        f"{target_adjective} фонарик."
    )
    favorable = defective if target == "defective" else working
    value = Fraction(favorable, total)
    return _problem(
        EMPIRICAL,
        seed,
        condition,
        space,
        event,
        (total, known_count, 1 if known_label == "working" else 0),
        (
            "Используйте данные наблюдений как относительную частоту.",
            "Найдите число нужных предметов как дополнение до размера всей партии.",
        ),
        (
            f"Нужных фонариков {total} − {known_count} = "
            f"{counted_phrase(favorable, _FLASHLIGHTS)}.",
            f"Относительная частота равна {favorable}/{total}.",
            f"Вероятность равна {_exact_answer(value)}.",
        ),
    )


def _remainder_category(seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    total = rng.choice((20, 24, 30, 40, 50, 60, 80, 100))
    first = rng.randint(1, total // 3)
    second = rng.randint(1, total - first - 1)
    remainder = total - first - second
    space = (
        tuple(frozenset({"blue"}) for _ in range(first))
        + tuple(frozenset({"green"}) for _ in range(second))
        + tuple(frozenset({"red"}) for _ in range(remainder))
    )
    event = {"kind": "has", "label": "red"}
    condition = (
        f"На колесе обозрения {counted_phrase(total, _CABINS)}: "
        f"{counted_phrase(first, _CABINS, ('синяя', 'синие', 'синих'))}, "
        f"{counted_phrase(second, _CABINS, ('зелёная', 'зелёные', 'зелёных'))}, "
        "остальные красные. Кабинку выбирают наугад. Найдите вероятность попасть "
        "в красную кабинку."
    )
    value = Fraction(remainder, total)
    return _problem(
        REMAINDER_CATEGORY,
        seed,
        condition,
        space,
        event,
        (total, first, second),
        (
            "Количество красных кабинок не дано напрямую.",
            "Вычтите из общего количества кабинки двух известных цветов.",
        ),
        (
            f"Красных кабинок {total} − {first} − {second} = "
            f"{counted_phrase(remainder, _CABINS, ('красная', 'красные', 'красных'))}.",
            f"Всего равновозможных кабинок {total}.",
            f"Вероятность равна {remainder}/{total} = {_exact_answer(value)}.",
        ),
    )


def _disjoint_union(seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    total = rng.choice((40, 50, 80, 100, 120, 200))
    first = rng.randint(1, total // 3)
    second = rng.randint(1, total // 8)
    max_third = min(total // 8, total - first - second - 3)
    wanted_parity = (total - first - second) % 2
    choices = [n for n in range(1, max_third + 1) if n % 2 == wanted_parity]
    if not choices:
        raise ValueError("Unable to choose visible counts with a positive even remainder")
    third = rng.choice(choices)
    hidden_each = (total - first - second - third) // 2
    if total - first - second - third <= 2 or (total - first - second - third) % 2:
        raise ValueError("The visible counts must leave an even positive remainder")
    space = (
        tuple(frozenset({"red"}) for _ in range(first))
        + tuple(frozenset({"green"}) for _ in range(second))
        + tuple(frozenset({"violet"}) for _ in range(third))
        + tuple(frozenset({"blue"}) for _ in range(hidden_each))
        + tuple(frozenset({"black"}) for _ in range(hidden_each))
    )
    event = {
        "kind": "or",
        "events": [{"kind": "has", "label": "red"}, {"kind": "has", "label": "black"}],
    }
    condition = (
        f"В ящике {counted_phrase(total, _MARKERS)}: "
        f"{counted_phrase(first, _MARKERS, ('красный', 'красных', 'красных'))}, "
        f"{counted_phrase(second, _MARKERS, ('зелёный', 'зелёных', 'зелёных'))}, "
        f"{counted_phrase(third, _MARKERS, ('фиолетовый', 'фиолетовых', 'фиолетовых'))}. "
        "Синих и чёрных поровну; других маркеров нет. Один маркер выбирают наугад. "
        "Найдите вероятность выбрать красный или чёрный маркер."
    )
    favorable = first + hidden_each
    value = Fraction(favorable, total)
    return _problem(
        DISJOINT_UNION,
        seed,
        condition,
        space,
        event,
        (total, first, second, third, hidden_each),
        (
            "Сначала вычислите остаток после подсчёта известных цветов.",
            "Остаток делится поровну между синими и чёрными; нужные цвета не пересекаются.",
        ),
        (
            f"Остаток: {total} − {first} − {second} − {third} = {2 * hidden_each}.",
            "Чёрных маркеров "
            f"{counted_phrase(hidden_each, _MARKERS, ('чёрный', 'чёрных', 'чёрных'))}; "
            f"благоприятных {first} + {hidden_each} = {counted_phrase(favorable, _MARKERS)}.",
            f"Вероятность равна {favorable}/{total} = {_exact_answer(value)}.",
        ),
    )


def _overlapping_groups(seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    total = rng.randint(20, 60)
    only_english = rng.randint(1, total // 5)
    only_french = rng.randint(1, total // 5)
    both = rng.randint(1, total // 6)
    neither = total - only_english - only_french - both
    if neither <= 0:
        raise ValueError("The groups must leave at least one person outside both groups")
    space = (
        tuple(frozenset({"english"}) for _ in range(only_english))
        + tuple(frozenset({"french"}) for _ in range(only_french))
        + tuple(frozenset({"english", "french"}) for _ in range(both))
        + tuple(frozenset() for _ in range(neither))
    )
    event = {"kind": "has", "label": "french"}
    condition = (
        f"В группе {counted_phrase(total, _PEOPLE)}: {only_english} знают только английский, "
        f"{only_french} — только французский, а {both} знают оба языка. "
        "Найдите вероятность того, что случайно выбранный человек знает французский."
    )
    favorable = only_french + both
    value = Fraction(favorable, total)
    return _problem(
        OVERLAPPING_GROUP,
        seed,
        condition,
        space,
        event,
        (total, only_english, only_french, both),
        (
            "Человек, знающий оба языка, тоже входит в группу знающих французский.",
            "Сложите только число знающих французский и число знающих оба языка.",
        ),
        (
            f"Знают французский {counted_phrase(only_french, _PEOPLE)} + "
            f"{counted_phrase(both, _PEOPLE)} = {counted_phrase(favorable, _PEOPLE)}.",
            f"Всего равновозможных выборов {total}.",
            f"Вероятность равна {favorable}/{total} = {_exact_answer(value)}.",
        ),
    )


def _diagram_problem(family: str, seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    values: tuple[int, ...]
    signature: tuple[int, ...]
    solution: tuple[str, ...]
    indices: tuple[int, ...]
    terms: tuple[int, ...]
    if family == PROBABILITY_TREE:
        a, left, right = (rng.randrange(1, 10) for _ in range(3))
        values = (a, left, right)
        space = tuple(
            frozenset({"B"}) if y < (left if x < a else right) else frozenset()
            for x in range(10)
            for y in range(10)
        )
        event: dict[str, object] = {"kind": "has", "label": "B"}
        text = "На рисунке изображено дерево случайного опыта. Найдите вероятность события B."
        hints = (
            "Найдите все пути от начала дерева к исходу B.",
            "Для каждого пути перемножьте вероятности ветвей, затем сложите произведения.",
        )
        favorable = a * left + (10 - a) * right
        solution = (
            f"Через A: {a}/10 · {left}/10 = {a * left}/100.",
            f"Через противоположное событие: {10 - a}/10 · {right}/10 = {(10 - a) * right}/100.",
            f"Пути несовместны. Складываем: {favorable}/100 = "
            f"{_exact_answer(Fraction(favorable, 100))}.",
        )
        signature = values
    elif family == EQUAL_POINTS:
        cuts = sorted(rng.sample(range(1, 10), 3))
        values = tuple(b - a for a, b in zip([0, *cuts], [*cuts, 10], strict=True))
        space = tuple(
            frozenset(region)
            for region, count in zip(("A", "AB", "B", ""), values, strict=True)
            for _ in range(count)
        )
        a_event: dict[str, object] = {"kind": "has", "label": "A"}
        b_event: dict[str, object] = {"kind": "has", "label": "B"}
        question = rng.randrange(3)
        if question == 0:
            target, favorable = "B", values[1] + values[2]
            event = b_event
            reason = "Считаем все точки внутри B, включая пересечение с A."
        elif question == 1:
            target, favorable = "A ∪ B̅", 10 - values[2]
            event = {"kind": "or", "events": [a_event, {"kind": "not", "event": b_event}]}
            reason = "Учитываем все точки, кроме лежащих в B вне A."
        else:
            target, favorable = "A̅ ∪ B", 10 - values[0]
            event = {"kind": "or", "events": [{"kind": "not", "event": a_event}, b_event]}
            reason = "Учитываем все точки, кроме лежащих в A вне B."
        text = (
            "Точками показаны все равновозможные исходы опыта. "
            f"Найдите вероятность события {target}."
        )
        hints = (
            "Определите, какие точки входят в событие.",
            "Разделите число подходящих точек на общее число точек.",
        )
        solution = (
            reason,
            f"Подходящих точек: {favorable}, всего точек: 10. "
            f"Вероятность равна {favorable}/10 = {_exact_answer(Fraction(favorable, 10))}.",
        )
        signature = (*values, question)
    elif family == WEIGHTED_POINTS:
        cuts = sorted(rng.sample(range(1, 100), 7))
        values = tuple(b - a for a, b in zip([0, *cuts], [*cuts, 100], strict=True))
        regions = ("A", "A", "AB", "AB", "B", "B", "", "")
        space = tuple(
            frozenset(region)
            for region, mass in zip(regions, values, strict=True)
            for _ in range(mass)
        )
        a_event = {"kind": "has", "label": "A"}
        b_event = {"kind": "has", "label": "B"}
        complement = rng.randrange(2)
        union: dict[str, object] = {
            "kind": "or",
            "events": [{"kind": "not", "event": a_event}, b_event],
        }
        if complement:
            event, target, terms = union, "A̅ ∪ B", values[2:]
            reason = "Берём все точки, кроме тех, которые лежат только в A."
        else:
            event, target, terms = {"kind": "not", "event": union}, "A ∩ B̅", values[:2]
            reason = "Берём точки внутри A, лежащие вне B."
        signature = (*values, complement)
        text = (
            "На диаграмме показаны все исходы опыта. У каждой точки указана её вероятность. "
            f"Найдите вероятность события {target}."
        )
        hints = (
            "Выберите точки, принадлежащие указанному событию.",
            "Вероятности исходов различны. Сложите вероятности выбранных точек.",
        )
        solution = (
            reason,
            "Складываем вероятности: "
            + " + ".join(_exact_answer(Fraction(n, 100)) for n in terms)
            + " = "
            + _exact_answer(Fraction(sum(terms), 100))
            + ".",
        )
    else:
        total = 100 if family == EULER_MASSES else rng.choice((20, 25, 40, 50, 100))
        cuts = sorted(rng.sample(range(1, total), 3))
        values = tuple(b - a for a, b in zip([0, *cuts], [*cuts, total], strict=True))
        labels: tuple[frozenset[str], ...] = (
            frozenset("A"),
            frozenset("AB"),
            frozenset("B"),
            frozenset(),
        )
        space = tuple(
            label for label, count in zip(labels, values, strict=True) for _ in range(count)
        )
        complement = rng.randrange(2)
        a_event = {"kind": "has", "label": "A"}
        b_event = {"kind": "has", "label": "B"}
        if complement:
            target = "A̅ ∪ B"
            event = {"kind": "or", "events": [{"kind": "not", "event": a_event}, b_event]}
            indices = (1, 2, 3)
            reason = "Подходят все области, кроме части A вне B."
        elif family == EULER_COUNTS:
            target = "A ∪ B"
            event = {"kind": "or", "events": [a_event, b_event]}
            indices = (0, 1, 2)
            reason = "Объединение содержит обе непересекающиеся части кругов и их пересечение."
        else:
            target, event, indices = "A", a_event, (0, 1)
            reason = "В A входят его собственная часть и пересечение с B."
        signature = (*values, complement)
        terms = tuple(values[i] for i in indices)
        favorable = sum(terms)
        if family == EULER_COUNTS:
            description = "В областях диаграммы указаны количества равновозможных исходов."
            solution = (
                reason,
                "Благоприятных исходов: " + " + ".join(map(str, terms)) + f" = {favorable}.",
                "Всего: "
                + " + ".join(map(str, values))
                + f" = {total}. Вероятность: {favorable}/{total} = "
                + _exact_answer(Fraction(favorable, total))
                + ".",
            )
            method = "Разделите число благоприятных исходов на общее число исходов."
        else:
            description = "В каждой области диаграммы указана её вероятность."
            solution = (
                reason,
                "Складываем вероятности: "
                + " + ".join(_exact_answer(Fraction(n, 100)) for n in terms)
                + " = "
                + _exact_answer(Fraction(favorable, 100))
                + ".",
            )
            method = "Сложите вероятности выбранных непересекающихся областей."
        text = f"{description} Найдите вероятность события {target}."
        hints = ("Определите, какие области удовлетворяют условию события.", method)
    return replace(
        _problem(family, seed, text, space, event, signature, hints, solution), diagram=values
    )


_DIAGRAM_INTROS = {
    EULER_COUNTS: "В областях диаграммы указаны количества равновозможных исходов.",
    EULER_MASSES: "В каждой области диаграммы указана её вероятность.",
    EQUAL_POINTS: "Точками показаны все равновозможные исходы опыта.",
    WEIGHTED_POINTS: (
        "На диаграмме показаны все исходы опыта. У каждой точки указана её вероятность."
    ),
    PROBABILITY_TREE: "На рисунке изображено дерево случайного опыта.",
}

# V1 encoded the question with a local index. Retain the old hash as the
# suffix whenever a V2 question has the same data and mathematical target.
_LEGACY_MASKS = {
    EULER_COUNTS: (7, 14),
    EULER_MASSES: (3, 14),
    EQUAL_POINTS: (6, 11, 14),
    WEIGHTED_POINTS: (1, 14),
}


def event_questions(family: str) -> tuple[EventQuestion, ...]:
    return TREE_QUESTIONS if family == PROBABILITY_TREE else DIAGRAM_QUESTIONS


_LEGACY_EVENT_WORDS = {
    "A": "A",
    "B": "B",
    "A ∪ B": "A или B",
    "A̅ ∪ B": "не A или B",
    "A ∪ B̅": "A или не B",
    "A ∩ B̅": "A и не B",
}


def snapshot_event_mask(snapshot: Mapping[str, object]) -> int | None:
    if snapshot.get("family_id") not in GRAPH_FAMILIES:
        return None
    if snapshot.get("generator_version") == DIAGRAM_GENERATOR_VERSION:
        event = snapshot.get("event")
        value = event.get("mask") if isinstance(event, dict) else None
        return value if type(value) is int else None
    if snapshot.get("generator_version") == GENERATOR_VERSION:
        target = str(snapshot.get("condition", "")).rpartition("события ")[2].removesuffix(".")
        words = _LEGACY_EVENT_WORDS.get(target)
        return next(
            (question.mask for question in DIAGRAM_QUESTIONS if question.words == words), None
        )
    return None


def school_decimal(value: Fraction) -> str:
    return _exact_answer(value).replace(".", ",")


def tree_solution(values: tuple[int, ...], target_b: bool) -> tuple[str, str, str]:
    a, left, right = values
    second_label = "B" if target_b else "не B"
    left_branch, right_branch = (left, right) if target_b else (10 - left, 10 - right)
    first, second = Fraction(a * left_branch, 100), Fraction((10 - a) * right_branch, 100)
    first_text, second_text = school_decimal(first), school_decimal(second)
    return (
        f"Первый путь: A, затем {second_label}.\n"
        f"{school_decimal(Fraction(a, 10))} · {school_decimal(Fraction(left_branch, 10))}"
        f" = {first_text}.",
        f"Второй путь: не A, затем {second_label}.\n"
        f"{school_decimal(Fraction(10 - a, 10))} · {school_decimal(Fraction(right_branch, 10))}"
        f" = {second_text}.",
        "Эти пути несовместны: первый проходит через A, второй — через не A.\n"
        f"{first_text} + {second_text} = {school_decimal(first + second)}.",
    )


def _tree_counts(values: tuple[int, ...]) -> tuple[int, ...]:
    a, left, right = values
    return (a * (10 - left), a * left, (10 - a) * right, (10 - a) * (10 - right))


def _diagram_v2(family: str, seed: int) -> ProbabilityProblem:
    rng = random.Random(seed)
    questions = event_questions(family)
    question = questions[seed % len(questions)]
    answer: Fraction
    solution: tuple[str, ...]
    if family == PROBABILITY_TREE:
        values = tuple(rng.randrange(1, 10) for _ in range(3))
        counts = _tree_counts(values)
        target_b = question == TREE_QUESTIONS[0]
        endpoint = "B" if target_b else "не B"
        hints = (
            f"Отметьте окончания «{endpoint}» после A и после не A.",
            "Перемножьте вероятности двух ветвей каждого пути. Сложите вероятности этих путей.",
        )
        answer = Fraction(sum(counts[i] for i in question.regions), 100)
        solution = tree_solution(values, target_b)
        signature = values if target_b else (*values, -question.mask)
    else:
        total = {
            EQUAL_POINTS: 10,
            EULER_MASSES: 100,
            WEIGHTED_POINTS: 100,
        }.get(family)
        if total is None:
            total = rng.choice((20, 25, 40, 50, 100))
        weighted = family == WEIGHTED_POINTS
        cuts = [0, *sorted(rng.sample(range(1, total), 7 if weighted else 3)), total]
        values = tuple(right - left for left, right in zip(cuts[:-1], cuts[1:], strict=True))
        counts = tuple(sum(values[i : i + 2]) for i in range(0, 8, 2)) if weighted else values
        # Indexed per visible point in the weighted diagram, per region elsewhere.
        size = 2 if weighted else 1
        terms = tuple(values[i * size + j] for i in question.regions for j in range(size))
        favorable = sum(terms)
        answer = Fraction(favorable, total)
        selected = "; ".join(REGION_NAMES[i] for i in question.regions)
        reason = "Берём следующие области: " + selected + "."
        if family in (EULER_COUNTS, EQUAL_POINTS):
            hints = (
                f"Отметьте области, где выполняется условие «{question.words}».",
                "Разделите число подходящих исходов на общее число исходов, "
                "включая внешнюю область.",
            )
            decimal_tex = school_decimal(answer).replace(",", "{,}")
            solution = (
                reason,
                f"Подходящих исходов {favorable}, всего исходов {total}.",
                rf"\(\frac{{{favorable}}}{{{total}}} = {decimal_tex}\).",
            )
        else:
            hints = (
                f"Отметьте области, где выполняется условие «{question.words}».",
                "Сложите вероятности всех "
                + ("точек в выбранных областях." if weighted else "выбранных областей."),
            )
            equation = " + ".join(school_decimal(Fraction(n, 100)) for n in terms)
            solution = (
                reason,
                f"Искомая вероятность равна {equation} = {school_decimal(answer)}."
                if len(terms) > 1
                else f"Вероятность этой области — {equation}.",
            )
        old_masks = _LEGACY_MASKS[family]
        signature = (
            *values,
            old_masks.index(question.mask) if question.mask in old_masks else -question.mask,
        )
    space = tuple(
        frozenset(region)
        for region, count in zip(REGIONS, counts, strict=True)
        for _ in range(count)
    )
    version = DIAGRAM_GENERATOR_VERSION
    return ProbabilityProblem(
        problem_id=str(uuid5(NAMESPACE_URL, f"oge10:{version}:{family}:{seed}")),
        seed=seed,
        generator_version=version,
        family_id=family,
        reference_ids=SOURCE_IDS[family],
        condition=f"{_DIAGRAM_INTROS[family]} {question.condition}",
        answer=answer,
        correct_answer=_exact_answer(answer),
        answer_policy_id=ANSWER_POLICY.policy_id,
        answer_policy_version=ANSWER_POLICY.version,
        sample_space=space,
        event={"kind": "regions", "mask": question.mask},
        hints=hints,
        solution=solution,
        fingerprint=f"{family}:{question.mask}:{_fingerprint(family, signature)}",
        diagram=values,
    )


def _rendered_diagram_v2(problem: ProbabilityProblem) -> Fraction | None:
    """Check all four truth values before independently weighing the printed event."""
    family, values = problem.family_id, problem.diagram
    expected_intro = _DIAGRAM_INTROS.get(family)
    if not expected_intro or not problem.condition.startswith(expected_intro + " "):
        return None
    if not values or min(values) < 1:
        return None
    weights: tuple[Fraction, ...]
    if family == PROBABILITY_TREE:
        if len(values) != 3 or max(values) > 9:
            return None
        a, left, right = (Fraction(value, 10) for value in values)
        weights = (a * (1 - left), a * left, (1 - a) * right, (1 - a) * (1 - right))
    else:
        total = sum(values)
        if family == WEIGHTED_POINTS and len(values) == 8 and total == 100:
            weights = tuple(Fraction(values[i] + values[i + 1], 100) for i in range(0, 8, 2))
        elif len(values) == 4 and total in {
            EULER_MASSES: (100,),
            EULER_COUNTS: (20, 25, 40, 50, 100),
            EQUAL_POINTS: (10,),
        }.get(family, ()):
            weights = tuple(Fraction(value, total) for value in values)
        else:
            return None
    try:
        shown = tuple(
            rendered_event_matches(problem.condition, a, b)
            for a, b in ((True, False), (True, True), (False, True), (False, False))
        )
    except (ValueError, KeyError):
        return None
    mask = sum(1 << i for i, visible in enumerate(shown) if visible)
    if mask not in {q.mask for q in event_questions(family)}:
        return None
    if problem.event != {"kind": "regions", "mask": mask}:
        return None
    if (
        not problem.sample_space
        or sum(weights) != 1
        or any(
            Fraction(problem.sample_space.count(frozenset(region)), len(problem.sample_space))
            != mass
            for region, mass in zip(REGIONS, weights, strict=True)
        )
    ):
        return None
    return sum((weight for yes, weight in zip(shown, weights, strict=True) if yes), Fraction())


_GENERATORS = {
    DRAW_CATEGORY: _draw_category,
    COMPLEMENT: _complement,
    REMAINDER_CATEGORY: _remainder_category,
    DISJOINT_UNION: _disjoint_union,
    OVERLAPPING_GROUP: _overlapping_groups,
    EMPIRICAL: _empirical_frequency,
}


_RACE = (
    "В лыжной гонке участвуют спортсмены из трёх стран. "
    "Россия — {}, Норвегия — {}, Швеция — {}. Порядок старта определяют жребием. "
    "Какова вероятность, что первым стартует спортсмен {}России?"
)
_BULBS = (
    "По данным проверки на каждые {} лампочек приходится {} бракованных. "
    "Оцените вероятность купить исправную лампочку."
)


def _context_variant(family: str, seed: int) -> ProbabilityProblem:
    if seed % 2 == 0:
        version = COMPLEMENT_PRACTICE_VERSION if family == COMPLEMENT else GENERATOR_VERSION
        original = generate(family, seed // 2, version)
        return replace(
            original, seed=seed, generator_version=CONTEXT_VERSION,
            problem_id=str(uuid5(NAMESPACE_URL, f"oge10:{CONTEXT_VERSION}:{family}:{seed}")),
        )
    rng = random.Random(f"oge10:contexts:{family}:{seed}")
    total = rng.choice((20, 25, 50, 100))
    values: tuple[int, ...]
    event: dict[str, object]
    if family == EMPIRICAL:
        total *= 10
        defective = rng.randint(1, total // 10)
        values = (total, defective)
        condition = _BULBS.format(*values)
        groups = [("defective", defective), ("working", total - defective)]
        event = {"kind": "has", "label": "working"}
        favorable = total - defective
        sources = ("315195",)
        hint = "Используйте долю исправных лампочек среди проверенных."
    else:
        first = rng.randint(1, total - 2)
        second = rng.randint(1, total - first - 1)
        values = (first, second, total - first - second)
        groups = list(zip(("RU", "NO", "SE"), values, strict=True))
        event = {"kind": "has", "label": "RU"}
        favorable = first
        sources = ("315159",)
        if family == COMPLEMENT:
            event = {"kind": "not", "event": event}
            favorable = total - first
            sources = ("315173",)
        condition = _RACE.format(*values, "не из " if family == COMPLEMENT else "из ")
        hint = "При жеребьёвке любой участник может стартовать первым с одинаковой вероятностью."
    space = tuple(frozenset({label}) for label, count in groups for _ in range(count))
    value = Fraction(favorable, total)
    calculation = (
        f"{total} − {total - favorable} = {favorable}"
        if family in (EMPIRICAL, COMPLEMENT) else str(favorable)
    )
    result = _problem(
        family, seed, condition, space, event, (-2, *values),
        (hint, "Разделите число подходящих исходов на общее число исходов."),
        (f"Всего исходов: {total}. Подходящих: {calculation}.",
         f"Вероятность: {favorable}/{total} = {_exact_answer(value)}."),
        generator_version=CONTEXT_VERSION,
    )
    return replace(result, reference_ids=sources)


def _visible_context(problem: ProbabilityProblem) -> Fraction | None:
    text = problem.condition
    values = tuple(map(int, re.findall(r"\d+", text)))
    if problem.family_id == EMPIRICAL and len(values) == 2 and text == _BULBS.format(*values):
        total, defective = values
        return Fraction(total - defective, total) if 0 < defective < total else None
    if problem.family_id in (DRAW_CATEGORY, COMPLEMENT) and len(values) == 3 and min(values) > 0:
        complement = problem.family_id == COMPLEMENT
        if text == _RACE.format(*values, "не из " if complement else "из "):
            return Fraction(sum(values[1:]) if complement else values[0], sum(values))
    version = COMPLEMENT_PRACTICE_VERSION if problem.family_id == COMPLEMENT else GENERATOR_VERSION
    return solve_rendered_condition(replace(problem, generator_version=version))


def generate(family_id: str, seed: int, generator_version: str | None = None) -> ProbabilityProblem:
    if seed < 0:
        raise ValueError("seed must be non-negative")
    if generator_version == CONTEXT_VERSION and family_id in (DRAW_CATEGORY, COMPLEMENT, EMPIRICAL):
        problem = _context_variant(family_id, seed)
        if not validate_rendered_problem(problem):
            raise RuntimeError("Inconsistent probability context")
        return problem
    if family_id == INDEPENDENT_TRIALS and generator_version in {
        None, INDEPENDENT_TRIALS_VERSION
    }:
        problem = _independent_trials(seed)
        if not validate_rendered_problem(problem):
            raise RuntimeError("Inconsistent independent trial probability")
        return problem
    if family_id == COMPLEMENT and generator_version == COMPLEMENT_PRACTICE_VERSION:
        if seed % 2:
            variant = _complement_from_probability(seed)
        else:
            # Consecutive seeds must not share the legacy retry stream.
            count_seed = random.Random(f"oge10:complement-count:{seed}").randrange(2**63)
            variant = generate(family_id, count_seed, GENERATOR_VERSION)
        problem = replace(
            variant,
            seed=seed,
            generator_version=generator_version,
            problem_id=str(uuid5(NAMESPACE_URL, f"oge10:{generator_version}:{family_id}:{seed}")),
        )
        if not validate_rendered_problem(problem):
            raise RuntimeError("Inconsistent complement probability")
        return problem
    if generator_version is None:
        generator_version = (
            DIAGRAM_GENERATOR_VERSION if family_id in GRAPH_FAMILIES else GENERATOR_VERSION
        )
    if generator_version != GENERATOR_VERSION and not (
        generator_version == DIAGRAM_GENERATOR_VERSION and family_id in GRAPH_FAMILIES
    ):
        raise ValueError(f"Unsupported OGE-10 generator version: {generator_version}")
    if family_id in GRAPH_FAMILIES:
        problem = (
            _diagram_v2(family_id, seed)
            if generator_version == DIAGRAM_GENERATOR_VERSION
            else _diagram_problem(family_id, seed)
        )
        if not validate_rendered_problem(problem):
            raise RuntimeError("Inconsistent probability diagram")
        return problem
    generator = _GENERATORS.get(family_id)
    if generator is None:
        raise ValueError(f"OGE-10 family is not enabled: {family_id}")
    # Some valid sample-space counts yield repeating or overlong decimals. Retry
    # boundedly with a deterministic seed stream, retaining the caller's seed in
    # the public problem identity and snapshot.
    for offset in range(128):
        try:
            generated = generator(seed + offset)
        except ValueError:
            continue
        if generated.seed != seed:
            generated = replace(
                generated,
                seed=seed,
                problem_id=str(
                    uuid5(NAMESPACE_URL, f"oge10:{GENERATOR_VERSION}:{family_id}:{seed}")
                ),
            )
        if validate_rendered_problem(generated):
            return generated
    raise RuntimeError(f"Bounded generation failed for {family_id} at seed {seed}")


def solve_rendered_condition(problem: ProbabilityProblem) -> Fraction | None:
    """Reconstruct the probability from the student-facing Russian text alone."""
    if problem.generator_version == CONTEXT_VERSION:
        return _visible_context(problem)
    if problem.family_id == INDEPENDENT_TRIALS:
        trial_target = _parsed_trial(problem.condition)
        return Fraction(*_trial_ratio(trial_target)) if trial_target is not None else None
    if problem.generator_version == DIAGRAM_GENERATOR_VERSION:
        return _rendered_diagram_v2(problem)
    if problem.family_id == EQUAL_POINTS:
        if len(problem.diagram) != 4 or min(problem.diagram) < 1 or sum(problem.diagram) != 10:
            return None
        only_a_points, both, only_b_points, outside = problem.diagram
        for query, favorable in (
            ("B", both + only_b_points),
            ("A ∪ B̅", only_a_points + both + outside),
            ("A̅ ∪ B", both + only_b_points + outside),
        ):
            if problem.condition == (
                "Точками показаны все равновозможные исходы опыта. "
                f"Найдите вероятность события {query}."
            ):
                return Fraction(favorable, 10)
        return None
    if problem.family_id == WEIGHTED_POINTS:
        if len(problem.diagram) != 8 or min(problem.diagram) <= 0 or sum(problem.diagram) != 100:
            return None
        point_mass = Fraction(sum(problem.diagram[:2]), 100)
        if problem.condition.endswith("события A ∩ B̅."):
            return point_mass
        if problem.condition.endswith("события A̅ ∪ B."):
            return 1 - point_mass
        return None
    if problem.family_id == PROBABILITY_TREE:
        if len(problem.diagram) != 3 or not problem.condition.endswith("события B."):
            return None
        a, left, right = (Fraction(n, 10) for n in problem.diagram)
        return a * left + (1 - a) * right
    if problem.family_id in (EULER_COUNTS, EULER_MASSES):
        if len(problem.diagram) != 4 or min(problem.diagram) <= 0:
            return None
        only_a, both, only_b, outside = problem.diagram
        total = sum(problem.diagram)
        if problem.family_id == EULER_MASSES and total != 100:
            return None
        if problem.condition.endswith("события A̅ ∪ B."):
            return Fraction(total - only_a, total)
        if problem.condition.endswith("события A ∪ B."):
            return Fraction(total - outside, total)
        if problem.condition.endswith("события A."):
            return Fraction(only_a + both, total)
        return None
    if problem.family_id == COMPLEMENT and (
        problem.generator_version == COMPLEMENT_PRACTICE_VERSION
        and (match := _COMPLEMENT_PROBABILITY_STATEMENT.fullmatch(problem.condition))
    ):
        known = Fraction(match[1].replace(",", "."))
        return 1 - known if 0 < known < 1 else None
    visible = tuple(int(value) for value in re.findall(r"\d+", problem.condition))
    if problem.family_id == DRAW_CATEGORY:
        if len(visible) != 4 or sum(visible[1:]) != visible[0]:
            return None
        target = next(
            (
                label
                for word, label in (("красную", "red"), ("синюю", "blue"), ("зелёную", "green"))
                if word in problem.condition
            ),
            None,
        )
        if target is None:
            return None
        counts = dict(zip(("red", "blue", "green"), visible[1:], strict=True))
        return Fraction(counts[target], visible[0])
    if problem.family_id == COMPLEMENT:
        if (
            len(visible) != 2
            or "не выучил" not in problem.condition
            or "выучен" not in problem.condition
        ):
            return None
        return Fraction(visible[0] - visible[1], visible[0])
    if problem.family_id == EMPIRICAL:
        if len(visible) != 2 or "относительной частоте" not in problem.condition:
            return None
        return Fraction(visible[0] - visible[1], visible[0])
    if problem.family_id == REMAINDER_CATEGORY:
        if len(visible) != 3 or "остальные красные" not in problem.condition:
            return None
        return Fraction(visible[0] - visible[1] - visible[2], visible[0])
    if problem.family_id == DISJOINT_UNION:
        if (
            len(visible) != 4
            or "или" not in problem.condition
            or "поровну" not in problem.condition
        ):
            return None
        total, red, green, violet = visible
        remainder = total - red - green - violet
        if remainder <= 0 or remainder % 2:
            return None
        return Fraction(red + remainder // 2, total)
    if problem.family_id == OVERLAPPING_GROUP:
        if (
            len(visible) != 4
            or "оба языка" not in problem.condition
            or "французский" not in problem.condition
        ):
            return None
        total, _only_english, only_french, both = visible
        if total <= 0 or only_french + both > total:
            return None
        return Fraction(only_french + both, total)
    return None


def validate_rendered_problem(problem: ProbabilityProblem) -> bool:
    """Require the visible condition, explicit sample space and event oracle to agree."""
    if problem.family_id == INDEPENDENT_TRIALS:
        if problem.generator_version != INDEPENDENT_TRIALS_VERSION:
            return False
        expected = _independent_trials(problem.seed)
        rendered = solve_rendered_condition(problem)
        return (
            rendered is not None
            and rendered == problem.answer
            and problem.correct_answer == _exact_answer(rendered)
            and problem.condition == expected.condition
            and problem.sample_space == expected.sample_space
            and problem.event == expected.event
            and problem.reference_ids == expected.reference_ids
            and problem.fingerprint == expected.fingerprint
            and rendered == enumerate_probability(problem.sample_space, problem.event)
        )
    rendered = solve_rendered_condition(problem)
    if rendered is None or rendered != problem.answer:
        return False
    if problem.generator_version == CONTEXT_VERSION:
        return (
            rendered == enumerate_probability(problem.sample_space, problem.event)
            and problem.correct_answer == _exact_answer(rendered)
        )
    if problem.generator_version == DIAGRAM_GENERATOR_VERSION:
        return problem.correct_answer == _exact_answer(rendered)
    if problem.family_id == COMPLEMENT and (
        problem.generator_version == COMPLEMENT_PRACTICE_VERSION
        and _COMPLEMENT_PROBABILITY_STATEMENT.fullmatch(problem.condition)
    ):
        poor = problem.sample_space.count(frozenset({"poor"}))
        working = problem.sample_space.count(frozenset({"working"}))
        return (
            poor + working == len(problem.sample_space) == 100
            and Fraction(working, 100) == rendered
            and problem.event == {"kind": "not", "event": {"kind": "has", "label": "poor"}}
            and problem.reference_ids == _COMPLEMENT_PROBABILITY_SOURCES
            and problem.fingerprint == COMPLEMENT_PROBABILITY_FINGERPRINT_PREFIX
            + _fingerprint(COMPLEMENT, (100, poor, -1))
            and problem.correct_answer == _exact_answer(rendered)
        )
    visible = tuple(int(value) for value in re.findall(r"\d+", problem.condition))
    if problem.family_id == DRAW_CATEGORY:
        color_forms = {
            "red": ("красная", "красные", "красных"),
            "blue": ("синяя", "синие", "синих"),
            "green": ("зелёная", "зелёные", "зелёных"),
        }
        if len(visible) != 4 or not all(
            phrase in problem.condition
            for phrase in (
                counted_phrase(visible[0], _CHIPS),
                counted_phrase(visible[1], _CHIPS, color_forms["red"]),
                counted_phrase(visible[2], _CHIPS, color_forms["blue"]),
                counted_phrase(visible[3], _CHIPS, color_forms["green"]),
            )
        ):
            return False
        target = next(
            (
                label
                for word, label in (
                    ("красную", "red"),
                    ("синюю", "blue"),
                    ("зелёную", "green"),
                )
                if word in problem.condition
            ),
            None,
        )
        counts = tuple(
            sum(label in outcome for outcome in problem.sample_space)
            for label in ("red", "blue", "green")
        )
        if target is None or len(visible) != 4 or visible[1:] != counts:
            return False
        if problem.event != {"kind": "has", "label": target}:
            return False
    elif problem.family_id == COMPLEMENT:
        if len(visible) != 2 or counted_phrase(visible[0], _TICKETS) not in problem.condition:
            return False
        excluded = problem.event.get("event")
        if problem.event.get("kind") != "not" or excluded != {
            "kind": "has",
            "label": "unprepared",
        }:
            return False
        if (
            len(visible) != 2
            or visible[0] != len(problem.sample_space)
            or sum("unprepared" in outcome for outcome in problem.sample_space) != visible[1]
        ):
            return False
    elif problem.family_id == EMPIRICAL:
        if len(visible) != 2 or counted_phrase(visible[0], _FLASHLIGHTS) not in problem.condition:
            return False
        known_label_word = (
            "исправных" if "Количество исправных" in problem.condition else "неисправных"
        )
        if f"Количество {known_label_word} фонариков — {visible[1]}." not in problem.condition:
            return False
        target = "defective" if "неисправный фонарик" in problem.condition else "working"
        if problem.event != {"kind": "has", "label": target}:
            return False
        known_label = "working" if target == "defective" else "defective"
        if len(visible) != 2 or visible[0] != len(problem.sample_space):
            return False
        if sum(known_label in outcome for outcome in problem.sample_space) != visible[1]:
            return False
    elif problem.family_id == REMAINDER_CATEGORY:
        if len(visible) != 3 or not all(
            phrase in problem.condition
            for phrase in (
                counted_phrase(visible[0], _CABINS),
                counted_phrase(visible[1], _CABINS, ("синяя", "синие", "синих")),
                counted_phrase(visible[2], _CABINS, ("зелёная", "зелёные", "зелёных")),
            )
        ):
            return False
        if problem.event != {"kind": "has", "label": "red"}:
            return False
        counts = (
            sum("blue" in outcome for outcome in problem.sample_space),
            sum("green" in outcome for outcome in problem.sample_space),
        )
        if len(visible) != 3 or visible[0] != len(problem.sample_space) or visible[1:] != counts:
            return False
    elif problem.family_id == DISJOINT_UNION:
        if len(visible) != 4 or not all(
            phrase in problem.condition
            for phrase in (
                counted_phrase(visible[0], _MARKERS),
                counted_phrase(visible[1], _MARKERS, ("красный", "красных", "красных")),
                counted_phrase(visible[2], _MARKERS, ("зелёный", "зелёных", "зелёных")),
                counted_phrase(visible[3], _MARKERS, ("фиолетовый", "фиолетовых", "фиолетовых")),
            )
        ):
            return False
        if problem.event != {
            "kind": "or",
            "events": [
                {"kind": "has", "label": "red"},
                {"kind": "has", "label": "black"},
            ],
        }:
            return False
        counts = (
            sum("red" in outcome for outcome in problem.sample_space),
            sum("green" in outcome for outcome in problem.sample_space),
            sum("violet" in outcome for outcome in problem.sample_space),
        )
        if len(visible) != 4 or visible[0] != len(problem.sample_space) or visible[1:] != counts:
            return False
    elif problem.family_id == OVERLAPPING_GROUP:
        if not visible or counted_phrase(visible[0], _PEOPLE) not in problem.condition:
            return False
        if problem.event != {"kind": "has", "label": "french"}:
            return False
        counts = (
            sum(outcome == frozenset({"english"}) for outcome in problem.sample_space),
            sum(outcome == frozenset({"french"}) for outcome in problem.sample_space),
            sum(outcome == frozenset({"english", "french"}) for outcome in problem.sample_space),
        )
        if len(visible) != 4 or visible[0] != len(problem.sample_space) or visible[1:] != counts:
            return False
    return enumerate_probability(problem.sample_space, problem.event) == rendered


def structural_signature(problem: ProbabilityProblem) -> str:
    return problem.family_id
