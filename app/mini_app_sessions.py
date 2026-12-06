"""Transactions for the Mini App, writing to the bot's training archive."""

import asyncio
import json
import secrets
from datetime import date, datetime
from hashlib import sha256
from random import Random
from typing import Any, cast
from uuid import UUID, uuid4

import asyncpg
from fastapi import HTTPException

from app.adaptive.engine import CURRENT
from app.adaptive.mixed_rotation import preview_plan
from app.adaptive.planner import PlanResult
from app.adaptive.skills import title
from app.adaptive.store import restore, sync
from app.bot.adaptive import _select, catalog
from app.bot.mixed_training import _is_correct
from app.bot.task_view import answer_instruction
from app.mini_app_economy import award, periods
from app.mini_app_league import deposit, league_lock
from app.mini_app_math import (
    STORIES,
    input_spec,
    make_scene,
    materials_meta,
    ordinary_question,
    prompt_text,
    saved_materials,
    story_question,
)
from app.mini_app_written import present_written, read_written

SCORED_MODES = {"exam", "challenge"}
SESSION_ROW = """SELECT * FROM sessions WHERE user_id=$1 AND id=$2 AND mode='mini_app'"""


async def owner_id(conn: asyncpg.Connection, learner: int) -> UUID:
    await conn.execute(
        "INSERT INTO users(telegram_user_id) VALUES($1) ON CONFLICT DO NOTHING", learner
    )
    owner: UUID = await conn.fetchval("SELECT id FROM users WHERE telegram_user_id=$1", learner)
    return owner


async def lock_owner(conn: asyncpg.Connection, owner: UUID) -> None:
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 352))", str(owner))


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
    excluded: list[str] | None = None,
) -> PlanResult:
    day, *_ = periods(now)
    return _select(
        "personal", learner, records, insights, size=size, seed=f"{owner}:{day}",
        number=number, excluded=excluded, as_of=now,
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
           EXISTS(SELECT FROM mini_app_xp WHERE source=p.id AND independent) AS independent
           FROM issued_problems p WHERE p.user_id=$1 AND p.id=$2 AND p.session_id=$3""",
        session["user_id"], session["active_problem_id"], session["id"],
    )


async def present(conn: asyncpg.Connection, row: asyncpg.Record) -> dict[str, Any]:
    state = json.loads(row["state"])
    status = state.get("status", "active")
    mode = state["mode"]
    item: dict[str, Any] | None
    if mode == "written":
        item = present_written(row, state, await read_written(conn, row, state))
    else:
        ordinary = await read_item(conn, row)
        item = present_item(row, state, ordinary) if ordinary else None
    result = state.get("result")
    story = state.get("story")
    return {
        "id": row["id"], "mode": mode, "status": status, "position": state["position"] + 1,
        "count": len(state["plan"]), "result": result,
        "story": {"id": story, "title": STORIES[story]} if story in STORIES else None,
        "item": item,
    }


def present_item(
    row: asyncpg.Record, state: dict[str, Any], item: asyncpg.Record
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
    materials = [
        {"kind": "image", "id": material_id, "title": label,
         "url": f"/api/mini-app/v1/sessions/{row['id']}/items/{item_id}/materials/{index}"}
        for index, (material_id, label) in enumerate(
            state.get("materials") or materials_meta(number, snapshot, state["material_count"])
        )
    ]
    hints = snapshot.get("hints") or []
    hint_count = item["hints_used"]
    instruction = (
        "Введите ответ." if number not in {7, 11, 13, 19}
        else answer_instruction(number, snapshot)
    )
    return {
        "id": item_id, "number": number, "family_id": item["family_id"],
        "title": title(item["family_id"]), "prompt": prompt_text(number, snapshot),
        "context": state.get("context", ""), "materials": materials,
        "instruction": instruction, **input_spec(number, snapshot), "attempts": attempts,
        "hints_used": hint_count, "has_hint": not scored and hint_count < len(hints),
        "hint": hints[hint_count - 1] if hint_count and not scored else None,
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
    number = data["number"]
    story = data["scenario_id"]
    if mode == "number" and number not in range(1, 20):
        raise HTTPException(422, detail="invalid_practice_number")
    if any(f not in available or number and available[f] != number
           or story and not f.startswith(f"{story}-") for f in requested):
        raise HTTPException(422, detail="family_unavailable")
    eligible = [
        family for family, n in available.items()
        if (number is None or n == number)
        and (story is None or family.startswith(f"{story}-"))
        and (not requested or family in requested)
    ]
    if not eligible or mode == "custom" and not requested:
        raise HTTPException(422, detail="family_unavailable")
    if mode == "mixed":
        rotation = {"seed": str(seed)}
        selected = preview_plan({f: available[f] for f in eligible}, rotation, count)
    elif mode in {"number", "custom"} and requested:
        selected = [requested[i % len(requested)] for i in range(count)]
    else:
        values = await history(conn, owner)
        excluded = list(set(available) - set(eligible))
        if mode == "personal":
            now = await conn.fetchval("SELECT clock_timestamp()")
            selection = personal_plan(
                learner, owner, values, insights, now, number=number, size=count,
                excluded=excluded,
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
        plan.append([family] if requested else [family, *backups])
    return plan, scope


async def daily_problem(conn: asyncpg.Connection, day: date) -> dict[str, Any]:
    existing = await conn.fetchval(
        "SELECT snapshot FROM mini_app_daily_challenges WHERE day=$1", day
    )
    if existing is None:
        await conn.execute("SELECT pg_advisory_xact_lock(353, $1)", day.toordinal())
        existing = await conn.fetchval(
            "SELECT snapshot FROM mini_app_daily_challenges WHERE day=$1", day
        )
        if existing is None:
            eligible = sorted(f for f, n in catalog().items() if n in {6, 8, 9, 10, 12, 14})
            Random(day.isoformat()).shuffle(eligible)
            for family in eligible[:6]:
                snapshot = await asyncio.to_thread(ordinary_question, family, [])
                if snapshot:
                    await conn.execute(
                        "INSERT INTO mini_app_daily_challenges VALUES ($1,$2)",
                        day, json.dumps(snapshot, ensure_ascii=False),
                    )
                    return snapshot
            raise HTTPException(503, detail="challenge_unavailable")
    return cast(dict[str, Any], json.loads(existing))


async def issue(
    conn: asyncpg.Connection, session: asyncpg.Record, state: dict[str, Any],
) -> None:
    owner = session["user_id"]
    candidates = state["plan"][state["position"]]
    snapshot = None
    number = 0
    context = ""
    photos: tuple[bytes, ...] = ()
    for family in candidates[:8]:
        try:
            if family == "challenge":
                snapshot = await daily_problem(conn, date.fromisoformat(state["challenge_day"]))
                number = catalog()[snapshot["family_id"]]
            elif family.startswith("story:"):
                number = int(family.split(":")[1])
                snapshot = story_question(state["scene"], number)
            elif family == "replay":
                snapshot = state["replay"]
                number = state["replay_number"]
            else:
                number = catalog()[family]
                await project(conn, owner)
                recent = await conn.fetch(
                    """SELECT variant FROM (
                       SELECT fingerprint AS variant,issued_at AS occurred FROM issued_problems
                       WHERE user_id=$1 AND (family_id=$2 OR $3=19 AND family_id LIKE 'OGE19-%')
                       UNION ALL
                       SELECT variant,occurred FROM adaptive_evidence
                       WHERE owner=$1 AND outcome='issued' AND (skill=$2 OR $3=19 AND number=19)
                       ) history WHERE variant<>'' GROUP BY variant
                       ORDER BY max(occurred),variant""",
                    owner, family, number,
                )
                snapshot = await asyncio.to_thread(
                    ordinary_question, family, [r["variant"] for r in recent]
                )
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
    baseline = state.setdefault("baseline", {})
    if family not in baseline:
        await project(conn, owner)
        previous = await conn.fetchval(
            "SELECT state FROM adaptive_skills WHERE owner=$1 AND skill=$2", owner, family,
        )
        baseline[family] = restore(previous).stage if previous else "unchecked"
    await conn.execute(
        """INSERT INTO issued_problems
           (id,user_id,session_id,family_id,generator_version,seed,fingerprint,snapshot)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8)""",
        problem_id, owner, session["id"], snapshot["family_id"], snapshot["generator_version"],
        snapshot.get("seed", snapshot.get("scenario_seed")), snapshot["fingerprint"], serialized,
    )
    for key in ("draft", "draft_revision"):
        state.pop(key, None)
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
           )) AS independent,
           coalesce(sum(x.points),0) AS xp
           FROM issued_problems p LEFT JOIN mini_app_xp x ON x.source=p.id
           WHERE p.session_id=$1""",
        row["id"],
    )
    state["result"] = dict(total)
    if state.get("baseline"):
        changed = await conn.fetch(
            """SELECT skill,state FROM adaptive_skills WHERE owner=$1 AND skill=ANY($2::text[])""",
            owner, list(state["baseline"]),
        )
        state["result"]["learning_changes"] = [
            {"family_id": value["skill"], "title": title(value["skill"]),
             "before": state["baseline"][value["skill"]], "after": latest.stage,
             "practice": latest.practice}
            for value in changed for latest in [restore(value["state"])]
            if latest.stage != state["baseline"][value["skill"]]
        ]
    state["status"] = "abandoned" if abandoned else "completed"
    if state["mode"] == "exam" and not abandoned:
        state["result"].update(exam_score=total["correct"], exam_max=len(state["plan"]))
    await conn.execute(
        "UPDATE sessions SET state=$2,finished_at=clock_timestamp() WHERE id=$1",
        row["id"], json.dumps(state, ensure_ascii=False),
    )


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
    if correct and mode not in {*SCORED_MODES, "mistakes"}:
        await project(conn, row["user_id"])
        learner, ranked = await conn.fetchrow(
            """SELECT telegram_user_id,preferences->>'mini_app_ranked'='true'
               FROM users WHERE id=$1""", row["user_id"],
        )
        if ranked:
            await league_lock(conn)
            now = await conn.fetchval("SELECT clock_timestamp()")
        points = await award(conn, row["user_id"], item, attempt, now)
        if ranked and points:
            _, _, week_start, _ = periods(now)
            await deposit(conn, row["user_id"], learner, week_start.date(), points)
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
