"""Deterministic practice selection with a trace of learning priorities."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256
from random import Random
from uuid import UUID

import asyncpg

from app.adaptive.content_types import TYPES_BY_FAMILY
from app.adaptive.engine import CURRENT, Stage, State
from app.adaptive.skills import adaptive_skill_id
from app.math.first_rotation import construction

History = Sequence[tuple[int, str, State, datetime]]


@dataclass(frozen=True)
class NumberPerformance:
    answered: int
    correct: int

    @property
    def needs_practice(self) -> bool:
        return self.answered >= 5 and self.correct * 5 <= self.answered * 3

    @property
    def weakness(self) -> float:
        if self.answered <= 0:
            return 0.0
        confidence = min(self.answered / 5, 1.0)
        accuracy = min(max(self.correct, 0), self.answered) / self.answered
        return confidence * (1 - accuracy)


@dataclass(frozen=True)
class SelectionReason:
    position: int
    family: str
    number: int
    reason: str
    score: float
    by_number: bool = False
    learning_skill: str | None = None


@dataclass(frozen=True)
class PlanResult:
    slots: tuple[str, ...]
    reasons: tuple[SelectionReason, ...]


def unlocked(history: History) -> bool:
    """Whether reliable diagnostic history exists (not a navigation gate)."""
    return any(
        1 <= number <= 19 and state.stage != Stage.UNCHECKED for number, _, state, _ in history
    )


def _stage_weight(state: State) -> tuple[float, str]:
    if state.opened > state.closed:
        return 10.0, "актуальное затруднение"
    if state.stage == Stage.CHECK:
        return 7.0, "стоит проверить на новом задании"
    if state.stage == Stage.PRACTICE:
        return 6.0, f"самостоятельно решено подряд {state.practice}/{CURRENT.practice_count}"
    if state.stage == Stage.CONFIRMED:
        return 1.0, "повторение ранее закреплённого типа"
    return 3.0, "пока недостаточно данных"


def _tie(seed: int | str, family: str) -> int:
    return int.from_bytes(sha256(f"{seed}:{family}".encode()).digest()[:8], "big")


def plan_with_trace(
    history: History,
    available: Mapping[str, int],
    *,
    prefix: Sequence[str] = (),
    excluded: Sequence[str] = (),
    size: int = 5,
    support: Mapping[str, float] | None = None,
    number_performance: Mapping[int, NumberPerformance] | None = None,
    seed: int | str = 0,
    as_of: datetime | None = None,
    difficulties: Mapping[str, int] | None = None,
    recommendations_only: bool = False,
    include_practice: bool = True,
) -> PlanResult:
    """Keep issued positions and explain every newly selected family."""
    states = {family: state for _, family, state, _ in history}
    latest = {family: at.timestamp() for _, family, _, at in history}
    skill_keys = {family: adaptive_skill_id(family) for family in available}
    state_keys = {
        family: skill if skill in states else family for family, skill in skill_keys.items()
    }
    mixed_19 = adaptive_skill_id("OGE19-MIXED")
    ambiguous_19 = states.get(mixed_19, states.get("OGE19-MIXED", State())).stage == Stage.CHECK
    excluded_set = set(excluded)
    number_bonus = {
        number: 5 * performance.weakness
        for number, performance in (number_performance or {}).items()
    }
    candidates: dict[str, tuple[float, str, bool]] = {}
    for family, number in available.items():
        if not 1 <= number <= 19 or family in excluded_set:
            continue
        if ambiguous_19 and family == "OGE19-MIXED":
            continue
        state = states.get(state_keys[family], State())
        base, reason = _stage_weight(state)
        if ambiguous_19 and number == 19:
            base, reason = max(base, 7.0), "тематическая проверка №19"
        difficulty = (difficulties or {}).get(family, 0)
        if difficulty and state.opened <= state.closed and state.stage != Stage.CONFIRMED:
            base = max(base, 7.0)
            reason = "в этой тренировке были ошибки или понадобилась помощь"
        else:
            difficulty = 0
        focus = (
            state.opened > state.closed or state.stage == Stage.CHECK or bool(difficulty)
            or ambiguous_19 and number == 19
            or include_practice and state.stage == Stage.PRACTICE
        )
        performance = (number_performance or {}).get(number)
        number_focus = bool(performance and performance.needs_practice)
        if recommendations_only and not (focus or number_focus):
            continue
        support_bonus = 2 * (support or {}).get(family, 0.0)
        candidates[family] = (
            base + number_bonus.get(number, 0.0) + support_bonus + min(difficulty, 2),
            reason,
            not focus and number_focus,
        )

    slots = list(prefix[:size])
    operations = {family: construction(family) for family in candidates}
    seeded_ties = {family: _tie(seed, family) for family in candidates}
    if as_of is not None:
        now = as_of.timestamp()
        for family in candidates:
            key = state_keys[family]
            state = states.get(key, State())
            if (
                not recommendations_only
                and state.stage == Stage.CONFIRMED
                and now - latest.get(key, now) >= 7 * 86400
                and seeded_ties[family] % 4 == 0
            ):
                raw, _, by_number = candidates[family]
                # Optional and individually bounded: it can beat an unchecked
                # family, but never a check, active gap or practice streak.
                candidates[family] = (raw + 3.5, "можно повторить после перерыва", by_number)
    counts = Counter(adaptive_skill_id(family) for family in slots)
    construction_counts = Counter(construction(family) for family in slots)
    load_group = {family: number if number > 5 else 1 for family, number in available.items()}
    group_counts = Counter(load_group[f] for f in slots if f in load_group)
    reasons: list[SelectionReason] = []

    while candidates and len(slots) < size:

        def rank(family: str) -> tuple[float, float, int]:
            raw, _, _ = candidates[family]
            operation = operations[family]
            diversity = 6 * counts[skill_keys[family]] + 3 * construction_counts[operation]
            score = raw - diversity - group_counts[load_group[family]]
            key = state_keys[family]
            recency = latest.get(key, 0)
            state = states.get(key)
            recent_error = state and (state.opened > state.closed or state.stage == Stage.CHECK)
            return score, recency if recent_error else -recency, seeded_ties[family]

        choice = max(candidates, key=rank)
        score = rank(choice)[0]
        _, reason, by_number = candidates[choice]
        number = available[choice]
        performance = (number_performance or {}).get(number)
        if performance and performance.needs_practice:
            accuracy = f"по №{number} верно {performance.correct} из {performance.answered}"
            reason = accuracy if by_number else f"{reason} · {accuracy}"
        slots.append(choice)
        key = state_keys[choice]
        reasons.append(SelectionReason(
            len(slots) - 1, choice, number, reason, score, by_number,
            learning_skill=key if key != choice else None,
        ))
        counts[skill_keys[choice]] += 1
        construction_counts[operations[choice]] += 1
        group_counts[load_group[choice]] += 1
        if recommendations_only:
            for family in tuple(candidates):
                if skill_keys[family] == skill_keys[choice] or (
                    by_number and available[family] == number and candidates[family][2]
                ):
                    del candidates[family]

    return PlanResult(tuple(slots), tuple(reasons))


def plan(
    history: History,
    available: Mapping[str, int],
    *,
    prefix: Sequence[str] = (),
    excluded: Sequence[str] = (),
    size: int = 5,
    support: Mapping[str, float] | None = None,
    number_performance: Mapping[int, NumberPerformance] | None = None,
    seed: int | str = 0,
    as_of: datetime | None = None,
) -> list[str]:
    return list(plan_with_trace(
        history,
        available,
        prefix=prefix,
        excluded=excluded,
        size=size,
        support=support,
        number_performance=number_performance,
        seed=seed,
        as_of=as_of,
    ).slots)


async def recent_families(
    conn: asyncpg.Connection, owner: UUID, available: Mapping[str, int], *, limit: int = 100,
) -> tuple[str, ...]:
    rows = await conn.fetch(
        """SELECT family_id FROM issued_problems WHERE user_id=$1 AND family_id=ANY($2::text[])
           ORDER BY issued_at DESC,id DESC LIMIT $3""",
        owner, list(available), limit,
    )
    return tuple(row["family_id"] for row in rows)


def plan_scoped(
    history: History,
    available: Mapping[str, int],
    *,
    size: int = 5,
    seed: int | str = 0,
    as_of: datetime | None = None,
    recent_families: Sequence[str] = (),
    balance_types: bool = False,
) -> PlanResult:
    """Cover the mathematical types in a chosen category or custom selection."""
    if balance_types and size > 0:
        groups: dict[str, dict[str, int]] = {}
        for family, number in available.items():
            entry = TYPES_BY_FAMILY.get(family)
            key = entry.id if entry else adaptive_skill_id(family)
            groups.setdefault(key, {})[family] = number
        if len(groups) > 1:
            rng = Random(seed)
            order: list[str] = []
            while len(order) < size:
                round_types = sorted(groups)
                rng.shuffle(round_types)
                order.extend(round_types[:size - len(order)])
            choices = {
                key: iter(_plan_by_skill(
                    history, groups[key], size=count, seed=rng.getrandbits(63),
                    as_of=as_of, recent_families=recent_families, explicit_type=True,
                ).reasons)
                for key, count in Counter(order).items()
            }
            reasons = tuple(replace(next(choices[key]), position=i) for i, key in enumerate(order))
            return PlanResult(tuple(reason.family for reason in reasons), reasons)
    return _plan_by_skill(
        history, available, size=size, seed=seed, as_of=as_of, recent_families=recent_families,
        explicit_type=balance_types,
    )


def _plan_by_skill(
    history: History,
    available: Mapping[str, int],
    *,
    size: int,
    seed: int | str,
    as_of: datetime | None,
    recent_families: Sequence[str],
    explicit_type: bool,
) -> PlanResult:
    """Choose content by learning skill, then order it using family diversity."""
    rng = Random(seed)
    families: dict[str, list[str]] = {}
    for family in sorted(available):
        families.setdefault(adaptive_skill_id(family), []).append(family)
    if not families or size <= 0:
        return PlanResult((), ())

    states = {skill: state for _, skill, state, _ in history}
    latest = {skill: at for _, skill, _, at in history}
    practice: list[str] = []
    review: list[str] = []
    priorities: dict[str, tuple[float, str]] = {}
    for skill in families:
        state = states.get(skill, State())
        score, reason = _stage_weight(state)
        if state.stage == Stage.CONFIRMED and state.opened <= state.closed:
            review.append(skill)
            if as_of is not None and skill in latest:
                reviewed = state.last_independent
                if reviewed is None:
                    reviewed = latest[skill].timestamp()
                days = (as_of.timestamp() - reviewed) / 86400
                if days >= 7:
                    score += min(days / 7, 3.5)
                    reason = "можно повторить после перерыва"
        else:
            practice.append(skill)
        priorities[skill] = score, reason

    operations = {family: construction(family) for family in available}
    skill_operations = {
        skill: {operations[family] for family in choices} for skill, choices in families.items()
    }
    single_operation = {
        skill: next(iter(choices)) for skill, choices in skill_operations.items()
        if len(choices) == 1
    }
    operation_limit = (size + 1) // 2
    forced: Counter[str] = Counter()
    counts: Counter[str] = Counter()
    for _ in range(size):
        group = review or practice
        if review and practice and rng.random() >= 0.3:
            group = practice
        # A flexible skill can still use a different construction in the next pass.
        with_room = [skill for skill in families if any(
            forced[operation] < operation_limit for operation in skill_operations[skill]
        )]
        eligible_skills = [skill for skill in group if skill in with_room] or with_room or group
        fewest = min(counts[skill] for skill in eligible_skills)
        choices = [skill for skill in eligible_skills if counts[skill] == fewest]
        selected = rng.choices(choices, weights=[priorities[skill][0] for skill in choices])[0]
        counts[selected] += 1
        if selected in single_operation:
            forced[single_operation[selected]] += 1

    recent = list(recent_families[:5])
    # Once the learning skill and the construction quota are fixed, give
    # another mathematical action in that skill a turn across short sessions.
    types = {f: entry.id for f in available if (entry := TYPES_BY_FAMILY.get(f))}
    recency: dict[str, int] = {}
    for position, family in enumerate(recent_families):
        if family in types:
            recency.setdefault(types[family], position)
    type_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    operation_counts: Counter[str] = Counter()
    queue: list[str] = []
    skills = list(counts.elements())
    rng.shuffle(skills)
    for skill in skills:
        choices = families[skill]
        fewest = min(operation_counts[operations[family]] for family in choices)
        eligible = [family for family in choices
                    if operation_counts[operations[family]] == fewest]
        used = min(family_counts[family] for family in eligible)
        eligible = [family for family in eligible if family_counts[family] == used]
        if not explicit_type and recency and all(f in types for f in eligible):
            priority = {f: (type_counts[types[f]], -recency.get(types[f], len(recent_families)))
                        for f in eligible}
            best_priority = min(priority.values())
            eligible = [f for f in eligible if priority[f] == best_priority]
        weights = [1 + (recent.index(family) if family in recent else 5) for family in eligible]
        family = rng.choices(eligible, weights=weights)[0]
        queue.append(family)
        if family in types:
            type_counts[types[family]] += 1
        family_counts[family] += 1
        operation_counts[operations[family]] += 1

    def minimum_repeats(remaining: int, previous: str | None) -> int:
        return max(0, *(2 * count - remaining - int(op != previous)
                        for op, count in operation_counts.items()))

    # Shuffle among orders with the minimum number of adjacent repetitions.
    recent_operation = construction(recent[0]) if recent else None
    previous = None
    slots: list[str] = []
    reasons: list[SelectionReason] = []
    # With two equally represented constructions, forbidding every adjacent
    # repeat reveals the rest of the exercise after the first question.
    balanced_pair = (
        explicit_type and len(operation_counts) == 2
        and max(operation_counts.values()) - min(operation_counts.values()) <= 1
    )
    while queue:
        eligible_positions = []
        if balanced_pair:
            most = max(operation_counts.values())
            eligible_positions = [i for i, family in enumerate(queue)
                                  if operation_counts[operations[family]] == most]
        else:
            best = minimum_repeats(len(queue), previous)
            for position, family in enumerate(queue):
                operation = operations[family]
                operation_counts[operation] -= 1
                if int(operation == previous) + minimum_repeats(len(queue) - 1, operation) == best:
                    eligible_positions.append(position)
                operation_counts[operation] += 1
        if not slots and recent_operation:
            preferred = [
                position for position in eligible_positions
                if operations[queue[position]] != recent_operation
            ]
            eligible_positions = preferred or eligible_positions
        family = queue.pop(rng.choice(eligible_positions))
        previous = operations[family]
        operation_counts[previous] -= 1
        score, reason = priorities[adaptive_skill_id(family)]
        reasons.append(SelectionReason(len(slots), family, available[family], reason, score))
        slots.append(family)
    return PlanResult(tuple(slots), tuple(reasons))
