"""Server-period activity and optional pseudonymous rankings."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

import asyncpg

from app.mini_app_league import standings

MOSCOW = timezone(timedelta(hours=3), "Europe/Moscow")
GOAL = 5
DAILY_XP_CAP = 100


def periods(now: datetime) -> tuple[date, datetime, datetime, datetime]:
    day = now.astimezone(MOSCOW).date()
    week = day - timedelta(days=day.weekday())
    season = day.replace(month=1 + 3 * ((day.month - 1) // 3), day=1)
    return (
        day, datetime.combine(day, time.min, MOSCOW), datetime.combine(week, time.min, MOSCOW),
        datetime.combine(season, time.min, MOSCOW),
    )


async def award(
    conn: asyncpg.Connection, owner: UUID, item: asyncpg.Record, attempt: int, now: datetime
) -> int:
    if not item["fingerprint"]:
        return 0
    _, day_start, _, _ = periods(now)
    independent = attempt == 1 and not item["hints_used"]
    points = 10 if independent else 5
    today = await conn.fetchval(
        "SELECT coalesce(sum(points),0) FROM mini_app_xp WHERE owner=$1 AND occurred >= $2",
        owner,
        day_start,
    )
    points = min(points, DAILY_XP_CAP - today)
    accepted: int | None = await conn.fetchval(
        """INSERT INTO mini_app_xp (owner,source,variant,points,independent,corrected,occurred)
           SELECT $1,$2,$3,$4,$5,$6,$7 WHERE NOT EXISTS (
               SELECT FROM adaptive_evidence
               WHERE owner=$1 AND variant=$8 AND (skill=$9 OR $9 LIKE 'OGE19-%' AND number=19)
               AND outcome='correct' AND NOT (source='ordinary' AND task=$2::uuid::text)
           ) ON CONFLICT DO NOTHING RETURNING points""",
        owner, item["id"], f"{item['family_id']}:{item['fingerprint']}",
        points, independent, attempt > 1, now, item["fingerprint"], item["family_id"],
    )
    return accepted or 0


async def arena(
    conn: asyncpg.Connection, owner: UUID, learner: int, prefs: dict[str, object], now: datetime
) -> dict[str, Any]:
    day, day_start, week_start, season_start = periods(now)
    totals = await conn.fetchrow(
        """SELECT coalesce(sum(points),0) AS xp,
           count(*) FILTER(WHERE occurred >= $2) AS today,
           count(*) FILTER(WHERE occurred >= $2 AND independent) AS independent_today,
           count(*) FILTER(WHERE occurred >= $3 AND corrected) AS corrected_week,
           coalesce(sum(points) FILTER(WHERE occurred >= $4),0) AS season_xp
           FROM mini_app_xp WHERE owner=$1""",
        owner, day_start, week_start, season_start,
    )
    days = await conn.fetch(
        """SELECT DISTINCT (occurred AT TIME ZONE 'Europe/Moscow')::date AS active_day
           FROM mini_app_xp WHERE owner=$1 ORDER BY active_day DESC LIMIT 366""",
        owner,
    )
    streak = 0
    expected = day - timedelta(days=bool(days and days[0]["active_day"] != day))
    for row in days:
        if row["active_day"] != expected:
            break
        streak += 1
        expected -= timedelta(days=1)
    challenge = await conn.fetchrow(
        """SELECT correct FROM mini_app_daily_results WHERE owner=$1 AND day=$2""", owner, day
    )
    league = await standings(
        conn, owner, learner, week_start.date(), prefs.get("mini_app_ranked") is True,
    )
    month = 1 + 3 * ((day.month - 1) // 3)
    season_end = date(day.year + int(month == 10), (month + 2) % 12 + 1, 1)
    return {
        "timezone": "Europe/Moscow", "day": day, "xp": totals["xp"], "streak": streak,
        "daily_goal": {"progress": totals["today"], "target": prefs.get("mini_app_goal", GOAL)},
        "daily_challenges": [
            {"id": "independent_three", "progress": totals["independent_today"], "target": 3},
        ],
        "weekly_challenges": [
            {"id": "correct_three", "progress": totals["corrected_week"], "target": 3},
        ],
        "daily_challenge": {"played": challenge is not None,
                            "correct": challenge["correct"] if challenge else None},
        "league": league,
        "season": {"id": f"{day.year}-Q{1 + (day.month - 1) // 3}", "ends_on": season_end,
                   "progress": totals["season_xp"], "target": 500},
    }
