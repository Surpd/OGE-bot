"""Transport for the shared, revisioned №20–25 written-work archive."""

import asyncio
import json
from typing import Any
from uuid import uuid4

import asyncpg
from fastapi import HTTPException, Request
from PIL import Image, UnidentifiedImageError

from app.bot.part2 import image_bytes
from app.bot.part2_check import grade_saved_work
from app.config import Settings
from app.part2_grading import available, clean_photo
from app.persistence.part2_grades import reserve
from app.persistence.part2_training import Part2Training

PHOTO_LIMIT = 4_000_000
WRITTEN_NOTE_LIMIT = 6000


async def available_subtypes(pool: asyncpg.Pool) -> set[str]:
    records = await pool.fetch(
        """SELECT DISTINCT c.subtype_id FROM part2_versions v
           JOIN part2_cards c USING(task_id) WHERE v.available"""
    )
    return {row["subtype_id"] for row in records}


async def new_state(
    bank: Part2Training, conn: asyncpg.Connection, learner: int, data: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    number = data["number"]
    families = data["family_ids"]
    if number not in range(20, 26) or len(families) > 1 or data["count"] not in (None, 1):
        raise HTTPException(422, detail="select_one_written_type")
    await conn.execute("SELECT pg_advisory_xact_lock($1)", learner)
    active = await conn.fetchrow(
        """SELECT id,number,subtype_id FROM part2_issues WHERE owner=$1 AND NOT closed
           ORDER BY touched_at DESC,id DESC LIMIT 1""", learner,
    )
    if active:
        if active["number"] != number or families and active["subtype_id"] != families[0]:
            raise HTTPException(409, detail="resume_current_written_work")
        issue = active["id"]
    else:
        issue = await bank.open(learner, number, (families or [None])[0], connection=conn)
    if issue is None:
        raise HTTPException(409, detail="verified_variant_unavailable")
    return {
        "mode": "written", "position": 0, "plan": [[]], "item_id": str(uuid4()),
        "issue": issue, "allow_photo": available(settings),
    }


async def read_written(
    conn: asyncpg.Connection, row: asyncpg.Record, state: dict[str, Any],
) -> asyncpg.Record:
    record = await conn.fetchrow(
        """SELECT i.*, v.payload, s.title, g.status AS grade_status, scored.score,
                  g.result AS grade, g.failure_reason
           FROM users u JOIN part2_issues i ON i.owner=u.telegram_user_id
           JOIN part2_versions v ON v.task_id=i.task_id AND v.version=i.version
           JOIN part2_subtypes s ON s.subtype_id=i.subtype_id
           LEFT JOIN LATERAL (
               SELECT status,result,failure_reason FROM part2_grades
               WHERE issue_id=i.id ORDER BY revision DESC LIMIT 1
           ) g ON true
           LEFT JOIN LATERAL (
               SELECT score FROM part2_grades WHERE issue_id=i.id AND score IS NOT NULL
               ORDER BY revision DESC LIMIT 1
           ) scored ON true
           WHERE u.id=$1 AND i.id=$2""",
        row["user_id"], state["issue"],
    )
    if record is None:
        raise HTTPException(404, detail="written_work_not_found")
    return record


def present_written(
    row: asyncpg.Record, state: dict[str, Any], work: asyncpg.Record, *, prefix: str,
) -> dict[str, Any]:
    card = json.loads(work["payload"])
    result = json.loads(work["grade"]) if work["grade"] else {}
    material_roles = {"condition"}
    feedback = None
    outcome = "issued"
    if work["solution_viewed_at"]:
        material_roles.add("solution")
        outcome = "solution_viewed"
        feedback = {"answer": card["answer_or_claim"], "solution": card["solution_steps"]}
    elif work["skipped_at"]:
        outcome = "skipped"
    if result.get("feedback"):
        feedback = {**(feedback or {}), "explanation": result["feedback"]}
    materials = [
        {"kind": "image", "id": str(index),
         "title": "Чертёж к условию" if visual["role"] == "condition" else "Рисунок к разбору",
         "url": f"{prefix}/sessions/{row['id']}/items/{state['item_id']}/materials/{index}"}
        for index, visual in enumerate(card["visuals"]) if visual["role"] in material_roles
    ]
    return {
        "id": state["item_id"], "number": work["number"], "family_id": work["subtype_id"],
        "title": work["title"], "prompt": card["statement"], "materials": materials,
        "instruction": (
            "Запишите решение и приложите одно фото."
            if state["allow_photo"] and outcome == "issued" else "Сверьте решение с разбором."
        ),
        "input": "written",
        "attempts": 0, "hints_used": work["hints"], "outcome": outcome,
        "has_hint": outcome == "issued" and work["hints"] < min(2, len(card["hints"])),
        "hint": card["hints"][work["hints"] - 1] if work["hints"] else None,
        "feedback": feedback, "draft": state.get("draft", ""),
        "draft_revision": state.get("draft_revision", 0),
        "written": {"allow_photo": state["allow_photo"] and outcome == "issued",
                    "score": work["score"], "max_score": 2, "status": work["grade_status"],
                    "revision": work["revision"],
                    "notice": work["failure_reason"] or (
                        None if state["allow_photo"] else "Автопроверка фото сейчас недоступна."
                    )},
    }


async def load_photo(request: Request) -> bytes:
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > PHOTO_LIMIT:
            raise HTTPException(413, detail="written_photo_too_large")
        raw.extend(chunk)
    try:
        return await asyncio.to_thread(clean_photo, bytes(raw))
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, detail="invalid_written_photo") from exc


async def grade(
    bank: Part2Training, settings: Settings, learner: int, issue: int, revision: int,
    request: Request,
) -> None:
    if not available(settings):
        raise HTTPException(503, detail="written_grading_unavailable")
    row = await bank.current(learner, issue)
    if row is None:
        raise HTTPException(409, detail="written_work_closed")
    if revision < row["revision"]:
        if await bank.pool.fetchval(
            "SELECT EXISTS(SELECT FROM part2_grades WHERE issue_id=$1 AND revision=$2)",
            issue, revision,
        ):
            return
        raise HTTPException(409, detail="stale_written_revision")
    if revision != row["revision"]:
        raise HTTPException(409, detail="stale_written_revision")
    photo = await load_photo(request)
    notice, _ = await reserve(bank.pool, settings, learner, issue, revision, web_photo=True)
    if notice:
        if await bank.pool.fetchval(
            "SELECT EXISTS(SELECT FROM part2_grades WHERE issue_id=$1 AND revision=$2)",
            issue, revision,
        ):
            return
        raise HTTPException(409, detail=notice)

    async def photo_content() -> list[bytes]:
        return [photo]

    await grade_saved_work(bank, settings, row, photo_content)


async def written_material(work: asyncpg.Record, index: int) -> bytes:
    visual = json.loads(work["payload"])["visuals"][index]
    if visual["role"] != "condition" and (
        visual["role"] != "solution" or work["solution_viewed_at"] is None
    ):
        raise ValueError("Material unavailable")
    return await asyncio.to_thread(image_bytes, visual)


async def act_written(
    conn: asyncpg.Connection, row: asyncpg.Record, state: dict[str, Any],
    work: asyncpg.Record, action: str,
) -> None:
    await conn.execute("SELECT pg_advisory_xact_lock($1)", work["owner"])
    # Grading and Telegram can transition this issue while a Mini App view is open.
    work = await read_written(conn, row, state)
    if work["closed"] and action in {"next", "skip", "abandon"}:
        action = "abandon" if work["skipped_at"] else "next"
    elif work["closed"] or work["grade_status"] == "pending":
        raise HTTPException(409, detail="written_work_unavailable")
    if action == "solution":
        await conn.execute(
            """UPDATE part2_issues SET solution_viewed_at=coalesce(solution_viewed_at,now())
               WHERE id=$1""", work["id"],
        )
    elif action == "hint":
        if work["solution_viewed_at"] or work["hints"] >= 2:
            raise HTTPException(409, detail="hint_unavailable")
        await conn.execute("UPDATE part2_issues SET hints=hints+1 WHERE id=$1", work["id"])
    elif action in {"next", "skip", "abandon"}:
        skipped = action != "next"
        if not skipped and work["score"] is None and not work["solution_viewed_at"]:
            raise HTTPException(409, detail="answer_or_skip_first")
        await conn.execute(
            """UPDATE part2_issues SET closed=true,skipped_at=CASE WHEN $2
               THEN coalesce(skipped_at,now()) ELSE skipped_at END WHERE id=$1 AND NOT closed""",
            work["id"], skipped,
        )
        state["status"] = "abandoned" if skipped else "completed"
        state["result"] = {
            "total": 1, "correct": 0, "independent": 0, "xp": 0,
            "written_score": work["score"], "written_max": 2,
        }
        await conn.execute(
            "UPDATE sessions SET state=$2,finished_at=clock_timestamp() WHERE id=$1",
            row["id"], json.dumps(state, ensure_ascii=False),
        )
    else:
        raise HTTPException(409, detail="written_photo_required")
