"""Opt-in Monday-to-Monday standings and immutable promotion results."""

from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

import asyncpg

from app.mini_app_auth import LOCAL_LEARNER

TIERS = ("bronze", "silver", "gold", "diamond")
MIN_PARTICIPANTS = 3


async def league_lock(conn: asyncpg.Connection) -> None:
    await conn.execute("SELECT pg_advisory_xact_lock(354, 1)")


async def close_weeks(conn: asyncpg.Connection, current_week: date) -> None:
    # Most requests have nothing to close. Re-read under the same lock as
    # deposits and withdrawals before writing immutable standings.
    pending = """
        SELECT DISTINCT e.week FROM mini_app_league_entries e
        WHERE e.week<$1 AND NOT EXISTS(SELECT FROM mini_app_league_closed c WHERE c.week=e.week)
        ORDER BY e.week
    """
    if not await conn.fetch(pending, current_week):
        return
    await league_lock(conn)
    for row in await conn.fetch(pending, current_week):
        week = row["week"]
        await conn.execute("INSERT INTO mini_app_league_closed(week) VALUES($1)", week)
        await conn.execute(
            """WITH ranked AS (
                   SELECT owner,week,tier,points,
                          rank() OVER(PARTITION BY tier,local ORDER BY points DESC) AS place,
                          count(*) OVER(PARTITION BY tier,local) AS size
                   FROM mini_app_league_entries WHERE week=$1
               )
               INSERT INTO mini_app_league_standings
                   (owner,week,tier,points,place,participants,next_tier)
               SELECT owner,week,tier,points,CASE WHEN size >= $2 THEN place END,size,
                      CASE WHEN tier < 3 AND size >= $2 AND place <= greatest(1,size/4)
                           THEN tier+1 ELSE tier END
               FROM ranked""", week, MIN_PARTICIPANTS,
        )


async def current_tier(conn: asyncpg.Connection, owner: UUID, week: date) -> int:
    tier: int | None = await conn.fetchval(
        """SELECT next_tier FROM mini_app_league_standings
           WHERE owner=$1 AND week<$2 ORDER BY week DESC LIMIT 1""", owner, week,
    )
    return tier if tier is not None else 0


async def deposit(
    conn: asyncpg.Connection, owner: UUID, learner: int, week: date, points: int,
) -> None:
    if points <= 0:
        return
    await close_weeks(conn, week)
    tier = await current_tier(conn, owner, week)
    await conn.execute(
        """INSERT INTO mini_app_league_entries(owner,week,tier,local,points)
           VALUES($1,$2,$3,$4,$5)
           ON CONFLICT(owner,week) DO UPDATE SET points=mini_app_league_entries.points+$5""",
        owner, week, tier, learner == LOCAL_LEARNER, points,
    )


async def withdraw(conn: asyncpg.Connection, owner: UUID, current_week: date) -> None:
    await conn.execute(
        "DELETE FROM mini_app_league_entries WHERE owner=$1 AND week=$2", owner, current_week,
    )


async def standings(
    conn: asyncpg.Connection, owner: UUID, learner: int, week: date, opted_in: bool,
) -> dict[str, Any]:
    await close_weeks(conn, week)
    tier = await current_tier(conn, owner, week)
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] = {
        "tier": TIERS[tier], "tier_index": tier, "opted_in": opted_in,
        "rank": None, "xp": 0, "promotion_boundary": None, "promotion_tier": None,
        "participants": 0, "entries": entries, "week": week,
        "ends_on": week + timedelta(days=7),
    }
    if not opted_in:
        return current
    counts = await conn.fetchrow(
        """SELECT count(*) AS participants, coalesce(max(points) FILTER(WHERE owner=$4),0) xp
           FROM mini_app_league_entries WHERE week=$1 AND tier=$2 AND local=$3""",
        week, tier, learner == LOCAL_LEARNER, owner,
    )
    current.update(dict(counts))
    if counts["participants"] < MIN_PARTICIPANTS or not counts["xp"]:
        return current
    if tier < len(TIERS) - 1:
        current["promotion_boundary"] = max(1, counts["participants"] // 4)
        current["promotion_tier"] = TIERS[tier + 1]
    ranked = await conn.fetch(
        """WITH ranked AS (
               SELECT owner,points,rank() OVER(ORDER BY points DESC) AS place,
                      row_number() OVER(ORDER BY points DESC,owner) AS position
               FROM mini_app_league_entries WHERE week=$1 AND tier=$2 AND local=$3
           )
           SELECT * FROM ranked WHERE position<=20 OR owner=$4 ORDER BY position""",
        week, tier, learner == LOCAL_LEARNER, owner,
    )
    for entry in ranked:
        own = entry["owner"] == owner
        if own:
            current["rank"] = entry["place"]
        if entry["position"] <= 20:
            pseudonym = sha256(f"{week}:{entry['owner']}".encode()).hexdigest()[:8]
            entries.append({
                "name": "Вы" if own else f"Игрок {pseudonym}", "rank": entry["place"],
                "xp": entry["points"], "is_you": own,
            })
    return current


async def honours(conn: asyncpg.Connection, owner: UUID) -> list[tuple[str, datetime]]:
    rows = await conn.fetch(
        """SELECT s.place,s.tier,s.next_tier,h.closed_at FROM mini_app_league_standings s
           JOIN mini_app_league_closed h USING(week)
           WHERE s.owner=$1 AND s.place IS NOT NULL AND (s.place=1 OR s.next_tier>s.tier)
           ORDER BY s.week""",
        owner,
    )
    awards: list[tuple[str, datetime]] = []
    for row in rows:
        if row["place"] == 1:
            awards.append((f"league-win-{TIERS[row['tier']]}", row["closed_at"]))
        if row["next_tier"] > row["tier"]:
            awards.append((f"league-promotion-{TIERS[row['next_tier']]}", row["closed_at"]))
    return awards
