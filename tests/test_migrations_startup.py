import asyncio
import os
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import asyncpg
import pytest

from app.config import get_settings
from app.main import _migration_files, create_app
from app.persistence.repository import PostgresRepository, read_migration


async def _create_test_database(database_url: str) -> tuple[asyncpg.Connection, str, str]:
    admin = await asyncpg.connect(database_url)
    database_name = f"oge_migrations_{uuid4().hex}"
    await admin.execute(f'CREATE DATABASE "{database_name}"')
    parsed = urlsplit(database_url)
    test_url = urlunsplit(
        (parsed.scheme, parsed.netloc, f"/{database_name}", parsed.query, parsed.fragment)
    )
    return admin, database_name, test_url


async def _drop_test_database(admin: asyncpg.Connection, database_name: str) -> None:
    await admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
    await admin.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("seed_count", [0, 6, 36])
async def test_create_app_lifespan_applies_ordered_migrations_idempotently(
    monkeypatch: pytest.MonkeyPatch,
    seed_count: int,
) -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not configured")
    admin, database_name, test_url = await _create_test_database(database_url)
    seed_pool = await asyncpg.create_pool(test_url)
    try:
        for number, migration in enumerate(_migration_files(), 1):
            if number > seed_count:
                break
            await seed_pool.execute(await read_migration(str(migration)))
        if seed_count == 36:
            await seed_pool.execute(
                "INSERT INTO telegram_updates (update_id,status) VALUES (101,'processed')"
            )
    finally:
        await seed_pool.close()

    monkeypatch.setenv("DATABASE_URL", test_url)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:TEST_TOKEN")
    get_settings.cache_clear()
    app = create_app()
    expected_versions = [migration.name for migration in _migration_files()]

    try:

        async def start_and_read_versions(app_instance) -> list[str]:
            async with app_instance.router.lifespan_context(app_instance):
                repository = cast(PostgresRepository, app_instance.state.repository)
                rows = await repository._pool.fetch(
                    "SELECT version FROM app_schema_migrations ORDER BY version"
                )
                return [row["version"] for row in rows]

        concurrent_results = await asyncio.gather(
            start_and_read_versions(create_app()),
            start_and_read_versions(create_app()),
        )
        assert concurrent_results == [expected_versions, expected_versions]
        assert {
            "0007_task14_sessions.sql",
            "0008_task13_sessions.sql",
            "0009_task8_sessions.sql",
            "0011_task11_sessions.sql",
        }.issubset(expected_versions)
        assert [int(version[:4]) for version in expected_versions] == sorted(
            int(version[:4]) for version in expected_versions
        )

        async with app.router.lifespan_context(app):
            repository = cast(PostgresRepository, app.state.repository)
            rows = await repository._pool.fetch(
                "SELECT version FROM app_schema_migrations ORDER BY version"
            )
            assert [row["version"] for row in rows] == expected_versions
            if seed_count == 36:
                assert await repository._pool.fetchval(
                    "SELECT status FROM telegram_updates WHERE update_id=101 AND bot_id=0"
                ) == "processed"
                assert await repository.claim_update(101)
                await repository.finish_update(101)
                assert not await repository.claim_update(101)
            assert await repository._pool.fetchval(
                "SELECT to_regclass('sessions_one_active_task8_per_user') IS NOT NULL"
            )
            assert await repository._pool.fetchval(
                "SELECT to_regclass('sessions_one_active_task11_per_user') IS NOT NULL"
            )
            assert await repository._pool.fetchval(
                "SELECT to_regclass('sessions_one_active_task19_per_user') IS NOT NULL"
            )
            assert await repository._pool.fetchval(
                "SELECT to_regclass('oge15_one_open_session_per_story_mode') IS NOT NULL"
            )
            assert await repository._pool.fetchval(
                "SELECT to_regclass('oge15_one_foreground_session_per_user') IS NOT NULL"
            )
            assert await repository._pool.fetchval(
                "SELECT to_regclass('oge15_one_open_session_per_user') IS NULL"
            )
            assert (
                await repository._pool.fetch(
                    Path("scripts/preflight_active_sessions.sql").read_text(encoding="utf-8")
                )
                == []
            )
    finally:
        get_settings.cache_clear()
        await _drop_test_database(admin, database_name)


@pytest.mark.asyncio
async def test_read_only_active_session_preflight_reports_supported_task_modes() -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not configured")
    admin, database_name, test_url = await _create_test_database(database_url)
    pool = await asyncpg.create_pool(test_url)
    try:
        await pool.execute(await read_migration("migrations/0001_foundation.sql"))
        for mode in ("task14", "task13", "task8", "task11"):
            user_id = await pool.fetchval(
                "INSERT INTO users (telegram_user_id) VALUES ($1) RETURNING id",
                int(uuid4().int % (2**62)) + 1,
            )
            await pool.execute(
                "INSERT INTO sessions (user_id, mode, state) VALUES ($1, $2, '{}'::jsonb), "
                "($1, $2, '{}'::jsonb)",
                user_id,
                mode,
            )
        before = await pool.fetchval("SELECT count(*) FROM sessions")
        query = Path("scripts/preflight_active_sessions.sql").read_text(encoding="utf-8")
        rows = await pool.fetch(query)
        after = await pool.fetchval("SELECT count(*) FROM sessions")
        assert before == after == 8
        assert [row["mode"] for row in rows] == ["task14", "task13", "task8", "task11"]
        assert all(row["affected_users"] == 1 for row in rows)
        assert all(row["affected_sessions"] == 2 for row in rows)
    finally:
        await pool.close()
        await _drop_test_database(admin, database_name)


@pytest.mark.asyncio
async def test_create_app_fails_before_unique_index_without_changing_duplicate_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not configured")
    admin, database_name, test_url = await _create_test_database(database_url)
    seed_pool = await asyncpg.create_pool(test_url)
    try:
        await seed_pool.execute(await read_migration("migrations/0001_foundation.sql"))
        user_id = await seed_pool.fetchval(
            "INSERT INTO users (telegram_user_id) VALUES ($1) RETURNING id",
            int(uuid4().int % (2**62)) + 1,
        )
        await seed_pool.execute(
            "INSERT INTO sessions (user_id, mode, state) VALUES ($1, 'task8', '{}'::jsonb), "
            "($1, 'task8', '{}'::jsonb)",
            user_id,
        )
    finally:
        await seed_pool.close()

    monkeypatch.setenv("DATABASE_URL", test_url)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:TEST_TOKEN")
    get_settings.cache_clear()
    app = create_app()
    try:
        with pytest.raises(RuntimeError, match="duplicate active task8 sessions"):
            async with app.router.lifespan_context(app):
                pytest.fail("Startup must stop before creating an index over duplicate sessions")

        verify_pool = await asyncpg.create_pool(test_url)
        try:
            assert (
                await verify_pool.fetchval(
                    "SELECT count(*) FROM sessions WHERE user_id=$1 AND mode='task8' "
                    "AND finished_at IS NULL",
                    user_id,
                )
                == 2
            )
            assert await verify_pool.fetchval(
                "SELECT to_regclass('sessions_one_active_task8_per_user') IS NULL"
            )
        finally:
            await verify_pool.close()
    finally:
        get_settings.cache_clear()
        await _drop_test_database(admin, database_name)


@pytest.mark.asyncio
async def test_main_migrations_upgrade_adds_only_mixed_training_and_preserves_task17(
    monkeypatch, tmp_path
):
    """Upgrade the exact main migration prefix, then retry without reapplying it."""
    from app import main
    from app.math.oge17_generator import generate

    url = os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not configured")
    admin, name, test_url = await _create_test_database(url)
    pool = await asyncpg.create_pool(test_url)
    try:
        all_files = _migration_files()
        assert [int(p.name[:4]) for p in all_files] == list(range(1, len(all_files) + 1))
        assert all_files[19].name == "0020_training_error_replays.sql"
        assert all_files[20].name == "0021_part2_bank.sql"
        files = [migration for migration in all_files if int(migration.name[:4]) <= 19]
        assert files[-1].name == "0019_mixed_training.sql"
        for migration in files[:-1]:
            (tmp_path / migration.name).write_text(migration.read_text())
        with monkeypatch.context() as patch:
            patch.setattr(main, "_MIGRATIONS_DIR", tmp_path)
            await main._run_schema_migrations(pool)
        repo = PostgresRepository(pool)
        await repo.ensure_task17_session(170016)
        snapshot = generate("OGE17-R03", 42).to_snapshot()
        await repo.advance_task17_problem(170016, None, [snapshot])
        before = await pool.fetch(
            "SELECT version, applied_at FROM app_schema_migrations ORDER BY version"
        )
        await main._run_schema_migrations(pool)
        await main._run_schema_migrations(pool)
        after = await pool.fetch(
            "SELECT version, applied_at FROM app_schema_migrations ORDER BY version"
        )
        assert after[:len(before)] == before
        assert [row["version"] for row in after[len(before):]] == [
            "0019_mixed_training.sql",
            "0020_training_error_replays.sql",
            *(path.name for path in all_files[20:]),
        ]
        restored = await PostgresRepository(pool).task17_state(170016)
        assert restored["problem"] == snapshot
        assert await pool.fetchval(
            "SELECT to_regclass('sessions_one_active_task16_per_user') IS NOT NULL"
        )
        assert await pool.fetchval(
            "SELECT to_regclass('sessions_one_active_task17_per_user') IS NOT NULL"
        )
        assert await pool.fetchval(
            "SELECT to_regclass('sessions_one_active_task19_per_user') IS NOT NULL"
        )
    finally:
        await pool.close()
        await _drop_test_database(admin, name)


@pytest.mark.asyncio
async def test_mini_app_game_upgrade_preserves_legacy_data_with_feature_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from datetime import UTC, date, datetime

    from app import main
    from app.mini_app_league import standings

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not configured")
    admin, name, test_url = await _create_test_database(database_url)
    try:
        seed_pool = await asyncpg.create_pool(test_url)
        try:
            for migration in _migration_files():
                if int(migration.name[:4]) <= 42:
                    (tmp_path / migration.name).write_bytes(migration.read_bytes())
            with monkeypatch.context() as patch:
                patch.setattr(main, "_MIGRATIONS_DIR", tmp_path)
                await main._run_schema_migrations(seed_pool)
            user = 876543
            owner = await seed_pool.fetchval(
                """INSERT INTO users(telegram_user_id,preferences)
                   VALUES($1,'{"mini_app_ranked":true}') RETURNING id""", user,
            )
            problem = await seed_pool.fetchval(
                """INSERT INTO issued_problems(
                       user_id,family_id,generator_version,fingerprint,snapshot
                   ) VALUES($1,'OGE06-F001-ADD','test','clear','{}') RETURNING id""", owner,
            )
            occurred = datetime(2026, 11, 23, 12, tzinfo=UTC)
            week = date(2026, 11, 23)
            await seed_pool.execute(
                """INSERT INTO attempts(problem_id,user_id,attempt_no,raw_answer,is_correct,
                                        created_at)
                   VALUES($1,$2,2,'4',true,$3)""", problem, owner, occurred,
            )
            await seed_pool.execute(
                """INSERT INTO mini_app_xp VALUES
                   ($1,$2,'OGE06-F001-ADD:clear',5,false,true,$3)""", owner, problem, occurred,
            )
            await seed_pool.execute(
                "INSERT INTO mini_app_awards VALUES($1,'xp-50',$2)", owner, occurred,
            )
            await seed_pool.execute(
                "INSERT INTO mini_app_league_entries VALUES($1,$2,0,false,5)", owner, week,
            )
        finally:
            await seed_pool.close()

        monkeypatch.setenv("DATABASE_URL", test_url)
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:TEST_TOKEN")
        monkeypatch.setenv("MINI_APP_ENABLED", "false")
        get_settings.cache_clear()
        app = create_app()
        async with app.router.lifespan_context(app):
            repo = cast(PostgresRepository, app.state.repository)
            async with repo._pool.acquire() as conn, conn.transaction():
                stored_owner = await conn.fetchval(
                    "SELECT id FROM users WHERE telegram_user_id=$1", user,
                )
                assert stored_owner == owner
                xp = await conn.fetchrow("SELECT * FROM mini_app_xp WHERE owner=$1", owner)
                assert (xp["source"], xp["source_type"], xp["ordinal"]) == (
                    str(problem), "ordinary", 2,
                )
                assert (xp["points"], xp["occurred"]) == (5, occurred)
                award = await conn.fetchrow("SELECT * FROM mini_app_awards WHERE owner=$1", owner)
                assert (award["award_id"], award["earned_at"], award["seen_at"]) == (
                    "xp-50", occurred, None,
                )
                assert await conn.fetchval("SELECT count(*) FROM mini_app_season_epoch") == 0
                assert await conn.fetchval("SELECT count(*) FROM mini_app_activity") == 0
                assert await conn.fetchval(
                    "SELECT task FROM mini_app_game_dirty WHERE owner=$1", owner,
                ) == str(problem)
                league = await standings(conn, owner, user, week)
                assert not league["opted_in"] and league["xp"] == 0
                assert await conn.fetchval(
                    "SELECT points FROM mini_app_league_entries WHERE owner=$1 AND week=$2",
                    owner, week,
                ) == 5
            # A process can stop after committing the SQL and before recording its version.
            versions = ["0046_mini_app_quests.sql", "0047_mini_app_league_consent.sql"]
            epoch = await repo._pool.fetchval("SELECT started_at FROM mini_app_quest_epoch")
            await repo._pool.execute(
                "INSERT INTO mini_app_league_consent(owner,joined_at) VALUES($1,$2)",
                owner, occurred,
            )
            await repo._pool.execute(
                "DELETE FROM app_schema_migrations WHERE version=ANY($1::text[])", versions,
            )
            await main._run_schema_migrations(repo._pool)
            assert await repo._pool.fetchval(
                "SELECT count(*) FROM app_schema_migrations WHERE version=ANY($1::text[])",
                versions,
            ) == len(versions)
            assert await repo._pool.fetchval(
                "SELECT started_at FROM mini_app_quest_epoch"
            ) == epoch
            assert await repo._pool.fetchval(
                "SELECT joined_at FROM mini_app_league_consent WHERE owner=$1", owner,
            ) == occurred
    finally:
        get_settings.cache_clear()
        await _drop_test_database(admin, name)
