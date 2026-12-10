"""Persist personalized Moscow-period quests and award collection items from learning facts."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import TypedDict
from uuid import UUID

import asyncpg

from app.mini_app_league import MOSCOW


class QuestProgress(TypedDict):
    id: str
    title: str
    progress: int
    target: int


GOALS = {
    "independent_three": ("Решить три задачи самостоятельно", 3, "independent"),
    "numbers_three": ("Самостоятельно решить задачи из трёх номеров", 3, "numbers"),
    "attempt_five": ("Выполнить пять разных заданий", 5, "attempts"),
    "daily_success": ("Решить вызов дня с первой попытки", 1, "challenge"),
    "correct_one": ("Исправить ошибку предыдущего дня", 1, "yesterday_corrections"),
    "active_one": ("Позаниматься один день", 1, "days"),
    "active_two": ("Заниматься два разных дня", 2, "days"),
    "active_three": ("Заниматься три разных дня", 3, "days"),
    "active_four": ("Заниматься четыре разных дня", 4, "days"),
    "active_five": ("Заниматься пять разных дней", 5, "days"),
    "numbers_ten": ("Самостоятельно решить задачи из десяти номеров", 10, "numbers"),
    "numbers_six": ("Самостоятельно решить задачи из шести номеров", 6, "numbers"),
    "independent_thirty": ("Самостоятельно решить 30 разных задач", 30, "independent"),
    "xp_three_hundred": ("Набрать 300 XP", 300, "xp"),
    "correct_three": ("Исправить три ошибки предыдущих дней", 3, "corrections"),
}

ACTIVE_GOALS = ("active_one", "active_two", "active_three", "active_four", "active_five")


# A correction must follow an original error from an earlier Moscow day.
PRIOR_ERRORS = """
    SELECT a.variant, max(a.occurred) AS wrong_at
    FROM mini_app_activity a
    WHERE a.owner=$1 AND a.variant<>'' AND a.outcome='wrong'
      AND a.mode NOT IN ('replay','mistakes') AND a.occurred<$2
    GROUP BY a.variant
"""


def select_goals(
    owner: UUID, period: str, day: date, *, prior_errors: int, yesterday_errors: int,
    challenge_available: bool, available_numbers: int = 19,
    possible_days: int = 5, possible_xp: int = 300,
) -> list[str]:
    if period == "daily":
        turn = (day.toordinal() + owner.int) % 4
        if turn % 2:
            return ["numbers_three", "daily_success" if challenge_available else "attempt_five"]
        return [
            "independent_three",
            "correct_one" if yesterday_errors else "attempt_five",
        ] if turn == 0 else ["independent_three", "attempt_five"]
    turn = (day.toordinal() // 7 + owner.int) % 3
    quality = ("independent_thirty", "xp_three_hundred", "correct_three")[turn]
    if (quality == "correct_three" and prior_errors < 3) or (
        quality == "xp_three_hundred" and possible_xp < 300
    ):
        quality = "independent_thirty"
    diversity = "numbers_three"
    if available_numbers >= 10 and turn != 1:
        diversity = "numbers_ten"
    elif available_numbers >= 6:
        diversity = "numbers_six"
    return [ACTIVE_GOALS[min(possible_days, len(ACTIVE_GOALS)) - 1], diversity, quality]


async def _weekly_capacity(
    conn: asyncpg.Connection, owner: UUID, start: datetime, as_of: datetime,
) -> tuple[int, int]:
    from app.mini_app_economy import DAILY_XP_CAP

    day = as_of.astimezone(MOSCOW).date()
    today = datetime.combine(day, time.min, MOSCOW)
    remaining_days = 7 - day.weekday()
    progress = await conn.fetchrow(
        """SELECT
               (SELECT count(DISTINCT (occurred AT TIME ZONE 'Europe/Moscow')::date)
                FROM mini_app_activity WHERE owner=$1 AND occurred >= $2 AND occurred<$3)
                AS past_days,
               coalesce(sum(points),0) AS weekly_xp,
               coalesce(sum(points) FILTER (WHERE occurred >= $3),0) AS today_xp
           FROM mini_app_xp WHERE owner=$1 AND occurred >= $2 AND occurred<=$4""",
        owner, start, today, as_of,
    )
    remaining_xp = DAILY_XP_CAP * (remaining_days - 1)
    remaining_xp += max(0, DAILY_XP_CAP - progress["today_xp"])
    return progress["past_days"] + remaining_days, progress["weekly_xp"] + remaining_xp


async def _assignment(
    conn: asyncpg.Connection, owner: UUID, period: str, start: datetime, as_of: datetime,
) -> list[str]:
    existing: list[str] | None = await conn.fetchval(
        """SELECT goals FROM mini_app_quest_sets
           WHERE owner=$1 AND period=$2 AND starts_on=$3""",
        owner, period, start.date(),
    )
    if existing is not None:
        return existing
    from app.bot.adaptive import catalog

    available = set(catalog().values())
    errors = await conn.fetchrow(
        f"""SELECT count(*) AS prior, count(*) FILTER(WHERE wrong_at >= $3) AS yesterday
            FROM ({PRIOR_ERRORS}) errors
            WHERE NOT EXISTS (SELECT FROM mini_app_activity r
                  WHERE r.owner=$1 AND r.variant=errors.variant
                    AND r.mode IN ('replay','mistakes') AND r.outcome='correct'
                    AND r.occurred>errors.wrong_at AND r.occurred<$2)""",
        owner, start, start - timedelta(days=1),
    )
    played_wrong = period == "daily" and await conn.fetchval(
        "SELECT NOT correct FROM mini_app_daily_results WHERE owner=$1 AND day=$2",
        owner, start.date(),
    )
    possible_days, possible_xp = (
        await _weekly_capacity(conn, owner, start, as_of) if period == "weekly" else (5, 300)
    )
    goals = select_goals(
        owner, period, start.date(), prior_errors=errors["prior"],
        yesterday_errors=errors["yesterday"],
        challenge_available=not played_wrong and any(6 <= number <= 19 for number in available),
        available_numbers=len(available), possible_days=possible_days, possible_xp=possible_xp,
    )
    await conn.execute(
        """INSERT INTO mini_app_quest_sets(owner,period,starts_on,goals)
           VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING""",
        owner, period, start.date(), goals,
    )
    saved: list[str] | None = await conn.fetchval(
        """SELECT goals FROM mini_app_quest_sets
           WHERE owner=$1 AND period=$2 AND starts_on=$3""",
        owner, period, start.date(),
    )
    assert saved is not None
    return saved


async def _events(
    conn: asyncpg.Connection, owner: UUID, start: datetime, end: datetime, now: datetime,
) -> list[asyncpg.Record]:
    events: list[asyncpg.Record] = await conn.fetch(
        """WITH activity AS (
               SELECT a.* FROM mini_app_activity a
               WHERE a.owner=$1 AND a.occurred >= $2 AND a.occurred<$3 AND a.occurred<=$4
           ), facts AS (
               SELECT 'days' AS metric,(occurred AT TIME ZONE 'Europe/Moscow')::date::text AS key,
                      1 AS amount,occurred,source_type,source FROM activity
               UNION ALL
               SELECT 'attempts',variant,1,occurred,source_type,source FROM activity
               WHERE variant<>'' AND outcome IN ('correct','wrong')
               UNION ALL
               SELECT 'independent',variant,1,occurred,source_type,source FROM activity
               WHERE variant<>'' AND outcome='correct' AND attempt=1 AND assisted=false
                 AND NOT coalesce(solution_before,false)
                 AND number BETWEEN 1 AND 19
                 AND mode IN ('ordinary','scenario','mixed','personal','number','custom')
               UNION ALL
               SELECT 'numbers',number::text,1,occurred,source_type,source FROM activity
               WHERE variant<>'' AND outcome='correct' AND attempt=1 AND assisted=false
                 AND NOT coalesce(solution_before,false)
                 AND number BETWEEN 1 AND 19
                 AND mode IN ('ordinary','scenario','mixed','personal','number','custom')
               UNION ALL
               SELECT 'corrections',a.variant,1,a.occurred,a.source_type,a.source FROM activity a
               WHERE a.variant<>'' AND a.mode IN ('replay','mistakes') AND a.outcome='correct'
                 AND EXISTS (SELECT FROM mini_app_activity e
                    WHERE e.owner=$1 AND e.variant=a.variant AND e.outcome='wrong'
                      AND e.mode NOT IN ('replay','mistakes')
                      AND e.occurred<date_trunc('day',a.occurred,'Europe/Moscow')
                      AND NOT EXISTS (SELECT FROM mini_app_activity r
                          WHERE r.owner=$1 AND r.variant=e.variant AND r.outcome='correct'
                            AND r.mode IN ('replay','mistakes') AND r.occurred>e.occurred
                            AND r.occurred<$2))
               UNION ALL
               SELECT 'yesterday_corrections',a.variant,1,a.occurred,a.source_type,a.source
               FROM activity a
               WHERE a.variant<>'' AND a.mode IN ('replay','mistakes') AND a.outcome='correct'
                 AND EXISTS (SELECT FROM mini_app_activity e
                    WHERE e.owner=$1 AND e.variant=a.variant AND e.outcome='wrong'
                      AND e.mode NOT IN ('replay','mistakes')
                      AND e.occurred >= $2 - interval '24 hours' AND e.occurred<$2
                      AND NOT EXISTS (SELECT FROM mini_app_activity r
                          WHERE r.owner=$1 AND r.variant=e.variant AND r.outcome='correct'
                            AND r.mode IN ('replay','mistakes') AND r.occurred>e.occurred
                            AND r.occurred<$2))
               UNION ALL
               SELECT 'challenge',day::text,1,occurred,NULL,NULL FROM mini_app_daily_results
               WHERE owner=$1 AND correct AND occurred >= $2 AND occurred<$3 AND occurred<=$4
               UNION ALL
               SELECT 'xp',NULL,points,occurred,source_type,source FROM mini_app_xp
               WHERE owner=$1 AND points>0 AND occurred >= $2 AND occurred<$3 AND occurred<=$4
           )
           SELECT f.*,p.session_id
           FROM facts f LEFT JOIN issued_problems p ON p.user_id=$1 AND p.id=
             CASE WHEN f.source_type='ordinary' THEN f.source::uuid END
           ORDER BY occurred,metric,source_type,source,key""",
        owner, start, end, now,
    )
    return events


def measure(
    goals: list[str], events: list[asyncpg.Record],
) -> tuple[Counter[str], dict[str, tuple[datetime, UUID | None]]]:
    targets = {GOALS[goal][2]: GOALS[goal][1] for goal in goals}
    totals: Counter[str] = Counter()
    seen: set[tuple[str, str]] = set()
    achieved: dict[str, tuple[datetime, UUID | None]] = {}
    for event in events:
        metric, key = event["metric"], event["key"]
        if metric not in targets or (key is not None and (metric, key) in seen):
            continue
        if key is not None:
            seen.add((metric, key))
        totals[metric] += event["amount"]
        if totals[metric] >= targets[metric]:
            achieved.setdefault(metric, (event["occurred"], event["session_id"]))
    return totals, achieved


async def quests(
    conn: asyncpg.Connection, owner: UUID, now: datetime, *, on_day: date | None = None,
) -> tuple[list[QuestProgress], list[QuestProgress]]:
    day = on_day or now.astimezone(MOSCOW).date()
    # Delayed facts can first establish a set for a past day. Use that day's
    # remaining week rather than the time at which the queue caught up.
    as_of = min(now, datetime.combine(day, time.max, MOSCOW))
    week = day - timedelta(days=day.weekday())
    results: list[list[QuestProgress]] = []
    awards: list[tuple[UUID, str, datetime, UUID | None]] = []
    for period, begins, length in (("daily", day, 1), ("weekly", week, 7)):
        start = datetime.combine(begins, time.min, MOSCOW)
        end = start + timedelta(days=length)
        goals = await _assignment(conn, owner, period, start, as_of)
        totals, achieved = measure(goals, await _events(conn, owner, start, end, now))
        meters: list[QuestProgress] = []
        for goal in goals:
            title, target, metric = GOALS[goal]
            meters.append({
                "id": goal, "title": title, "progress": min(target, totals[metric]),
                "target": target,
            })
            if metric in achieved:
                code = begins if period == "daily" else end.date()
                awards.append((owner, f"{period}:{code}:{goal}", *achieved[metric]))
        results.append(meters)
    await conn.executemany(
        """INSERT INTO mini_app_awards(owner,award_id,earned_at,earned_session) VALUES($1,$2,$3,$4)
           ON CONFLICT(owner,award_id) DO UPDATE SET earned_at=excluded.earned_at,
             earned_session=excluded.earned_session
           WHERE excluded.earned_at<mini_app_awards.earned_at""",
        awards,
    )
    return results[0], results[1]

