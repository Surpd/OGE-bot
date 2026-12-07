"""Durable achievements and original evidence dates for Mini App rewards."""

from collections import Counter
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import asyncpg

from app.mini_app_league import MOSCOW, TIERS

TARGETS = {
    "runs": (1, 5, 15, 30, 75),
    "independent": (1, 5, 15, 30, 50),
    "corrections": (1, 5, 15, 30, 50),
    "daily": (1, 3, 7, 15, 30),
    "streak": (2, 3, 7, 14, 30),
    "xp": (50, 200, 500, 1000, 2500),
    "exam": (5, 10, 15, 18, 19),
}
SEASON_TARGET = 500
TERRITORIES = {
    "scenarios": range(1, 6), "algebra": range(6, 15), "geometry": range(15, 20),
}
CORRECTIONS = """
    SELECT min(a.occurred) AS occurred
    FROM mini_app_activity a
    WHERE a.owner=$1 AND a.mode IN ('replay','mistakes') AND a.outcome='correct'
      AND a.variant<>''
      AND EXISTS (
          SELECT FROM mini_app_activity original WHERE original.owner=a.owner
            AND original.variant=a.variant AND original.outcome='wrong'
            AND original.mode NOT IN ('replay','mistakes')
            AND original.occurred < date_trunc('day', a.occurred, 'Europe/Moscow')
      )
    GROUP BY a.variant
"""


def season_bounds(now: datetime) -> tuple[str, datetime, datetime]:
    local = now.astimezone(MOSCOW)
    month = 1 + 3 * ((local.month - 1) // 3)
    start = datetime(local.year, month, 1, tzinfo=MOSCOW)
    end = datetime(local.year + int(month == 10), (month + 2) % 12 + 1, 1, tzinfo=MOSCOW)
    return f"{local.year}-Q{1 + (local.month - 1) // 3}", start, end


async def season_activation(conn: asyncpg.Connection, now: datetime) -> datetime:
    activation: datetime | None = await conn.fetchval(
        "SELECT started_at FROM mini_app_season_epoch"
    )
    if activation is None:
        await conn.execute(
            "INSERT INTO mini_app_season_epoch(started_at) VALUES($1) ON CONFLICT DO NOTHING", now,
        )
        activation = await conn.fetchval("SELECT started_at FROM mini_app_season_epoch")
    assert activation is not None
    return activation


async def season_progress(
    conn: asyncpg.Connection, owner: UUID, now: datetime,
) -> dict[str, Any]:
    code, start, end = season_bounds(now)
    activation = await season_activation(conn, now)
    since = max(start, activation)
    value = await conn.fetchval(
        """SELECT coalesce(sum(points),0) FROM mini_app_xp
           WHERE owner=$1 AND occurred >= $2 AND occurred <= $3""",
        owner, since, now,
    )
    return {"id": code, "starts_on": since.astimezone(MOSCOW).date(), "ends_on": end.date(),
            "progress": value, "target": SEASON_TARGET}


async def correction_progress(
    conn: asyncpg.Connection, owner: UUID, start: datetime, now: datetime,
) -> int:
    count: int = await conn.fetchval(
        f"SELECT count(*) FROM ({CORRECTIONS}) c WHERE occurred >= $2 AND occurred <= $3",
        owner, start, now,
    )
    return count


async def metric_events(
    conn: asyncpg.Connection, owner: UUID, now: datetime,
) -> list[asyncpg.Record]:
    events: list[asyncpg.Record] = await conn.fetch(
        f"""WITH corrections AS ({CORRECTIONS}), days AS (
               SELECT min(occurred) AS occurred
               FROM mini_app_activity
               WHERE owner=$1 GROUP BY (occurred AT TIME ZONE 'Europe/Moscow')::date
           ), events AS (
               SELECT occurred,'xp' AS metric,points AS amount FROM mini_app_xp
               WHERE owner=$1 AND points>0
               UNION ALL
               SELECT occurred,'independent',1 FROM mini_app_xp WHERE owner=$1 AND independent
               UNION ALL
               SELECT occurred,'corrections',1 FROM corrections
               UNION ALL
               SELECT occurred,'streak',1 FROM days
               UNION ALL
               SELECT occurred,'daily',1 FROM mini_app_daily_results WHERE owner=$1 AND correct
               UNION ALL
               SELECT finished_at,'runs',1 FROM sessions WHERE user_id=$1 AND mode='mini_app'
                 AND state->>'status'='completed'
                 AND state->>'mode' IN ('personal','mixed','number','custom','scenario')
                 AND (state #>> '{{result,correct}}')::int>0
               UNION ALL
               SELECT finished_at,'exam',(state #>> '{{result,exam_score}}')::int
               FROM sessions WHERE user_id=$1 AND mode='mini_app' AND state->>'mode'='exam'
                 AND state->>'status'='completed'
           )
           SELECT * FROM events WHERE occurred <= $2 ORDER BY occurred,metric""",
        owner, now,
    )
    return events


async def territory_awards(conn: asyncpg.Connection, owner: UUID) -> dict[str, datetime]:
    from app.bot.adaptive import catalog

    confirmed = await conn.fetch(
        """SELECT skill,to_timestamp((state->>'confirmed_at')::double precision) AS at
           FROM adaptive_skills WHERE owner=$1 AND state->>'stage'='confirmed'
           AND state->>'confirmed_at' IS NOT NULL""", owner,
    )
    dates = {row["skill"]: row["at"] for row in confirmed}
    awards = {}
    for area, numbers in TERRITORIES.items():
        families = {skill for skill, number in catalog().items() if number in numbers}
        if families and families.issubset(dates):
            awards[f"territory-{area}"] = max(dates[skill] for skill in families)
    return awards


async def earn(
    conn: asyncpg.Connection, owner: UUID, now: datetime,
) -> dict[str, int]:
    activation = await season_activation(conn, now)
    totals: Counter[str] = Counter()
    periods: Counter[str] = Counter()
    met: dict[str, datetime] = {}
    streak = 0
    previous_day = None
    for event in await metric_events(conn, owner, now):
        metric, at, amount = event["metric"], event["occurred"], event["amount"]
        day = at.astimezone(MOSCOW).date()
        if metric == "streak":
            streak = streak + 1 if previous_day == day - timedelta(days=1) else 1
            previous_day = day
            totals[metric] = max(totals[metric], streak)
        elif metric == "exam":
            totals[metric] = max(totals[metric], amount)
        else:
            totals[metric] += amount
        for target in TARGETS[metric]:
            if totals[metric] >= target:
                met.setdefault(f"{metric}-{target}", at)
        if metric == "independent":
            key, limit = f"daily:{day}:independent_three", 3
        elif metric == "corrections":
            end = day + timedelta(days=7 - day.weekday())
            key, limit = f"weekly:{end}:correct_three", 3
        elif metric == "xp" and at >= activation:
            key, limit = f"season:{season_bounds(at)[0]}", SEASON_TARGET
        else:
            continue
        periods[key] += amount
        if periods[key] >= limit:
            met.setdefault(key, at)
    met.update(await territory_awards(conn, owner))
    await conn.executemany(
        """INSERT INTO mini_app_awards(owner,award_id,earned_at) VALUES($1,$2,$3)
           ON CONFLICT(owner,award_id) DO UPDATE SET earned_at=excluded.earned_at
           WHERE excluded.earned_at<mini_app_awards.earned_at""",
        [(owner, key, at) for key, at in met.items()],
    )
    return dict(totals)


async def mark_seen(
    conn: asyncpg.Connection, owner: UUID, award_ids: list[str], now: datetime,
) -> None:
    await conn.execute(
        """UPDATE mini_app_awards SET seen_at=$3 WHERE owner=$1
           AND award_id=ANY($2::text[]) AND seen_at IS NULL""",
        owner, award_ids, now,
    )


async def achievement_progress(
    conn: asyncpg.Connection, owner: UUID, game: dict[str, Any], now: datetime,
) -> list[dict[str, Any]]:
    totals = await earn(conn, owner, now)
    progress: list[dict[str, Any]] = [
        {"id": f"{metric}-{target}", "current": totals.get(metric, 0), "target": target}
        for metric, targets in TARGETS.items() for target in targets
    ]
    for territory in game["territories"]:
        award_id = f"territory-{territory['id']}"
        target = territory["target"]
        progress.append({"id": award_id, "current": territory["confirmed"], "target": target})
    for period, code, events in (
        ("daily", game["day"], game["daily_challenges"]),
        ("weekly", game["league"]["ends_on"], game["weekly_challenges"]),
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
    rows = await conn.fetch(
        """SELECT award_id,earned_at,seen_at FROM mini_app_awards
           WHERE owner=$1 AND award_id NOT LIKE 'dailyPerfect-%' ORDER BY award_id""", owner,
    )
    earned = {row["award_id"]: row for row in rows}
    for entry in progress:
        row = earned.pop(entry["id"], None)
        entry["earned"] = row is not None
        entry["earned_at"] = row["earned_at"] if row else None
        entry["seen_at"] = row["seen_at"] if row else None
        if row and entry["id"].startswith("league-"):
            entry["current"] = 1
    for award_id, row in earned.items():
        progress.append({
            "id": award_id, "current": 1, "target": 1, "earned": True,
            "earned_at": row["earned_at"], "seen_at": row["seen_at"],
        })
    return progress
