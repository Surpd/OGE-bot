"""Server-period activity and optional pseudonymous rankings."""

from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from uuid import UUID

import asyncpg

from app.mini_app_auth import LOCAL_LEARNER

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
) -> None:
    if not item["fingerprint"]:
        return
    _, day_start, _, _ = periods(now)
    independent = attempt == 1 and not item["hints_used"]
    points = 10 if independent else 5
    today = await conn.fetchval(
        "SELECT coalesce(sum(points),0) FROM mini_app_xp WHERE owner=$1 AND occurred >= $2",
        owner,
        day_start,
    )
    points = min(points, DAILY_XP_CAP - today)
    await conn.execute(
        """INSERT INTO mini_app_xp (owner,source,variant,points,independent,corrected,occurred)
           SELECT $1,$2,$3,$4,$5,$6,$7 WHERE NOT EXISTS (
               SELECT FROM adaptive_evidence
               WHERE owner=$1 AND variant=$8 AND (skill=$9 OR $9 LIKE 'OGE19-%' AND number=19)
               AND outcome='correct' AND NOT (source='ordinary' AND task=$2::uuid::text)
           ) ON CONFLICT DO NOTHING""",
        owner, item["id"], f"{item['family_id']}:{item['fingerprint']}",
        points, independent, attempt > 1, now, item["fingerprint"], item["family_id"],
    )


async def arena(
    conn: asyncpg.Connection, owner: UUID, learner: int, prefs: dict[str, object], now: datetime
) -> dict[str, object]:
    day, day_start, week_start, season_start = periods(now)
    totals = await conn.fetchrow(
        """SELECT coalesce(sum(points),0) AS xp,
           count(*) FILTER(WHERE occurred >= $2) AS today,
           count(*) FILTER(WHERE occurred >= $2 AND independent) AS independent_today,
           count(*) FILTER(WHERE occurred >= $3 AND corrected) AS corrected_week,
           coalesce(sum(points) FILTER(WHERE occurred >= $3),0) AS week_xp,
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
    opted_in = prefs.get("mini_app_ranked") is True
    leaderboard: list[dict[str, object]] = []
    participant_count = 0
    rank = None
    if opted_in:
        rows = await conn.fetch(
            """WITH scored AS (
                SELECT x.owner, sum(x.points) AS xp
                FROM mini_app_xp x JOIN users u ON u.id=x.owner
                WHERE x.occurred >= $1 AND u.preferences->>'mini_app_ranked'='true'
                  AND (u.telegram_user_id = $3::bigint) = $4
                GROUP BY x.owner HAVING sum(x.points)>0
            ), ranked AS (
                SELECT owner,xp,rank() OVER(ORDER BY xp DESC) AS rank,
                       row_number() OVER(ORDER BY xp DESC,owner) AS position,
                       count(*) OVER() AS participants FROM scored
            )
            SELECT * FROM ranked WHERE position <= 20 OR owner=$2 ORDER BY position""",
            week_start, owner, LOCAL_LEARNER, learner == LOCAL_LEARNER,
        )
        participant_count = rows[0]["participants"] if rows else 0
        if participant_count >= 3:
            for entry in rows:
                own = entry["owner"] == owner
                if own:
                    rank = entry["rank"]
                if len(leaderboard) < 20:
                    pseudonym = sha256(f"{week_start}:{entry['owner']}".encode()).hexdigest()[:8]
                    leaderboard.append({
                        "name": "Вы" if own else f"Игрок {pseudonym}",
                        "rank": entry["rank"], "xp": entry["xp"], "is_you": own,
                    })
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
        "league": {"opted_in": opted_in, "participants": participant_count, "rank": rank,
                   "xp": totals["week_xp"], "entries": leaderboard,
                   "ends_on": (week_start + timedelta(days=7)).date()},
        "season": {"id": f"{day.year}-Q{1 + (day.month - 1) // 3}", "ends_on": season_end,
                   "progress": totals["season_xp"], "target": 500},
    }
