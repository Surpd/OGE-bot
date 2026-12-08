import asyncio
import json
import os
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
import pytest

from app.mini_app_economy import MOSCOW, arena, maintain_game, sync_game, try_sync_game
from app.mini_app_league import join


@pytest.fixture
async def game_db():
    url = os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("requires PostgreSQL")
    schema = f"game_{uuid4().hex}"
    control = await asyncpg.connect(url)
    await control.execute(f'CREATE SCHEMA "{schema}"')
    pool = await asyncpg.create_pool(url, min_size=1, server_settings={"search_path": schema})
    try:
        for path in sorted(Path("migrations").glob("*.sql")):
            if path.name < "0043":
                await pool.execute(path.read_text(encoding="utf-8"))
        yield pool
    finally:
        await pool.close()
        await control.execute(f'DROP SCHEMA "{schema}" CASCADE')
        await control.close()


async def migrate_game(pool: asyncpg.Pool) -> None:
    for path in sorted(Path("migrations").glob("*.sql")):
        if path.name >= "0043":
            await pool.execute(path.read_text(encoding="utf-8"))


async def learner(db: asyncpg.Pool) -> UUID:
    return await db.fetchval("INSERT INTO users(telegram_user_id) VALUES(1) RETURNING id")


async def answer(
    db: asyncpg.Pool, owner: UUID, fingerprint: str, at: datetime, *,
    bot: bool = True, known: bool = True, correct: bool = True, mode: str = "number",
    hint: bool = False,
) -> UUID:
    async with db.acquire() as conn, conn.transaction():
        session = None
        if not bot:
            session = await conn.fetchval(
                """INSERT INTO sessions(user_id,mode,state,finished_at)
                   VALUES($1,'mini_app',jsonb_build_object('mode',$2::text),$3)
                   RETURNING id""", owner, mode, at,
            )
        source = await conn.fetchval(
            """INSERT INTO issued_problems
               (user_id,session_id,family_id,fingerprint,generator_version,snapshot,issued_at)
               VALUES($1,$2,'OGE06-F001-ADD',$3,'test','{}',$4) RETURNING id""",
            owner, session, fingerprint, at - timedelta(seconds=5),
        )
        await conn.execute(
            """INSERT INTO attempts(problem_id,user_id,attempt_no,raw_answer,is_correct,
               created_at,telegram_message_id,used_hint)
               VALUES($1,$2,1,'4',$3,$4,$5,$6)""",
            source, owner, correct, at, source.int % (2**62) if bot and known else None, hint,
        )
        return source


async def drain(pool: asyncpg.Pool, owner: UUID) -> bool:
    async with pool.acquire() as conn, conn.transaction():
        return await sync_game(conn, owner)


async def test_historical_bootstrap_keeps_dates_and_prior_xp(game_db) -> None:
    owner = await learner(game_db)
    now = datetime.now(MOSCOW)
    yesterday = now.replace(hour=13, minute=0) - timedelta(days=1)
    legacy = await answer(game_db, owner, "scored", yesterday, bot=False)
    await game_db.execute(
        """INSERT INTO mini_app_xp(owner,source,variant,points,independent,corrected,occurred)
           VALUES($1,$2,'OGE06-F001-ADD:scored',10,true,false,$3)""", owner, legacy, yesterday,
    )
    await answer(game_db, owner, "unknown-help", yesterday, known=False)
    await answer(game_db, owner, "known", yesterday - timedelta(days=1))
    await answer(game_db, owner, "hinted", yesterday, hint=True)
    await migrate_game(game_db)
    assert await drain(game_db, owner)
    assert not await drain(game_db, owner)
    async with game_db.acquire() as conn, conn.transaction():
        state = await arena(conn, owner, 1, {}, now)
        assert state["xp"] == 25
        assert state["streak"] == 2
        assert state["daily_goal"]["progress"] == 0
        assert state["league"]["xp"] == 0
        assert state["season"]["progress"] == 0
    assert await game_db.fetchval(
        """SELECT earned_at FROM mini_app_awards WHERE owner=$1 AND award_id='independent-1'""",
        owner,
    ) == yesterday - timedelta(days=1)
    assert await game_db.fetchval(
        """SELECT assisted IS NULL FROM mini_app_activity
           WHERE owner=$1 AND variant LIKE '%:unknown-help'""", owner,
    )
    assert await game_db.fetchval(
        """SELECT assisted AND used_hint FROM mini_app_activity
           WHERE owner=$1 AND variant LIKE '%:hinted'""", owner,
    )
    assert await game_db.fetchval(
        """SELECT count(*) FROM mini_app_xp WHERE owner=$1 AND independent""", owner,
    ) == 2


async def test_concurrent_replay_and_caps_apply_across_learning_sources(game_db) -> None:
    owner = await learner(game_db)
    await migrate_game(game_db)
    now = datetime.now(MOSCOW)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    # Process newer points first. Historical XP still has its own day cap.
    await answer(game_db, owner, "tomorrow", day + timedelta(days=1))
    assert await drain(game_db, owner)
    at = day - timedelta(seconds=1)
    await asyncio.gather(
        answer(game_db, owner, "same", at, bot=True),
        answer(game_db, owner, "same", at, bot=False),
    )
    assert sorted(await asyncio.gather(drain(game_db, owner), drain(game_db, owner))) == [
        False, True,
    ]
    assert await game_db.fetchval(
        "SELECT count(*) FROM mini_app_xp WHERE owner=$1 AND variant LIKE '%:same'", owner,
    ) == 1
    assert await game_db.fetchval(
        "SELECT count(*) FROM mini_app_activity WHERE owner=$1 AND variant LIKE '%:same'", owner,
    ) == 2
    for index in range(10):
        await answer(game_db, owner, f"day-{index}", at, bot=bool(index % 2))
    await answer(game_db, owner, "scored-mode", at, bot=False, mode="exam")
    await answer(game_db, owner, "wrong", at, correct=False)
    assert await drain(game_db, owner)
    assert await game_db.fetchval(
        "SELECT sum(points) FROM mini_app_xp WHERE owner=$1 AND occurred<$2", owner, day,
    ) == 100
    assert await game_db.fetchval(
        "SELECT count(*) FROM mini_app_activity WHERE owner=$1 AND occurred<$2", owner, day,
    ) == 14
    capped = await game_db.fetchval(
        "SELECT variant FROM mini_app_xp WHERE owner=$1 AND points=0", owner,
    )
    await answer(game_db, owner, capped.split(":", 1)[1], day)
    assert await drain(game_db, owner)
    assert await game_db.fetch(
        "SELECT points FROM mini_app_xp WHERE owner=$1 AND variant=$2", owner, capped,
    ) == [(0,)]
    async with game_db.acquire() as conn, conn.transaction():
        state = await arena(conn, owner, 1, {}, now)
        assert state["daily_goal"]["progress"] == 1


async def test_failed_game_projection_retries_committed_answer(game_db, monkeypatch) -> None:
    owner = await learner(game_db)
    await migrate_game(game_db)
    from app import mini_app_awards

    at = datetime.now(MOSCOW)
    async with game_db.acquire() as conn, conn.transaction():
        await join(conn, owner, 1, at)
    source = await answer(game_db, owner, "durable", at)
    earn = mini_app_awards.earn

    async def unavailable(*args):
        raise RuntimeError("game temporarily unavailable")

    monkeypatch.setattr(mini_app_awards, "earn", unavailable)
    async with game_db.acquire() as conn:
        assert not await try_sync_game(conn, owner)
    assert await game_db.fetchval("SELECT is_correct FROM attempts WHERE problem_id=$1", source)
    assert not await game_db.fetchval("SELECT EXISTS(SELECT FROM mini_app_xp)")
    monkeypatch.setattr(mini_app_awards, "earn", earn)
    worker = asyncio.create_task(maintain_game(game_db))
    try:
        for _ in range(100):
            if await game_db.fetchval("SELECT EXISTS(SELECT FROM mini_app_xp)"):
                break
            await asyncio.sleep(0.05)
        assert await game_db.fetchval("SELECT points FROM mini_app_xp WHERE owner=$1", owner) == 10
        assert await game_db.fetchval(
            "SELECT points FROM mini_app_league_entries WHERE owner=$1", owner,
        ) == 10
        assert await game_db.fetchval(
            """SELECT EXISTS(SELECT FROM mini_app_awards
               WHERE owner=$1 AND award_id='independent-1')""",
            owner,
        )
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


async def test_error_replay_uses_original_attempt_dates_without_xp(game_db) -> None:
    owner = await learner(game_db)
    await migrate_game(game_db)
    today = datetime.now(MOSCOW).replace(hour=0, minute=0, second=0, microsecond=0)
    wrong_at = today - timedelta(seconds=1)
    original = await answer(game_db, owner, "error", wrong_at, correct=False)
    replay = await game_db.fetchval(
        """INSERT INTO training_error_replays
           (user_id,source_type,source_id,status,attempt_count,attempts,finished_at)
           VALUES($1,'ordinary',$2,'solved',2,$3,$4) RETURNING id""",
        owner, original, json.dumps([
            {"attempt_no": 1, "created_at": wrong_at.isoformat(),
             "is_correct": False, "used_hint": False},
            {"attempt_no": 2, "created_at": today.isoformat(),
             "is_correct": True, "used_hint": True},
        ]), today,
    )
    assert await drain(game_db, owner)
    assert await game_db.fetch(
        """SELECT occurred,outcome,assisted FROM mini_app_activity
           WHERE owner=$1 AND source_type='replay' AND source=$2 ORDER BY ordinal""",
        owner, str(replay),
    ) == [(wrong_at, "wrong", False), (today, "correct", True)]
    assert not await game_db.fetchval("SELECT EXISTS(SELECT FROM mini_app_xp)")
    assert await game_db.fetchval(
        "SELECT earned_at FROM mini_app_awards WHERE owner=$1 AND award_id='corrections-1'", owner,
    ) == today


async def test_long_archive_survives_interrupted_projection(game_db) -> None:
    owner = await learner(game_db)
    await game_db.execute(
        """WITH variants AS (
            INSERT INTO issued_problems
                (user_id,family_id,fingerprint,generator_version,snapshot,issued_at)
            SELECT $1,'OGE06-F001-ADD','archive-'||i,'test','{}',
                   timestamptz '2025-01-01 12:00:00+03'+i*interval '1 hour'
            FROM generate_series(1,512) AS i RETURNING id,issued_at
        )
        INSERT INTO attempts(problem_id,user_id,attempt_no,raw_answer,is_correct,
                             created_at,telegram_message_id,used_hint)
        SELECT id,$1,1,'4',true,issued_at+interval '1 minute',row_number() OVER (),false
        FROM variants""", owner,
    )
    await migrate_game(game_db)
    async with game_db.acquire() as conn:
        transaction = conn.transaction()
        await transaction.start()
        try:
            assert await sync_game(conn, owner)
        finally:
            await transaction.rollback()
    assert not await game_db.fetchval(
        "SELECT count(*) FROM mini_app_activity WHERE owner=$1", owner,
    )
    assert await drain(game_db, owner)
    assert not await drain(game_db, owner)
    totals = await game_db.fetchrow(
        """SELECT count(*) AS activity,count(DISTINCT (occurred AT TIME ZONE 'Europe/Moscow')::date)
           AS days FROM mini_app_activity WHERE owner=$1""", owner,
    )
    assert totals and totals["activity"] == 512 and totals["days"] == 22
    assert await game_db.fetchval(
        "SELECT sum(points) FROM mini_app_xp WHERE owner=$1", owner,
    ) == 2200
