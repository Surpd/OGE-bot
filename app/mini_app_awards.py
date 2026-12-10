"""Durable achievements and original evidence dates for Mini App rewards."""

from collections import Counter
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import asyncpg

from app.adaptive.practice import practice_catalog
from app.adaptive.skills import adaptive_skill_id
from app.mini_app_league import MOSCOW, TIERS
from app.mini_app_levels import player_level
from app.mini_app_quests import GOALS, quests

TARGETS = {
    "runs": (1, 5, 15, 30, 75, 150, 300),
    "independent": (1, 5, 15, 30, 50, 100, 250, 500),
    "corrections": (1, 5, 15, 30, 50, 100, 200),
    "daily": (1, 3, 7, 15, 30, 60, 100),
    "streak": (2, 3, 7, 14, 30, 60, 90, 180),
    "xp": (50, 200, 500, 1000, 2500, 5000, 10000, 20000),
    "level": (5, 10, 15, 20, 30, 50),
    "exam": (5, 10, 15, 18, 19),
}
SEASON_TARGET = 500
SEASON_STEPS = ((500, "bronze"), (1500, "silver"), (3000, "gold"), (4500, "cup"))


def season_steps(code: str, tiered: bool) -> list[tuple[int, str]]:
    if tiered:
        return [(target, f"season:{code}:{tier}") for target, tier in SEASON_STEPS]
    return [(SEASON_TARGET, f"season:{code}")]

TERRITORIES = {
    "scenarios": range(1, 6), "algebra": range(6, 15), "geometry": range(15, 20),
}
CORRECTIONS = """
    SELECT DISTINCT ON (a.variant) a.occurred,a.source_type,a.source
    FROM mini_app_activity a
    WHERE a.owner=$1 AND a.mode IN ('replay','mistakes') AND a.outcome='correct'
      AND a.variant<>''
      AND EXISTS (
          SELECT FROM mini_app_activity original WHERE original.owner=a.owner
            AND original.variant=a.variant AND original.outcome='wrong'
            AND original.mode NOT IN ('replay','mistakes')
            AND original.occurred < date_trunc('day', a.occurred, 'Europe/Moscow')
      )
    ORDER BY a.variant,a.occurred,a.source_type,a.source,a.ordinal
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
    first = await conn.fetchval("SELECT tiers_from FROM mini_app_season_epoch")
    steps = season_steps(code, start.date() >= first)
    target = next((goal for goal, _ in steps if goal > value), steps[-1][0])
    return {"steps": [{"target": goal, "award_id": key} for goal, key in steps],
            "id": code, "starts_on": since.astimezone(MOSCOW).date(), "ends_on": end.date(),
            "progress": value, "target": target}


async def metric_events(
    conn: asyncpg.Connection, owner: UUID, now: datetime,
) -> list[asyncpg.Record]:
    events: list[asyncpg.Record] = await conn.fetch(
        f"""WITH corrections AS ({CORRECTIONS}), days AS (
               SELECT DISTINCT ON ((occurred AT TIME ZONE 'Europe/Moscow')::date)
                      occurred,source_type,source
               FROM mini_app_activity
               WHERE owner=$1
               ORDER BY (occurred AT TIME ZONE 'Europe/Moscow')::date,
                        occurred,source_type,source,ordinal
           ), facts AS (
               SELECT occurred,'xp' AS metric,points AS amount,source_type,source FROM mini_app_xp
               WHERE owner=$1 AND points>0
               UNION ALL
               SELECT occurred,'independent',1,source_type,source
               FROM mini_app_xp WHERE owner=$1 AND independent
               UNION ALL
               SELECT occurred,'corrections',1,source_type,source FROM corrections
               UNION ALL
               SELECT occurred,'streak',1,source_type,source FROM days
               UNION ALL
               SELECT d.occurred,'daily',1,a.source_type,a.source
               FROM mini_app_daily_results d
               LEFT JOIN LATERAL (
                   SELECT source_type,source FROM mini_app_activity
                   WHERE owner=$1 AND occurred=d.occurred AND mode='challenge'
                     AND outcome='correct' ORDER BY source_type,source,ordinal LIMIT 1
               ) a ON true WHERE d.owner=$1 AND d.correct
           ), events AS (
               SELECT f.occurred,f.metric,f.amount,s.id AS session_id FROM facts f
               LEFT JOIN issued_problems p ON p.user_id=$1
                 AND p.id=CASE WHEN f.source_type='ordinary' THEN f.source::uuid END
               LEFT JOIN sessions s ON s.id=p.session_id AND s.mode='mini_app'
               UNION ALL
               SELECT finished_at,'runs',1,id FROM sessions WHERE user_id=$1 AND mode='mini_app'
                 AND state->>'status'='completed'
                 AND state->>'mode' IN ('personal','mixed','number','custom','scenario')
                 AND (state #>> '{{result,correct}}')::int>0
               UNION ALL
               SELECT finished_at,'exam',(state #>> '{{result,exam_score}}')::int,id
               FROM sessions WHERE user_id=$1 AND mode='mini_app' AND state->>'mode'='exam'
                 AND state->>'status'='completed'
           )
           SELECT * FROM events WHERE occurred <= $2
           ORDER BY occurred,metric,session_id NULLS FIRST""",
        owner, now,
    )
    return events


async def territory_awards(
    conn: asyncpg.Connection, owner: UUID,
) -> dict[str, tuple[datetime, UUID | None]]:
    from app.bot.adaptive import catalog

    confirmed = await conn.fetch(
        """SELECT k.skill,to_timestamp((k.state->>'confirmed_at')::double precision) AS at,
                  evidence.session_id
           FROM adaptive_skills k LEFT JOIN LATERAL (
               SELECT p.session_id FROM adaptive_evidence e
               JOIN issued_problems p ON p.user_id=e.owner
                 AND p.id=CASE WHEN e.source='ordinary' THEN e.task::uuid END
               WHERE e.owner=k.owner AND e.skill=k.skill AND e.mini_app_delta IS NOT NULL
                 AND e.occurred=to_timestamp((k.state->>'confirmed_at')::double precision)
                 AND e.reason IN ('gap_closed','skill_confirmed')
               ORDER BY e.task LIMIT 1
           ) evidence ON true
           WHERE k.owner=$1 AND k.state->>'stage'='confirmed'
             AND k.state->>'confirmed_at' IS NOT NULL""", owner,
    )
    dates = {row["skill"]: (row["at"], row["session_id"]) for row in confirmed}
    awards = {}
    families = practice_catalog(catalog())
    for area, numbers in TERRITORIES.items():
        skills = {adaptive_skill_id(family) for family, number in families.items()
                  if number in numbers}
        if skills and skills.issubset(dates):
            last = max(skills, key=lambda skill: (dates[skill][0], skill))
            awards[f"territory-{area}"] = dates[last]
    return awards


async def earn(
    conn: asyncpg.Connection, owner: UUID, now: datetime,
) -> dict[str, int]:
    activation = await season_activation(conn, now)
    quest_epoch = await conn.fetchval("SELECT started_at FROM mini_app_quest_epoch")
    quest_day = quest_epoch.astimezone(MOSCOW).date()
    quest_week = quest_day - timedelta(days=quest_day.weekday())
    first = await conn.fetchval("SELECT tiers_from FROM mini_app_season_epoch")
    totals: Counter[str] = Counter(level=1)
    periods: Counter[str] = Counter()
    met: dict[str, tuple[datetime, UUID | None]] = {}
    streak = 0
    previous_day = None
    for event in await metric_events(conn, owner, now):
        metric, at, amount = event["metric"], event["occurred"], event["amount"]
        origin = at, event["session_id"]
        day = at.astimezone(MOSCOW).date()
        if metric == "streak":
            streak = streak + 1 if previous_day == day - timedelta(days=1) else 1
            previous_day = day
            totals[metric] = max(totals[metric], streak)
        elif metric == "exam":
            totals[metric] = max(totals[metric], amount)
        else:
            totals[metric] += amount
        if metric == "xp":
            level = player_level(totals["xp"])["number"]
            totals["level"] = level
            for milestone in TARGETS["level"]:
                if level >= milestone:
                    met.setdefault(f"level-{milestone}", origin)
            if at >= activation:
                code, start, _ = season_bounds(at)
                periods[code] += amount
                for threshold, award in season_steps(code, start.date() >= first):
                    if periods[code] >= threshold:
                        met.setdefault(award, (at, None))
        for target in TARGETS[metric]:
            if totals[metric] >= target:
                met.setdefault(f"{metric}-{target}", origin)
        if metric == "independent" and day < quest_day:
            key, limit = f"daily:{day}:independent_three", 3
        elif metric == "corrections" and day < quest_week:
            end = day + timedelta(days=7 - day.weekday())
            key, limit = f"weekly:{end}:correct_three", 3
        else:
            continue
        periods[key] += amount
        if periods[key] >= limit:
            met.setdefault(key, origin)
    met.update(await territory_awards(conn, owner))
    await conn.executemany(
        """INSERT INTO mini_app_awards(owner,award_id,earned_at,earned_session) VALUES($1,$2,$3,$4)
           ON CONFLICT(owner,award_id) DO UPDATE SET earned_at=excluded.earned_at,
               earned_session=excluded.earned_session
           WHERE excluded.earned_at<mini_app_awards.earned_at""",
        [(owner, key, at, session) for key, (at, session) in met.items()],
    )
    if now >= quest_epoch:
        await quests(conn, owner, now)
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
                "target": event["target"], "quest_title": event["title"],
            })
    for step in game["season"]["steps"]:
        progress.append({"id": step["award_id"], "current": game["season"]["progress"],
                         "target": step["target"]})
    for tier in TIERS:
        progress.append({"id": f"league-win-{tier}", "current": 0, "target": 1})
    for tier in TIERS[1:]:
        progress.append({"id": f"league-promotion-{tier}", "current": 0, "target": 1})
    rows = await conn.fetch(
        """SELECT r.award_id,r.earned_at,r.seen_at,
                  CASE WHEN r.earned_session IS NOT NULL THEN 'session'
                       WHEN r.award_id LIKE 'league-%' OR r.award_id LIKE 'season:%' THEN 'event'
                       WHEN r.earned_at < (SELECT started_at FROM mini_app_season_epoch)
                         THEN 'restored'
                       WHEN EXISTS(SELECT FROM mini_app_activity a WHERE a.owner=r.owner
                                   AND a.occurred=r.earned_at AND a.channel='bot') THEN 'bot'
                       ELSE 'legacy'
                  END AS origin
           FROM mini_app_awards r
           WHERE r.owner=$1 AND r.award_id NOT LIKE 'dailyPerfect-%' ORDER BY r.award_id""", owner,
    )
    earned = {row["award_id"]: row for row in rows}
    for entry in progress:
        row = earned.pop(entry["id"], None)
        entry["earned"] = row is not None
        entry["earned_at"] = row["earned_at"] if row else None
        entry["seen_at"] = row["seen_at"] if row else None
        entry["origin"] = row["origin"] if row else None
        if row and entry["id"].startswith("league-"):
            entry["current"] = 1
    for award_id, row in earned.items():
        progress.append({
            "id": award_id, "current": 1, "target": 1, "earned": True,
            "earned_at": row["earned_at"], "seen_at": row["seen_at"], "origin": row["origin"],
        })
    for entry in progress:
        split = entry["id"].split(":")
        if len(split) == 3 and split[0] in {"daily", "weekly"} and split[2] in GOALS:
            title, target, _ = GOALS[split[2]]
            entry["quest_title"] = title
            if entry["earned"]:
                entry.update(current=target, target=target)
    return progress
