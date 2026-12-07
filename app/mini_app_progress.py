"""Compact review history drawn from the shared learner archive."""

from typing import Any
from uuid import UUID

import asyncpg


async def activity(conn: asyncpg.Connection, owner: UUID) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """SELECT (occurred AT TIME ZONE 'Europe/Moscow')::date AS day,
                  count(DISTINCT (source_type,source)) AS answered,
                  count(DISTINCT (source_type,source)) FILTER(WHERE outcome='correct') AS correct,
                  count(DISTINCT (source_type,source)) FILTER(
                    WHERE outcome='correct' AND attempt=1 AND assisted=false AND number<=19
                  ) AS independent
           FROM mini_app_activity
           WHERE owner=$1
             AND occurred >= (
               ((now() AT TIME ZONE 'Europe/Moscow')::date-13)::timestamp
               AT TIME ZONE 'Europe/Moscow'
             )
           GROUP BY day ORDER BY day""",
        owner,
    )
    return [dict(row) for row in rows]


async def exams(conn: asyncpg.Connection, owner: UUID) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """SELECT id, (finished_at AT TIME ZONE 'Europe/Moscow')::date AS day,
                  (state #>> '{result,exam_score}')::int AS score,
                  (state #>> '{result,exam_max}')::int AS max_points
           FROM sessions WHERE user_id=$1 AND mode='mini_app'
             AND state->>'mode'='exam' AND state->>'status'='completed'
           ORDER BY finished_at DESC,id DESC LIMIT 20""",
        owner,
    )
    return [dict(row) for row in rows]
