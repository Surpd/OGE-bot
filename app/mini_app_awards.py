"""Achievement progress derived from accepted archive events."""

from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from app.mini_app_league import TIERS, honours


async def achievement_progress(
    conn: asyncpg.Connection, owner: UUID, game: dict[str, Any], now: datetime,
) -> list[dict[str, Any]]:
    totals = await conn.fetchrow(
        """WITH event_days AS (
               SELECT DISTINCT (occurred AT TIME ZONE 'Europe/Moscow')::date AS day
               FROM mini_app_xp WHERE owner=$1
           ), streaks AS (
               SELECT count(*) AS length FROM (
                   SELECT day-row_number() OVER(ORDER BY day)::int AS streak FROM event_days
               ) grouped GROUP BY streak
           ), exams AS (
               SELECT (state #>> '{result,exam_score}')::int AS score
               FROM sessions WHERE user_id=$1 AND mode='mini_app' AND state->>'mode'='exam'
               AND state->>'status'='completed'
           )
           SELECT
               (SELECT coalesce(max(length),0) FROM streaks) AS streak,
               (SELECT count(*) FROM mini_app_daily_results WHERE owner=$1 AND correct) AS daily,
               (SELECT count(*) FROM mini_app_xp WHERE owner=$1 AND independent) AS independent,
               (SELECT count(*) FROM mini_app_xp WHERE owner=$1 AND corrected) AS corrections,
               (SELECT count(DISTINCT p.session_id) FROM mini_app_xp x
                JOIN issued_problems p ON p.id=x.source JOIN sessions s ON s.id=p.session_id
                WHERE x.owner=$1 AND s.state->>'status'='completed' AND x.points>0) AS runs,
               (SELECT coalesce(max(score),0) FROM exams) AS exam""",
        owner,
    )
    progress: list[dict[str, Any]] = []
    levels: dict[str, tuple[int, tuple[int, ...]]] = {
        "runs": (totals["runs"], (1, 5, 15, 30, 75)),
        "independent": (totals["independent"], (1, 5, 15, 30, 50)),
        "corrections": (totals["corrections"], (1, 5, 15, 30, 50)),
        "daily": (totals["daily"], (1, 3, 7, 15, 30)),
        "dailyPerfect": (totals["daily"], (1, 3, 7, 15, 30)),
        "streak": (totals["streak"], (2, 3, 7, 14, 30)),
        "xp": (game["xp"], (50, 200, 500, 1000, 2500)),
        "exam": (totals["exam"], (5, 10, 15, 18, 19)),
    }
    for metric, (count, targets) in levels.items():
        for target in targets:
            progress.append({"id": f"{metric}-{target}", "current": count, "target": target})
    for territory in game["territories"]:
        progress.append({
            "id": f"territory-{territory['id']}", "current": territory["confirmed"],
            "target": territory["target"],
        })
    for period, code, events in (
        ("daily", str(game["day"]), game["daily_challenges"]),
        ("weekly", str(game["league"]["ends_on"]), game["weekly_challenges"]),
    ):
        for event in events:
            progress.append({
                "id": f"{period}:{code}:{event['id']}", "current": event["progress"],
                "target": event["target"],
            })
    progress.append({
        "id": f"season:{game['season']['id']}", "current": game["season"]["progress"],
        "target": game["season"]["target"],
    })
    for tier in TIERS:
        progress.append({"id": f"league-win-{tier}", "current": 0, "target": 1})
    for tier in TIERS[1:]:
        progress.append({"id": f"league-promotion-{tier}", "current": 0, "target": 1})
    goals_met = [
        (owner, entry["id"], now)
        for entry in progress if entry["current"] >= entry["target"] > 0
    ]
    historical = await conn.fetch(
        """WITH local_events AS (
               SELECT occurred,independent,corrected,points,
                      occurred AT TIME ZONE 'Europe/Moscow' AS local_time
               FROM mini_app_xp WHERE owner=$1
           )
           SELECT 'daily:'||local_time::date||':independent_three' AS id,
                  max(occurred) AS earned_at
           FROM local_events WHERE independent GROUP BY local_time::date HAVING count(*)>=3
           UNION ALL
           SELECT 'weekly:'||(date_trunc('week',local_time)::date+7)||':correct_three',
                  max(occurred)
           FROM local_events WHERE corrected
           GROUP BY date_trunc('week',local_time) HAVING count(*)>=3
           UNION ALL
           SELECT 'season:'||extract(year FROM local_time)||'-Q'||extract(quarter FROM local_time),
                  max(occurred)
           FROM local_events GROUP BY extract(year FROM local_time),extract(quarter FROM local_time)
           HAVING sum(points)>=500""",
        owner,
    )
    goals_met.extend((owner, entry["id"], entry["earned_at"]) for entry in historical)
    goals_met.extend((owner, award_id, at) for award_id, at in await honours(conn, owner))
    await conn.executemany(
        "INSERT INTO mini_app_awards VALUES($1,$2,$3) ON CONFLICT DO NOTHING", goals_met,
    )
    rows = await conn.fetch("SELECT award_id,earned_at FROM mini_app_awards WHERE owner=$1", owner)
    earned = {row["award_id"]: row["earned_at"] for row in rows}
    for entry in progress:
        entry["earned"] = entry["id"] in earned
        entry["earned_at"] = earned.pop(entry["id"], None)
        if entry["earned"] and entry["id"].startswith("league-"):
            entry["current"] = 1
    for award_id, earned_at in earned.items():
        progress.append({"id": award_id, "current": 1, "target": 1, "earned": True,
                         "earned_at": earned_at})
    return progress
