"""Persistent opt-in, weekly participation and immutable final standings."""

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from typing import Any
from uuid import UUID

import asyncpg

from app.mini_app_auth import LOCAL_LEARNER

TIERS = ("bronze", "silver", "gold", "diamond")
MIN_PARTICIPANTS = 3
MOSCOW = timezone(timedelta(hours=3), "Europe/Moscow")

ACTIVE = """
    SELECT e.* FROM mini_app_league_entries e
    WHERE e.week=$1 AND e.points>0
      AND (
        EXISTS(SELECT FROM mini_app_league_windows w
               WHERE w.owner=e.owner AND w.week=e.week AND w.left_at IS NULL)
        OR e.consent_credited AND EXISTS(SELECT FROM mini_app_league_consent c
                  WHERE c.owner=e.owner
                    AND c.joined_at < (e.week+7)::timestamp AT TIME ZONE 'Europe/Moscow'
                    AND (c.left_at IS NULL OR
                         c.left_at >= (e.week+7)::timestamp AT TIME ZONE 'Europe/Moscow'))
      )
"""


def week_of(at: datetime) -> date:
    day = at.astimezone(MOSCOW).date()
    return day - timedelta(days=day.weekday())


async def league_lock(conn: asyncpg.Connection) -> None:
    await conn.execute("SELECT pg_advisory_xact_lock(354, 1)")


async def close_weeks(conn: asyncpg.Connection, current_week: date) -> None:
    await league_lock(conn)
    pending = """
        SELECT DISTINCT e.week FROM mini_app_league_entries e
        WHERE e.week<$1
          AND (e.consent_credited OR EXISTS(SELECT FROM mini_app_league_windows w
                                          WHERE w.owner=e.owner AND w.week=e.week))
          AND NOT EXISTS(SELECT FROM mini_app_league_closed c WHERE c.week=e.week)
        ORDER BY e.week
    """
    for row in await conn.fetch(pending, current_week):
        week = row["week"]
        # An eligible learner's first XP may still be in the projection queue.
        if await conn.fetchval(
            """SELECT EXISTS(SELECT FROM mini_app_game_dirty d
               WHERE EXISTS(SELECT FROM mini_app_league_windows w
                            WHERE w.owner=d.owner AND w.week=$1 AND w.left_at IS NULL)
                  OR EXISTS(SELECT FROM mini_app_league_consent c
                            WHERE c.owner=d.owner
                              AND c.joined_at < ($1::date+7)::timestamp AT TIME ZONE 'Europe/Moscow'
                              AND (c.left_at IS NULL OR
                                   c.left_at >= ($1::date+7)::timestamp
                                                AT TIME ZONE 'Europe/Moscow')))""",
            week,
        ):
            break
        await conn.execute(
            """INSERT INTO mini_app_league_closed(week,closed_at)
               VALUES($1,($1::date+7)::timestamp AT TIME ZONE 'Europe/Moscow')""",
            week,
        )
        await conn.execute(
            f"""WITH active AS ({ACTIVE}), ranked AS (
                   SELECT owner,week,tier,points,
                          rank() OVER(PARTITION BY tier,local ORDER BY points DESC) AS place,
                          count(*) OVER(PARTITION BY tier,local) AS size
                   FROM active WHERE week=$1
               )
               INSERT INTO mini_app_league_standings
                   (owner,week,tier,points,place,participants,next_tier)
               SELECT owner,week,tier,points,CASE WHEN size >= $2 AND points>0 THEN place END,size,
                      CASE WHEN tier < 3 AND size >= $2 AND points>0
                                AND place <= greatest(1,size/4)
                           THEN tier+1 ELSE tier END
               FROM ranked""", week, MIN_PARTICIPANTS,
        )
        await conn.execute(
            """INSERT INTO mini_app_awards(owner,award_id,earned_at)
               SELECT s.owner, award.id, c.closed_at
               FROM mini_app_league_standings s JOIN mini_app_league_closed c USING(week)
               CROSS JOIN LATERAL (
                 SELECT 'league-win-'||($2::text[])[s.tier+1] AS id WHERE place=1
                 UNION ALL
                 SELECT 'league-promotion-'||($2::text[])[s.next_tier+1] WHERE next_tier>tier
               ) award
               WHERE s.week=$1
               ON CONFLICT DO NOTHING""",
            week, list(TIERS),
        )
        # Learners may already have joined the new week while the preceding
        # board was waiting for pending results.
        await conn.execute(
            """UPDATE mini_app_league_entries e SET tier=s.next_tier
               FROM mini_app_league_standings s
               WHERE s.week=$1 AND e.week>s.week AND e.owner=s.owner
               AND NOT EXISTS(SELECT FROM mini_app_league_closed c WHERE c.week=e.week)""",
            week,
        )


async def current_tier(conn: asyncpg.Connection, owner: UUID, week: date) -> int:
    tier: int | None = await conn.fetchval(
        """SELECT next_tier FROM mini_app_league_standings
           WHERE owner=$1 AND week<$2 ORDER BY week DESC LIMIT 1""", owner, week,
    )
    return tier if tier is not None else 0


async def join(conn: asyncpg.Connection, owner: UUID, _learner: int, now: datetime) -> None:
    await league_lock(conn)
    await conn.execute(
        """INSERT INTO mini_app_league_consent(owner,joined_at)
           VALUES($1,$2) ON CONFLICT DO NOTHING""",
        owner, now,
    )


async def project_league(
    conn: asyncpg.Connection, owner: UUID, occurred: datetime, points: int,
) -> None:
    if points <= 0:
        return
    week = week_of(occurred)
    await league_lock(conn)
    tier = await current_tier(conn, owner, week)
    await conn.execute(
        """WITH eligibility AS (
               SELECT
                 EXISTS(SELECT FROM mini_app_league_windows w
                        WHERE w.owner=$1 AND w.week=$2 AND w.joined_at<=$3
                          AND (w.left_at IS NULL OR w.left_at>$3)) AS legacy,
                 EXISTS(SELECT FROM mini_app_league_consent c
                        WHERE c.owner=$1 AND c.joined_at<=$3
                          AND (c.left_at IS NULL OR c.left_at>$3)) AS consent
           )
           INSERT INTO mini_app_league_entries AS e(owner,week,tier,local,points,consent_credited)
           SELECT id,$2,$5,telegram_user_id=$6,$4,consent FROM users CROSS JOIN eligibility
           WHERE id=$1 AND (legacy OR consent)
             AND NOT EXISTS(SELECT FROM mini_app_league_closed c WHERE c.week=$2)
           ON CONFLICT(owner,week) DO UPDATE SET
               points=EXCLUDED.points + CASE WHEN e.consent_credited OR EXISTS(
                   SELECT FROM mini_app_league_windows w WHERE w.owner=e.owner AND w.week=e.week
               ) THEN e.points ELSE 0 END,
               consent_credited=e.consent_credited OR EXCLUDED.consent_credited""",
        owner, week, occurred, points, tier, LOCAL_LEARNER,
    )


async def withdraw(conn: asyncpg.Connection, owner: UUID, now: datetime) -> None:
    week = week_of(now)
    await league_lock(conn)
    await conn.execute(
        """UPDATE mini_app_league_consent SET left_at=$2
           WHERE owner=$1 AND left_at IS NULL AND joined_at<=$2""",
        owner, now,
    )
    await conn.execute(
        """UPDATE mini_app_league_windows SET left_at=$3
           WHERE owner=$1 AND week=$2 AND left_at IS NULL AND joined_at<=$3
           AND NOT EXISTS(SELECT FROM mini_app_league_closed c WHERE c.week=$2)""",
        owner, week, now,
    )


async def standings(
    conn: asyncpg.Connection, owner: UUID, learner: int, week: date,
) -> dict[str, Any]:
    await close_weeks(conn, week)
    tier = await current_tier(conn, owner, week)
    entries: list[dict[str, Any]] = []
    last = await conn.fetchrow(
        """SELECT week,tier,points,place,participants,next_tier FROM mini_app_league_standings
           WHERE owner=$1 AND week<$2 ORDER BY week DESC LIMIT 1""", owner, week,
    )
    opted_in, legacy = await conn.fetchrow(
        """SELECT EXISTS(SELECT FROM mini_app_league_consent c
                         WHERE c.owner=$1 AND c.left_at IS NULL),
                  EXISTS(SELECT FROM mini_app_league_windows w
                         WHERE w.owner=$1 AND w.week=$2 AND w.left_at IS NULL)""",
        owner, week,
    )
    current: dict[str, Any] = {
        "tier": TIERS[tier], "tier_index": tier,
        "opted_in": opted_in, "legacy_participation": legacy,
        "rank": None, "xp": 0, "promotion_boundary": None, "promotion_tier": None,
        "participants": 0, "minimum_participants": MIN_PARTICIPANTS,
        "promotion_target_xp": None, "xp_to_promotion": None, "entries": entries, "week": week,
        "ends_on": week + timedelta(days=7),
        "last_result": {
            "week": last["week"], "tier": TIERS[last["tier"]], "xp": last["points"],
            "rank": last["place"], "participants": last["participants"],
            "next_tier": TIERS[last["next_tier"]],
        } if last else None,
    }
    cohort = f"""WITH active AS ({ACTIVE}), cohort AS (
                 SELECT owner,points FROM active WHERE week=$1 AND tier=$2 AND local=$3
               )"""
    if not (opted_in or legacy):
        return current
    counts = await conn.fetchrow(
        f"""{cohort}
           SELECT count(*) AS participants, coalesce(max(points) FILTER(WHERE owner=$4),0) xp
           FROM cohort""",
        week, tier, learner == LOCAL_LEARNER, owner,
    )
    current.update(dict(counts))
    if counts["participants"] < MIN_PARTICIPANTS:
        return current
    if tier < len(TIERS) - 1:
        boundary = max(1, counts["participants"] // 4)
        cutoff = await conn.fetchval(
            f"{cohort} SELECT points FROM cohort ORDER BY points DESC OFFSET $4 LIMIT 1",
            week, tier, learner == LOCAL_LEARNER, boundary - 1,
        )
        current.update(
            promotion_boundary=boundary, promotion_tier=TIERS[tier + 1],
            promotion_target_xp=cutoff, xp_to_promotion=max(0, cutoff - counts["xp"]),
        )
    ranked = await conn.fetch(
        f"""{cohort}, ranked AS (
               SELECT owner,points,rank() OVER(ORDER BY points DESC) AS place,
                      row_number() OVER(ORDER BY points DESC,owner) AS position
               FROM cohort WHERE points>0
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
        """SELECT award_id,earned_at FROM mini_app_awards
           WHERE owner=$1 AND award_id LIKE 'league-%' ORDER BY award_id""",
        owner,
    )
    return [(row["award_id"], row["earned_at"]) for row in rows]
