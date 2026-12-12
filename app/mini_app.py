"""Versioned, same-origin Mini App API."""

import asyncio
import json
from datetime import date, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

import asyncpg
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.adaptive.content_types import TYPES_BY_FAMILY, TYPES_BY_ID
from app.adaptive.engine import Stage, family_status
from app.adaptive.exam_progress import load_progress, type_title
from app.adaptive.practice import practice_catalog
from app.adaptive.skills import adaptive_skill_id, title
from app.adaptive.taxonomy import load_taxonomy
from app.bot.adaptive import catalog
from app.config import Settings, get_settings
from app.mini_app_awards import TERRITORIES, achievement_progress, mark_seen
from app.mini_app_economy import arena, periods, try_sync_game
from app.mini_app_league import join, league_lock, withdraw
from app.mini_app_math import (
    graph_options,
    materials_meta,
    math_text,
    public_catalog,
    saved_materials,
    solve_presentation,
    story_question,
)
from app.mini_app_progress import activity, exams
from app.mini_app_sessions import (
    SESSION_ROW,
    apply_action,
    build_plan,
    current,
    history,
    issue,
    lock_owner,
    owner_id,
    personal_plan,
    present,
    project,
    read_item,
    receipt,
    remember,
)
from app.mini_app_written import (
    WRITTEN_NOTE_LIMIT,
    act_written,
    available_subtypes,
    grade,
    new_state,
    read_written,
    written_material,
)
from app.persistence.error_replay import (
    _number_from_snapshot,
    load_original_source,
    load_replay_source,
    parse_record_ref,
)
from app.persistence.part2_insights import summary
from app.persistence.part2_training import Part2Training
from app.persistence.repository import PostgresRepository
from app.persistence.training_insights import (
    history_family_name,
    training_insights,
    training_record_detail,
)

PREFIX = "/api/mini-app/v1"
MAX_ANSWER = 256
AnswerText = Annotated[str, Field(max_length=MAX_ANSWER)]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Payload):
    request_id: UUID
    mode: Literal[
        "personal", "mixed", "number", "custom", "scenario", "exam", "challenge",
        "mistakes", "written",
    ]
    number: int | None = Field(default=None, ge=1, le=25)
    count: int | None = Field(default=None, ge=1, le=20)
    family_ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=50,
    )
    topic_ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=50,
    )
    skill_ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=50,
    )
    type_ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=50,
    )
    level: Literal["basic", "intermediate", "advanced"] | None = None
    scenario_id: str | None = Field(default=None, min_length=1, max_length=30)
    record_id: str | None = Field(default=None, min_length=1, max_length=80)


class Action(Payload):
    request_id: UUID
    item_id: UUID


class Answer(Action):
    answer: AnswerText
    attempt: int = Field(ge=0, le=1)


class Draft(Payload):
    item_id: UUID
    attempt: int | None = Field(default=None, ge=0)
    answer: str = Field(max_length=WRITTEN_NOTE_LIMIT)
    revision: int = Field(ge=1, le=2**31 - 1)


class Membership(Payload):
    participate: bool
    ends_on: date


class SeenAwards(Payload):
    ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        min_length=1, max_length=50,
    )


class Preferences(Payload):
    daily_goal: Literal[3, 5, 10] | None = None
    alias: str | None = Field(default=None, max_length=24)
    avatar: Literal["avatar", "win", "coach", "think", "phone"] | None = None
    motion: bool | None = None
    haptics: bool | None = None
    favorites: list[Annotated[str, Field(min_length=1, max_length=80)]] | None = Field(
        default=None, max_length=3,
    )


def public_preferences(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "daily_goal": data.get("mini_app_goal", 5),
        "alias": data.get("mini_app_alias", ""),
        "avatar": data.get("mini_app_avatar", "avatar"),
        "motion": data.get("mini_app_motion", True),
        "haptics": data.get("mini_app_haptics", True),
        "favorites": data.get("mini_app_favorites", []),
    }


def repo_learner(request: Request) -> tuple[PostgresRepository, int]:
    learner: int = getattr(request.state, "mini_app_learner", 0)
    if not learner:
        raise HTTPException(401, detail="invalid_telegram_session")
    repo = getattr(request.state, "mini_app_repository", None)
    if not isinstance(repo, PostgresRepository):
        raise HTTPException(503, detail="database_unavailable")
    return repo, learner


async def require_session(
    conn: asyncpg.Connection, owner: UUID, session_id: UUID,
) -> asyncpg.Record:
    row = await conn.fetchrow(SESSION_ROW, owner, session_id)
    if row is None:
        raise HTTPException(404, detail="session_not_found")
    return row


async def require_active_item(
    conn: asyncpg.Connection, owner: UUID, session_id: UUID, item_id: UUID,
) -> tuple[asyncpg.Record, asyncpg.Record]:
    row = await require_session(conn, owner, session_id)
    item = await read_item(conn, row)
    if row["finished_at"] or item is None or item["id"] != item_id:
        raise HTTPException(409, detail="stale_item")
    return row, item


async def require_written(
    conn: asyncpg.Connection, row: asyncpg.Record, item_id: UUID,
) -> tuple[dict[str, Any], asyncpg.Record]:
    state = json.loads(row["state"])
    if row["finished_at"] or state.get("item_id") != str(item_id):
        raise HTTPException(409, detail="stale_item")
    return state, await read_written(conn, row, state)


async def replay_snapshot(
    repo: PostgresRepository, learner: int, record_id: str | None,
) -> tuple[dict[str, Any], int]:
    if record_id is None:
        records = await training_insights(repo, learner, "errors")
        if not records["errors"]:
            raise HTTPException(409, detail="no_errors_to_review")
        record_id = records["errors"][0]["record_id"]
    try:
        source = await load_replay_source(repo, learner, record_id)
        if source.scenario_snapshot:
            snapshot = story_question(source.scenario_snapshot, source.number)
        else:
            snapshot = source.snapshot
    except ValueError as exc:
        raise HTTPException(404, detail="error_record_not_found") from exc
    return snapshot, source.number


async def journal_snapshot(
    repo: PostgresRepository, learner: int, record_id: str,
) -> tuple[int, dict[str, Any], str, tuple[bytes, ...]]:
    source = await load_original_source(repo, learner, record_id)
    snapshot = source.snapshot
    if source.scenario_snapshot:
        snapshot = story_question(source.scenario_snapshot, source.number)
        # Reuse the material cache for the same original, even for scenario questions.
        snapshot["problem_id"] = str(source.source_id)
    if source.source_type == "ordinary":
        frozen_photos = await repo._pool.fetchval(
            """SELECT d.material_pngs FROM issued_problems p
               JOIN sessions s ON s.id=p.session_id AND s.user_id=p.user_id
               JOIN users u ON u.id=p.user_id
               JOIN mini_app_daily_challenges d ON d.day=(s.state->>'challenge_day')::date
                 AND d.snapshot->>'problem_id'=p.snapshot->>'problem_id'
               WHERE u.telegram_user_id=$1 AND p.id=$2
                 AND s.mode='mini_app' AND s.state->>'mode'='challenge'""",
            learner, source.source_id,
        )
        if frozen_photos is not None:
            return source.number, snapshot, "", tuple(frozen_photos)
    context, photos = await asyncio.to_thread(
        saved_materials, source.number, json.dumps(snapshot, ensure_ascii=False), source.source_id,
    )
    return source.number, snapshot, context, photos


async def _journal_exam(
    repo: PostgresRepository, learner: int, record_id: str,
) -> dict[str, Any]:
    source, problem, position = parse_record_ref(record_id)
    task = f"{problem}:{position}" if position else str(problem)
    extra: dict[str, Any] = {}
    async with repo._pool.acquire() as conn, conn.transaction():
        owner = await owner_id(conn, learner)
        if source == "ordinary":
            saved = await conn.fetchrow(
                """SELECT s.id,s.state->'result'->'exam_outcomes' AS outcomes
                   FROM issued_problems p JOIN sessions s ON p.session_id=s.id
                   WHERE p.user_id=$1 AND s.user_id=$1 AND p.id=$2 AND s.mode='mini_app'
                   AND s.finished_at IS NOT NULL AND s.state ? 'result'""",
                owner, problem,
            )
            if saved:
                extra["session_id"] = saved["id"]
                if saved["outcomes"]:
                    for item in json.loads(saved["outcomes"]):
                        if item.get("task") == task:
                            return {**extra, "exam_outcome": item, "family_name": item["title"]}
        await project(conn, owner)
        exam = await load_progress(
            conn, owner, practice_catalog(catalog()),
            await conn.fetchval("SELECT clock_timestamp()"),
        )
        if details := exam.outcomes({task}):
            extra.update(exam_outcome=details[0], family_name=details[0]["title"])
    return extra


def router(settings: Settings, *, prefix: str = PREFIX) -> APIRouter:
    routes = APIRouter(prefix=prefix)

    @routes.get("/bootstrap")
    async def bootstrap(request: Request) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        pool = repo._pool
        insights, recent, errors = await asyncio.gather(
            training_insights(repo, learner, "numbers"),
            training_insights(repo, learner, "history"),
            training_insights(repo, learner, "errors"),
        )
        subtypes = await available_subtypes(pool) if settings.oge_part2_enabled else set()
        written = await summary(pool, learner) if settings.oge_part2_enabled else {}
        async with pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            records = await history(conn, owner)
            await try_sync_game(conn, owner)
            counts: dict[str, int] = {}
            type_progress: dict[str, dict[str, int]] = {}
            for row in insights["families"]:
                skill_id = adaptive_skill_id(row["family_id"])
                counts[skill_id] = counts.get(skill_id, 0) + row["attempts"]
                if item := TYPES_BY_FAMILY.get(row["family_id"]):
                    metrics = type_progress.setdefault(item.id, {"answered_tasks": 0, "correct": 0})
                    metrics["answered_tasks"] += row["answered_tasks"]
                    metrics["correct"] += row["correct"]
            progress = {}
            for number, family, state, _ in records:
                status = family_status(state)
                progress[family] = {
                    "number": number, "stage": status.key, "practice": status.practice,
                    "target": status.target, "attempts": counts.get(family, 0),
                }
            prefs = json.loads(await conn.fetchval(
                "SELECT preferences FROM users WHERE id=$1", owner
            ))
            now = await conn.fetchval("SELECT clock_timestamp()")
            active = await current(conn, owner)
            game = await arena(conn, owner, learner, prefs, now)
            families = practice_catalog(catalog())
            game["territories"] = [
                {"id": area, "confirmed": confirmed, "target": len(skills),
                 "earned": confirmed == len(skills) > 0}
                for area, numbers in TERRITORIES.items()
                for skills in [{adaptive_skill_id(f) for f, n in families.items() if n in numbers}]
                for confirmed in [sum(progress.get(s, {}).get("stage") == Stage.CONFIRMED
                                      for s in skills)]
            ]
            legacy_progress = {
                f: progress[skill_id] for f in families
                if (skill_id := adaptive_skill_id(f)) in progress
            }
            awards = await achievement_progress(conn, owner, game, now)
            exam = None
            if get_settings().oge_exam_progress_enabled:
                exam = await load_progress(conn, owner, families, now)
                plan = exam.plan(families, 5, f"{owner}:{periods(now)[0]}")
            else:
                plan = personal_plan(learner, owner, records, insights, now)
            return {
                "catalog": public_catalog(subtypes),
                "progress": {"families": legacy_progress, "skills": progress,
                             **({"exam": exam.public()} if exam else {}),
                             "numbers": insights["numbers"], "types": type_progress,
                             "total": insights["total"], "written": written,
                             "history": recent["history"], "errors": errors["errors"],
                             "history_total": recent["page_total"],
                             "errors_total": errors["page_total"],
                             "activity": await activity(conn, owner),
                             "exams": await exams(conn, owner)},
                "arena": game,
                "awards": awards,
                "preferences": public_preferences(prefs),
                "personal_plan": [
                    {"family_id": part.family, "number": part.number,
                     "title": (type_title(part.family) if exam
                               else title(adaptive_skill_id(part.family))),
                     "reason": part.reason}
                    for part in plan.reasons
                ],
                "active_session": (
                    await present(conn, active, prefix=prefix, exam=exam) if active else None
                ),
                "capabilities": {"written": bool(subtypes), "exam_max": 19},
            }

    @routes.get("/journal")
    async def journal(
        request: Request,
        section: Literal["history", "errors"] = "history",
        number: Annotated[int | None, Query(ge=1, le=19)] = None,
        family: Annotated[list[Annotated[str, Field(min_length=1, max_length=80)]] | None,
                          Query(max_length=100)] = None,
        story: Annotated[str | None, Query(max_length=24)] = None,
        topic: Annotated[str | None, Query(max_length=80)] = None,
        type_id: Annotated[str | None, Query(max_length=80)] = None,
        before_at: datetime | None = None,
        before_id: Annotated[str | None, Query(max_length=45)] = None,
    ) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        if (before_at is None) != (before_id is None) or (
            before_at is not None and before_at.utcoffset() is None
        ):
            raise HTTPException(422, detail="invalid_journal_cursor")
        if before_id is not None:
            try:
                parse_record_ref(before_id)
            except ValueError as exc:
                raise HTTPException(422, detail="invalid_journal_cursor") from exc
        families = tuple(family or ())
        if type_id is not None:
            content_type = TYPES_BY_ID.get(type_id)
            if content_type is None or (topic is not None and content_type.topic_id != topic):
                raise HTTPException(422, detail="invalid_journal_type")
            families = content_type.family_ids
        elif topic is not None:
            taxonomy = load_taxonomy()
            if taxonomy.topic(topic) is None:
                raise HTTPException(422, detail="invalid_journal_topic")
            skills = {skill.id: skill for skill in taxonomy.skills if skill.topic_id == topic}
            families = tuple(
                family_id for skill in skills.values() for family_id in skill.family_ids
            ) + tuple(f.id for f in taxonomy.practice_families if f.skill_id in skills)
        page = await training_insights(
            repo, learner, section, number_filter=number,
            history_families=families, history_story=story,
            history_before=(before_at, before_id) if before_at and before_id else None,
        )
        records = page[section]
        return {
            "entries": records, "total": page["page_total"],
            "next": {"before_at": records[-1]["issued_at"], "before_id": records[-1]["record_id"]}
            if page["has_more"] else None,
        }

    @routes.get("/journal/{record_id}")
    async def journal_record(request: Request, record_id: str) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        detail = await training_record_detail(repo, learner, record_id)
        if detail is None:
            raise HTTPException(404, detail="journal_record_not_found")
        try:
            number, snapshot, context, photos = await journal_snapshot(repo, learner, record_id)
        except (ValueError, KeyError, RuntimeError, TypeError, OSError):
            saved = detail.get("snapshot") or {}
            snapshot = json.loads(saved) if isinstance(saved, str) else saved
            number = int(str(detail["number"]).removeprefix("№"))
            context, photos = "", ()
        family = str(detail["family_id"])
        outcome = detail["outcome"]
        attempts = detail["attempt_records"]
        locked = bool(detail.get("solution_locked"))
        if locked and not attempts and isinstance(raw := detail.get("submitted_answer"), str):
            attempts = [{"attempt_no": 1, "raw_answer": raw, "is_correct": None}]
        accepted: dict[str, Any] = next((a for a in attempts if a["is_correct"]), {})
        can_review = outcome in {"solved", "failed", "skipped", "solution_viewed"} and not locked
        has_error = not locked and (
            outcome == "failed" or any(not attempt["is_correct"] for attempt in attempts)
        )
        material_url = f"{prefix}/journal/{record_id}/materials"
        prompt = (
            solve_presentation(number, snapshot, material_url)
            if snapshot.get("condition") and (photos or not graph_options(number, snapshot))
            else {"display_prompt": math_text(str(detail.get("condition") or ""), snapshot)}
        )
        answer = snapshot.get("correct_answer", snapshot.get("canonical_answer"))
        solution = snapshot.get("solution", snapshot.get("solution_steps")) or []
        if isinstance(solution, str):
            solution = [solution]
        return {
            "record_id": record_id, "number": number,
            "outcome": "submitted" if locked and attempts else outcome,
            "family_name": history_family_name(family, snapshot.get("family_id"),
                                               detail.get("story_code")),
            "correct_attempt_no": accepted.get("attempt_no") if not locked else None,
            "correct_used_hint": accepted.get("used_hint") if not locked else None,
            "issued_at": detail["issued_at"], "has_error": has_error, **prompt, "context": context,
            "materials": [
                {"id": key, "title": label, "url": f"{material_url}/{index}"}
                for index, (key, label) in enumerate(materials_meta(number, snapshot, len(photos)))
            ],
            "attempts": [
                {"number": attempt["attempt_no"], "answer": attempt["raw_answer"],
                 "correct": None if locked else attempt["is_correct"]}
                for attempt in attempts
            ],
            "correct_answer": math_text(str(answer), snapshot) if can_review and answer else None,
            "solution": [math_text(step, snapshot) for step in solution if isinstance(step, str)]
            if can_review else [],
            "drawing_unavailable": detail["drawing_unavailable"] and not photos,
            **(await _journal_exam(repo, learner, record_id)
               if get_settings().oge_exam_progress_enabled and not locked else {}),
        }

    @routes.get("/journal/{record_id}/materials/{index}")
    async def journal_material(request: Request, record_id: str, index: int) -> Response:
        repo, learner = repo_learner(request)
        try:
            if index < 0:
                raise IndexError
            _, _, _, photos = await journal_snapshot(repo, learner, record_id)
            return Response(photos[index], media_type="image/png",
                            headers={"Cache-Control": "private, no-store"})
        except (IndexError, ValueError, KeyError, RuntimeError, TypeError, OSError) as exc:
            raise HTTPException(404, detail="material_not_found") from exc

    @routes.get("/sessions/{session_id}")
    async def get_session(request: Request, session_id: UUID) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            row = await require_session(conn, owner, session_id)
            return await present(conn, row, prefix=prefix)

    @routes.post("/sessions")
    async def start(request: Request, payload: Start) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        data = payload.model_dump(exclude={"request_id"})
        for key in ("topic_ids", "skill_ids", "type_ids", "level"):
            if not data[key]:
                del data[key]
        if payload.mode not in {"number", "custom"} and (payload.topic_ids
                or payload.skill_ids or payload.type_ids or payload.level):
            raise HTTPException(422, detail="family_unavailable")
        if payload.mode == "written" and not settings.oge_part2_enabled:
            raise HTTPException(409, detail="written_training_available_in_bot")
        replay = (
            await replay_snapshot(repo, learner, payload.record_id)
            if payload.mode == "mistakes" else None
        )
        insights = (
            await training_insights(repo, learner, "numbers")
            if payload.mode in {"personal", "number", "custom"} else {}
        )
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            await lock_owner(conn, owner)
            reused, digest = await receipt(conn, owner, payload.request_id, "start", data)
            if reused:
                row = await require_session(conn, owner, reused)
                return await present(conn, row, prefix=prefix)
            if await current(conn, owner):
                raise HTTPException(409, detail="active_session_exists")
            if payload.mode == "written":
                bank = Part2Training(repo._pool, bot_id=repo.bot_id)
                state = await new_state(bank, conn, learner, data, settings)
            else:
                if replay:
                    plan = [["replay"]]
                    scope = {"replay": replay[0], "replay_number": replay[1]}
                else:
                    plan, scope = await build_plan(conn, owner, learner, data, insights)
                state = {"mode": payload.mode, "plan": plan, "position": 0, **scope}
            row = await conn.fetchrow(
                """INSERT INTO sessions(user_id,mode,state) VALUES($1,'mini_app',$2) RETURNING *""",
                owner, json.dumps(state, ensure_ascii=False),
            )
            if payload.mode != "written":
                await issue(conn, row, state)
            await remember(conn, owner, payload.request_id, "start", digest, row["id"])
            return await present(conn, await require_session(conn, owner, row["id"]), prefix=prefix)

    @routes.put("/sessions/{session_id}/draft")
    async def draft(request: Request, session_id: UUID, payload: Draft) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            await lock_owner(conn, owner)
            row = await require_session(conn, owner, session_id)
            state = json.loads(row["state"])
            if state["mode"] == "written":
                _, work = await require_written(conn, row, payload.item_id)
                if work["closed"] or work["solution_viewed_at"]:
                    raise HTTPException(409, detail="item_already_completed")
            else:
                row, item = await require_active_item(conn, owner, session_id, payload.item_id)
                if item["outcome"] != "issued" or str(item["id"]) in state.get("exam_entries", {}):
                    raise HTTPException(409, detail="item_already_completed")
                if payload.attempt is not None and payload.attempt != item["attempts"]:
                    raise HTTPException(409, detail="stale_attempt")
                if len(payload.answer) > MAX_ANSWER:
                    raise HTTPException(422, detail="draft_too_long")
            if "\x00" in payload.answer:
                raise HTTPException(422, detail="invalid_draft")
            if payload.revision > state.get("draft_revision", 0):
                state.update(draft=payload.answer, draft_revision=payload.revision)
                row = await conn.fetchrow(
                    "UPDATE sessions SET state=$2 WHERE id=$1 RETURNING *",
                    session_id, json.dumps(state, ensure_ascii=False),
                )
            return await present(conn, row, prefix=prefix)

    async def act(
        request: Request, session_id: UUID, payload: Action, action: str,
    ) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        data = {"session_id": session_id, **payload.model_dump(exclude={"request_id"})}
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            await lock_owner(conn, owner)
            reused, digest = await receipt(conn, owner, payload.request_id, action, data)
            if not reused:
                row = await require_session(conn, owner, session_id)
                if json.loads(row["state"])["mode"] == "written":
                    state, work = await require_written(conn, row, payload.item_id)
                    await act_written(conn, row, state, work, action)
                else:
                    row, item = await require_active_item(conn, owner, session_id, payload.item_id)
                    await apply_action(conn, row, item, action, data)
                await remember(conn, owner, payload.request_id, action, digest, session_id)
            row = await require_session(conn, owner, session_id)
            return await present(conn, row, prefix=prefix)

    @routes.post("/sessions/{session_id}/answer")
    async def answer(request: Request, session_id: UUID, payload: Answer) -> dict[str, Any]:
        return await act(request, session_id, payload, "answer")

    @routes.post("/sessions/{session_id}/written-check")
    async def written_check(
        request: Request, session_id: UUID, item_id: UUID, revision: Annotated[int, Field(ge=1)],
    ) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        if not settings.oge_part2_enabled:
            raise HTTPException(409, detail="written_training_available_in_bot")
        async with repo._pool.acquire() as conn:
            owner = await owner_id(conn, learner)
            row = await require_session(conn, owner, session_id)
            state, _ = await require_written(conn, row, item_id)
        await grade(
            Part2Training(repo._pool, bot_id=repo.bot_id), settings, learner,
            state["issue"], revision, request,
        )
        async with repo._pool.acquire() as conn:
            row = await require_session(conn, owner, session_id)
            return await present(conn, row, prefix=prefix)

    @routes.post("/sessions/{session_id}/{action}")
    async def action_endpoint(
        request: Request, session_id: UUID, payload: Action,
        action: Literal["next", "hint", "skip", "solution", "abandon"],
    ) -> dict[str, Any]:
        return await act(request, session_id, payload, action)

    @routes.get("/sessions/{session_id}/items/{item_id}/materials/{index}")
    async def material(
        request: Request, session_id: UUID, item_id: UUID, index: int,
    ) -> Response:
        repo, learner = repo_learner(request)
        row = await repo._pool.fetchrow(
            """SELECT p.snapshot,p.user_id,d.material_pngs
               FROM issued_problems p JOIN users u ON u.id=p.user_id
               JOIN sessions s ON s.id=p.session_id AND s.user_id=p.user_id
               LEFT JOIN mini_app_daily_challenges d
                 ON s.state->>'mode'='challenge' AND d.day=(s.state->>'challenge_day')::date
                 AND d.snapshot->>'problem_id'=p.snapshot->>'problem_id'
               WHERE u.telegram_user_id=$1 AND s.id=$2 AND p.id=$3 AND s.mode='mini_app'""",
            learner, session_id, item_id,
        )
        if index < 0:
            raise HTTPException(404, detail="material_not_found")
        if not row:
            async with repo._pool.acquire() as conn:
                owner = await owner_id(conn, learner)
                session = await require_session(conn, owner, session_id)
                state = json.loads(session["state"])
                if state["mode"] != "written" or state["item_id"] != str(item_id):
                    raise HTTPException(404, detail="material_not_found")
                work = await read_written(conn, session, state)
            try:
                return Response(await written_material(work, index), media_type="image/png")
            except (IndexError, ValueError, RuntimeError, KeyError, OSError) as exc:
                raise HTTPException(404, detail="material_not_found") from exc
        snapshot = json.loads(row["snapshot"])
        try:
            photos = row["material_pngs"]
            if photos is None:
                number = _number_from_snapshot(snapshot)
                _, photos = await asyncio.to_thread(
                    saved_materials, number, row["snapshot"], row["user_id"],
                )
            return Response(photos[index], media_type="image/png")
        except (IndexError, ValueError, RuntimeError, KeyError, OSError) as exc:
            raise HTTPException(404, detail="material_not_found") from exc

    @routes.put("/league/membership")
    async def membership(request: Request, payload: Membership) -> dict[str, bool]:
        repo, learner = repo_learner(request)
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            await league_lock(conn)
            now = await conn.fetchval("SELECT clock_timestamp()")
            if payload.ends_on != periods(now)[2].date() + timedelta(days=7):
                raise HTTPException(409, detail="league_week_changed")
            if payload.participate:
                await join(conn, owner, learner, now)
            else:
                await withdraw(conn, owner, now)
        return {"saved": True}

    @routes.post("/awards/seen")
    async def seen(request: Request, payload: SeenAwards) -> dict[str, bool]:
        repo, learner = repo_learner(request)
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            now = await conn.fetchval("SELECT clock_timestamp()")
            await mark_seen(conn, owner, payload.ids, now)
        return {"saved": True}

    @routes.put("/preferences")
    async def save_preferences(request: Request, payload: Preferences) -> dict[str, Any]:
        repo, learner = repo_learner(request)
        data = {
            f"mini_app_{key}": val for key, val in
            payload.model_dump(exclude_none=True, exclude={"daily_goal"}).items()
        }
        if payload.alias is not None:
            alias = payload.alias.strip()
            if any(not (char.isalnum() or char in " _-") for char in alias):
                raise HTTPException(422, detail="invalid_alias")
            data["mini_app_alias"] = alias
        if payload.daily_goal is not None:
            data["mini_app_goal"] = payload.daily_goal
        async with repo._pool.acquire() as conn, conn.transaction():
            owner = await owner_id(conn, learner)
            await lock_owner(conn, owner)
            if payload.favorites is not None and payload.favorites:
                earned = await conn.fetchval(
                    """SELECT count(*) FROM mini_app_awards
                       WHERE owner=$1 AND award_id=ANY($2::text[])""", owner, payload.favorites,
                )
                if earned != len(payload.favorites):
                    raise HTTPException(422, detail="unearned_favorite")
            prefs = await conn.fetchval(
                "UPDATE users SET preferences=preferences || $2 WHERE id=$1 RETURNING preferences",
                owner, json.dumps(data),
            )
        return {"saved": True, "preferences": public_preferences(json.loads(prefs))}

    return routes
