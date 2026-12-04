import asyncio
import json
import logging
import secrets
from dataclasses import replace
from datetime import UTC, datetime
from functools import lru_cache, partial
from random import Random
from typing import Any, cast
from uuid import UUID, uuid4

from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyParameters,
)

from app.adaptive.engine import CURRENT, Stage
from app.adaptive.planner import (
    History,
    NumberPerformance,
    PlanResult,
    SelectionReason,
    plan_with_trace,
)
from app.adaptive.session import BLOCK_SIZE, OPEN_PRACTICE, Session, at_checkpoint
from app.adaptive.skills import title
from app.adaptive.sources import scenario_variant
from app.adaptive.store import overview
from app.bot.bop_copy import LABELS, reply
from app.bot.callbacks import answer_callback
from app.bot.math_layout import TrainingMessage, solution_message
from app.bot.menu import (
    main_menu,
    main_menu_visual,
    picker_title,
    trainings_hub,
    trainings_hub_card,
)
from app.bot.mixed_training import _is_correct, _scenario_question, _send_problem
from app.bot.presentation import hint_message, send_text
from app.bot.result_cards import (
    TRAINING_PROGRESS,
    practice_fallback,
    practice_page,
    result_card,
    result_fallback,
)
from app.bot.scenario_materials import send_scenario_materials
from app.bot.scenario_training import STORY_NAMES, public_registry
from app.bot.similar_practice import targeted_candidates
from app.bot.trainings import BY_NUMBER, PART2_TRAININGS, TRAININGS
from app.bot.visual_delivery import build_visual, visual_enabled
from app.bot.visual_models import (
    VisualCard,
    VisualEntry,
    VisualPractice,
    VisualSection,
    remaining_practice,
)
from app.config import get_settings
from app.math.scenario_engine import (
    PracticeMode,
    PracticeRequest,
    ScenarioSnapshot,
    snapshot_digest,
)
from app.math.scenarios.recent_questions import NoFreshScenarioVariant, fresh_family_plan
from app.persistence.rotation_history import enabled, story_family_recency
from app.persistence.scenario_repository import ScenarioPostgresRepository

logger = logging.getLogger(__name__)
_MORE_TASKS = "Ещё 5 заданий →"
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
    skill: str, seen: list[str], *, probability_event: int | None = None,
) -> dict[str, Any] | None:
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
        "number": catalog().get(skill, saved.get("number")),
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
) -> PlanResult:
    choices = catalog()
    if number is not None:
        choices = {f: n for f, n in choices.items() if n == number}
    if strategy == "mixed":
        return plan_with_trace([], choices, prefix=prefix or (), excluded=excluded or (), size=size,
                    seed=seed or "0")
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


def _recommendation_action(item: SelectionReason) -> tuple[str, str]:
    if item.by_number:
        return f"Тренировать №{item.number}", f"train:number:{item.number}"
    return title(item.family), f"train:family:{item.family}"


def _recommendation_copy(
    item: SelectionReason, *, lesson: bool = False, changed_here: bool = False,
) -> tuple[str, str, str]:
    subject = f"№{item.number}" if item.by_number else f"№{item.number} · {title(item.family)}"
    heading = {
        "gap": "Стоит повторить", "session": "Стоит повторить",
        "practice": "Продолжи закрепление", "review": "Повтори после перерыва",
        "unchecked": "Попробуй этот тип", "check": "Проверь этот тип",
        "number": "Потренируй этот номер",
    }.get(item.basis, "Следующий шаг")
    if item.by_number:
        reason = "За всё время " + item.reason
    elif lesson and item.observations and item.basis in {"session", "gap", "check"}:
        labels = {
            "mistake": "ошибка", "hint": "подсказка", "retry": "повторная попытка",
            "review": "открыт разбор", "failed": "не решено",
        }
        reason = "За занятие: " + " · ".join(labels[code] for code in item.observations)
    elif item.basis == "practice" and item.remaining:
        reason = remaining_practice(item.remaining)
        if lesson and not changed_here:
            reason = "Серия из прошлых занятий. " + reason
    elif lesson and item.basis == "gap":
        reason = "Повторные затруднения на прошлых занятиях"
    elif lesson and item.basis == "check" and not changed_here:
        reason = "По результатам прошлых занятий: " + item.reason
    else:
        reason = item.reason.capitalize()
    return heading, subject, reason


def _recommendation_text(item: SelectionReason) -> str:
    heading, subject, reason = _recommendation_copy(item)
    return f"{heading} · {subject}. {reason}."



def personal_choice_card(item: SelectionReason) -> VisualCard:
    return VisualCard(
        screen="personal_choice", title="Персональная тренировка",
        subtitle="Первое задание",
        sections=(VisualSection("", (VisualEntry(
            title(item.family), key=str(item.number), detail=_recommendation_copy(item)[2],
        ),)),),
        personalized=True,
        voice_event="personal_review" if item.basis == "gap" else "",
    )


def _scope(row: Any) -> dict[str, Any]:
    value = row["scope"]
    return cast(dict[str, Any], json.loads(value) if isinstance(value, str) else value or {})


async def progress_target(repository: Any, learner: int, insights: dict[str, Any]) -> None:
    if not await repository.personal_enabled(learner):
        return
    history, insights = await _learner_inputs(repository, learner, insights)
    store = Session(repository, learner)
    current = await store.current()
    if current and current["strategy"] == "personal" and current["problem"]:
        insights["personal_tip"] = "Можно продолжить сохранённую персональную тренировку."
        insights["personal_action"] = ("Продолжить", "train:resume")
        return
    recommendations = _select(
        "personal", learner, history, insights,
        excluded=await store.excluded_for_learner(), size=1, recommendations_only=True,
    ).reasons
    if recommendations:
        item = recommendations[0]
        insights["personal_tip"] = _recommendation_text(item)
        insights["personal_action"] = _recommendation_action(item)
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
    elif strategy == "personal":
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
    mode_name = {
        "personal": "Персональная тренировка",
        "mixed": "Смешанная тренировка",
        "number": "Тренировка по номеру",
        "family": title(json.loads(row["plan"])[row["position"]]),
    }.get(strategy, "Тренировка")
    if strategy == "number" and (story_label := STORY_NAMES.get(_scope(row).get("story", ""))):
        mode_name = story_label
    position = f"№{data['number']} — задание {row['position'] + 1}"
    if strategy not in OPEN_PRACTICE:
        position += f" из {len(skills)}"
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
    mixed_options: list[str] | None = None
    mixed_claim = None
    if strategy == "mixed" and not exact and "mixed_rotation" in scope:
        mixed_number, mixed_options, next_rotation = await store.mixed_choices(
            row, catalog(), scope,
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
    history, insights = (
        await _learner_inputs(repository, store.learner)
        if not exact and not repeat and (
            strategy == "personal" or strategy == "number" and not story_number
        ) else ([], {})
    )
    exhausted_plan = None
    technical_failure = bool(excluded)
    attempts = 8
    if mixed_options is not None and not repeat:
        attempts = len(mixed_options)
    elif story_number:
        attempts = sum(map(len, story_families(story_number).values())) + 1
    for _ in range(attempts):  # Search the selected number's available families on mixed retries.
        updated = skills
        reasons: tuple[SelectionReason, ...] = ()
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
        elif not exact and not repeat and (strategy == "personal" or skills[position] in excluded):
            selection = _select(
                strategy, store.learner, history, insights, prefix=skills[:position],
                excluded=excluded, number=scope.get("number"), size=len(skills),
                seed=str(scope.get("plan_seed", store.learner)),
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
        try:
            preferred = scope.get("probability_event")
            if type(preferred) is int:
                candidate = await asyncio.to_thread(
                    generate, skill, seen, probability_event=preferred,
                )
            else:
                candidate = await asyncio.to_thread(generate, skill, seen)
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
            save_kwargs: dict[str, Any] = {"repeat": repeat}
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
                if (strategy == "personal" and position == 0 and reasons
                        and visual_enabled("personal_choice", message, store.learner)):
                    selected = reasons[0]
                    card = build_visual(
                        "personal_choice", partial(personal_choice_card, selected),
                    )
                    await send_text(
                        message, repository,
                        f"Персональная тренировка · первое задание\n"
                        f"№{selected.number} · {title(selected.family)}\n"
                        f"{_recommendation_copy(selected)[2]}.",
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
) -> list[str]:
    if strategy == "number" and number is not None and 1 <= number <= 5:
        return _story_slots(
            number, story=story, recent=recent_story or [], excluded=excluded or [],
            size=BLOCK_SIZE, seed=seed or str(learner),
        )
    if strategy == "family":
        return [family] * 5 if family is not None and family in catalog() else []
    return list(_select(
        strategy, learner, history, insights, number=number, excluded=excluded, seed=seed,
    ).slots)


def _requested_mode(
    row: Any, strategy: str, number: int | None, family: str | None, story: str | None = None,
) -> bool:
    if str(row["strategy"]) != strategy:
        return False
    scope = _scope(row)
    if strategy == "number":
        return scope.get("number") == number and scope.get("story") == story
    return strategy != "family" or scope.get("family") == family


def _switch_callback(
    strategy: str, number: int | None, family: str | None, story: str | None = None,
) -> str:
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
) -> None:
    if not get_settings().oge_adaptive_enabled or not message.from_user:
        return
    learner = message.from_user.id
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
    if current is not None and not _requested_mode(current, strategy, number, family, story):
        personal_available = await repository.personal_enabled(learner)
        current_name = {
            "personal": "персональная",
            "mixed": "смешанная",
            "number": "по номеру",
            "family": "по типу",
        }.get(str(current["strategy"]), "короткая")
        rows = [
            [button("Завершить и переключиться", _switch_callback(
                strategy, number, family, story,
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
        history, insights = (
            await _learner_inputs(repository, learner)
            if strategy == "personal" or strategy == "number" and not story_number
            else ([], {})
        )
        recent_story = (
            await story_family_recency(repository, learner, number)
            if story_number and number is not None else []
        )
        plan_seed = str(learner) if strategy == "personal" else secrets.token_hex(8)
        mixed_catalog = catalog() if strategy == "mixed" else None
        skills = [] if mixed_catalog else _mode_plan(
            strategy, learner, history, insights, number=number, family=family,
            excluded=await store.excluded_for_learner(), seed=plan_seed,
            story=story, recent_story=recent_story,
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
        scope["plan_seed"] = plan_seed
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
    rows = [[button("Все типы", f"train:story-all:{number}:{story}")]]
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
    return VisualCard(
        screen="types", title="Выбери тип",
        subtitle=f"№{number}" + (f" · {STORY_NAMES[story]}" if story else ""),
        sections=(VisualSection("", tuple(
            VisualEntry(title(skill), key=str(i)) for i, skill in
            enumerate(families[page * page_size:(page + 1) * page_size], page * page_size + 1)
        )),),
        note=f"Страница {page + 1} из {pages}",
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
        history, insights = await _learner_inputs(repository, learner)
        reasons = _select(
            "personal", learner, history, insights, size=1, recommendations_only=True,
            excluded=await Session(repository, learner).excluded_for_learner(),
        ).reasons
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
        delta = await store.answer_delta(row["id"], message.message_id)
        if delta is not None:
            if delta["reason"] == "independent_review":
                text += " " + reply("series", message.message_id)
            else:
                state = json.loads(delta["after_state"])
                if delta.get("selection") == "similar":
                    text = reply("analog", message.message_id)
                text += " " + _practice_feedback(
                    state["practice"], confirmed=state.get("stage") == Stage.CONFIRMED,
                )
    if result.startswith("completed_"):
        if terminal_result == "failed":
            await send_text(
                message, repository, text, user_id_override=learner, math_family=problem,
            )
        await completion(message, repository, store, row)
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


def _practice_changes(deltas: list[Any]) -> tuple[VisualPractice, ...]:
    target = CURRENT.practice_count
    # These are the snapshots of each event caused by this session. Using the
    # current global state here could credit practice from a different session.
    by_family: dict[str, list[Any]] = {}
    for delta in deltas:
        by_family.setdefault(delta["skill"], []).append(delta)
    changes: list[VisualPractice] = []
    for family, events in by_family.items():
        snapshots = [(json.loads(e["before_state"] or "{}"), json.loads(e["after_state"]))
                     for e in events]
        initial, latest = snapshots[0][0], snapshots[-1][1]
        count = min(latest["practice"], target)
        confirmed = latest.get("stage") == Stage.CONFIRMED
        reasons = {e.get("reason") for e in events}
        series: list[list[int]] = []
        interruptions = 0
        advanced = False
        for previous, following in snapshots:
            start = min(previous.get("practice", 0), target)
            end = min(following["practice"], target)
            interruptions += end < start
            advanced |= end > start
            if not series or series[-1][-1] != start:
                # Another activity may have changed the global series between slots.
                series.append([start])
            path = series[-1]
            if len(path) > 1 and path[-2] < start < end:
                path[-1] = end
            elif start != end:
                path.append(end)
        if confirmed and reasons & {"skill_confirmed", "gap_closed"}:
            last, (previous, _) = next(
                (e, states) for e, states in reversed(list(zip(events, snapshots, strict=True)))
                if e.get("reason") in {"skill_confirmed", "gap_closed"}
            )
            if last["reason"] == "gap_closed":
                change, copy = "restored", "Восстановил серию"
            elif (
                previous.get("confirmed_at") is not None or initial.get("stage") == Stage.CONFIRMED
            ):
                change, copy = "confirmed_again", "Вновь закрепил за тренировку"
            else:
                change, copy = "new", "Закрепил за тренировку"
        elif confirmed and "independent_review" in reasons:
            change, copy = "review", "Подтвердил закрепление после перерыва"
        elif count > 0 and not confirmed and (advanced or interruptions):
            change = "restarted" if interruptions else "advanced"
            lead = "Начал серию заново" if interruptions else "Продвинулся в закреплении"
            copy = f"{lead}. {remaining_practice(target - count)}"
        elif not confirmed and reasons & {"gap_opened", "gap_reopened"}:
            change, copy = "difficulty", "Стоит повторить: трудности в разных задачах"
        elif not confirmed and interruptions:
            change, copy = "interrupted", "Серия прервалась"
        elif latest.get("stage") == Stage.CHECK and initial.get("stage") != Stage.CHECK:
            change, copy = "check", "Стоит проверить на новой задаче"
        else:
            continue
        earlier = ""
        if not confirmed and reasons & {"skill_confirmed", "gap_closed"}:
            earlier = "успел закрепить в этом занятии"
        elif not confirmed and "independent_review" in reasons:
            earlier = "было подтверждение после перерыва"
        elif change in {"advanced", "restarted"} and reasons & {"gap_opened", "gap_reopened"}:
            earlier = "были затруднения"
        changes.append(VisualPractice(
            title(family), count, target, confirmed, copy, change,
            tuple(tuple(path) for path in series), interruptions, earlier,
        ))
    priority = ("new", "restored", "confirmed_again", "review", "difficulty", "interrupted",
                "check", "restarted", "advanced")
    return tuple(sorted(changes, key=lambda item: priority.index(item.change)))



def _result_card(
    heading: str, totals: Any, deltas: list[Any], *, subtitle: str = "", recommendation: str = "",
    result_id: str = "", result_scope: str = "", recommendation_action: str = "",
    voice_event: str = "", is_final: bool = False,
    recommended: SelectionReason | None = None, note: str = "",
) -> VisualCard:
    notes = []
    if note:
        notes.append(note)
    mistakes = totals.get("wrong_tasks", 0) - totals.get("retry_only", 0)
    mistakes -= totals.get("retry_and_hint", 0)
    if mistakes > 0:
        notes.append(f"Заданий с ошибкой без верного ответа: {mistakes}")
    complete = totals.get("completed", totals["issued"]) == totals["issued"]
    facts: list[str] = []
    if is_final and complete:
        if (totals["independent"] == totals["issued"] and not totals.get("wrong_tasks", 0)
                and not totals.get("hinted", 0) and not totals.get("reviewed", 0)
                and not totals.get("skipped", 0)):
            facts.append("strong_verified")
        # Two difficult tasks can dominate a short block but be incidental in a long session.
        difficult_count = max(2, (2 * (totals["issued"] - totals.get("skipped", 0)) + 4) // 5)
        if totals.get("hinted", 0) >= difficult_count:
            facts.append("significant_help")
        if totals.get("wrong_tasks", 0) >= difficult_count:
            facts.append("hard_verified")
        if (totals["issued"] >= BLOCK_SIZE and totals["solved"] * 10 >= totals["issued"] * 9
                and totals["independent"] * 5 >= totals["issued"] * 4
                and "strong_verified" not in facts):
            facts.append("strong_result")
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
    recommendation_title, reason = "Следующий шаг", ""
    if recommended:
        recommendation_title, recommendation, reason = _recommendation_copy(
            recommended, lesson=True, changed_here=any(
                d["skill"] == recommended.family for d in deltas
            ),
        )
    return result_card(
        heading, totals["issued"], totals["solved"], totals["independent"],
        totals.get("skipped", 0), subtitle=subtitle, practice=_practice_changes(deltas),
        recommendation=recommendation, note="\n".join(notes), result_id=result_id,
        result_scope=result_scope, recommendation_action=recommendation_action,
        recommendation_reason=reason, recommendation_title=recommendation_title,
        voice_event=voice_event,
        voice_facts=tuple(facts) + _recommendation_voice_facts(recommended),
        retry_only=totals.get("retry_only", 0), hint_only=totals.get("hint_only", 0),
        retry_and_hint=totals.get("retry_and_hint", 0), reviewed=totals.get("review_only", 0),
        unfinished=totals["issued"] - totals.get("completed", totals["issued"]),
        known_repeat=totals.get("known_repeat", 0),
    )



def _recommendation_voice_facts(item: SelectionReason | None) -> tuple[str, ...]:
    return ("recommend_inequalities",) if item and item.number == 13 else ()



def _saved_pointer_event(row: Any, item: SelectionReason | None) -> str:
    if item is None:
        return ""
    scope = _scope(row) if row.get("scope") else {}
    family = scope.get("family")
    number = scope.get("number") if row.get("strategy") == "number" else (
        catalog().get(family) if row.get("strategy") == "family" and isinstance(family, str)
        else None
    )
    return "recommend_same_number" if number == item.number else ""



def _result_training_name(row: Any) -> str:
    strategy = row.get("strategy")
    scope = _scope(row) if row.get("scope") else {}
    if strategy == "family" and (family := scope.get("family")):
        return title(family)
    if strategy == "number" and (number := scope.get("number")):
        registered = BY_NUMBER.get(number)
        name = STORY_NAMES.get(scope.get("story", "")) or (
            registered.title if registered else "Практические задания"
        )
        return f"№{number} · {name}"
    return {
        "personal": "Персональная тренировка",
        "mixed": "Смешанная тренировка",
        "number": "Тренировка по номеру",
        "family": "Тренировка по типу",
    }.get(strategy, "")


def _training_progress_topic(strategy: str, scope: str) -> str:
    name = _result_training_name({"strategy": strategy, "scope": scope})
    if strategy == "family":
        family = json.loads(scope).get("family") if scope else None
        if family and (number := catalog().get(family)):
            return f"№{number} · {name}"
    return name


async def _result_recommendation(
    repository: Any, store: Session, session_id: Any, totals: Any, *, from_position: int = 0,
) -> SelectionReason | None:
    history, insights = await _learner_inputs(repository, store.learner)
    difficulties = await store.difficulties(session_id, from_position=from_position)
    reasons = _select(
        "personal", store.learner, history, insights,
        excluded=await store.excluded_for_learner(), size=1, recommendations_only=True,
        difficulties={family: detail.total for family, detail in difficulties.items()},
        include_practice=totals["independent"] < totals["issued"],
    ).reasons
    if not reasons:
        return None
    item = reasons[0]
    detail = difficulties.get(item.family)
    return replace(item, observations=detail.observations) if detail else item


def _checkpoint_button(message: Message, problem_id: Any) -> InlineKeyboardButton | None:
    if message.reply_markup is None:
        return None
    return next((
        button for row in message.reply_markup.inline_keyboard for button in row
        if (button.callback_data or "").partition("~")[0] == f"ad:continue:{problem_id}"
    ), None)


async def checkpoint(message: Message, repository: Any, store: Session, row: Any) -> None:
    completed = row["position"] + 1
    start_position = completed - BLOCK_SIZE
    deltas = await store.summary_deltas(row["id"], from_position=start_position)
    totals = await store.totals(row["id"], from_position=start_position, result_detail=True)
    visual_active = visual_enabled("training_result", message, store.learner)
    pid = row["problem"]
    continue_label = _MORE_TASKS if visual_active else "➡ Продолжить"
    rows = [[button(continue_label, f"ad:continue:{pid}"), button("Завершить", f"ad:finish:{pid}")]]
    recommendation = await _visible_result_recommendation(
        repository, store, row["id"], totals, from_position=start_position,
    ) if await repository.personal_enabled(store.learner) else None
    if recommendation:
        rows.append([button(*_recommendation_action(recommendation))])
    heading = "Первые 5 заданий" if start_position == 0 else "Итог блока"
    card = _result_card(
        heading, totals, deltas, subtitle=_result_training_name(row),
        recommendation_action=_recommendation_action(recommendation)[1] if recommendation else "",
        result_id=f"{row['id']}:block:{completed}", result_scope="Последние 5 заданий",
        recommended=recommendation, voice_event=_saved_pointer_event(row, recommendation),
    )
    details = f"train:r:{UUID(str(row['id'])).hex}:{start_position}:{completed}:0"
    rows.append([button(TRAINING_PROGRESS, details)])
    text = TrainingMessage(*result_fallback(card).blocks, ("instruction", _CONTINUE_PROMPT))
    rows.append([button("В меню", f"ad:menu:{pid}")])
    markup = InlineKeyboardMarkup(inline_keyboard=rows)
    sent = await send_text(
        message, repository, text, reply_markup=markup, user_id_override=store.learner,
        visual=card if visual_active else None,
        visual_caption=_CONTINUE_PROMPT if visual_active else None,
    )
    await store.set_prompt(store.learner, str(pid), sent.message_id)


async def _visible_result_recommendation(
    repository: Any, store: Session, session_id: Any, totals: Any, *, from_position: int = 0,
) -> SelectionReason | None:
    try:
        return await _result_recommendation(
            repository, store, session_id, totals, from_position=from_position,
        )
    except Exception as error:
        logger.warning("result_recommendation_unavailable type=%s", type(error).__name__)
    return None


async def completion(
    message: Message, repository: Any, store: Session, row: Any,
    *, edit_existing: bool = False, early: bool = False,
) -> None:
    deltas = await store.summary_deltas(row["id"])
    totals = await store.totals(row["id"], result_detail=True)
    if not totals["issued"]:
        await trainings(message, repository)
        return
    visual_active = visual_enabled("training_result", message, store.learner)
    personal_available = await repository.personal_enabled(store.learner)
    item = (
        await _visible_result_recommendation(repository, store, row["id"], totals)
        if personal_available else None
    )
    rows = [[button(*_recommendation_action(item))]] if item else []
    plan = json.loads(row["plan"]) if row.get("plan") else []
    active_stop = early and row.get("outcome") == "issued"
    partial = early and (not plan or totals["issued"] < len(plan) or active_stop)
    note = ""
    if active_stop:
        note = "Последнее задание отмечено как пропущенное при завершении."
    elif partial:
        note = "В тренировке остались невыданные задания."
    card = _result_card(
        "Итоги тренировки", totals, deltas, subtitle=_result_training_name(row),
        recommendation_action=_recommendation_action(item)[1] if item else "",
        result_id=f"{row['id']}:final", result_scope="Вся тренировка",
        is_final=not partial, recommended=item, note=note,
        voice_event=_saved_pointer_event(row, item),
    )
    text = result_fallback(card)
    text_limit = 1000 if edit_existing else 4000
    if card.practice and len(text.encode("utf-16-le")) // 2 > text_limit:
        text = result_fallback(card, summarize_types=True)
    details = f"train:r:{UUID(str(row['id'])).hex}:0:{totals['issued']}:0"
    rows.append([button(TRAINING_PROGRESS, details)])
    if not (visual_active or edit_existing) and personal_available:
        rows.append([button("Персональная тренировка", "train:personal")])
    else:
        rows.append([button("К тренировкам", "train:hub")])
    rows.append([button("Мой прогресс", "train:progress"), button("В меню", "nav:main")])
    await repository.save_user_state(store.learner, "trainings")
    await send_text(
        message, repository, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        user_id_override=store.learner, visual=card if visual_active else None,
        edit_existing=edit_existing,
    )


def result_progress_keyboard(
    scope: str, page: int, pages: int, origin: str,
) -> InlineKeyboardMarkup:
    pager = []
    if page:
        pager.append(button("← Назад", f"train:r:{scope}:{page - 1}"))
    if page + 1 < pages:
        pager.append(button("Дальше →", f"train:r:{scope}:{page + 1}"))
    rows = [pager] if pager else []
    rows.append([button("К итогу", f"train:b:{scope}:{origin}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _result_callbacks(message: Message) -> set[str]:
    if not message.reply_markup:
        return set()
    return {(item.callback_data or "").partition("~")[0]
            for row in message.reply_markup.inline_keyboard for item in row}


async def _close_result_progress(message: Message) -> None:
    try:
        await message.delete()
    except (TelegramAPIError, OSError) as error:
        logger.info("training_progress_delete_failed type=%s", type(error).__name__)


async def _training_progress_action(
    cb: CallbackQuery, message: Message, repository: Any, parts: list[str],
) -> None:
    from app.bot.bop_v3 import visits
    from app.bot.navigation import (
        NavigationMessage,
        navigation_revision,
        navigation_screen,
        prepare_navigation_markup,
    )

    learner = cb.from_user.id
    back = parts[1] == "b"
    try:
        session_id = UUID(parts[2])
        first, end = int(parts[3]), int(parts[4])
        page = 0 if back else int(parts[5])
        if not (0 <= first < end <= 2_147_483_647 and page >= 0
                and len(":".join(parts).encode()) <= 51):
            raise ValueError("Invalid result range")
    except ValueError:
        await answer_callback(cb, "Результат недоступен.")
        return

    scope = f"{session_id.hex}:{first}:{end}"
    callbacks = _result_callbacks(message)
    paging = bool(callbacks & {f"train:b:{scope}:a", f"train:b:{scope}:t"})
    original = message.reply_to_message if paging else message
    original_markup = original.reply_markup if original else None
    original_screen = navigation_screen(original_markup)
    variant = "a" if original_screen == "adaptive" else "t"
    if (original is None or original_screen not in {"adaptive", "trainings"}
            or f"train:r:{scope}:0" not in _result_callbacks(original)
            or back and (not paging or parts[5] != variant)):
        # A deleted origin cannot be recreated from live data or given a new reaction.
        if screen := navigation_screen(message.reply_markup):
            await repository.set_navigation_message(
                learner, screen, message.message_id, navigation_revision(message.reply_markup),
            )
        await answer_callback(cb, "Исходный итог недоступен.")
        return

    # send_text binds the result of both transports, including a text page edit.
    view = NavigationMessage(message, cb, repository, edit_navigation=paging, bind_text=False)
    if back:
        if visits.is_current():
            markup = cast(InlineKeyboardMarkup,
                          prepare_navigation_markup(original_markup, renew=True))
            try:
                await original.as_(message.bot).edit_reply_markup(reply_markup=markup)
            except TelegramBadRequest:
                await repository.set_navigation_message(
                    learner, original_screen, message.message_id,
                    navigation_revision(message.reply_markup),
                )
                await answer_callback(cb, "Не удалось вернуться к исходному итогу.")
                return
            if await repository.set_navigation_message(
                learner, original_screen, original.message_id, navigation_revision(markup),
            ):
                await _close_result_progress(message)
        await answer_callback(cb)
        return

    saved = await Session(repository, learner).result_deltas(session_id, first, end)
    result = practice_page(
        _practice_changes(saved.deltas), page, first, end, whole=variant == "t",
        topic=_training_progress_topic(saved.strategy, saved.scope),
    ) if saved is not None else None
    if result is None:
        await repository.set_navigation_message(
            learner, original_screen, message.message_id, navigation_revision(message.reply_markup),
        )
        await answer_callback(cb, "Эта страница недоступна.")
        return
    card, pages = result
    target = cast(Message, view)
    sent = await send_text(
        target, repository, practice_fallback(card), user_id_override=learner,
        reply_markup=result_progress_keyboard(scope, page, pages, variant),
        reply_parameters=ReplyParameters(message_id=original.message_id), edit_progress=paging,
        visual=card if visual_enabled(card.screen, target, learner) else None,
    )
    if paging and sent.message_id != message.message_id:
        await _close_result_progress(message)
    await answer_callback(cb)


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
        if action in {"r", "b"} and len(parts) == 6:
            await _training_progress_action(cb, cb.message, repository, parts)
            return
        view = NavigationMessage(cb.message, cb, repository, edit_navigation=False)
        actor_message = cast(Message, view)
        if action == "hub":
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
        elif action == "number" and len(parts) == 3 and parts[2].isdigit():
            await start(actor_message, repository, strategy="number", number=int(parts[2]))
        elif action == "family" and len(parts) == 3:
            await start(actor_message, repository, strategy="family", family=parts[2])
        elif action == "x" and len(parts) in {3, 4, 5}:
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
                    early=True,
                )
            await start(
                actor_message, repository, strategy=requested_strategy,
                number=requested_number, family=requested_family, story=requested_story,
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
        next_block = _mode_plan(
            strategy, learner, history, insights, number=practice_number,
            family=scope.get("family"), seed=secrets.token_hex(8),
            story=scope.get("story"), recent_story=recent_story,
        )
        result = await store.act(
            row["problem"], row["prompt"], action, session_id=row["id"],
            position=row["position"], revision=row["revision"], next_block=next_block,
        )
        if result == "next":
            old_button = _checkpoint_button(cb.message, row["problem"])
            if (old_button and old_button.text == _MORE_TASKS) or visual_enabled(
                "training_result", cb.message, learner,
            ):
                try:
                    await cb.message.edit_reply_markup(reply_markup=None)
                except (TelegramAPIError, OSError) as error:
                    logger.info("checkpoint_markup_edit_failed type=%s", type(error).__name__)
            await present(cb.message, repository, learner)
        elif not next_block:
            await answer_callback(
                cb, "Сейчас это направление недоступно. Можно завершить тренировку.",
            )
            return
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
                cb.message, repository, store, row,
            )
            await answer_callback(cb)
            return
        if result in {"finished", "completed"}:
            old_button = (
                _checkpoint_button(cb.message, row["problem"])
                if action == "finish" and at_checkpoint(row) else None
            )
            edit_existing = old_button is not None and (
                old_button.text == _MORE_TASKS
                or visual_enabled("training_result", cb.message, learner)
            )
            await completion(
                cb.message, repository, store, row,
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
            await feedback(
                cb.message,
                repository,
                learner,
                text or hint_message(p["hints"][row["hints_used"]], p),
            )
    await answer_callback(cb)
