"""Project accepted learning facts into the shared activity and XP ledgers."""

import asyncio
import logging
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

import asyncpg

from app.adaptive.sources import Fact, Item, item
from app.mini_app_league import MOSCOW, close_weeks, standings, week_of
from app.mini_app_levels import player_level

logger = logging.getLogger(__name__)
GOAL = 5
DAILY_XP_CAP = 100
XP_MODES = {"ordinary", "scenario", "mixed", "personal", "number", "custom"}
ACTIVITY_OUTCOMES = {"correct", "wrong", "revision", "ungraded"}


def periods(now: datetime) -> tuple[date, datetime, datetime, datetime]:
    day = now.astimezone(MOSCOW).date()
    week = day - timedelta(days=day.weekday())
    season = day.replace(month=1 + 3 * ((day.month - 1) // 3), day=1)
    return (
        day, datetime.combine(day, time.min, MOSCOW), datetime.combine(week, time.min, MOSCOW),
        datetime.combine(season, time.min, MOSCOW),
    )


def xp_variant(source: Item) -> str:
    if not source.variant:
        return ""
    skill = str(source.number) if source.number == 19 else source.skill
    return f"{skill}:{source.variant}"


async def game_lock(conn: asyncpg.Connection, owner: UUID) -> None:
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 352))", str(owner))


async def _credit(
    conn: asyncpg.Connection, owner: UUID, source: Item, fact: Fact, variant: str,
) -> None:
    from app.mini_app_league import project_league

    independent = fact.attempt == 1 and fact.assisted is False
    points = 10 if independent else 5
    _, day_start, _, _ = periods(fact.at)
    today = await conn.fetchval(
        """SELECT coalesce(sum(points),0) FROM mini_app_xp
           WHERE owner=$1 AND occurred >= $2 AND occurred < $3""",
        owner, day_start, day_start + timedelta(days=1),
    )
    points = max(0, min(points, DAILY_XP_CAP - today))
    corrected = any(f.outcome == "wrong" and 0 < f.attempt < fact.attempt for f in source.facts)
    accepted = await conn.fetchval(
        """INSERT INTO mini_app_xp
           (owner,source_type,source,ordinal,variant,points,independent,corrected,occurred)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) ON CONFLICT DO NOTHING RETURNING points""",
        owner, source.source, source.task, fact.ordinal, variant, points, independent,
        corrected, fact.at,
    )
    if accepted:
        await project_league(conn, owner, fact.at, accepted)


async def sync_game(conn: asyncpg.Connection, owner: UUID) -> bool:
    """Consume pending source changes in the caller's transaction."""
    from app.mini_app_awards import earn

    await game_lock(conn, owner)
    pending = await conn.fetch(
        """WITH consumed AS (
               DELETE FROM mini_app_game_dirty WHERE owner=$1 RETURNING source,task
           ) SELECT DISTINCT source,task FROM consumed""", owner,
    )
    if not pending:
        return False
    events = []
    for key in pending:
        if key["source"] == "completion":
            continue
        source = await item(conn, owner, key["source"], key["task"])
        if source is None:
            continue
        facts = source.game_facts if source.game_facts is not None else source.facts
        for fact in facts:
            if fact.outcome in ACTIVITY_OUTCOMES and fact.grade_status != "teacher_confirmed":
                events.append((source, fact))
    for source, fact in sorted(
        events, key=lambda event: (event[1].at, event[0].source, event[0].task, event[1].ordinal),
    ):
        mode = source.mode or source.source
        variant = xp_variant(source)
        added = await conn.fetchval(
            """INSERT INTO mini_app_activity
               (owner,source_type,source,ordinal,variant,number,outcome,assisted,
                used_hint,solution_before,attempt,mode,channel,occurred)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
               ON CONFLICT DO NOTHING RETURNING true""",
            owner, source.source, source.task, fact.ordinal, variant, source.number,
            fact.outcome, fact.assisted, fact.used_hint, fact.solution_before, fact.attempt,
            mode, fact.channel or source.channel, fact.at,
        )
        if (
            added and variant and mode in XP_MODES and source.number <= 19
            and fact.outcome == "correct" and fact.assisted is not None
            and not fact.solution_before
        ):
            await _credit(conn, owner, source, fact, variant)
    from app.mini_app_quests import quests

    now = await conn.fetchval("SELECT clock_timestamp()")
    await earn(conn, owner, now)
    today = now.astimezone(MOSCOW).date()
    quest_epoch = await conn.fetchval("SELECT started_at FROM mini_app_quest_epoch")
    delayed_days = {
        fact.at.astimezone(MOSCOW).date() for _, fact in events if quest_epoch <= fact.at <= now
    }
    for day in sorted(delayed_days - {today}):
        await quests(conn, owner, now, on_day=day)
    return True


async def try_sync_game(conn: asyncpg.Connection, owner: UUID) -> bool:
    try:
        async with conn.transaction():
            return await sync_game(conn, owner)
    except Exception as error:
        # A savepoint restores the queue and game state together on any failure.
        logger.warning("game_projection_failed type=%s", type(error).__name__)
        return False


async def maintain_game(pool: asyncpg.Pool) -> None:
    from app.mini_app_awards import season_activation

    started = False
    while True:
        try:
            async with pool.acquire() as conn:
                if not started:
                    await season_activation(conn, await conn.fetchval("SELECT clock_timestamp()"))
                    started = True
                # Rotate past any temporarily blocked learner to keep independent users current.
                owners = await conn.fetch(
                    """SELECT owner,min(id) AS first FROM mini_app_game_dirty
                       GROUP BY owner ORDER BY first"""
                )
            for record in owners:
                async with pool.acquire() as conn:
                    await try_sync_game(conn, record["owner"])
            async with pool.acquire() as conn, conn.transaction():
                await close_weeks(conn, week_of(await conn.fetchval("SELECT clock_timestamp()")))
        except Exception as error:
            logger.warning("game_queue_unavailable type=%s", type(error).__name__)
        await asyncio.sleep(5)


async def arena(
    conn: asyncpg.Connection, owner: UUID, learner: int, prefs: dict[str, object], now: datetime
) -> dict[str, Any]:
    from app.mini_app_awards import season_progress
    from app.mini_app_quests import quests

    day, day_start, week_start, _ = periods(now)
    tomorrow = day_start + timedelta(days=1)
    xp = await conn.fetchval(
        "SELECT coalesce(sum(points),0) FROM mini_app_xp WHERE owner=$1", owner,
    )
    goal = await conn.fetchval(
        """SELECT count(DISTINCT (source_type,source)) FROM mini_app_activity
           WHERE owner=$1 AND occurred >= $2 AND occurred < $3""",
        owner, day_start, tomorrow,
    )
    days = await conn.fetch(
        """SELECT DISTINCT (occurred AT TIME ZONE 'Europe/Moscow')::date AS active_day
           FROM mini_app_activity WHERE owner=$1 AND occurred <= $2
           ORDER BY active_day DESC""",
        owner, now,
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
    daily_quests, weekly_quests = await quests(conn, owner, now)
    return {
        "level": player_level(xp),
        "timezone": "Europe/Moscow", "day": day, "xp": xp, "streak": streak,
        "daily_goal": {"progress": goal, "target": prefs.get("mini_app_goal", GOAL)},
        "daily_challenges": daily_quests,
        "weekly_challenges": weekly_quests,
        "daily_challenge": {"played": challenge is not None,
                            "correct": challenge["correct"] if challenge else None},
        "league": await standings(conn, owner, learner, week_start.date()),
        "season": await season_progress(conn, owner, now),
    }
