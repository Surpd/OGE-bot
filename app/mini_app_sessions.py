"""Transactions for the Mini App, writing to the bot's training archive."""

import asyncio
import json
import secrets
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from functools import partial
from hashlib import sha256
from random import Random
from typing import Any
from uuid import UUID, uuid4

import asyncpg
from fastapi import HTTPException

from app.adaptive.content_types import TYPES_BY_FAMILY
from app.adaptive.engine import CURRENT
from app.adaptive.exam_progress import ExamProgress, load_progress, type_key, type_title
from app.adaptive.finite_review import mark_review, review_label
from app.adaptive.gap_practice import MONTHS
from app.adaptive.mixed_rotation import order_mixed_families, preview_plan, reserve_number
from app.adaptive.planner import PlanResult, plan_scoped, recent_families
from app.adaptive.practice import (
    confirmed_versions,
    practice_catalog,
    practice_versions,
    select_families,
)
from app.adaptive.skills import adaptive_skill_id, title
from app.adaptive.store import restore, sync
from app.adaptive.taxonomy import skill_for_family
from app.adaptive.variant_rotation import (
    ROTATION_VERSION,
    VARIANT_ROTATION,
    recent_content,
    rotate_variant,
    uses_variant_rotation,
)
from app.bot.adaptive import _select, catalog
from app.bot.mixed_training import _is_correct
from app.bot.task_view import answer_instruction
from app.config import get_settings
from app.math.inequalities import PRACTICE_FAMILIES, PRACTICE_GENERATOR_VERSION
from app.math.practice_variants import finite_trial_reuse_history
from app.mini_app_economy import XP_MODES, game_lock, periods, try_sync_game
from app.mini_app_math import (
    STORIES,
    input_spec,
    make_scene,
    materials_meta,
    math_text,
    ordinary_question,
    prompt_text,
    saved_materials,
    solve_presentation,
    story_question,
)
from app.mini_app_written import present_written, read_written
from app.persistence.error_replay import _number_from_snapshot

SCORED_MODES = {"exam", "challenge"}
SESSION_ROW = """SELECT * FROM sessions WHERE user_id=$1 AND id=$2 AND mode='mini_app'"""


async def owner_id(conn: asyncpg.Connection, learner: int) -> UUID:
    await conn.execute(
        "INSERT INTO users(telegram_user_id) VALUES($1) ON CONFLICT DO NOTHING", learner
    )
    owner: UUID = await conn.fetchval("SELECT id FROM users WHERE telegram_user_id=$1", learner)
    return owner


async def lock_owner(conn: asyncpg.Connection, owner: UUID) -> None:
    await game_lock(conn, owner)


async def current(conn: asyncpg.Connection, owner: UUID) -> asyncpg.Record | None:
    return await conn.fetchrow(
        "SELECT * FROM sessions WHERE user_id=$1 AND mode='mini_app' AND finished_at IS NULL",
        owner,
    )


async def project(conn: asyncpg.Connection, owner: UUID) -> None:
    if await conn.fetchval(
        """SELECT EXISTS(SELECT FROM adaptive_dirty WHERE owner=$1)
           OR EXISTS(SELECT FROM adaptive_skills WHERE owner=$1 AND policy<>$2)""",
        owner, CURRENT.version,
    ):
        await sync(conn, owner)


async def history(conn: asyncpg.Connection, owner: UUID) -> list[tuple[int, str, Any, datetime]]:
    await project(conn, owner)
    rows = await conn.fetch(
        "SELECT number,skill,state,latest FROM adaptive_skills WHERE owner=$1 ORDER BY latest DESC",
        owner,
    )
    return [(row["number"], row["skill"], restore(row["state"]), row["latest"]) for row in rows]


def personal_plan(
    learner: int, owner: UUID, records: list[tuple[int, str, Any, datetime]],
    insights: dict[str, Any], now: datetime, *, size: int = 5, number: int | None = None,
    excluded: list[str] | None = None, available: dict[str, int] | None = None,
) -> PlanResult:
    day, *_ = periods(now)
    return _select(
        "personal", learner, records, insights, size=size, seed=f"{owner}:{day}",
        number=number, excluded=excluded, as_of=now,
        available=practice_catalog(catalog()) if available is None else available,
    )


async def receipt(
    conn: asyncpg.Connection, owner: UUID, request_id: UUID, action: str, data: dict[str, Any],
) -> tuple[UUID | None, str]:
    digest = sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
    row = await conn.fetchrow(
        "SELECT * FROM mini_app_requests WHERE owner=$1 AND request_id=$2", owner, request_id
    )
    if row and (row["action"] != action or row["digest"] != digest):
        raise HTTPException(409, detail="request_id_reused")
    return (row["session_id"] if row else None), digest


async def remember(
    conn: asyncpg.Connection, owner: UUID, request_id: UUID, action: str,
    digest: str, session_id: UUID,
) -> None:
    await conn.execute(
        "INSERT INTO mini_app_requests VALUES($1,$2,$3,$4,$5)",
        owner, request_id, action, digest, session_id,
    )


async def read_item(conn: asyncpg.Connection, session: asyncpg.Record) -> asyncpg.Record | None:
    return await conn.fetchrow(
        """SELECT p.*,(SELECT count(*) FROM attempts WHERE problem_id=p.id) AS attempts,
           EXISTS(SELECT FROM mini_app_xp WHERE owner=p.user_id AND source_type='ordinary'
                  AND source=p.id::text AND independent) AS independent,
           (SELECT reason FROM adaptive_evidence WHERE owner=p.user_id AND source='ordinary'
              AND task=p.id::text AND reason IN ('gap_closed','skill_confirmed')
              ORDER BY ordinal DESC LIMIT 1) AS milestone,
           coalesce((SELECT prev.outcome='solved' AND prev.hints_used=0 AND
                (SELECT count(*) FROM attempts WHERE problem_id=prev.id)=1
                FROM issued_problems prev WHERE prev.session_id=p.session_id
                AND prev.user_id=p.user_id AND prev.issued_at<p.issued_at
                ORDER BY prev.issued_at DESC,prev.id DESC LIMIT 1),false) AS previous_independent
           FROM issued_problems p WHERE p.user_id=$1 AND p.id=$2 AND p.session_id=$3""",
        session["user_id"], session["active_problem_id"], session["id"],
    )


async def present(
    conn: asyncpg.Connection, row: asyncpg.Record, *, prefix: str,
    exam: ExamProgress | None = None,
) -> dict[str, Any]:
    state = json.loads(row["state"])
    status = state.get("status", "active")
    mode = state["mode"]
    item: dict[str, Any] | None
    if mode == "written":
        item = present_written(row, state, await read_written(conn, row, state), prefix=prefix)
    else:
        ordinary = await read_item(conn, row)
        item = present_item(row, state, ordinary, prefix=prefix) if ordinary else None
        if item and get_settings().oge_exam_progress_enabled and mode not in SCORED_MODES:
            reasons = state.get("personal_reasons", [])
            if state["position"] < len(reasons):
                proposed = reasons[state["position"]]
                if proposed["family"] == item["family_id"] and not item.get("exam_reason"):
                    item["exam_reason"] = proposed["reason"]
            if status == "active" and (item["attempts"] or item["outcome"] != "issued"):
                if exam is None:
                    owner = row["user_id"]
                    await project(conn, owner)
                    exam = await load_progress(
                        conn, owner, practice_catalog(catalog()),
                        await conn.fetchval("SELECT clock_timestamp()"),
                    )
                if details := exam.outcomes({str(item["id"])}):
                    item["exam_outcome"] = details[0]
    result = state.get("result")
    if result is not None and mode != "written":
        result.update(await session_game(conn, row, mode))
    story = state.get("story")
    return {
        "id": row["id"], "mode": mode, "status": status, "position": state["position"] + 1,
        "count": len(state["plan"]), "result": result,
        "story": {"id": story, "title": STORIES[story]} if story in STORIES else None,
        "item": item,
    }


async def session_game(
    conn: asyncpg.Connection, row: asyncpg.Record, mode: str,
) -> dict[str, Any]:
    # Read the queue and ledger in one snapshot. Projection consumes the queue
    # and writes XP and awards atomically, including after a worker restart.
    game = await conn.fetchrow(
        """WITH problems AS (
               SELECT id,outcome FROM issued_problems WHERE user_id=$1 AND session_id=$2
           ), pending AS (
               SELECT q.source,p.outcome FROM mini_app_game_dirty q
               LEFT JOIN problems p ON q.source='ordinary' AND q.task=p.id::text
               WHERE q.owner=$1
                 AND (p.id IS NOT NULL OR q.source='completion' AND q.task=$2::uuid::text)
           ), credit AS (
               SELECT a.source,x.source AS credited_source,x.source_type,x.points
               FROM mini_app_activity a JOIN problems p ON a.source=p.id::text
               JOIN mini_app_xp x ON x.owner=a.owner AND x.variant=a.variant
               WHERE a.owner=$1 AND a.source_type='ordinary' AND a.outcome='correct'
                 AND a.assisted IS NOT NULL AND NOT coalesce(a.solution_before,false)
           )
           SELECT CASE WHEN NOT $3 THEN ARRAY['mode'] ELSE array_remove(ARRAY[
                    CASE WHEN EXISTS(SELECT FROM credit WHERE credited_source=source
                           AND source_type='ordinary' AND points=0) THEN 'daily_limit' END,
                    CASE WHEN EXISTS(SELECT FROM issued_problems p WHERE p.session_id=$2
                           AND p.user_id=$1 AND p.snapshot ? '_finite_review')
                           OR EXISTS(SELECT FROM credit WHERE
                           (source_type,credited_source)<>('ordinary',source))
                         THEN 'repeat' END,
                    CASE WHEN NOT EXISTS(SELECT FROM problems WHERE outcome='solved')
                         THEN 'no_solution' END],NULL) END AS xp_reasons,
                  (SELECT coalesce(sum(x.points),0) FROM problems p JOIN mini_app_xp x
                   ON x.owner=$1 AND x.source_type='ordinary' AND x.source=p.id::text) AS xp,
                  ($3 AND EXISTS(SELECT FROM pending WHERE outcome='solved')) AS xp_pending,
                  EXISTS(SELECT FROM pending) AS game_pending,
                  ARRAY(SELECT award_id FROM mini_app_awards WHERE owner=$1 AND earned_session=$2
                        AND seen_at IS NULL ORDER BY earned_at,award_id) AS award_ids""",
        row["user_id"], row["id"], mode in XP_MODES,
    )
    return dict(game)


async def session_learning(conn: asyncpg.Connection, row: asyncpg.Record) -> list[dict[str, Any]]:
    facts = await conn.fetch(
        """SELECT p.family_id,e.mini_app_delta,e.reason,e.outcome,e.attempt,e.used_hint
           FROM issued_problems p LEFT JOIN adaptive_evidence e ON e.owner=p.user_id
             AND e.source='ordinary' AND e.task=p.id::text
             AND e.outcome IN ('correct','wrong','solution')
           WHERE p.user_id=$1 AND p.session_id=$2
           ORDER BY p.issued_at,p.id,e.ordinal""",
        row["user_id"], row["id"],
    )
    families: dict[str, dict[str, Any]] = {}
    for fact in facts:
        family = adaptive_skill_id(fact["family_id"])
        summary = families.setdefault(family, {
            "family_id": family, "title": title(family), "target": CURRENT.practice_count,
            "steps": [], "with_hint": 0, "without_hint": 0, "retried": 0, "independent": 0,
        })
        if fact["outcome"] == "correct":
            if fact["used_hint"] is not None:
                summary["with_hint" if fact["used_hint"] else "without_hint"] += 1
            summary["retried"] += int(fact["attempt"] > 1)
            summary["independent"] += int(fact["attempt"] == 1 and fact["used_hint"] is False)
        if fact["mini_app_delta"]:
            delta = json.loads(fact["mini_app_delta"])
            summary["steps"].append({**delta, "reason": fact["reason"]})
    return list(families.values())


def present_item(
    row: asyncpg.Record, state: dict[str, Any], item: asyncpg.Record, *, prefix: str,
) -> dict[str, Any]:
    number = state["number"]
    snapshot = json.loads(item["snapshot"])
    mode = state["mode"]
    outcome = item["outcome"]
    attempts = item["attempts"]
    scored = mode in SCORED_MODES
    finished = state.get("status") == "completed"
    feedback = None
    if not scored or finished and mode == "challenge":
        if outcome != "issued" and outcome != "skipped":
            feedback = {
                "answer": snapshot.get("correct_answer"),
                "solution": snapshot.get("solution", []),
                "correct": outcome == "solved",
            }
        elif outcome == "issued" and attempts:
            feedback = {"correct": False}
    elif outcome in {"solved", "failed"} or str(item["id"]) in state.get("exam_entries", {}):
        outcome = "submitted"
        attempts = 1
    item_id = item["id"]
    material_url = f"{prefix}/sessions/{row['id']}/items/{item_id}/materials"
    presentation = solve_presentation(number, snapshot, material_url)
    if feedback:
        if feedback.get("solution"):
            feedback["display_solution"] = [
                math_text(step, snapshot) for step in feedback["solution"]
            ]
        if feedback.get("answer"):
            feedback["display_answer"] = math_text(feedback["answer"], snapshot)
    materials = [
        {"kind": "image", "id": material_id, "title": label,
         "url": f"{material_url}/{index}"}
        for index, (material_id, label) in enumerate(
            state.get("materials") or materials_meta(number, snapshot, state["material_count"])
        )
    ]
    hints = snapshot.get("hints") or []
    hint_count = item["hints_used"]
    hint = hints[hint_count - 1] if hint_count and not scored else None
    instruction = (
        "Введите ответ." if number not in {7, 11, 13, 19}
        else answer_instruction(number, snapshot)
    )
    exam_mode = get_settings().oge_exam_progress_enabled
    family = item["family_id"]
    review = review_label(snapshot, exam_mode) if mode != "mistakes" else ""
    return {
        **({"exam_reason": review} if review else {}),
        "id": item_id, "number": number, "family_id": family,
        "title": type_title(family) if exam_mode else title(adaptive_skill_id(family)),
        "prompt": prompt_text(number, snapshot), **presentation,
        "context": state.get("context", ""), "materials": materials,
        "instruction": instruction, **input_spec(number, snapshot), "attempts": attempts,
        "milestone": None if exam_mode else item["milestone"],
        "previous_independent": item["previous_independent"],
        "hints_used": hint_count, "has_hint": not scored and hint_count < len(hints),
        "hint": hint, "display_hint": math_text(hint, snapshot) if hint else None,
        "outcome": outcome, "draft": state.get("draft", ""),
        "draft_revision": state.get("draft_revision", 0), "feedback": feedback,
    }


async def build_plan(
    conn: asyncpg.Connection, owner: UUID, learner: int, data: dict[str, Any],
    insights: dict[str, Any],
) -> tuple[list[list[str]], dict[str, Any]]:
    available = catalog()
    mode = data["mode"]
    seed = secrets.randbits(63)
    count = data["count"] or 5
    scope: dict[str, Any] = {}
    exam = None
    if mode == "challenge":
        now = await conn.fetchval("SELECT clock_timestamp()")
        day, *_ = periods(now)
        scope["challenge_day"] = day.isoformat()
        return [["challenge"]], scope
    if mode in {"scenario", "exam"}:
        recent = await conn.fetch(
            """SELECT family_id FROM issued_problems WHERE user_id=$1
               AND snapshot ? 'scenario_snapshot' ORDER BY issued_at DESC LIMIT 30""",
            owner,
        )
        try:
            scene = await asyncio.to_thread(
                make_scene, data["scenario_id"], seed, [row["family_id"] for row in recent],
            )
        except (ValueError, KeyError) as exc:
            raise HTTPException(422, detail="scenario_unavailable") from exc
        scope["scene"] = scene
        plan = [[f"story:{number}"] for number in range(1, 6)]
        if mode == "exam":
            rng = Random(seed)
            for number in range(6, 20):
                choices = [f for f, n in available.items() if n == number]
                rng.shuffle(choices)
                plan.append(choices)
        return plan, scope

    requested = data["family_ids"]
    topics = data.get("topic_ids", ())
    skills = data.get("skill_ids", ())
    types = data.get("type_ids", ())
    level = data.get("level")
    if mode in {"number", "custom"}:
        available = practice_catalog(available, include_authored_13=bool(level))
        if level and get_settings().oge13_practice_enabled:
            scope["oge13_version"] = PRACTICE_GENERATOR_VERSION
    elif mode in {"mixed", "personal"}:
        available = practice_catalog(available)
    number = data["number"]
    story = data["scenario_id"]
    if mode == "number" and number not in range(1, 20):
        raise HTTPException(422, detail="invalid_practice_number")
    if any(f not in available or number and available[f] != number
           or story and not f.startswith(f"{story}-") for f in requested):
        raise HTTPException(422, detail="family_unavailable")
    try:
        eligible = select_families(
            {f: n for f, n in available.items() if not story or f.startswith(f"{story}-")},
            number=number, family_ids=requested, topic_ids=topics, skill_ids=skills,
            type_ids=types, level=level,
        )
    except ValueError as exc:
        raise HTTPException(422, detail="family_unavailable") from exc
    if not eligible or mode == "custom" and not (requested or topics or skills or types):
        raise HTTPException(422, detail="family_unavailable")
    if mode in {"mixed", "personal"}:
        scope["practice_versions"] = confirmed_versions(eligible)
    scoped = mode in {"number", "custom"} and any(n >= 6 for n in eligible.values())
    if scoped:
        now = await conn.fetchval("SELECT clock_timestamp()")
        selection = plan_scoped(
            await history(conn, owner), eligible, size=count, seed=seed, as_of=now,
            recent_families=await recent_families(conn, owner, eligible),
            balance_types=bool(types or topics),
        )
        selected = list(selection.slots)
        scope["selection_reasons"] = [
            {"family_id": part.family, "reason": part.reason} for part in selection.reasons
        ]
        scope["plan_seed"] = str(seed)
        if any(6 <= number <= 19 for number in eligible.values()):
            scope[VARIANT_ROTATION] = ROTATION_VERSION
        if versions := practice_versions(eligible):
            scope["practice_versions"] = versions
    elif mode == "mixed":
        numbers = sorted(set(eligible.values()))
        previous = await conn.fetchval(
            """SELECT s.state->'mixed_rotation' FROM issued_problems p
               JOIN sessions s ON s.id=p.session_id AND s.user_id=p.user_id
               WHERE p.user_id=$1 AND s.mode='mini_app' AND s.state->>'mode'='mixed'
                 AND s.state->'mixed_numbers'=$2::jsonb
               ORDER BY p.issued_at DESC,p.id DESC LIMIT 1""", owner, json.dumps(numbers),
        )
        rotation = json.loads(previous) if previous else {"seed": str(seed)}
        selected = preview_plan(eligible, rotation, count)
        scope.update(mixed_rotation=rotation, mixed_batch=[], mixed_numbers=numbers)
    elif mode in {"number", "custom"} and requested:
        # A single mathematical choice can contain both tariff scales. Rotate even for
        # subsequent one-question sessions, without changing explicitly chosen families.
        if set(MONTHS.family_ids) <= set(requested):
            recent = await recent_families(
                conn, owner, dict.fromkeys(MONTHS.family_ids, 1), limit=1,
            )
            if recent:
                requested = list(requested)
                first, second = sorted(requested.index(f) for f in MONTHS.family_ids)
                if recent[0] == requested[first]:
                    requested[first], requested[second] = requested[second], requested[first]
        selected = [requested[i % len(requested)] for i in range(count)]
    else:
        values = await history(conn, owner)
        excluded = list(set(available) - set(eligible))
        if mode == "personal":
            now = await conn.fetchval("SELECT clock_timestamp()")
            if get_settings().oge_exam_progress_enabled:
                exam = await load_progress(conn, owner, available, now)
                selection = exam.plan(eligible, count, f"{owner}:{periods(now)[0]}")
                scope[VARIANT_ROTATION] = ROTATION_VERSION
                scope["exam_plan"] = True
                scope["personal_reasons"] = [
                    {"family": part.family, "reason": part.reason} for part in selection.reasons
                ]
            else:
                selection = personal_plan(
                    learner, owner, values, insights, now, number=number, size=count,
                    excluded=excluded, available=eligible,
                )
        else:
            selection = _select(
                mode, learner, values, insights, number=number, size=count, seed=str(seed),
                excluded=excluded,
            )
        selected = list(selection.slots)
    if not selected:
        raise HTTPException(409, detail="no_training_available")
    rng = Random(seed)
    plan = []
    for family in selected:
        backups = [f for f in eligible if f != family and available[f] == available[family]]
        rng.shuffle(backups)
        if scope.get("exam_plan"):
            backups.sort(key=lambda f: type_key(f) != type_key(family))
        if scoped:
            backups = [f for f in backups if adaptive_skill_id(f) == adaptive_skill_id(family)]
        exact = requested and not scoped and mode != "mixed"
        plan.append([family] if exact else [family, *backups])
    if ("OGE17-T03" in selected and mode != "mixed" and get_settings().oge_exam_progress_enabled):
        if exam is None:
            now = await conn.fetchval("SELECT clock_timestamp()")
            exam = await load_progress(conn, owner, available, now)
        if direction := exam.projection_source():
            scope["projection_source"] = direction
    return plan, scope


def _challenge_type(family: str) -> str:
    content_type = TYPES_BY_FAMILY.get(family)
    return content_type.id if content_type else adaptive_skill_id(family)


def challenge_order(
    day: date, available: dict[str, int], history: Iterable[tuple[date, str]],
) -> list[str]:
    """Prefer the least recently shown number, then mathematical type, then family."""
    numbers: dict[int, date] = {}
    types: dict[str, date] = {}
    families: dict[str, date] = {}
    for played, family in history:
        number = available.get(family)
        if number is None:
            try:
                number = _number_from_snapshot({"family_id": family})
            except ValueError:
                continue
        content_type = _challenge_type(family)
        numbers[number] = max(played, numbers.get(number, date.min))
        types[content_type] = max(played, types.get(content_type, date.min))
        families[family] = max(played, families.get(family, date.min))
    eligible = sorted(family for family, number in available.items() if 6 <= number <= 19)
    Random(day.isoformat()).shuffle(eligible)
    return sorted(eligible, key=lambda family: (
        numbers.get(available[family], date.min),
        types.get(_challenge_type(family), date.min),
        families.get(family, date.min),
    ))


async def daily_problem(
    conn: asyncpg.Connection, day: date, owner: UUID,
) -> tuple[dict[str, Any], tuple[bytes, ...]]:
    query = "SELECT snapshot,material_pngs FROM mini_app_daily_challenges WHERE day=$1"
    existing = await conn.fetchrow(query, day)
    if existing is not None and existing["material_pngs"] is not None:
        return json.loads(existing["snapshot"]), tuple(existing["material_pngs"])
    await conn.execute("SELECT pg_advisory_xact_lock(353, $1)", day.toordinal())
    existing = await conn.fetchrow(query, day)
    if existing is not None:
        photos = existing["material_pngs"]
        snapshot = json.loads(existing["snapshot"])
        if photos is None:
            _, photos = await asyncio.to_thread(
                saved_materials, _number_from_snapshot(snapshot), existing["snapshot"], owner,
            )
            await conn.execute(
                "UPDATE mini_app_daily_challenges SET material_pngs=$2 WHERE day=$1", day, photos,
            )
        return snapshot, tuple(photos)

    history = await conn.fetch(
        """SELECT day,snapshot->>'family_id' AS family,snapshot->>'fingerprint' AS variant
           FROM mini_app_daily_challenges WHERE day<$1 ORDER BY day""", day,
    )
    available = practice_catalog(catalog())
    versions = confirmed_versions(available)
    recent: dict[str, list[str]] = defaultdict(list)
    for row in history:
        if row["variant"] and row["day"] >= day - timedelta(days=56):
            recent[_challenge_type(row["family"])].append(row["variant"])
    for family in challenge_order(day, available, ((r["day"], r["family"]) for r in history)):
        number = available[family]
        try:
            snapshot = await asyncio.to_thread(
                ordinary_question, family, recent[_challenge_type(family)],
                generator_version=versions.get(family),
            )
            if not snapshot or snapshot.get("family_id") != family:
                continue
            snapshot["number"] = number
            canonical = snapshot.get("correct_answer")
            if not isinstance(canonical, str) or not await asyncio.to_thread(
                _is_correct, number, snapshot, canonical,
            ):
                continue
            prompt_text(number, snapshot)
            serialized = json.dumps(snapshot, ensure_ascii=False)
            _, photos = await asyncio.to_thread(saved_materials, number, serialized, owner)
        except (ValueError, RuntimeError, KeyError, OSError):
            continue
        await conn.execute(
            """INSERT INTO mini_app_daily_challenges(day,snapshot,material_pngs)
               VALUES($1,$2,$3)""", day, serialized, photos,
        )
        return snapshot, photos
    raise HTTPException(503, detail="challenge_unavailable")


async def issue(
    conn: asyncpg.Connection, session: asyncpg.Record, state: dict[str, Any],
) -> None:
    owner = session["user_id"]
    candidates = state["plan"][state["position"]]
    next_rotation = None
    if "mixed_rotation" in state:
        mixed_number, next_rotation = reserve_number(
            state["mixed_rotation"], set(state["mixed_numbers"]), state["mixed_batch"],
        )
        candidates = await order_mixed_families(
            conn, owner, mixed_number, candidates,
            f"{session['id']}:{state['position']}",
        )
    else:
        candidates = candidates[:8]
    snapshot = None
    number = 0
    context = ""
    photos: tuple[bytes, ...] = ()
    for family in candidates:
        try:
            if family == "challenge":
                snapshot, photos = await daily_problem(
                    conn, date.fromisoformat(state["challenge_day"]), owner,
                )
                number = _number_from_snapshot(snapshot)
                serialized = json.dumps(snapshot, ensure_ascii=False)
                break
            elif family.startswith("story:"):
                number = int(family.split(":")[1])
                snapshot = story_question(state["scene"], number)
            elif family == "replay":
                snapshot = state["replay"]
                number = state["replay_number"]
            else:
                version = state.get("practice_versions", {}).get(family)
                if family in PRACTICE_FAMILIES:
                    version = state.get("oge13_version", version)
                    number = 13
                else:
                    available = practice_catalog(catalog()) if version else catalog()
                    number = available[family]
                skill = skill_for_family(family)
                candidates_for_skill = (
                    [f for f in dict.fromkeys((*practice_catalog(catalog()), *PRACTICE_FAMILIES))
                     if adaptive_skill_id(f) == skill.id] if skill else [family]
                )
                await project(conn, owner)
                recent = await conn.fetch(
                    """SELECT variant FROM (
                       SELECT fingerprint AS variant,issued_at AS occurred FROM issued_problems
                       WHERE user_id=$1
                         AND (family_id=ANY($2::text[]) OR $3=19 AND family_id LIKE 'OGE19-%')
                       UNION ALL
                       SELECT variant,occurred FROM adaptive_evidence
                       WHERE owner=$1 AND outcome='issued' AND (skill=$4 OR $3=19 AND number=19)
                       ) history WHERE variant<>'' GROUP BY variant
                       ORDER BY max(occurred),variant""",
                    owner, candidates_for_skill, number, adaptive_skill_id(family),
                )
                seen = [record["variant"] for record in recent]
                kwargs = {"generator_version": version} if version else {}
                if (family == "OGE17-T03" and state.get("projection_source")
                        and (state["mode"] == "personal" or not any(
                            slot[0] == family for slot in state["plan"][:state["position"]]
                        ))):
                    kwargs["projection_source"] = state["projection_source"]
                if uses_variant_rotation(state, family):
                    variants = await recent_content(conn, owner, family)
                    snapshot = await asyncio.to_thread(
                        rotate_variant, family, seen, variants,
                        partial(ordinary_question, family, **kwargs),
                    )
                else:
                    snapshot = await asyncio.to_thread(ordinary_question, family, seen, **kwargs)
                if snapshot is None:
                    reuse = finite_trial_reuse_history(family, seen, version)
                    if reuse is not None:
                        snapshot = await asyncio.to_thread(
                            ordinary_question, family, reuse, **kwargs,
                        )
                        if snapshot:
                            await mark_review(conn, owner, snapshot)
            if snapshot:
                serialized = json.dumps(snapshot, ensure_ascii=False)
                canonical = snapshot.get("correct_answer")
                if not isinstance(canonical, str) or not await asyncio.to_thread(
                    _is_correct, number, snapshot, canonical,
                ):
                    raise ValueError("The saved policy cannot verify its own answer")
                context, photos = await asyncio.to_thread(
                    saved_materials, number, serialized, owner,
                )
                prompt_text(number, snapshot)
                break
        except (ValueError, RuntimeError, KeyError, OSError):
            snapshot = None
    if not snapshot:
        raise HTTPException(409, detail="verified_variant_unavailable")
    problem_id = uuid4() if family in {"challenge", "replay"} else UUID(snapshot["problem_id"])
    family = snapshot["family_id"]
    await conn.execute(
        """INSERT INTO issued_problems
           (id,user_id,session_id,family_id,generator_version,seed,fingerprint,snapshot)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8)""",
        problem_id, owner, session["id"], snapshot["family_id"], snapshot["generator_version"],
        snapshot.get("seed", snapshot.get("scenario_seed")), snapshot["fingerprint"], serialized,
    )
    for key in ("draft", "draft_revision"):
        state.pop(key, None)
    if next_rotation is not None:
        state["mixed_rotation"] = next_rotation
        state["mixed_batch"].append(number)
    state.update(
        number=number, material_count=len(photos), context=context,
        story=snapshot.get("story_code"),
        materials=materials_meta(number, snapshot, len(photos)),
    )
    await conn.execute(
        "UPDATE sessions SET active_problem_id=$2,state=$3 WHERE id=$1",
        session["id"], problem_id, json.dumps(state, ensure_ascii=False),
    )


async def finalize(
    conn: asyncpg.Connection, row: asyncpg.Record, state: dict[str, Any], *,
    abandoned: bool = False,
) -> None:
    owner = row["user_id"]
    if state["mode"] == "exam":
        entries = state.pop("exam_entries", {})
        if abandoned:
            await conn.execute(
                """UPDATE issued_problems SET outcome='skipped'
                   WHERE session_id=$1 AND outcome='issued'""", row["id"],
            )
        else:
            await conn.executemany(
                """INSERT INTO attempts(problem_id,user_id,attempt_no,raw_answer,is_correct,
                   used_hint,created_at) VALUES($1,$2,1,$3,$4,false,$5)""",
                [(UUID(item), owner, event["raw"], event["correct"],
                  datetime.fromisoformat(event["at"])) for item, event in entries.items()],
            )
            await conn.executemany(
                "UPDATE issued_problems SET outcome=$2 WHERE id=$1",
                [(UUID(item), "solved" if event["correct"] else "failed")
                 for item, event in entries.items()],
            )
    await try_sync_game(conn, owner)
    await project(conn, owner)
    total = await conn.fetchrow(
        """SELECT count(*) AS total, count(*) FILTER(WHERE p.outcome='solved') AS correct,
           count(*) FILTER(WHERE p.outcome IN ('failed','skipped','solution_viewed')) AS missed,
           count(*) FILTER(WHERE EXISTS(
               SELECT FROM adaptive_evidence e WHERE e.owner=p.user_id AND e.task=p.id::text
               AND e.source='ordinary' AND e.outcome='correct' AND e.attempt=1
               AND e.assisted=false AND e.variant<>'' AND NOT EXISTS(
                   SELECT FROM adaptive_evidence old WHERE old.owner=e.owner
                   AND (old.skill=e.skill OR e.number=19 AND old.number=19)
                   AND old.variant=e.variant AND old.task<>e.task AND old.outcome='issued'
                   AND old.occurred<=p.issued_at
               )
           )) AS independent
           FROM issued_problems p
           WHERE p.session_id=$1""",
        row["id"],
    )
    state["result"] = dict(total)
    if get_settings().oge_exam_progress_enabled:
        now = await conn.fetchval("SELECT clock_timestamp()")
        exam = await load_progress(conn, owner, practice_catalog(catalog()), now)
        tasks = await conn.fetch(
            "SELECT id::text AS task FROM issued_problems WHERE user_id=$1 AND session_id=$2",
            owner, row["id"],
        )
        task_ids = {item["task"] for item in tasks}
        outcomes = exam.outcomes(task_ids, unfinished=state.get("unfinished_task"))
        if any(o["reason"] == "recheck" for o in outcomes):
            state["result"]["independent"] = sum(o["credited"] for o in outcomes)
        state["result"].update(
            exam_changes=exam.changes(task_ids), exam_outcomes=outcomes,
            exam_next=exam.continuation(outcomes),
        )
    else:
        state["result"]["learning_details"] = await session_learning(conn, row)
    state.pop("baseline", None)
    state["status"] = "abandoned" if abandoned else "completed"
    if state["mode"] == "exam" and not abandoned:
        state["result"].update(exam_score=total["correct"], exam_max=len(state["plan"]))
    await conn.execute(
        "UPDATE sessions SET state=$2,finished_at=clock_timestamp() WHERE id=$1",
        row["id"], json.dumps(state, ensure_ascii=False),
    )
    await try_sync_game(conn, owner)


async def apply_action(
    conn: asyncpg.Connection, row: asyncpg.Record, item: asyncpg.Record,
    action: str, data: dict[str, Any],
) -> None:
    state = json.loads(row["state"])
    mode = state["mode"]
    snapshot = json.loads(item["snapshot"])
    problem = item["id"]
    active = (
        item["outcome"] == "issued" and str(problem) not in state.get("exam_entries", {})
    )
    if action == "abandon":
        if active:
            if mode not in SCORED_MODES and get_settings().oge_exam_progress_enabled:
                state["unfinished_task"] = str(problem)
            await conn.execute("UPDATE issued_problems SET outcome='skipped' WHERE id=$1", problem)
        await finalize(conn, row, state, abandoned=True)
    elif action == "next":
        if active:
            raise HTTPException(409, detail="answer_or_skip_first")
        if state["position"] + 1 == len(state["plan"]):
            await finalize(conn, row, state)
        else:
            state["position"] += 1
            await issue(conn, row, state)
    elif not active:
        raise HTTPException(409, detail="item_already_completed")
    elif action == "answer":
        await record_answer(conn, row, item, state, snapshot, data)
    elif action == "hint":
        if mode in SCORED_MODES or item["hints_used"] >= len(snapshot.get("hints") or []):
            raise HTTPException(409, detail="hint_unavailable")
        await conn.execute(
            "UPDATE issued_problems SET hints_used=hints_used+1 WHERE id=$1", problem
        )
    elif action == "solution":
        if mode in SCORED_MODES:
            raise HTTPException(409, detail="solution_unavailable")
        await conn.execute(
            """UPDATE issued_problems SET outcome='solution_viewed',
               solution_viewed_at=clock_timestamp() WHERE id=$1""",
            problem,
        )
    elif action == "skip":
        await conn.execute("UPDATE issued_problems SET outcome='skipped' WHERE id=$1", problem)


async def record_answer(
    conn: asyncpg.Connection, row: asyncpg.Record, item: asyncpg.Record, state: dict[str, Any],
    snapshot: dict[str, Any], data: dict[str, Any],
) -> None:
    if data["attempt"] != item["attempts"]:
        raise HTTPException(409, detail="stale_attempt")
    raw = data["answer"]
    if "\x00" in raw:
        raise HTTPException(422, detail="invalid_answer_format")
    correct = await asyncio.to_thread(_is_correct, state["number"], snapshot, raw)
    if correct is None:
        raise HTTPException(422, detail="invalid_answer_format")
    attempt = item["attempts"] + 1
    mode = state["mode"]
    now: datetime = await conn.fetchval("SELECT clock_timestamp()")
    if mode == "exam":
        state.setdefault("exam_entries", {})[str(item["id"])] = {
            "raw": raw, "correct": correct, "at": now.isoformat(),
        }
    if mode == "challenge":
        day, *_ = periods(now)
        if state["challenge_day"] != day.isoformat():
            raise HTTPException(409, detail="challenge_period_ended")
        await conn.execute(
            """INSERT INTO mini_app_daily_results VALUES($1,$2,$3,$4)
               ON CONFLICT DO NOTHING""",
            row["user_id"], day, correct, now,
        )
    if mode != "exam":
        await conn.execute(
            """INSERT INTO attempts(problem_id,user_id,attempt_no,raw_answer,is_correct,used_hint,
               created_at) VALUES($1,$2,$3,$4,$5,$6,$7)""",
            item["id"], row["user_id"], attempt, raw, correct, bool(item["hints_used"]), now,
        )
        terminal = attempt == 2 or mode in SCORED_MODES
        outcome = "solved" if correct else "failed" if terminal else "issued"
        await conn.execute("UPDATE issued_problems SET outcome=$2 WHERE id=$1", item["id"], outcome)
    state["draft"] = ""
    state["draft_revision"] = state.get("draft_revision", 0) + 1
    await conn.execute(
        "UPDATE sessions SET state=$2 WHERE id=$1", row["id"], json.dumps(state, ensure_ascii=False)
    )
    if mode != "exam":
        await try_sync_game(conn, row["user_id"])
