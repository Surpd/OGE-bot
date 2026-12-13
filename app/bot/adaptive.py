from __future__ import annotations

import asyncio
import json
import logging
import secrets
from dataclasses import replace
from datetime import UTC, datetime
from functools import lru_cache, partial
from random import Random
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.adaptive.content_types import TYPES_BY_ID, practice_topic_id, types_for_number
from app.adaptive.engine import CURRENT, Stage
from app.adaptive.exam_progress import type_key
from app.adaptive.finite_review import review_label
from app.adaptive.planner import (
    History,
    NumberPerformance,
    PlanResult,
    SelectionReason,
    plan_scoped,
    plan_with_trace,
    recent_families,
)
from app.adaptive.practice import (
    LEGACY_TOPIC_IDS,
    confirmed_versions,
    practice_catalog,
    practice_versions,
    resolve_topic_ids,
    select_families,
    session_catalog,
)
from app.adaptive.session import (
    BLOCK_SIZE,
    OPEN_PRACTICE,
    PRACTICE_BLOCK_SIZES,
    Session,
    at_checkpoint,
    block_size,
)
from app.adaptive.skills import adaptive_skill_id, title
from app.adaptive.sources import scenario_variant
from app.adaptive.store import overview
from app.adaptive.taxonomy import load_taxonomy, skills_for_number, topics_for_number
from app.adaptive.variant_rotation import (
    ROTATION_VERSION,
    VARIANT_ROTATION,
    recent_content,
    rotate_variant,
    uses_variant_rotation,
)
from app.bot.bop_copy import LABELS, reply
from app.bot.callbacks import answer_callback
from app.bot.exam_progress import (
    STAGE_LABELS,
    exam_progress_enabled,
    load_exam_progress,
    number_status,
    type_action,
    type_status,
    type_title,
)
from app.bot.math_layout import Role, TrainingMessage, solution_message
from app.bot.menu import (
    main_menu,
    main_menu_visual,
    picker_title,
    trainings_hub,
    trainings_hub_card,
)
from app.bot.mixed_training import _is_correct, _scenario_question, _send_problem
from app.bot.presentation import hint_message, send_text
from app.bot.result_cards import result_caption, result_card, result_fallback
from app.bot.scenario_materials import send_scenario_materials
from app.bot.scenario_training import STORY_NAMES, public_registry
from app.bot.similar_practice import targeted_candidates
from app.bot.trainings import BY_NUMBER, PART2_TRAININGS, TRAININGS
from app.bot.visual_delivery import build_visual, visual_enabled
from app.bot.visual_models import VisualCard, VisualEntry, VisualPractice, VisualSection
from app.config import get_settings
from app.math.inequalities import ALL_FAMILIES as OGE13_FAMILIES
from app.math.inequalities import (
    PRACTICE_FAMILIES,
    PRACTICE_GENERATOR_VERSION,
    SUPPORTED_GENERATOR_VERSIONS,
)
from app.math.oge13_scheduler import build_task13_candidate_batch
from app.math.practice_variants import finite_trial_reuse_history, scoped_snapshot
from app.math.scenario_engine import (
    PracticeMode,
    PracticeRequest,
    ScenarioSnapshot,
    snapshot_digest,
)
from app.math.scenarios.recent_questions import NoFreshScenarioVariant, fresh_family_plan
from app.persistence.rotation_history import enabled, story_family_recency
from app.persistence.scenario_repository import ScenarioPostgresRepository

if TYPE_CHECKING:
    from app.adaptive.exam_progress import ExamProgress

logger = logging.getLogger(__name__)
_CONTINUE_PROMPT = "Хочешь продолжить?"


class VariantIdentityError(ValueError):
    """A generated task has no usable mathematical identity."""


def button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


@lru_cache(maxsize=1)
def catalog() -> dict[str, int]:
    available = {f: t.number for t in TRAININGS if t.available for f in enabled(t.number)}
    registry = public_registry()
    for story in registry.available_stories(PracticeMode.SINGLE):
        for f in registry.adapter(story).family_registry:
            if f.available:
                available[f.family_id] = f.position
    return available


def story_families(number: int) -> dict[str, tuple[str, ...]]:
    if not 1 <= number <= 5:
        return {}
    registry = public_registry()
    available_stories = registry.available_stories(PracticeMode.SINGLE, position=number)
    groups: dict[str, tuple[str, ...]] = {}
    for story in STORY_NAMES:
        if story not in available_stories:
            continue
        families = tuple(sorted((
            family.family_id for family in registry.adapter(story).family_registry
            if family.position == number and family.available
        ), key=title))
        if families:
            groups[story] = families
    return groups


def _story_slots(
    number: int, *, story: str | None, recent: list[str], excluded: list[str],
    size: int, seed: str,
) -> list[str]:
    groups = {
        code: available
        for code, families in story_families(number).items()
        if (story is None or code == story)
        and (available := tuple(f for f in families if f not in excluded))
    }
    rng = Random(seed)
    slots = []
    for _ in range(size):
        if not groups:
            break
        age = {family: -index for index, family in enumerate(dict.fromkeys(recent), start=1)}
        unseen = -len(age) - 1

        # Choose a story by its last issuance first, independent of catalogue size.
        # Use all recent families, including families that are currently excluded.
        story_age = {
            code: max(
                (value for family, value in age.items() if family.partition("-")[0] == code),
                default=unseen,
            )
            for code in groups
        }
        oldest = min(story_age.values())
        selected = rng.choice([code for code, rank in story_age.items() if rank == oldest])
        family_age = {family: age.get(family, unseen) for family in groups[selected]}
        oldest = min(family_age.values())
        family = rng.choice([family for family, rank in family_age.items() if rank == oldest])
        slots.append(family)
        recent = [family, *recent]
    return slots


def generate(
    skill: str,
    seen: list[str],
    *,
    probability_event: int | None = None,
    generator_version: str | None = None,
    projection_source: str | None = None,
) -> dict[str, Any] | None:
    if skill in OGE13_FAMILIES and generator_version in SUPPORTED_GENERATOR_VERSIONS:
        assert generator_version is not None
        candidates = build_task13_candidate_batch(
            {"recent_fingerprints": seen},
            secrets.randbits(63),
            limit=1,
            family_ids=(skill,),
            generator_version=generator_version,
        )
        return candidates[0] if candidates else None
    if generator_version is not None:
        return scoped_snapshot(
            skill, secrets.randbits(63), generator_version, seen,
            projection_source=projection_source,
        )
    number = catalog().get(skill)
    if number is None:
        return None
    if number <= 5:
        registry = public_registry()
        story = skill.partition("-")[0]
        bundle = fresh_family_plan(
            PracticeRequest(
                PracticeMode.SINGLE, secrets.randbits(63), story, number, family_id=skill,
            ),
            registry, recent_fingerprints=seen,
        )
        if bundle.snapshot.questions[number - 1].family_id != skill:
            raise VariantIdentityError("generated a different family")
        fp = scenario_variant(bundle.snapshot, number)
        if not fp or fp in seen:
            raise VariantIdentityError("generated scenario identity does not match the selection")
        return {
            **_scenario_question(bundle.snapshot.to_snapshot(), number),
            "problem_id": str(uuid4()),
            "fingerprint": fp,
            "scenario_digest": snapshot_digest(bundle.snapshot),
            "number": number,
        }
    state: dict[str, object] = {"recent_fingerprints": seen}
    if number == 10 and probability_event is not None:
        state["probability_event"] = probability_event
    if number == 19:
        state["recent_proposition_ids"] = [p for fp in seen[-10:] for p in fp.split(":")]
    candidates = targeted_candidates(number, skill, state)
    if not candidates:
        return None
    for p in candidates:
        if p.get("fingerprint") and p.get("problem_id") != p["fingerprint"] and p.get("problem_id"):
            return p
    raise VariantIdentityError("generated task is missing its fingerprint")


def keyboard(row: Any) -> InlineKeyboardMarkup:
    pid = row["problem"] or f"{row['id']}.{row['position']}"

    def action(label: str, code: str) -> InlineKeyboardButton:
        return button(label, f"ad:{code}:{pid}")

    rows = []
    if row["outcome"] == "issued":
        rows.append([action(LABELS["hint"], "hint"), action(LABELS["solution"], "solution")])
        rows.append([action(LABELS["skip"], "skip")])
    else:
        rows.append([action(LABELS["similar"], "similar"), action(LABELS["next"], "next")])
    if row.get("snapshot") and problem_data(row).get("scenario_snapshot") is not None:
        rows.append([action(LABELS["data"], "data")])
    rows.append([action(LABELS["menu"], "menu"), action("Завершить", "finish")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def problem_data(row: Any) -> dict[str, Any]:
    saved = json.loads(row["snapshot"])
    skill = json.loads(row["plan"])[row["position"]]
    return {
        **saved,
        "number": practice_catalog(catalog()).get(skill, saved.get("number")),
        "outcome": row["outcome"],
        "hints_used": row["hints_used"],
        "prompt_message_id": row["prompt"],
    }


def _solution(problem: dict[str, Any], intro: str = "") -> TrainingMessage:
    raw = problem.get("solution", [])
    steps = [str(step) for step in raw] if isinstance(raw, list) else [str(raw)]
    return solution_message(steps, str(problem.get("correct_answer", "")), intro)


def _family_support(insights: dict[str, Any]) -> dict[str, float]:
    from app.persistence.training_insights import MIN_ANSWERED_SAMPLE

    def difficulty(row: dict[str, Any]) -> float:
        n = row.get("answered_tasks", 0)
        if n < MIN_ANSWERED_SAMPLE:
            return 0.0
        # Shrink small samples. Unknown help contributes only to answer accuracy.
        known = max(0, row.get("correct", 0) - row.get("unknown_assistance", 0))
        assisted = max(0, known - row.get("unassisted_correct", 0))
        return float((n - row.get("correct", 0) + 0.5 * assisted) / (n + MIN_ANSWERED_SAMPLE))

    return {r["family_id"]: difficulty(r) for r in insights.get("families", [])}


async def _learner_inputs(
    repository: Any, learner: int, insights: dict[str, Any] | None = None
) -> tuple[History, dict[str, Any]]:
    from app.persistence.training_insights import training_insights

    history = await overview(repository, learner)
    if insights is None:
        insights = await training_insights(repository, learner, "numbers")
    return history, insights


def _select(
    strategy: str,
    learner: int,
    history: History,
    insights: dict[str, Any],
    *,
    prefix: list[str] | None = None,
    excluded: list[str] | None = None,
    number: int | None = None,
    seed: str | None = None,
    as_of: datetime | None = None,
    size: int = 5,
    recommendations_only: bool = False,
    difficulties: dict[str, int] | None = None,
    include_practice: bool = True,
    available: dict[str, int] | None = None,
    exam: ExamProgress | None = None,
) -> PlanResult:
    choices = catalog() if available is None else available
    if number is not None:
        choices = {f: n for f, n in choices.items() if n == number}
    if strategy == "mixed":
        return plan_with_trace([], choices, prefix=prefix or (), excluded=excluded or (), size=size,
                    seed=seed or "0")
    if strategy == "personal" and exam is not None:
        excluded_set = set(excluded or ())
        states = exam.public()["types"] if recommendations_only and not include_practice else None
        if states is not None:
            excluded_set.update(
                f for f in choices if (state := states.get(type_key(f))) is not None
                and state["stage"] not in {"gap", "check"} and not state["review_due"]
                and not (state["stage"] == "practice" and state["missing"])
            )
        eligible = {f: n for f, n in choices.items() if f not in excluded_set}
        issued = tuple(prefix or ())
        unused = {f: n for f, n in eligible.items() if f not in issued}
        result = exam.plan(unused or eligible, size - len(issued), seed or str(learner))
        return PlanResult((*issued, *result.slots), result.reasons)
    performance = {
        int(number): NumberPerformance(int(row["answered_tasks"]), int(row["correct"]))
        for number, row in insights.get("numbers", {}).items()
    }
    return plan_with_trace(
        history, choices, prefix=prefix or (), excluded=excluded or (), size=size,
        number_performance=performance, support=_family_support(insights),
        seed=seed or str(learner), as_of=as_of or datetime.now(UTC),
        recommendations_only=recommendations_only, difficulties=difficulties,
        include_practice=include_practice,
    )


def skill_training_callback(number: int, skill_id: str) -> str | None:
    for index, skill in enumerate(skills_for_number(number, include_practice=True)):
        if skill.id == skill_id:
            return f"train:g:{number}:0:{1 << index}:{BLOCK_SIZE}:0"
    return None


def _recommendation_action(
    item: SelectionReason, exam: ExamProgress | None = None,
) -> tuple[str, str]:
    if item.by_number:
        return f"Тренировать №{item.number}", f"train:number:{item.number}"
    if exam_progress_enabled():
        key = type_key(item.family)
        state = exam.types.get(key) if exam is not None else None
        return _recommendation_title(item), type_action(item.number, key, state)
    if item.learning_skill is not None:
        action = skill_training_callback(item.number, item.learning_skill)
        if action:
            return title(item.learning_skill), action
    return title(item.family), f"train:family:{item.family}"


def _recommendation_text(item: SelectionReason) -> str:
    if item.by_number:
        return f"{item.reason.capitalize()}. Стоит потренироваться."
    label = _recommendation_title(item)
    if exam_progress_enabled():
        label = f"№{item.number} · {label}"
    return f"{label} · {item.reason.rstrip('.')}."


def _recommendation_title(item: SelectionReason) -> str:
    if exam_progress_enabled():
        return type_title(type_key(item.family))
    return title(item.learning_skill or item.family)


def personal_choice_card(item: SelectionReason) -> VisualCard:
    return VisualCard(
        screen="personal_choice", title="Персональная тренировка",
        subtitle="Первое задание",
        sections=(VisualSection("", (VisualEntry(
            _recommendation_title(item), key=str(item.number),
            detail=item.reason.capitalize(),
        ),)),),
        personalized=True,
        voice_event="personal_review" if item.reason == "актуальное затруднение" else "",
    )


def _scope(row: Any) -> dict[str, Any]:
    value = row["scope"]
    return cast(dict[str, Any], json.loads(value) if isinstance(value, str) else value or {})


async def progress_target(repository: Any, learner: int, insights: dict[str, Any]) -> None:
    available = practice_catalog(catalog())
    exam = await load_exam_progress(repository, learner, available)
    if exam is not None:
        insights["exam_progress"] = exam.public()
    if not await repository.personal_enabled(learner):
        return
    history, insights = (
        await _learner_inputs(repository, learner, insights) if exam is None else ([], insights)
    )
    store = Session(repository, learner)
    current = await store.current()
    if current and current["strategy"] == "personal" and current["problem"]:
        insights["personal_tip"] = "Можно продолжить сохранённую персональную тренировку."
        insights["personal_action"] = ("Продолжить", "train:resume")
        return
    recommendations = _select(
        "personal", learner, history, insights,
        excluded=await store.excluded_for_learner(), size=1, recommendations_only=True,
        available=available, exam=exam,
    ).reasons
    if recommendations:
        item = recommendations[0]
        insights["personal_tip"] = _recommendation_text(item)
        insights["personal_action"] = _recommendation_action(item, exam)
    else:
        insights["personal_tip"] = "Выбери персональную тренировку, чтобы попробовать новые задачи."
        insights["personal_action"] = ("Персональная тренировка", "train:personal")


async def _pending_task(
    message: Message, repository: Any, store: Session, row: Any, *, exhausted: bool,
) -> None:
    token = f"{row['id']}.{row['position']}"
    rows = []
    if exhausted:
        rows.append([button("🔁 Повторить вариант", f"ad:repeat:{token}")])
    else:
        rows.append([button("Попробовать ещё раз", f"ad:retry:{token}")])
    scope = _scope(row)
    if scope.get("similar_position") == row["position"]:
        rows.append([button("Вернуться к заданию", f"ad:back:{token}")])
    rows.append([button("Выбрать другой тип", "train:areas")])
    rows.append([
        button(LABELS["menu"], f"ad:menu:{token}"), button("Завершить", f"ad:finish:{token}"),
    ])
    sent = await send_text(
        message, repository,
        "Ты уже видел все варианты этого типа. Можно повторить один из них."
        if exhausted else "Не получилось подготовить задачу. Попробуй ещё раз.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), user_id_override=store.learner,
    )
    await store.set_pending_prompt(row, sent.message_id)


async def present(
    message: Message, repository: Any, learner: int, *, repeat: bool = False,
    expected_prompt: int | None = None,
) -> None:
    store = Session(repository, learner)
    row = await store.current()
    if row is None:
        return
    if expected_prompt is not None and (row["problem"] or row["prompt"] != expected_prompt):
        return
    if at_checkpoint(row):
        await checkpoint(message, repository, store, row)
        return
    skills = json.loads(row["plan"])
    strategy = str(row.get("strategy", "personal"))
    if not row["problem"]:
        row = await _issue_task(message, repository, store, row, skills, repeat=repeat)
    elif strategy == "personal" and not _scope(row).get("persisted_plan"):
        history, insights = await _learner_inputs(repository, learner)
        scope = _scope(row)
        updated = list(_select(
            strategy, learner, history, insights, prefix=skills[:row["position"] + 1],
            excluded=await store.excluded_for_learner(), size=len(skills),
            seed=str(scope.get("plan_seed", learner)),
        ).slots)
        if len(updated) == len(skills) and updated != skills:
            if not await store.refresh(row, updated):
                return
    if not row:
        return
    data = problem_data(row)
    family = json.loads(row["plan"])[row["position"]] if strategy == "family" else ""
    mode_name = {
        "personal": "Персональная тренировка",
        "mixed": "Смешанная тренировка",
        "number": "Тренировка по номеру",
        "family": type_title(type_key(family)) if exam_progress_enabled() else title(family),
    }.get(strategy, "Тренировка")
    if strategy == "number":
        scope = _scope(row)
        mode_name = _curriculum_title(scope) or STORY_NAMES.get(scope.get("story", ""), mode_name)
    position = f"№{data['number']} — задание {row['position'] + 1}"
    if strategy not in OPEN_PRACTICE:
        position += f" из {len(skills)}"
    if label := review_label(data, exam_progress_enabled()):
        position += "\n" + label
    await _send_problem(
        message,
        repository,
        store,
        data,
        user_id=learner,
        keyboard=keyboard(row),
        heading=mode_name,
        position_text=position,
    )


async def _issue_task(
    message: Message, repository: Any, store: Session, row: Any, skills: list[str],
    *, repeat: bool,
) -> Any:
    position, strategy = row["position"], row["strategy"]
    scope = _scope(row)
    exact = strategy == "family" or scope.get("similar_position") == position
    available = session_catalog(catalog(), scope.get("practice_versions"))
    mixed_options: list[str] | None = None
    mixed_claim = None
    if strategy == "mixed" and not exact and "mixed_rotation" in scope:
        mixed_number, mixed_options, next_rotation = await store.mixed_choices(
            row, available, scope,
        )
        mixed_claim = mixed_number, next_rotation
    excluded = (
        [] if exact or repeat or mixed_options is not None else await store.excluded_for_learner()
    )
    number = scope.get("number")
    story_number = (
        number if strategy == "number" and isinstance(number, int) and 1 <= number <= 5 else None
    )
    recent_story = (
        await story_family_recency(repository, store.learner, story_number)
        if story_number and not exact and not repeat else []
    )
    curriculum = scope.get("eligible_families")
    legacy_personal = strategy == "personal" and not scope.get("persisted_plan")
    exam = (
        await load_exam_progress(repository, store.learner, practice_catalog(catalog()))
        if strategy == "personal" and not exact and not repeat and (
            position == 0 or bool(excluded) or legacy_personal
        ) else None
    )
    history, insights = (
        await _learner_inputs(repository, store.learner)
        if not exact and not repeat and curriculum is None and not story_number
        and exam is None
        and (bool(excluded) or legacy_personal or strategy == "personal" and position == 0)
        else ([], {})
    )
    exhausted_plan = None
    technical_failure = bool(excluded)
    attempts = len(curriculum) + 1 if curriculum else 8
    if mixed_options is not None and not repeat:
        attempts = len(mixed_options)
    elif story_number:
        attempts = sum(map(len, story_families(story_number).values())) + 1
    for _ in range(attempts):  # Search the selected number's available families on mixed retries.
        updated = skills
        reasons: tuple[SelectionReason, ...] = ()
        if strategy == "personal" and position == 0 and not exact and not repeat:
            reasons = _select(
                "personal", store.learner, history, insights, size=1,
                excluded=excluded, seed=str(scope.get("plan_seed", store.learner)),
                available=available, exam=exam,
            ).reasons
            if reasons and reasons[0].family != skills[0]:
                reasons = ()
        if mixed_options is not None:
            if repeat:
                if skills[position] not in mixed_options:
                    break
            elif mixed_options:
                updated = [*skills[:position], mixed_options[0], *skills[position + 1:]]
            else:
                break
        elif story_number and not exact and not repeat:
            rotated = _story_slots(
                story_number, story=scope.get("story"), recent=recent_story, excluded=excluded,
                size=len(skills) - position, seed=str(scope.get("plan_seed", store.learner)),
            )
            updated = [*skills[:position], *rotated]
        elif curriculum is not None and not exact and not repeat and skills[position] in excluded:
            alternatives = {
                family: scope["number"] for family in curriculum if family not in excluded
            }
            key = adaptive_skill_id(skills[position])
            preferred = {family: number for family, number in alternatives.items()
                         if adaptive_skill_id(family) == key}
            selection = plan_scoped(
                [], preferred or alternatives, size=1, seed=scope["plan_seed"],
                recent_families=tuple(reversed(skills[:position])),
            )
            if not selection.slots:
                break
            updated = [*skills[:position], selection.slots[0], *skills[position + 1:]]
        elif not exact and not repeat and (legacy_personal or skills[position] in excluded):
            if strategy == "personal" and exam is None and exam_progress_enabled():
                exam = await load_exam_progress(
                    repository, store.learner, practice_catalog(catalog()),
                )
            selection = _select(
                strategy, store.learner, history, insights, prefix=skills[:position],
                excluded=excluded, number=scope.get("number"), size=len(skills),
                seed=str(scope.get("plan_seed", store.learner)),
                available=available, exam=exam,
            )
            updated = list(selection.slots)
            reasons = selection.reasons
        if len(updated) <= position:
            break
        if updated != skills and not await store.refresh(row, updated):
            return None
        skills = updated
        skill = skills[position]
        seen = await store.seen(row["owner"], skill)
        repeat_candidate = repeat
        try:
            kwargs: dict[str, Any] = {}
            preferred_event = scope.get("probability_event")
            if type(preferred_event) is int:
                kwargs["probability_event"] = preferred_event
            version = scope.get("practice_versions", {}).get(skill)
            if skill in PRACTICE_FAMILIES:
                version = scope.get("generator_version", version)
            if version:
                kwargs["generator_version"] = version
            if (skill == "OGE17-T03" and scope.get("projection_source")
                    and (strategy == "personal" or skill not in skills[:position])):
                kwargs["projection_source"] = scope["projection_source"]
            if not exact and not repeat and uses_variant_rotation(scope, skill):
                recent = await recent_content(store.pool, row["owner"], skill)
                candidate = await asyncio.to_thread(
                    rotate_variant, skill, seen, recent, partial(generate, skill, **kwargs),
                )
            else:
                candidate = await asyncio.to_thread(generate, skill, seen, **kwargs)
            if candidate is None and not repeat:
                reuse = finite_trial_reuse_history(skill, seen, version)
                if reuse is not None:
                    candidate = await asyncio.to_thread(generate, skill, reuse, **kwargs)
                    repeat_candidate = bool(candidate)
        except NoFreshScenarioVariant:
            exhausted_plan = skills
            try:
                candidate = await asyncio.to_thread(generate, skill, []) if repeat else None
            except (ValueError, RuntimeError, KeyError, OSError):
                logger.warning("Could not reissue a scenario for family %s", skill)
                technical_failure = True
                candidate = None
        except (ValueError, RuntimeError, KeyError, OSError) as error:
            logger.warning("Adaptive generation failed for %s (%s)", skill, type(error).__name__)
            technical_failure = True
            candidate = None
        else:
            if repeat:  # Repeat is available only after checking the entire certified pool.
                candidate = None
            technical_failure |= candidate is None
        if candidate:
            save_kwargs: dict[str, Any] = {"repeat": repeat_candidate}
            if mixed_claim is not None:
                save_kwargs["mixed_claim"] = mixed_claim
            if not await store.save(row, skill, candidate, **save_kwargs):
                # A competing update can reserve the cursor or issue this very variant.
                # Neither case proves that the family is exhausted.
                current = await store.current()
                if not _same_pending(current, row, skills):
                    return None
                technical_failure = True
                continue
            current = await store.current()
            if current and str(current["problem"]) == candidate["problem_id"]:
                if strategy == "personal" and position == 0 and reasons and (
                    (show_choice := visual_enabled("personal_choice", message, store.learner))
                    or exam is not None
                ):
                    selected = reasons[0]
                    card = build_visual(
                        "personal_choice", partial(personal_choice_card, selected),
                    ) if show_choice else None
                    await send_text(
                        message, repository,
                        f"Персональная тренировка · первое задание\n"
                        f"№{selected.number} · {_recommendation_title(selected)}\n"
                        f"{selected.reason.capitalize()}.",
                        user_id_override=store.learner, visual=card,
                    )
                return current
            return None
        if exact or repeat:
            break
        if mixed_options is not None:
            mixed_options.pop(0)
        else:
            excluded.append(skill)
    else:
        technical_failure |= mixed_options is None or bool(mixed_options)
    current = await store.current()
    if _same_pending(current, row, skills) and (
        await repository.user_state(store.learner) == "adaptive"
    ):
        exhausted = exhausted_plan is not None and not technical_failure
        if exhausted and exhausted_plan != skills:
            assert exhausted_plan is not None
            if not await store.refresh(row, exhausted_plan):
                return None
        await _pending_task(message, repository, store, current, exhausted=exhausted)
    return None


def _same_pending(current: Any, row: Any, plan: list[str]) -> bool:
    return (
        current is not None and current["problem"] is None
        and json.loads(current["plan"]) == plan
        and all(current[key] == row[key] for key in ("id", "position", "revision", "prompt"))
    )


_PRACTICE_LEVELS = (None, "basic", "intermediate", "advanced")
_LEVEL_LABELS = ("Все уровни", "Базовый", "Средний", "Продвинутый")


def _curriculum_scope(number: int, choice: tuple[int, int, int, int] | None) -> dict[str, Any]:
    topics = topics_for_number(number)
    skills = skills_for_number(number, include_practice=True)
    topic_mask, skill_mask, size, level = choice or (0, 0, BLOCK_SIZE, 0)
    enhanced = number == 13 and get_settings().oge13_practice_enabled
    types = types_for_number(number)
    if not (
        0 <= topic_mask < 1 << len(topics)
        and -(1 << len(types)) < skill_mask < 1 << len(skills)
    ):
        raise ValueError("invalid curriculum scope")
    if size not in PRACTICE_BLOCK_SIZES or not 0 <= level < len(_PRACTICE_LEVELS):
        raise ValueError("invalid practice options")
    if not enhanced and (size != BLOCK_SIZE or level):
        raise ValueError("advanced practice options unavailable")
    topic_ids = list(resolve_topic_ids(
        [topic.id for index, topic in enumerate(topics) if topic_mask & (1 << index)]
    ))
    # Existing callbacks keep positive skill masks. Type selection uses the negative range.
    skill_ids = [
        skill.id for index, skill in enumerate(skills)
        if skill_mask > 0 and skill_mask & (1 << index)
    ]
    type_ids = [
        item.id for index, item in enumerate(types) if skill_mask < 0 and -skill_mask & (1 << index)
    ]
    if topic_ids and (
        any(
            not set(resolve_topic_ids([skill.topic_id])).intersection(topic_ids)
            for skill in skills if skill.id in skill_ids
        )
        or any(TYPES_BY_ID[item].topic_id not in topic_ids for item in type_ids)
    ):
        raise ValueError("type outside selected topics")
    available = practice_catalog(catalog(), include_authored_13=enhanced and bool(level))
    if 16 <= number <= 19 and topic_ids and skill_ids:
        # Legacy positive skill masks can span multiple current mathematical categories.
        available = select_families(available, number=number, topic_ids=topic_ids)
    eligible = select_families(
        available, number=number, topic_ids=topic_ids if not (skill_ids or type_ids) else [],
        skill_ids=skill_ids, type_ids=type_ids,
        level=_PRACTICE_LEVELS[level],
    )
    if not eligible:
        raise ValueError("empty practice")
    scope: dict[str, Any] = {
        "number": number, "topic_ids": topic_ids, "skill_ids": skill_ids,
        "eligible_families": list(eligible), "block_size": size,
    }
    if 6 <= number <= 19:
        scope[VARIANT_ROTATION] = ROTATION_VERSION
    if type_ids:
        scope["type_ids"] = type_ids
    if choice is not None and choice != (0, 0, BLOCK_SIZE, 0):
        scope["practice_choice"] = list(choice)
    if enhanced and level:
        scope["generator_version"] = PRACTICE_GENERATOR_VERSION
    versions = practice_versions(eligible)
    if versions:
        scope["practice_versions"] = versions
    return scope


def _curriculum_title(scope: dict[str, Any]) -> str:
    if type_ids := scope.get("type_ids"):
        return TYPES_BY_ID[type_ids[0]].title if len(type_ids) == 1 else "Выбранные типы"
    if skill_ids := scope.get("skill_ids"):
        return title(skill_ids[0]) if len(skill_ids) == 1 else "Выбранные навыки"
    if topic_ids := scope.get("topic_ids"):
        topic = load_taxonomy().topic(topic_ids[0])
        return topic.title if len(topic_ids) == 1 and topic else "Выбранные темы"
    return ""


async def _curriculum_plan(
    store: Session, history: History, scope: dict[str, Any], excluded: list[str], seed: str,
) -> PlanResult:
    available = {family: scope["number"] for family in scope["eligible_families"]
                 if family not in excluded}
    async with store.pool.acquire() as conn:
        owner = await conn.fetchval(
            "SELECT id FROM users WHERE telegram_user_id=$1", store.learner,
        )
        recent = await recent_families(conn, owner, available) if owner else ()
    return plan_scoped(
        history, available, size=scope["block_size"], seed=seed, as_of=datetime.now(UTC),
        recent_families=recent, balance_types=bool(scope.get("type_ids") or scope.get("topic_ids")),
    )


def _practice_args(parts: list[str]) -> tuple[int, tuple[int, int, int, int]]:
    if len(parts) != 5 or any(
        not (part.removeprefix("-") if i == 2 else part).isdecimal() or len(part) > 8
        for i, part in enumerate(parts)
    ):
        raise ValueError("invalid practice selection")
    number, topics, skills, size, level = map(int, parts)
    if not 6 <= number <= 19:
        raise ValueError("invalid practice number")
    practice = topics, skills, size, level
    _curriculum_scope(number, practice)
    return number, practice


async def _curriculum_picker(
    message: Message, repository: Any, learner: int, number: int,
    topic_mask: int = 0, skill_mask: int = 0, level: int = 0,
) -> None:
    scope = _curriculum_scope(number, (topic_mask, skill_mask, BLOCK_SIZE, level))
    exam = await load_exam_progress(repository, learner, practice_catalog(catalog()))
    progress_data = exam.public() if exam is not None else {}
    history = await overview(repository, learner) if exam is None else []
    state = {skill: value for _, skill, value, _ in history}
    topics = topics_for_number(number)
    skills = skills_for_number(number, include_practice=True)
    types = types_for_number(number)
    # Show sibling types even after selection, so the learner can change the set.
    visible = practice_catalog(catalog(), include_authored_13=bool(scope.get("generator_version")))
    active = {
        adaptive_skill_id(family) for family, n in visible.items()
        if n == number
    }
    rows: list[list[InlineKeyboardButton]] = []
    visual_entries: list[VisualEntry] = []
    heading = _curriculum_title(scope) or f"№{number} · {BY_NUMBER[number].title}"

    def open_selection(topics: int, skills: int, difficulty: int = level) -> str:
        return f"train:c:{number}:{topics}:{skills}:{difficulty}"

    if topic_mask == 0:
        for index, topic in enumerate(topics):
            entries = [
                skill for skill in skills if skill.id in active and any(
                    family in visible and practice_topic_id(family, skill.topic_id) == topic.id
                    for family in skill.family_ids
                )
            ]
            if not entries:
                continue
            confirmed = sum(state.get(item.id) is not None and
                            state[item.id].stage == Stage.CONFIRMED for item in entries)
            progress_label = f"Закреплено {confirmed}/{len(entries)}"
            if exam is not None and (summary := progress_data["topics"].get(topic.id)):
                progress_label = number_status(summary)
            rows.append([button(f"{topic.title} · {progress_label.lower()}",
                                open_selection(1 << index, 0, 0))])
            visual_entries.append(VisualEntry(topic.title, detail=progress_label))
        if len(topics) > 1:
            rows.append([button("Выбрать несколько тем", f"train:u:{number}:0")])
    elif types and skill_mask <= 0:
        selected_types = -skill_mask
        for index, item in enumerate(types):
            shown = any(family in visible for family in item.family_ids)
            if item.topic_id not in scope["topic_ids"] or not shown:
                continue
            bit = 1 << index
            mark = "✓ " if selected_types & bit else ""
            action = open_selection(topic_mask, -(selected_types ^ bit), 0)
            status = progress_data.get("types", {}).get(item.id)
            detail = type_status(status) if status is not None else ""
            label = f"{mark}{item.title}"
            rows.append([button(f"{label} · {STAGE_LABELS[status['stage']]}" if status else label,
                                action)])
            visual_entries.append(VisualEntry(label, detail=detail))
    else:
        scoped_skills = (
            {adaptive_skill_id(family) for family in select_families(
                visible, number=number, topic_ids=scope["topic_ids"],
            )}
            if 16 <= number <= 19 else {
                item.id for item in skills if item.topic_id in scope["topic_ids"]
            }
        )
        for index, skill in enumerate(skills):
            if skill.id not in scoped_skills or skill.id not in active:
                continue
            progress = state.get(skill.id)
            mark = "✓ " if skill_mask & (1 << index) else ""
            streak = (
                f" · серия {progress.practice}/{CURRENT.practice_count}" if progress else ""
            )
            rows.append([button(f"{mark}{skill.title}{streak}",
                                open_selection(topic_mask, skill_mask ^ (1 << index), 0))])
            visual_entries.append(VisualEntry(f"{mark}{skill.title}", detail=streak.removeprefix(
                " · ",
            ).capitalize()))
    label = "Начать тренировку" if topic_mask or skill_mask else f"Весь №{number}"
    callback_prefix = f"train:g:{number}:{topic_mask}:{skill_mask}"
    start_action = (
        f"{callback_prefix}:{BLOCK_SIZE}:{level}" if topic_mask or skill_mask or level
        else f"train:number:{number}"
    )
    rows.insert(0, [button(label, start_action)])
    if scope.get("generator_version"):
        if topic_mask or skill_mask:
            sizes = [size for size in PRACTICE_BLOCK_SIZES if size != BLOCK_SIZE]
            rows.append([button(f"{size} задания" if size < 5 else f"{size} заданий",
                                f"{callback_prefix}:{size}:{level}")
                         for size in sizes])
        levels = []
        for candidate, name in enumerate(_LEVEL_LABELS):
            try:
                _curriculum_scope(number, (topic_mask, skill_mask, BLOCK_SIZE, candidate))
            except ValueError:
                continue
            active_label = f"✓ {name}" if candidate == level else name
            levels.append(button(active_label, open_selection(topic_mask, skill_mask, candidate)))
        if len(levels) > 1:
            rows.extend(levels[index:index + 2] for index in range(0, len(levels), 2))
    rows.append([button("↩ Назад", f"train:area:{number}" if topic_mask else "train:areas")])
    visual = None
    if visual_entries and visual_enabled("types", message, learner):
        visual = build_visual("types", lambda: VisualCard(
            screen="types", title="Выбери типы" if topic_mask else "Выбери тему",
            subtitle=heading, sections=(VisualSection("", tuple(visual_entries)),),
            personalized=True,
        ))
    await send_text(message, repository, heading, reply_markup=InlineKeyboardMarkup(
        inline_keyboard=rows,
    ), user_id_override=learner, visual=visual)


async def _topic_multiselect(
    message: Message, repository: Any, learner: int, number: int, mask: int,
) -> None:
    topics = topics_for_number(number)
    if not topics or not 0 <= mask < 1 << len(topics):
        raise ValueError("invalid topic selection")
    rows = []
    for index, topic in enumerate(topics):
        if topic.id in LEGACY_TOPIC_IDS:
            continue
        bit = 1 << index
        try:
            _curriculum_scope(number, (bit, 0, BLOCK_SIZE, 0))
        except ValueError:
            continue
        label = f"✓ {topic.title}" if mask & bit else topic.title
        rows.append([button(label, f"train:u:{number}:{mask ^ bit}")])
    if mask:
        rows.append([button("Продолжить", f"train:c:{number}:{mask}:0:0")])
    rows.append([button("↩ Назад", f"train:area:{number}")])
    await send_text(message, repository, "Выбери темы", reply_markup=InlineKeyboardMarkup(
        inline_keyboard=rows,
    ), user_id_override=learner)


def _mode_plan(
    strategy: str,
    learner: int,
    history: History,
    insights: dict[str, Any],
    *,
    number: int | None = None,
    family: str | None = None,
    excluded: list[str] | None = None,
    seed: str | None = None,
    story: str | None = None,
    recent_story: list[str] | None = None,
    available: dict[str, int] | None = None,
    exam: ExamProgress | None = None,
) -> list[str]:
    if strategy == "number" and number is not None and 1 <= number <= 5:
        return _story_slots(
            number, story=story, recent=recent_story or [], excluded=excluded or [],
            size=BLOCK_SIZE, seed=seed or str(learner),
        )
    if strategy == "family":
        return [family] * 5 if family is not None and family in practice_catalog(catalog()) else []
    return list(_select(
        strategy, learner, history, insights, number=number, excluded=excluded, seed=seed,
        available=available, exam=exam,
    ).slots)


def _requested_mode(
    row: Any, strategy: str, number: int | None, family: str | None, story: str | None = None,
    practice: tuple[int, int, int, int] | None = None,
) -> bool:
    if str(row["strategy"]) != strategy:
        return False
    scope = _scope(row)
    if strategy == "number":
        return (
            scope.get("number") == number and scope.get("story") == story
            and scope.get("practice_choice") == (
                list(practice) if practice is not None and practice != (0, 0, BLOCK_SIZE, 0)
                else None
            )
        )
    return strategy != "family" or scope.get("family") == family


def _switch_callback(
    strategy: str, number: int | None, family: str | None, story: str | None = None,
    practice: tuple[int, int, int, int] | None = None,
) -> str:
    if practice is not None:
        return "train:x:g:" + ":".join(map(str, (number, *practice)))
    if strategy == "number" and story is not None:
        return f"train:x:s:{number}:{story}"
    codes = {"personal": "p", "mixed": "m", "number": "n", "family": "f"}
    value = family if strategy == "family" else str(number) if strategy == "number" else ""
    return f"train:x:{codes[strategy]}" + (f":{value}" if value else "")


async def start(
    message: Message,
    repository: Any,
    *,
    strategy: str = "personal",
    number: int | None = None,
    family: str | None = None,
    story: str | None = None,
    practice: tuple[int, int, int, int] | None = None,
) -> None:
    if not get_settings().oge_adaptive_enabled or not message.from_user:
        return
    learner = message.from_user.id
    curriculum: dict[str, Any] = {}
    if strategy == "number" and number is not None and 6 <= number <= 19:
        try:
            curriculum = _curriculum_scope(number, practice)
        except ValueError:
            await send_text(message, repository, "Для этого выбора пока нет доступных задач.",
                            reply_markup=family_area_keyboard(number), user_id_override=learner)
            return
    if strategy == "personal" and not await repository.personal_enabled(learner):
        await send_text(
            message,
            repository,
            "Персональная тренировка выключена в настройках.",
            reply_markup=main_menu(),
            user_id_override=learner,
        )
        return
    pool = getattr(repository, "_pool", None)
    store = Session(repository, learner) if pool is not None else None
    current = await store.current() if store else None
    if current is not None and not _requested_mode(
        current, strategy, number, family, story, practice,
    ):
        personal_available = await repository.personal_enabled(learner)
        current_name = {
            "personal": "персональная",
            "mixed": "смешанная",
            "number": "по номеру",
            "family": "по типу",
        }.get(str(current["strategy"]), "короткая")
        rows = [
            [button("Завершить и переключиться", _switch_callback(
                strategy, number, family, story, practice,
            ))],
            [button("↩ К тренировкам", "train:hub")],
        ]
        if current["strategy"] != "personal" or personal_available:
            rows.insert(0, [button(f"Продолжить: {current_name}", "train:resume")])
        markup = InlineKeyboardMarkup(inline_keyboard=rows)
        await repository.save_user_state(learner, "trainings")
        await send_text(
            message, repository,
            "У тебя уже есть начатая тренировка. Продолжить её или выбрать другую?",
            reply_markup=markup, user_id_override=learner,
        )
        return
    if current is None:
        if store is None:
            return
        story_number = strategy == "number" and number is not None and 1 <= number <= 5
        available = (practice_catalog(catalog())
                     if strategy in {"personal", "mixed", "family"} else None)
        exam = (
            await load_exam_progress(repository, learner, available)
            if strategy == "personal" and available is not None else None
        )
        history, insights = (
            await _learner_inputs(repository, learner)
            if (strategy == "personal" and exam is None)
            or (strategy == "number" and not story_number)
            else ([], {})
        )
        recent_story = (
            await story_family_recency(repository, learner, number)
            if story_number and number is not None else []
        )
        plan_seed = secrets.token_hex(8)
        mixed_catalog = available if strategy == "mixed" else None
        excluded = await store.excluded_for_learner()
        if curriculum:
            selection = await _curriculum_plan(store, history, curriculum, excluded, plan_seed)
            skills = list(selection.slots)
            curriculum["selection_reasons"] = [reason.reason for reason in selection.reasons]
        else:
            skills = [] if mixed_catalog else _mode_plan(
                strategy, learner, history, insights, number=number, family=family,
                excluded=excluded, seed=plan_seed, story=story, recent_story=recent_story,
                available=available, exam=exam,
            )
        if not skills and not mixed_catalog:
            await send_text(
                message,
                repository,
                "Сейчас нет свежих задач для этой тренировки.",
                reply_markup=main_menu(),
                user_id_override=learner,
            )
            return
        scope: dict[str, Any] = {"number": number} if strategy == "number" else (
            {"family": family} if strategy == "family" else {}
        )
        if story is not None:
            scope["story"] = story
        scope.update(curriculum)
        scope["plan_seed"] = plan_seed
        if available is not None:
            scope["practice_versions"] = confirmed_versions(
                {family: available[family]} if family and family in available else available
            )
        if strategy == "personal":
            scope["persisted_plan"] = True
        if "OGE17-T03" in skills and strategy != "mixed":
            exam = exam or await load_exam_progress(
                repository, learner, practice_catalog(catalog()),
            )
            if exam and (direction := exam.projection_source()):
                scope["projection_source"] = direction
        if mixed_catalog:
            await store.start(skills, strategy=strategy, scope=scope, mixed_catalog=mixed_catalog)
        else:
            await store.start(skills, strategy=strategy, scope=scope)
    elif store:
        await store.start([])
    await present(message, repository, learner)


async def trainings(
    message: Message, repository: Any, oge15_repository: ScenarioPostgresRepository | None = None,
) -> None:
    from app.bot.router import _has_resumable_session

    if not message.from_user:
        return
    learner = message.from_user.id
    short_enabled = get_settings().oge_adaptive_enabled
    personal_available = short_enabled and await repository.personal_enabled(learner)
    has_session = await _has_resumable_session(repository, learner, oge15_repository)
    await repository.save_user_state(learner, "trainings")
    await send_text(
        message, repository, TrainingMessage(("title", "Тренировки")),
        reply_markup=trainings_hub(
            personal_enabled=personal_available, short_enabled=short_enabled,
            has_session=has_session,
        ),
        user_id_override=learner,
        visual=(build_visual("trainings", trainings_hub_card)
                if visual_enabled("trainings", message, learner) else None),
    )


def area_keyboard() -> InlineKeyboardMarkup:
    numbers = sorted(set(catalog().values()))
    rows = [[button("№1–5 · Связанный сюжет", "nav:linked")]]
    rows.extend([button(f"№{n}", f"train:area:{n}") for n in numbers[i:i + 5]]
                for i in range(0, len(numbers), 5))
    if get_settings().oge_part2_enabled:
        written = [button(f"№{t.number}", f"p2:menu:{t.number}") for t in PART2_TRAININGS]
        rows.extend(written[i:i + 3] for i in range(0, len(written), 3))
    rows.append([button("↩ К тренировкам", "nav:trainings")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def area_card(page: int = 0) -> tuple[VisualCard, InlineKeyboardMarkup]:
    numbers = sorted(set(catalog().values()))
    written = page > 0 and get_settings().oge_part2_enabled
    if written:
        sections: tuple[VisualSection, ...] = (VisualSection("Развёрнутые решения", tuple(
            VisualEntry(t.title, key=str(t.number)) for t in PART2_TRAININGS
        ), layout="tiles"),)
        buttons = [button(f"№{t.number}", f"p2:menu:{t.number}") for t in PART2_TRAININGS]
        rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
        rows.append([button("← Первая часть", "train:areas:0")])
    else:
        names = {t.number: t.title for t in TRAININGS}
        sections = (
            VisualSection("Практические задания", tuple(
                VisualEntry("Сюжеты", key=str(n)) for n in numbers if n <= 5
            ), layout="practical"),
            *(VisualSection(label, tuple(
                VisualEntry(picker_title(n, names[n]), key=str(n)) for n in numbers if n in group
            ), layout="tiles") for label, group in (
                ("Алгебра и вероятность", range(6, 15)), ("Геометрия", range(15, 20)),
            )),
        )
        rows = [[button("№1–5 · Связанный сюжет", "nav:linked")]]
        for group in (range(1, 6), range(6, 15), range(15, 20)):
            buttons = [button(f"№{n}", f"train:area:{n}") for n in numbers if n in group]
            rows.extend(buttons[i:i + 5] for i in range(0, len(buttons), 5))
        if get_settings().oge_part2_enabled:
            rows.append([button("Вторая часть · №20–25", "train:areas:1")])
    rows.append([button("↩ К тренировкам", "nav:trainings")])
    return VisualCard(
        screen="part2" if written else "numbers", title="Выбери номер",
        subtitle="Вторая часть · №20–25" if written else "Первая часть · №1–19",
        sections=sections,
    ), InlineKeyboardMarkup(inline_keyboard=rows)


def family_area_keyboard(number: int, page: int = 0) -> InlineKeyboardMarkup:
    if 1 <= number <= 5:
        rows = [[button(f"Весь №{number}", f"train:number:{number}")]]
        rows.extend([
            [button(STORY_NAMES[story], f"train:story:{number}:{story}")]
            for story in story_families(number)
        ])
        rows.append([button("↩ К номерам", "train:areas")])
        return InlineKeyboardMarkup(inline_keyboard=rows)
    families = sorted((skill for skill, n in catalog().items() if n == number), key=title)
    page_count = max(1, (len(families) + 4) // 5)
    page = min(max(0, page), page_count - 1)
    rows = [[button(f"Весь №{number}", f"train:number:{number}")]]
    rows.extend([[button(title(skill), f"train:family:{skill}")]
                 for skill in families[page * 5:(page + 1) * 5]])
    arrows = []
    if page:
        arrows.append(button("←", f"train:area:{number}:{page - 1}"))
    if page + 1 < page_count:
        arrows.append(button("→", f"train:area:{number}:{page + 1}"))
    if arrows:
        rows.append(arrows)
    rows.append([button("↩ К номерам", "train:areas")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def story_area_keyboard(number: int, story: str, families: tuple[str, ...]) -> InlineKeyboardMarkup:
    both = "Обе шкалы" if number == 1 and story == "TARIFF" else "Все типы"
    rows = [[button(both, f"train:story-all:{number}:{story}")]]
    rows.extend([[button(title(family), f"train:family:{family}")] for family in families])
    rows.append([button("↩ К сюжетам", f"train:area:{number}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def picker_card(number: int, page: int = 0, story: str | None = None) -> VisualCard:
    """Read names and availability from the same registry as the real buttons."""
    if 1 <= number <= 5 and story is None:
        return VisualCard(
            screen="stories", title="Выбери сюжет", subtitle=f"Практические задания · №{number}",
            sections=(VisualSection("", tuple(
                VisualEntry(STORY_NAMES[code], icon=code) for code in story_families(number)
            ), layout="tiles"),),
        )
    families = (list(story_families(number).get(story, ())) if story else
                sorted((skill for skill, n in catalog().items() if n == number), key=title))
    page_size = (len(families) or 1) if story else 5
    pages = max(1, (len(families) + page_size - 1) // page_size)
    page = min(max(0, page), pages - 1)
    scales = number == 1 and story == "TARIFF"
    return VisualCard(
        screen="types", title="Выбери шкалу" if scales else "Выбери тип",
        subtitle=f"№{number}" + (f" · {STORY_NAMES[story]}" if story else ""),
        sections=(VisualSection("", tuple(
            VisualEntry(title(skill), key=str(i)) for i, skill in
            enumerate(families[page * page_size:(page + 1) * page_size], page * page_size + 1)
        )),),
        note="Обе шкалы идут в один зачёт" if scales else f"Страница {page + 1} из {pages}",
    )


def _mark_picker_target(
    card: VisualCard, keyboard: InlineKeyboardMarkup, item: SelectionReason | None,
) -> VisualCard:
    if item is None or item.by_number:
        return card
    label, action = _recommendation_action(item)
    if not any(b.callback_data == action for row in keyboard.inline_keyboard for b in row):
        return card
    matches = sum(entry.label == label for section in card.sections for entry in section.entries)
    if matches != 1:
        return card
    sections = tuple(replace(section, entries=tuple(
        replace(entry, detail="Рекомендованный тип", tone="warn", icon="target")
        if entry.label == label else entry for entry in section.entries
    )) for section in card.sections)
    return replace(
        card, sections=sections, personalized=True, recommendation_action=action,
        voice_event="recommend_same_number",
        voice_facts=_recommendation_voice_facts(item),
    )


async def _family_picker_visual(
    repository: Any, learner: int, number: int, page: int, keyboard: InlineKeyboardMarkup,
    *, story: str | None = None,
) -> VisualCard | None:
    screen = "stories" if number <= 5 and story is None else "types"
    card = build_visual(screen, lambda: picker_card(number, page, story))
    if card is None or card.screen != "types":
        return card
    try:
        if not await repository.personal_enabled(learner):
            return card
        available = practice_catalog(catalog())
        exam = await load_exam_progress(repository, learner, available)
        history, insights = (
            await _learner_inputs(repository, learner) if exam is None else ([], {})
        )
        reasons = _select(
            "personal", learner, history, insights, size=1, recommendations_only=True,
            number=number if exam is not None else None, available=available, exam=exam,
            excluded=await Session(repository, learner).excluded_for_learner(),
        ).reasons
        if exam is not None:
            states = exam.public()["types"]
            matching = {
                title(family): states[type_key(family)] for family in story_families(number).get(
                    story or "", (),
                ) if type_key(family) in states
            }
            card = replace(card, personalized=True, sections=tuple(
                replace(section, entries=tuple(
                    replace(entry, detail=type_status(matching[entry.label]))
                    if entry.label in matching else entry for entry in section.entries
                )) for section in card.sections
            ))
        return _mark_picker_target(card, keyboard, reasons[0] if reasons else None)
    except Exception as error:
        logger.warning("picker_recommendation_unavailable type=%s", type(error).__name__)
        return card


_REASON_NAMES = {
    "calculation": "вычислительная ошибка",
    "lost_root": "потерян корень",
    "equivalence": "нарушена равносильность",
    "domain": "не учтена область допустимых значений",
    "justification": "ошибка в обосновании",
    "theorem": "неверно применена теорема",
    "incomplete_proof": "неполное доказательство",
    "graph": "ошибка построения графика",
    "model": "ошибка в математической модели",
}


def _practice_feedback(count: int, *, confirmed: bool) -> str:
    target = CURRENT.practice_count
    if confirmed:
        return f"Тип закреплён. Серия самостоятельных решений подряд: {target}."
    return f"Закрепление типа: {count} из {target} самостоятельных решений подряд."


async def answer(message: Message, repository: Any) -> None:
    if not get_settings().oge_adaptive_enabled or not message.from_user or not message.text:
        raise SkipHandler
    learner = message.from_user.id
    if await repository.user_state(learner) != "adaptive":
        raise SkipHandler
    store = Session(repository, learner)
    row = await store.current()
    if (
        not row or row["outcome"] != "issued" or not row["problem"] or not row["prompt"]
        or message.message_id <= row["prompt"]
    ):
        return
    reply_to = message.reply_to_message
    if reply_to and reply_to.message_id != row["prompt"]:
        return
    problem = problem_data(row)
    correct = await asyncio.to_thread(_is_correct, problem["number"], problem, message.text)
    if correct is None:
        await send_text(message, repository, "Проверь формат ответа и попробуй ещё раз.")
        return
    result = await store.act(
        row["problem"],
        row["prompt"],
        "answer",
        raw=message.text,
        correct=correct,
        message_id=message.message_id,
        revision=row["revision"],
    )
    if result == "stale":
        return
    terminal_result = result.removeprefix("completed_")
    text = {
        "solved": reply("corrected" if row.get("attempt_count") else "correct", message.message_id),
        "issued": reply("wrong", message.message_id),
        "failed": _solution(problem, reply("review", message.message_id)),
    }[terminal_result]
    if terminal_result == "solved" and not result.startswith("completed_"):
        exam = await load_exam_progress(repository, learner, practice_catalog(catalog()))
        if exam is not None:
            if outcomes := exam.outcomes({str(row["problem"])}):
                text = outcomes[0]["text"]
        elif (delta := await store.answer_delta(row["id"], message.message_id)) is not None:
            if delta["reason"] == "independent_review":
                text += " " + reply("series", message.message_id)
            else:
                state = json.loads(delta["after_state"])
                if delta.get("selection") == "similar":
                    text = reply("analog", message.message_id)
                text += " " + _practice_feedback(
                    state["practice"], confirmed=state.get("stage") == Stage.CONFIRMED,
                )
    elif terminal_result == "issued" and exam_progress_enabled():
        text += " Верный ответ со второй попытки сохранится в результате занятия."
    if result.startswith("completed_"):
        if terminal_result == "failed":
            await send_text(
                message, repository, text, user_id_override=learner, math_family=problem,
            )
        await completion(message, repository, store, row, reply("done", message.message_id))
        return
    await feedback(message, repository, learner, text)


async def feedback(message: Message, repository: Any, learner: int, text: str) -> None:
    store = Session(repository, learner)
    row = await store.current()
    if row and row["problem"]:
        if at_checkpoint(row):
            if isinstance(text, TrainingMessage):
                await send_text(
                    message, repository, text,
                    user_id_override=learner, math_family=problem_data(row),
                )
            await checkpoint(message, repository, store, row)
            return
        sent = await send_text(
            message,
            repository,
            text,
            reply_markup=keyboard(row),
            user_id_override=learner,
            math_family=(
                problem_data(row)
                if isinstance(text, TrainingMessage) and text.has_role("hint", "solution")
                else None
            ),
        )
        await store.set_prompt(learner, str(row["problem"]), sent.message_id)


def _summary_changes(deltas: list[Any]) -> list[str]:
    # Combine contiguous series changes only when the projection really connects them.
    streaks: dict[str, list[tuple[int, int]]] = {}
    reviews: set[str] = set()
    gap_changes: dict[str, str] = {}
    for delta in deltas:
        family = delta["skill"]
        if delta["reason"] == "independent_review":
            reviews.add(family)
            continue
        if delta["reason"] in {"gap_opened", "gap_reopened", "gap_closed"}:
            gap_changes[family] = (
                "серия восстановлена" if delta["reason"] == "gap_closed"
                else "этот тип стоит потренировать"
            )
        before = json.loads(delta["before_state"]) if delta["before_state"] else {"practice": 0}
        after = json.loads(delta["after_state"])
        if before["practice"] != after["practice"]:
            segments = streaks.setdefault(family, [])
            if segments and segments[-1][1] == before["practice"]:
                segments[-1] = (segments[-1][0], after["practice"])
            else:
                segments.append((before["practice"], after["practice"]))
    changes = []
    for family, segments in streaks.items():
        series = ", ".join(
            f"{before} из {CURRENT.practice_count} → {after} из {CURRENT.practice_count}"
            for before, after in segments if before != after
        )
        if series:
            changes.append(f"• {title(family)} · серия {series}.")
    changes.extend(f"• {title(family)} · {detail}." for family, detail in gap_changes.items()
                   if family not in streaks)
    changes.extend(f"• {title(family)} · снова получилось после перерыва."
                   for family in sorted(reviews))
    return changes


def _result_lines(totals: Any, outcomes: list[dict[str, Any]] | None = None) -> str:
    independent = f"Самостоятельно: {totals['independent']} из {totals['issued']}"
    if outcomes is not None:
        credited = sum(item["credited"] for item in outcomes)
        independent = f"Для закрепления: {credited} из {totals['issued']}"
    return "\n".join((
        f"Решено верно: {totals['solved']} из {totals['issued']}",
        independent,
        f"Пропущено: {totals.get('skipped', 0)}",
    ))


def _practice_changes(deltas: list[Any]) -> tuple[VisualPractice, ...]:
    target = CURRENT.practice_count
    initial: dict[str, tuple[int, bool]] = {}
    latest: dict[str, tuple[int, bool, int]] = {}
    reasons: dict[str, str] = {}
    for index, delta in enumerate(deltas):
        family = delta["skill"]
        before = json.loads(delta["before_state"]) if delta["before_state"] else {}
        after = json.loads(delta["after_state"])
        initial.setdefault(family, (
            min(before.get("practice", 0), target), before.get("stage") == Stage.CONFIRMED,
        ))
        latest[family] = (
            min(after["practice"], target), after.get("stage") == Stage.CONFIRMED, index,
        )
        if delta.get("reason") in {"gap_opened", "gap_reopened"}:
            reasons[family] = "Этот тип стоит потренировать"
        elif delta.get("reason") == "gap_closed":
            reasons[family] = "Серия восстановлена"
        elif delta.get("reason") == "independent_review":
            reasons[family] = "Снова получилось после перерыва"
        else:
            reasons.pop(family, None)
    changed = [
        family for family, state in latest.items()
        if state[:2] != initial[family] or family in reasons
    ]
    significant = sorted(changed, key=latest.__getitem__, reverse=True)
    return tuple(
        VisualPractice(title(family), latest[family][0], target, latest[family][1],
                       reasons.get(family, ""))
        for family in significant
    )


def _exam_practice(changes: list[dict[str, Any]]) -> tuple[VisualPractice, ...]:
    return tuple(
        VisualPractice(
            f"№{change['number']} · {change['title']}", after["practice"], after["target"],
            after["stage"] == Stage.CONFIRMED, type_status(after),
        )
        for change in changes
        if (after := change["after"]) != change["before"]
    )


async def _exam_result(
    exam: ExamProgress, store: Session, session_id: UUID, *,
    start: int = 0, end: int | None = None,
) -> tuple[tuple[VisualPractice, ...], list[dict[str, Any]]]:
    rows = await store.pool.fetch(
        """SELECT s.problem, s.position FROM adaptive_slots s
        JOIN adaptive_sessions a ON a.id=s.session_id
        JOIN users u ON a.owner=u.id WHERE a.id=$1 AND u.telegram_user_id=$2
        AND s.position >= $3 AND ($4::int IS NULL OR s.position < $4)
        AND s.problem IS NOT NULL""",
        session_id, store.learner, start, end,
    )
    positions = {str(row["problem"]): row["position"] + 1 for row in rows}
    tasks = set(positions)
    outcomes = [{**item, "position": positions[item["task"]]} for item in exam.outcomes(tasks)]
    outcomes.sort(key=lambda item: item["position"])
    return _exam_practice(exam.changes(tasks)), outcomes


def _exam_result_note(outcomes: list[dict[str, Any]]) -> str:
    examples = {item["reason"]: item for item in reversed(outcomes) if not item["credited"]}
    if examples:
        return "\n".join(item["text"] for item in list(examples.values())[:3])
    return outcomes[-1]["text"] if outcomes else ""


def _result_progress_text(
    deltas: list[Any], exam_types: tuple[VisualPractice, ...] | None,
) -> list[str]:
    if exam_types is None:
        return _summary_changes(deltas)
    return [f"• {item.label} · {item.status}." for item in exam_types]


def _result_card(
    heading: str, totals: Any, deltas: list[Any], *, subtitle: str = "", recommendation: str = "",
    result_id: str = "", result_scope: str = "", recommendation_action: str = "",
    voice_event: str = "", is_final: bool = False,
    recommended: SelectionReason | None = None,
    exam_types: tuple[VisualPractice, ...] | None = None,
    exam_outcomes: list[dict[str, Any]] | None = None,
) -> VisualCard:
    note = _exam_result_note(exam_outcomes) if exam_outcomes is not None else " · ".join(
        f"{label}: {totals[key]}"
        for key, label in (("wrong_tasks", "Ошибки в заданиях"),
                           ("hinted", "С подсказками"), ("reviewed", "Открыто разборов"))
        if key in totals.keys() and totals[key] > 0
    )
    complete = totals.get("completed", totals["issued"]) == totals["issued"]
    credited = (totals["independent"] if exam_outcomes is None else
                sum(item["credited"] for item in exam_outcomes))
    facts: list[str] = []
    if is_final and complete:
        if (credited == totals["issued"] and not totals.get("wrong_tasks", 0)
                and not totals.get("hinted", 0) and not totals.get("reviewed", 0)
                and not totals.get("skipped", 0)):
            facts.append("strong_verified")
        # Two difficult tasks can dominate a short block but be incidental in a long session.
        difficult_count = max(2, (2 * (totals["issued"] - totals.get("skipped", 0)) + 4) // 5)
        if totals.get("hinted", 0) >= difficult_count:
            facts.append("significant_help")
        if totals.get("wrong_tasks", 0) >= difficult_count:
            facts.append("hard_verified")
        if (totals["independent"] > 0
                and (totals.get("hinted", 0) > 0 or totals.get("wrong_tasks", 0) > 0)):
            facts.append("mixed_verified")
        open_gap: dict[str, int] = {}
        for delta in deltas:
            if delta.get("reason") in {"gap_opened", "gap_reopened"}:
                open_gap[delta["skill"]] = delta.get("position", -1)
            elif (delta.get("reason") == "gap_closed"
                  and delta.get("position", -1) > open_gap.get(delta["skill"], 2**31)):
                facts.append("recovery_verified")
                break
    facts.extend(_recommendation_voice_facts(recommended))
    return result_card(
        heading, totals["issued"], totals["solved"], credited,
        totals.get("skipped", 0), subtitle=subtitle,
        practice=_practice_changes(deltas) if exam_types is None else exam_types,
        recommendation=recommendation, note=note, result_id=result_id,
        result_scope=result_scope, recommendation_action=recommendation_action,
        voice_event=voice_event,
        independent_label="Для закрепления" if exam_outcomes is not None else "Самостоятельно",
        voice_facts=tuple(facts),
    )


def _recommendation_voice_facts(item: SelectionReason | None) -> tuple[str, ...]:
    # Exam number 13 is the registered set of inequalities and systems of inequalities.
    return ("recommend_inequalities",) if item is not None and item.number == 13 else ()


def _same_number_recommendation(row: Any, item: SelectionReason | None) -> bool:
    if item is None:
        return False
    scope = _scope(row) if row.get("scope") else {}
    family = scope.get("family")
    number = scope.get("number") if row.get("strategy") == "number" else (
        practice_catalog(catalog()).get(family)
        if row.get("strategy") == "family" and isinstance(family, str)
        else None
    )
    return number == item.number


def _result_training_name(row: Any) -> str:
    strategy = row.get("strategy")
    scope = _scope(row) if row.get("scope") else {}
    if strategy == "family" and (family := scope.get("family")):
        if exam_progress_enabled() and (number := practice_catalog(catalog()).get(family)):
            return f"№{number} · {type_title(type_key(family))}"
        return title(family)
    if strategy == "number" and (number := scope.get("number")):
        registered = BY_NUMBER.get(number)
        name = _curriculum_title(scope) or STORY_NAMES.get(scope.get("story", "")) or (
            registered.title if registered else "Практические задания"
        )
        return f"№{number} · {name}"
    return {
        "personal": "Персональная тренировка",
        "mixed": "Смешанная тренировка",
        "number": "Тренировка по номеру",
        "family": "Тренировка по типу",
    }.get(strategy, "")


async def _result_recommendation(
    repository: Any, store: Session, session_id: Any, totals: Any, *, from_position: int = 0,
    exam: ExamProgress | None = None, outcomes: list[dict[str, Any]] | None = None,
) -> SelectionReason | None:
    excluded = await store.excluded_for_learner()
    if exam is not None and (step := exam.continuation(outcomes or [])):
        if family := next((f for f in step["focus"] if f not in excluded), None):
            return SelectionReason(0, family, step["number"], step["next"], 0)
    history, insights = (
        await _learner_inputs(repository, store.learner) if exam is None else ([], {})
    )
    reasons = _select(
        "personal", store.learner, history, insights,
        excluded=excluded, size=1, recommendations_only=True,
        available=practice_catalog(catalog()),
        difficulties=(await store.difficulties(session_id, from_position=from_position)
                      if exam is None else None),
        include_practice=totals["independent"] < totals["issued"],
        exam=exam,
    ).reasons
    return reasons[0] if reasons else None


def _compact_recommendation(item: SelectionReason | None, exam: ExamProgress | None = None) -> str:
    if item is None:
        return ""
    if exam is not None:
        return _recommendation_text(item)
    if item.by_number:
        return f"№{item.number}"
    topic = "Прямые и углы" if item.family == "OGE19-LINES-ANGLES" else (
        _recommendation_title(item) if exam_progress_enabled() else title(item.family)
    )
    return f"№{item.number} · {topic}"


def _checkpoint_button(message: Message, problem_id: Any) -> InlineKeyboardButton | None:
    if message.reply_markup is None:
        return None
    return next((
        button for row in message.reply_markup.inline_keyboard for button in row
        if (button.callback_data or "").partition("~")[0] == f"ad:continue:{problem_id}"
    ), None)


async def checkpoint(message: Message, repository: Any, store: Session, row: Any) -> None:
    completed = row["position"] + 1
    start_position = completed - block_size(row)
    deltas = await store.summary_deltas(row["id"], from_position=start_position)
    exam = await load_exam_progress(repository, store.learner, practice_catalog(catalog()))
    exam_types, outcomes = (await _exam_result(
        exam, store, row["id"], start=start_position, end=completed,
    ) if exam is not None else (None, None))
    totals = await store.totals(row["id"], from_position=start_position)
    positions = f"Задания {start_position + 1}–{completed}"
    visual_active = visual_enabled("training_result", message, store.learner)
    pid = row["problem"]
    rows = [
        [button(f"Ещё {block_size(row)} заданий →" if visual_active else "➡ Продолжить",
                f"ad:continue:{pid}"),
         button("Завершить", f"ad:finish:{pid}")],
    ]
    recommendation = None
    if visual_active or exam is not None:
        try:
            if await repository.personal_enabled(store.learner):
                recommendation = await _result_recommendation(
                    repository, store, row["id"], totals, from_position=start_position,
                    exam=exam, outcomes=outcomes,
                )
        except Exception as error:
            logger.warning(
                "checkpoint_recommendation_unavailable type=%s", type(error).__name__,
            )
    if recommendation is not None:
        label, action = _recommendation_action(recommendation, exam)
        scope = _scope(row) if exam is not None else {}
        same_family = action == f"train:family:{scope.get('family')}"
        current_choice = scope.get("practice_choice")
        same_choices = bool(current_choice) and action == ":".join(
            map(str, ("train", "g", scope.get("number"), *(current_choice or ()))),
        )
        if not (same_family or same_choices):
            rows.append([button(label, action)])
    if outcomes:
        details = f"train:r:{UUID(str(row['id'])).hex}:{start_position}:{completed}:0"
        rows.append([button("По заданиям", details), button("Мой прогресс", "train:progress")])
    card = None
    caption: str | None = _CONTINUE_PROMPT
    if visual_active:
        heading = "Результат тренировки"
        subtitle = "\n".join(filter(None, (_result_training_name(row), positions)))
        card = build_visual("training_result", lambda: _result_card(
            heading, totals, deltas, subtitle=subtitle,
            recommendation=_compact_recommendation(recommendation, exam),
            recommendation_action=(_recommendation_action(recommendation, exam)[1]
                                   if recommendation is not None else ""),
            result_id=f"{row['id']}:block:{completed}",
            result_scope=f"Задания {start_position + 1}–{completed}",
            voice_event="recommend_same_number"
            if _same_number_recommendation(row, recommendation) else "",
            recommended=recommendation, exam_types=exam_types, exam_outcomes=outcomes,
        ))
        if card:
            caption, more_types = result_caption(card, _CONTINUE_PROMPT)
            if more_types and not outcomes:
                details = f"train:r:{UUID(str(row['id'])).hex}:{start_position}:{completed}:0"
                rows.append([button("Все типы", details)])
        body: tuple[tuple[Role, str], ...] = result_fallback(card).blocks if card else (
            ("title", heading), ("position", subtitle), ("stats", _result_lines(totals, outcomes)),
            ("stats", _exam_result_note(outcomes or [])),
        )
        text = TrainingMessage(*body, ("instruction", _CONTINUE_PROMPT))
    else:
        blocks: list[tuple[Role, str]] = [
            ("title", "Промежуточный итог"),
            ("position", positions),
            ("stats", _result_lines(totals, outcomes)),
        ]
        if outcomes:
            blocks.append(("stats", _exam_result_note(outcomes)))
        if changes := _result_progress_text(deltas, exam_types):
            blocks.extend((("section", "Твой прогресс"), ("stats", "\n".join(changes))))
        if recommendation:
            blocks.append(("recommendation", _recommendation_text(recommendation)))
        text = TrainingMessage(*blocks)
    rows.append([button("В меню" if visual_active else LABELS["menu"], f"ad:menu:{pid}")])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)
    sent = await send_text(
        message, repository, text,
        reply_markup=markup,
        user_id_override=store.learner,
        visual=card, visual_caption=caption if card else None,
    )
    await store.set_prompt(store.learner, str(pid), sent.message_id)


async def completion(
    message: Message, repository: Any, store: Session, row: Any, heading: str,
    *, edit_existing: bool = False, early: bool = False,
) -> None:
    deltas = await store.summary_deltas(row["id"])
    totals = await store.totals(row["id"])
    if not totals["issued"]:
        await trainings(message, repository)
        return
    visual_active = visual_enabled("training_result", message, store.learner)
    exam = await load_exam_progress(repository, store.learner, practice_catalog(catalog()))
    exam_types, outcomes = (await _exam_result(exam, store, row["id"])
                            if exam is not None else (None, None))
    compact = visual_active or edit_existing
    personal_available = await repository.personal_enabled(store.learner)
    item = None
    if personal_available:
        try:
            item = await _result_recommendation(
                repository, store, row["id"], totals, exam=exam, outcomes=outcomes,
            )
        except Exception as error:
            logger.warning("result_recommendation_unavailable type=%s", type(error).__name__)
    rows = [[button(*_recommendation_action(item, exam))]] if item else []
    if outcomes:
        details = f"train:r:{UUID(str(row['id'])).hex}:0:{totals['issued']}:0"
        rows.append([button("По заданиям", details)])
    if compact:
        rows.extend([
            [button("К тренировкам", "train:hub")],
            [button("Мой прогресс", "train:progress"), button("В меню", "nav:main")],
        ])
    elif personal_available:
        rows.append([button("Персональная тренировка", "train:personal")])
    else:
        rows.append([button("К тренировкам", "train:hub")])
    if not compact:
        rows.append([
            button(LABELS["progress"], "train:progress"), button(LABELS["menu"], "nav:main"),
        ])
    keyboard = InlineKeyboardMarkup(inline_keyboard=rows)
    await repository.save_user_state(store.learner, "trainings")
    card = None
    if compact:
        heading = "Тренировка завершена досрочно" if early else "Тренировка завершена"
        scope = f"Вся тренировка · всего заданий: {totals['issued']}"
        if early:
            scope = f"Досрочный итог · всего заданий: {totals['issued']}"
        subtitle = _result_training_name(row)
        if totals["issued"] > BLOCK_SIZE:
            subtitle = "\n".join(filter(None, (subtitle, f"За все задания 1–{totals['issued']}")))
        card = build_visual("training_result", lambda: _result_card(
            heading, totals, deltas, subtitle=subtitle,
            recommendation=_compact_recommendation(item, exam),
            recommendation_action=_recommendation_action(item, exam)[1] if item else "",
            result_id=f"{row['id']}:final", result_scope=scope,
            voice_event="recommend_same_number" if _same_number_recommendation(row, item) else "",
            is_final=not early, recommended=item, exam_types=exam_types, exam_outcomes=outcomes,
        ))
        if card:
            caption, more_types = result_caption(card)
            # An edited photo uses this text as a caption when media rendering fails.
            text = result_fallback(card)
            text_limit = 1000 if edit_existing else 4000
            if card.practice and len(text.encode("utf-16-le")) // 2 > text_limit:
                text = result_fallback(
                    card, summarize_types=True,
                    details_label="По заданиям" if outcomes else "Все типы",
                )
                more_types = True
            if more_types and not outcomes:
                details = f"train:r:{UUID(str(row['id'])).hex}:0:{totals['issued']}:0"
                rows.insert(1 if item else 0, [
                    button("Все типы", details),
                ])
                keyboard = InlineKeyboardMarkup(inline_keyboard=rows)
        else:
            text = TrainingMessage(
                ("title", heading), ("position", subtitle),
                ("stats", _result_lines(totals, outcomes)),
                ("stats", _exam_result_note(outcomes or [])),
            )
    else:
        blocks: list[tuple[Role, str]] = [
            ("title", heading), ("stats", _result_lines(totals, outcomes)),
        ]
        if outcomes:
            blocks.append(("stats", _exam_result_note(outcomes)))
        if changes := _result_progress_text(deltas, exam_types):
            blocks.extend((("section", "Твой прогресс"), ("stats", "\n".join(changes))))
        if item:
            detail = _recommendation_text(item)
            if not item.by_number and exam is None:
                detail = f"№{item.number} · {detail}"
            blocks.extend((("section", "Что потренировать дальше"), ("recommendation", detail)))
        text = TrainingMessage(*blocks)
    await send_text(
        message, repository, text, reply_markup=keyboard, user_id_override=store.learner,
        visual=card if visual_active else None, edit_existing=edit_existing,
        visual_caption=caption if compact and card else None,
    )


async def callback(cb: CallbackQuery, repository: Any) -> None:
    if not get_settings().oge_adaptive_enabled or not isinstance(cb.message, Message):
        await answer_callback(cb)
        return
    learner = cb.from_user.id
    raw, _, nav_revision = (cb.data or "").partition("~")
    if raw.startswith("train:"):
        from app.bot.navigation import NavigationMessage

        if not nav_revision or not await repository.claim_navigation_message(
            learner, cb.message.message_id, nav_revision
        ):
            await answer_callback(cb, "Это меню устарело. Открой тренировки снова.")
            return
        parts = raw.split(":")
        action = parts[1] if len(parts) > 1 else ""
        view = NavigationMessage(cb.message, cb, repository, edit_navigation=False)
        actor_message = cast(Message, view)
        if action == "r" and len(parts) == 6:
            try:
                session_id = UUID(parts[2])
                first, end, page = (int(part) for part in parts[3:])
                if not (0 <= first < end <= 2_147_483_647 and page >= 0
                        and len(raw.encode()) <= 51):
                    raise ValueError("Invalid result range")
            except ValueError:
                await answer_callback(cb, "Результат недоступен.")
                return
            store = Session(repository, learner)
            exam = await load_exam_progress(repository, learner, practice_catalog(catalog()))
            if exam is not None:
                practice, outcomes = await _exam_result(
                    exam, store, session_id, start=first, end=end,
                )
                lines = [
                    f"{item['position']}. №{item['number']} · {item['title']}\n{item['text']}"
                    for item in outcomes
                ]
            else:
                deltas = await store.summary_deltas(session_id, from_position=first)
                practice = _practice_changes([delta for delta in deltas if delta["position"] < end])
                lines = [f"• {item.label} · {item.count} из {item.target}. {item.status}."
                         for item in practice]
            if exam is not None and practice:
                lines.extend(_result_progress_text([], practice))
            if not lines:
                await answer_callback(cb, "Подробности результата недоступны.")
                return
            pages = [lines[offset:offset + 6] for offset in range(0, len(lines), 6)]
            if page >= len(pages):
                await answer_callback(cb, "Эта страница недоступна.")
                return
            title = "Результаты" if exam is not None else "Изменения типов"
            lines = [f"{title} · задания {first + 1}–{end}", *pages[page]]
            controls = []
            if page:
                previous = f"train:r:{session_id.hex}:{first}:{end}:{page - 1}"
                controls.append(button("← Назад", previous))
            if page + 1 < len(pages):
                following = f"train:r:{session_id.hex}:{first}:{end}:{page + 1}"
                controls.append(button("Дальше →", following))
            detail_rows = [controls] if controls else []
            if exam is not None:
                detail_rows.append([button("Мой прогресс", "train:progress")])
                await repository.save_user_state(learner, "trainings")
            detail_rows.append([button("К тренировкам", "train:hub")])
            await send_text(actor_message, repository, "\n".join(lines),
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=detail_rows),
                            user_id_override=learner)
        elif action == "hub":
            await trainings(actor_message, repository)
        elif action == "progress" and len(parts) == 2:
            from app.bot.router import show_progress

            await show_progress(actor_message, repository)
        elif action == "areas" and (len(parts) == 2 or parts[2].isdigit()):
            await repository.save_user_state(learner, "trainings")
            page = int(parts[2]) if len(parts) > 2 else 0
            visual_screen = "part2" if page > 0 and get_settings().oge_part2_enabled else "numbers"
            visual_result = build_visual(visual_screen, lambda: area_card(page)) if visual_enabled(
                visual_screen, actor_message, learner,
            ) else None
            visual, visual_keyboard = visual_result if visual_result else (None, None)
            await send_text(actor_message, repository, TrainingMessage(("title", "Выбери номер")),
                            reply_markup=area_keyboard(), user_id_override=learner,
                            visual=visual, visual_reply_markup=visual_keyboard)
        elif action == "area" and len(parts) in {3, 4} and parts[2].isdigit():
            number = int(parts[2])
            page = int(parts[3]) if len(parts) == 4 and parts[3].isdigit() else 0
            if number not in catalog().values():
                await answer_callback(cb, "Этот номер пока недоступен.")
                return
            if number >= 6:
                await _curriculum_picker(actor_message, repository, learner, number)
                await answer_callback(cb)
                return
            choice = "сюжет" if number <= 5 else "конкретный тип"
            visual_screen = "stories" if number <= 5 else "types"
            keyboard = family_area_keyboard(number, page)
            await send_text(actor_message, repository, f"№{number}: весь номер или {choice}?",
                            reply_markup=keyboard,
                            user_id_override=learner,
                            visual=(await _family_picker_visual(
                                repository, learner, number, page, keyboard,
                            ) if visual_enabled(visual_screen, actor_message, learner)
                                    else None))
        elif action in {"story", "story-all"} and len(parts) == 4 and parts[2].isdigit():
            number, story = int(parts[2]), parts[3]
            families = story_families(number).get(story, ())
            if not families:
                await answer_callback(cb, "Этот сюжет недоступен для выбранного номера.")
                return
            if len(families) == 1:
                await start(actor_message, repository, strategy="family", family=families[0])
            elif action == "story-all":
                await start(
                    actor_message, repository, strategy="number", number=number, story=story,
                )
            else:
                keyboard = story_area_keyboard(number, story, families)
                await send_text(
                    actor_message, repository, f"№{number} · {STORY_NAMES[story]}",
                    reply_markup=keyboard,
                    user_id_override=learner,
                    visual=(await _family_picker_visual(
                        repository, learner, number, 0, keyboard, story=story,
                    )
                            if visual_enabled("types", actor_message, learner) else None),
                )
        elif action in {"personal", "mixed"} and len(parts) == 2:
            await start(actor_message, repository, strategy=action)
        elif action == "resume" and len(parts) == 2:
            store = Session(repository, learner)
            current = await store.current()
            if current is None:
                await answer_callback(cb, "Сохранённая тренировка уже завершена.")
                return
            if current["strategy"] == "personal" and not await repository.personal_enabled(
                learner
            ):
                await answer_callback(
                    cb, "Персональная тренировка выключена. Выбери другой режим."
                )
                return
            await store.start([])
            await present(actor_message, repository, learner)
        elif action in {"c", "u"}:
            try:
                args = parts[2:]
                expected = 4 if action == "c" else 2
                numbers = [arg.removeprefix("-") if i == 2 else arg for i, arg in enumerate(args)]
                if len(args) != expected or any(
                    not token.isdecimal() or len(token) > 8 for token in numbers
                ):
                    raise ValueError("invalid practice selection")
                selected, *options = map(int, args)
                if not 6 <= selected <= 19:
                    raise ValueError("invalid practice number")
                picker = _curriculum_picker if action == "c" else _topic_multiselect
                await picker(actor_message, repository, learner, selected, *options)
            except ValueError:
                await answer_callback(cb, "Для этого выбора пока нет доступных задач.")
                return
        elif action == "g":
            try:
                selected, practice_choice = _practice_args(parts[2:])
            except ValueError:
                await answer_callback(cb, "Для этого выбора пока нет доступных задач.")
                return
            await start(actor_message, repository, strategy="number", number=selected,
                        practice=practice_choice)
        elif action == "number" and len(parts) == 3 and parts[2].isdigit():
            await start(actor_message, repository, strategy="number", number=int(parts[2]))
        elif action == "family" and len(parts) == 3:
            await start(actor_message, repository, strategy="family", family=parts[2])
        elif action == "x" and (len(parts) in {3, 4, 5} or parts[2:3] == ["g"]):
            requested_practice = None
            if parts[2] == "g":
                try:
                    selected, requested_practice = _practice_args(parts[3:])
                except ValueError:
                    await answer_callback(cb, "Для этого выбора пока нет доступных задач.")
                    return
                parts = ["train", "x", "n", str(selected)]
            requested_strategy = {
                "p": "personal", "m": "mixed", "n": "number", "f": "family", "s": "number",
            }.get(
                parts[2], ""
            )
            requested_number = int(parts[3]) if (
                requested_strategy == "number" and len(parts) >= 4 and parts[3].isdigit()
            ) else None
            requested_story = parts[4] if parts[2] == "s" and len(parts) == 5 else None
            if (parts[2] == "s" and (
                requested_number is None
                or requested_story not in story_families(requested_number)
            )) or (len(parts) == 5 and parts[2] != "s"):
                await answer_callback(cb, "Это направление недоступно.")
                return
            requested_family = (
                parts[3] if requested_strategy == "family" and len(parts) == 4 else None
            )
            if requested_strategy not in {"personal", "mixed", "number", "family"} or (
                requested_strategy == "number" and requested_number is None
            ) or (requested_strategy == "family" and requested_family is None):
                await answer_callback(cb, "Это направление недоступно.")
                return
            store = Session(repository, learner)
            current = await store.current()
            if current is not None:
                disabled_personal = (
                    current["strategy"] == "personal"
                    and not await repository.personal_enabled(learner)
                )
                if disabled_personal:
                    result = await store.finish_disabled_personal(
                        current["id"], current["position"], current["problem"],
                        revision=current["revision"],
                    )
                else:
                    await store.start([])
                    result = await store.act(
                        current["problem"], current["prompt"], "finish",
                        session_id=current["id"], position=current["position"],
                        revision=current["revision"],
                    )
                if result != "finished":
                    await answer_callback(cb, "Тренировка уже изменилась.")
                    return
                await completion(
                    actor_message, repository, store, current,
                    "Тренировка завершена досрочно.",
                    early=True,
                )
            await start(
                actor_message, repository, strategy=requested_strategy,
                number=requested_number, family=requested_family, story=requested_story,
                practice=requested_practice,
            )
        else:
            await answer_callback(cb, "Это направление недоступно.")
            return
        await answer_callback(cb)
        return
    store = Session(repository, learner)
    row = await store.current()
    parts = raw.split(":")
    if (
        not row
        or len(parts) != 3
        or str(row["problem"] or f"{row['id']}.{row['position']}") != parts[2]
        or await repository.user_state(learner) != "adaptive"
        or row["prompt"] != cb.message.message_id
    ):
        await answer_callback(cb, "Это задание уже сменилось.")
        return
    action = parts[1]
    if action == "data":
        data = problem_data(row)
        raw_scenario = data.get("scenario_snapshot")
        await answer_callback(cb)
        if isinstance(raw_scenario, dict):
            snapshot = await asyncio.to_thread(ScenarioSnapshot.from_snapshot, raw_scenario)
            await send_scenario_materials(
                cb.message, repository, snapshot, data["number"], user_id=learner, full_story=True,
            )
        return
    if action in {"retry", "repeat"} and row["problem"] is None:
        await present(
            cb.message, repository, learner, repeat=action == "repeat",
            expected_prompt=cb.message.message_id,
        )
    elif action == "back" and row["problem"] is None:
        result = await store.cancel_similar(
            row["id"], row["position"], revision=row["revision"], prompt=cb.message.message_id,
        )
        if result == "exhausted":
            await present(cb.message, repository, learner)
    elif action == "continue" and at_checkpoint(row):
        scope = _scope(row)
        strategy = row["strategy"]
        practice_number = scope.get("number")
        story_number = (
            strategy == "number" and isinstance(practice_number, int) and 1 <= practice_number <= 5
        )
        history, insights = (
            await _learner_inputs(repository, learner)
            if strategy == "number" and not story_number else ([], {})
        )
        recent_story = (
            await story_family_recency(repository, learner, practice_number)
            if story_number and practice_number is not None else []
        )
        next_seed = secrets.token_hex(8)
        next_reasons = None
        if scope.get("eligible_families"):
            selection = await _curriculum_plan(
                store, history, scope, await store.excluded_for_learner(), next_seed,
            )
            next_block = list(selection.slots)
            next_reasons = [reason.reason for reason in selection.reasons]
        else:
            next_block = _mode_plan(
                strategy, learner, history, insights, number=practice_number,
                family=scope.get("family"), seed=next_seed,
                story=scope.get("story"), recent_story=recent_story,
                available=session_catalog(catalog(), scope.get("practice_versions")),
            )
        if not next_block:
            await answer_callback(cb, "Нет свежих задач для продолжения тренировки.")
            return
        planning: dict[str, Any] = (
            {"next_reasons": next_reasons, "next_seed": next_seed} if next_reasons else {}
        )
        result = await store.act(
            row["problem"], row["prompt"], action, session_id=row["id"],
            position=row["position"], revision=row["revision"], next_block=next_block,
            **planning,
        )
        if result == "next":
            old_button = _checkpoint_button(cb.message, row["problem"])
            checkpoint_label = f"Ещё {block_size(row)} заданий →"
            if (old_button and old_button.text == checkpoint_label) or visual_enabled(
                "training_result", cb.message, learner,
            ):
                try:
                    await cb.message.edit_reply_markup(reply_markup=None)
                except (TelegramAPIError, OSError) as error:
                    logger.info("checkpoint_markup_edit_failed type=%s", type(error).__name__)
            await present(cb.message, repository, learner)
    elif action == "menu":
        result = await store.act(
            row["problem"], row["prompt"], "menu", session_id=row["id"],
            position=row["position"], revision=row["revision"],
        )
        if result != "paused":
            await answer_callback(cb, "Это задание уже сменилось.")
            return
        await send_text(
            cb.message,
            repository,
            "Тренировка сохранена.",
            reply_markup=main_menu(has_session=True),
            user_id_override=learner,
            visual=main_menu_visual(cb.message, has_session=True, user_id=learner),
            visual_caption="Тренировка сохранена.",
        )
    elif action == "similar":
        result = await store.choose_similar(
            row["id"], row["position"], row["problem"], revision=row["revision"],
            prompt=cb.message.message_id,
        )
        if result == "next":
            await present(cb.message, repository, learner)
        elif result == "full":
            if at_checkpoint(row):
                await checkpoint(cb.message, repository, store, row)
        else:
            await answer_callback(cb, "Похожее задание сейчас недоступно.")
            return
    else:
        result = await store.act(
            row["problem"], row["prompt"], action, session_id=row["id"],
            position=row["position"], revision=row["revision"],
        )
        if result in {"completed_skip", "completed_solution"}:
            problem = problem_data(row)
            terminal_text = (
                _solution(problem)
                if result == "completed_solution" else "Задание пропущено."
            )
            await send_text(
                cb.message, repository, terminal_text, user_id_override=learner,
                math_family=problem if result == "completed_solution" else None,
            )
            await completion(
                cb.message, repository, store, row, "Тренировка завершена!",
            )
            await answer_callback(cb)
            return
        if result in {"finished", "completed"}:
            old_button = (
                _checkpoint_button(cb.message, row["problem"])
                if action == "finish" and at_checkpoint(row) else None
            )
            edit_existing = old_button is not None and (
                old_button.text == f"Ещё {block_size(row)} заданий →"
                or visual_enabled("training_result", cb.message, learner)
            )
            await completion(
                cb.message, repository, store, row, "Тренировка завершена.",
                edit_existing=edit_existing,
                early=action == "finish" and not at_checkpoint(row),
            )
        elif result == "next":
            await present(cb.message, repository, learner)
        elif result in {"hint", "skip", "solution", "no_hint"}:
            p = problem_data(row)
            text = {
                "skip": "Задание пропущено.",
                "solution": _solution(p),
                "no_hint": "Подсказок больше нет.",
            }.get(result)
            if text is None:
                text = hint_message(p["hints"][row["hints_used"]], p)
                if exam_progress_enabled():
                    text = TrainingMessage(
                        *text.blocks,
                        ("instruction", "Решение с подсказкой сохранится в результате занятия."),
                    )
            await feedback(
                cb.message,
                repository,
                learner,
                text,
            )
    await answer_callback(cb)
