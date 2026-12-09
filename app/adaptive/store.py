"""Owner-scoped incremental projection and controlled rebuild from the training archive."""

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from app.adaptive.engine import CURRENT, Evidence, State, apply, apply_written
from app.adaptive.skills import adaptive_skill_id
from app.adaptive.sources import item


def restore(raw: str) -> State:
    data = json.loads(raw)
    data["errors"] = tuple(tuple(e) for e in data.get("errors", ()))
    # State JSON is a rebuildable projection. Missing fields from prior policy
    # versions intentionally retain conservative defaults.
    allowed = State.__dataclass_fields__
    data = {key: value for key, value in data.items() if key in allowed}
    return State(**data)


_ARCHIVE = """
SELECT user_id owner,'ordinary' source,id::text task FROM issued_problems
UNION ALL SELECT s.user_id,'mixed',p.id::text FROM mixed_training_problems p
 JOIN mixed_training_sessions s ON s.id=p.session_id
UNION ALL SELECT s.user_id,'scenario',s.id::text||':'||p.position FROM oge15_question_progress p
 JOIN oge15_sessions s ON s.id=p.session_id WHERE p.status<>'pending'
UNION ALL SELECT u.id,'written',i.id::text FROM part2_issues i
 JOIN users u ON u.telegram_user_id=i.owner
UNION ALL SELECT user_id,'replay',id::text FROM training_error_replays
"""


async def sync(
    conn: asyncpg.Connection, owner: UUID, *, rebuild: bool = False
) -> list[tuple[str, str]]:
    # Readers serialize per learner; writes to source rows never acquire this lock.
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,294))", str(owner))
    # A policy rebuild must not erase genuine historical achievements.
    await conn.execute(
        """INSERT INTO adaptive_past_milestones
        SELECT owner,source,task,ordinal,policy,skill,reason,occurred
        FROM adaptive_evidence WHERE owner=$1 AND policy IS NOT NULL AND policy<>$2
        AND reason IN ('gap_opened','gap_closed','gap_reopened','skill_confirmed')
        ON CONFLICT DO NOTHING""",
        owner,
        CURRENT.version,
    )
    if rebuild:
        await conn.execute(
            """DELETE FROM adaptive_session_deltas d USING adaptive_sessions s
            WHERE d.session_id=s.id AND s.owner=$1""", owner
        )
        for table in ("adaptive_evidence", "adaptive_skills"):
            await conn.execute(f"DELETE FROM {table} WHERE owner=$1", owner)
        await conn.execute(
            "INSERT INTO adaptive_dirty SELECT * FROM ("
            + _ARCHIVE
            + ") a WHERE owner=$1 ON CONFLICT DO NOTHING",
            owner,
        )
    touched: dict[str, datetime] = {}
    if not rebuild:
        legacy_13 = False
        for old in await conn.fetch(
            "SELECT skill,number,latest FROM adaptive_skills WHERE owner=$1 AND policy<>$2",
            owner,
            CURRENT.version,
        ):
            previous = old["skill"]
            legacy_13 |= old["number"] == 13
            skill = adaptive_skill_id(previous)
            if skill != previous:
                await conn.execute(
                    "UPDATE adaptive_evidence SET skill=$3 WHERE owner=$1 AND skill=$2",
                    owner, previous, skill,
                )
                await conn.execute(
                    "DELETE FROM adaptive_skills WHERE owner=$1 AND skill=$2", owner, previous,
                )
                await conn.execute(
                    """DELETE FROM adaptive_session_deltas d USING adaptive_sessions s
                    WHERE d.session_id=s.id AND s.owner=$1 AND d.skill=$2""", owner, previous,
                )
            touched[skill] = min(touched.get(skill, old["latest"]), old["latest"])
        if legacy_13:
            await conn.execute(
                """INSERT INTO adaptive_dirty
                   SELECT DISTINCT owner,
                     CASE WHEN source='personal' THEN 'ordinary' ELSE source END, task
                   FROM adaptive_evidence WHERE owner=$1 AND number=13
                   AND source IN ('ordinary','personal','mixed')
                   ON CONFLICT DO NOTHING""",
                owner,
            )
    dirty = await conn.fetch(
        "DELETE FROM adaptive_dirty WHERE owner=$1 RETURNING source,task", owner
    )
    for key in dirty:
        result = await item(conn, owner, key["source"], key["task"])
        if result is None:
            continue
        skill = adaptive_skill_id(result.skill)
        for f in result.facts:
            added = await conn.fetchval(
                """INSERT INTO adaptive_evidence(owner,skill,number,source,task,ordinal,
                   variant,occurred,outcome,assisted,attempt,score,grade_status,used_hint,solution_before)
                   VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)
                   ON CONFLICT(owner,source,task,ordinal) DO UPDATE SET
                   variant=excluded.variant,reason=NULL,stage_after=NULL
                   WHERE adaptive_evidence.variant IS DISTINCT FROM excluded.variant
                   RETURNING true""",
                owner,
                skill,
                result.number,
                result.source,
                result.task,
                f.ordinal,
                result.learning_variant or result.variant,
                f.at,
                f.outcome,
                f.assisted,
                f.attempt,
                f.score,
                f.grade_status,
                f.used_hint,
                f.solution_before,
            )
            if added:
                touched[skill] = min(touched.get(skill, f.at), f.at)
    milestones = []
    for skill, earliest in touched.items():
        milestones.extend(await _project(conn, owner, skill, earliest))
    return milestones


async def _project(
    conn: asyncpg.Connection, owner: UUID, skill: str, earliest: datetime
) -> list[tuple[str, str]]:
    saved = await conn.fetchrow(
        "SELECT * FROM adaptive_skills WHERE owner=$1 AND skill=$2", owner, skill
    )
    incremental = saved and saved["policy"] == CURRENT.version and earliest > saved["latest"]
    after = saved["latest"] if incremental else None
    state = restore(saved["state"]) if incremental else State()
    rows = await conn.fetch(
        """SELECT e.*, issued.occurred AS issued_at,
           EXISTS(SELECT FROM issued_problems p JOIN sessions s ON s.id=p.session_id
                  WHERE p.user_id=e.owner AND s.mode='mini_app'
                  AND p.id=CASE WHEN e.source='ordinary' THEN e.task::uuid END) AS mini_app,
           NOT EXISTS(SELECT FROM adaptive_evidence prev
           WHERE prev.owner=e.owner
           AND (prev.skill=e.skill OR e.number=19 AND prev.number=19)
           AND prev.variant=e.variant AND prev.outcome='issued'
           AND (prev.source,prev.task)<>(e.source,e.task)
           AND (prev.source,prev.task)<>(e.source,e.task)
           AND prev.occurred<=issued.occurred)
           AND issued.task IS NOT NULL
           AND NOT (e.source='personal' AND EXISTS(
               SELECT FROM adaptive_slots sl
               WHERE sl.problem=CASE WHEN e.source='personal' THEN e.task::uuid END
               AND sl.selection='repeat')) AS fresh
           FROM adaptive_evidence e LEFT JOIN adaptive_evidence issued
           ON (issued.owner,issued.source,issued.task,issued.ordinal)=(e.owner,e.source,e.task,0)
           WHERE e.owner=$1 AND e.skill=$2 AND ($3::timestamptz IS NULL OR e.occurred>$3)
           ORDER BY e.occurred,e.source,e.task,e.ordinal""",
        owner,
        skill,
        after,
    )
    if saved and not incremental:
        # A backfilled event can make an old transition disappear entirely.
        await conn.execute(
            """DELETE FROM adaptive_session_deltas d USING adaptive_sessions s
            WHERE d.session_id=s.id AND s.owner=$1 AND d.skill=$2""", owner, skill
        )
    milestones = []
    updates = []
    for row in rows:
        before = state
        evidence = Evidence(
            row["source"] + ":" + row["task"],
            row["variant"],
            row["occurred"].timestamp(),
            (
                "ambiguous"
                if skill == adaptive_skill_id("OGE19-MIXED") and row["outcome"] == "wrong"
                else "ungraded"
                if skill == adaptive_skill_id("OGE19-MIXED") and row["outcome"] == "correct"
                else row["outcome"]
            ),
            row["attempt"],
            row["assisted"],
            row["fresh"],
            row["issued_at"].timestamp() if row["issued_at"] else None,
        )
        state, reason = (apply_written if row["number"] >= 20 else apply)(state, evidence)
        if reason and row["policy"] is None and row["source"] != "personal":
            milestones.append((skill, reason))
        before_compact = {
            key: getattr(before, key) for key in ("stage", "practice", "opened", "closed")
        }
        after_compact = {
            key: getattr(state, key) for key in ("stage", "practice", "opened", "closed")
        }
        if row["source"] == "personal" and (
            before_compact != after_compact or reason == "independent_review"
        ):
            await conn.execute(
                """INSERT INTO adaptive_session_deltas(session_id,position,ordinal,skill,
                before_state,after_state,reason)
                SELECT sl.session_id,sl.position,$2,$3,$4,$5,$6
                FROM adaptive_slots sl WHERE sl.problem=$1::uuid
                ON CONFLICT(session_id,position,ordinal) DO UPDATE SET
                before_state=excluded.before_state,after_state=excluded.after_state,
                reason=excluded.reason""",
                row["task"], row["ordinal"], skill, json.dumps(before_compact),
                json.dumps(after_compact), reason or "progress_changed",
            )
        delta = None
        if row["mini_app"] and (before_compact != after_compact or reason):
            delta = json.dumps({"before": before_compact, "after": after_compact})
        updates.append(
            (
                owner,
                row["source"],
                row["task"],
                row["ordinal"],
                reason,
                state.stage,
                CURRENT.version,
                delta,
            )
        )
    await conn.executemany(
        """UPDATE adaptive_evidence SET reason=$5,stage_after=$6,policy=$7,mini_app_delta=$8
        WHERE owner=$1 AND source=$2 AND task=$3 AND ordinal=$4""",
        updates,
    )
    await conn.execute(
        """INSERT INTO adaptive_skills(owner,skill,number,state,latest,policy)
        VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT(owner,skill) DO UPDATE SET
        state=excluded.state,latest=excluded.latest,policy=excluded.policy""",
        owner,
        skill,
        rows[-1]["number"],
        json.dumps(asdict(state)),
        rows[-1]["occurred"],
        CURRENT.version,
    )

    return milestones


async def overview(repository: Any, learner: int) -> list[tuple[int, str, State, datetime]]:
    pool = getattr(repository, "_pool", None)
    if pool is None:
        return []
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            """SELECT id,EXISTS(SELECT FROM adaptive_dirty d WHERE d.owner=u.id)
            OR EXISTS(SELECT FROM adaptive_skills s WHERE s.owner=u.id AND policy<>$2) pending
            FROM users u WHERE u.telegram_user_id=$1""",
            learner,
            CURRENT.version,
        )
        if not row:
            return []
        if row["pending"]:
            await sync(conn, row["id"])
        rows = await conn.fetch(
            """SELECT number,skill,state,latest FROM adaptive_skills
            WHERE owner=$1 ORDER BY latest DESC,skill""",
            row["id"],
        )
        return [(r["number"], r["skill"], restore(r["state"]), r["latest"]) for r in rows]


async def menu_available(repository: Any, learner: int) -> bool:
    return getattr(repository, "_pool", None) is not None and bool(
        await repository.personal_enabled(learner)
    )
