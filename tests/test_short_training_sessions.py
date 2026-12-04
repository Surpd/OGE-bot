import asyncio
import json
from uuid import UUID, uuid4

import pytest


def candidate(family: str, fingerprint: str) -> dict[str, object]:
    return {
        "problem_id": str(uuid4()),
        "family_id": family,
        "generator_version": "test-v1",
        "fingerprint": fingerprint,
        "correct_answer": "1",
        "hints": ["hint"],
        "solution": ["solution"],
    }


async def test_strategy_validation_and_cold_start(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    session = Session(PostgresRepository(bank_pool), 1)
    with pytest.raises(ValueError):
        await session.start(["f"] * 4)
    with pytest.raises(ValueError):
        await session.start(["f"] * 5, strategy="number")
    await session.start([f"f{i}" for i in range(5)], strategy="personal", scope={"reasons": []})
    row = await session.current()
    assert row["strategy"] == "personal" and row["revision"] == 0


async def test_similar_uses_next_slot_and_revision_is_callback_safe(bank_pool):
    from app.adaptive.session import Session, SessionDifficulty
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family, "other-1", "other-2", "other-3", "other-4"])
    row = await session.current()
    first = candidate(family, "fresh-a")
    assert await session.save(row, family, first)
    row = await session.current()
    assert await session.act(
        row["problem"], None, "answer", raw="0", correct=False, message_id=11,
        session_id=row["id"], position=0, revision=0,
    ) == "issued"
    assert await session.act(
        row["problem"], None, "answer", raw="0", correct=False, message_id=12,
        session_id=row["id"], position=0, revision=0,
    ) == "failed"
    assert await bank_pool.fetchval(
        "SELECT solution_viewed_at IS NOT NULL FROM issued_problems WHERE id=$1", row["problem"]
    )
    results = await asyncio.gather(*[
        session.choose_similar(row["id"], 0, row["problem"], revision=0) for _ in range(2)
    ])
    assert sorted(results) == ["next", "stale"]
    next_row = await session.current()
    assert next_row["position"] == 1 and next_row["revision"] == 1
    second = candidate(family, "fresh-b")
    assert await session.save(next_row, family, second)
    slot = await bank_pool.fetchrow(
        "SELECT position,selection FROM adaptive_slots WHERE problem=$1",
        UUID(str(second["problem_id"])),
    )
    assert tuple(slot) == (1, "similar")
    assert await session.difficulties(row["id"]) == {
        family: SessionDifficulty(1, ("mistake", "failed")),
    }
    assert await session.difficulties(row["id"], from_position=1) == {}
    from app.adaptive.store import sync
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, next_row["owner"])
    assert set(await session.seen(next_row["owner"], family)) == {"fresh-a", "fresh-b"}


async def test_finish_is_idempotent_and_summary_deltas_are_persisted(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5, strategy="family", scope={"family": family})
    row = await session.current()
    item = candidate(family, "only")
    assert await session.save(row, family, item)
    row = await session.current()
    assert await session.act(
        row["problem"], None, "solution", session_id=row["id"], position=0, revision=0
    ) == "solution"
    assert await session.act(
        row["problem"], None, "finish", session_id=row["id"], position=0, revision=0
    ) == "finished"
    assert await session.act(
        row["problem"], None, "finish", session_id=row["id"], position=0, revision=0
    ) == "stale"
    totals = await session.totals(row["id"])
    assert dict(totals) == {
        "issued": 1,
        "completed": 1,
        "attempted": 0,
        "wrong_tasks": 0,
        "solved": 0,
        "hinted": 0,
        "reviewed": 1,
        "skipped": 0,
        "independent": 0,
        "fresh": 1,
    }
    first = await session.summary_deltas(row["id"])
    second = await session.summary_deltas(row["id"])
    assert [dict(value) for value in first] == [dict(value) for value in second]
    assert await bank_pool.fetchval(
        "SELECT count(*) FROM adaptive_session_deltas WHERE session_id=$1", row["id"]
    ) == len(first)


async def test_exhausted_similar_does_not_consume_a_position(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family, "next-family", "a", "b", "c"])
    row = await session.current()
    assert await session.save(row, family, candidate(family, "fresh-a"))
    row = await session.current()
    assert await session.act(row["problem"], None, "skip") == "skip"
    assert await session.choose_similar(row["id"], 0, row["problem"], revision=0) == "next"
    assert await session.cancel_similar(row["id"], 1, revision=1) == "exhausted"
    restored = await session.current()
    assert restored["position"] == 0 and restored["problem"] == row["problem"]
    assert restored["revision"] == 2
    assert __import__("json").loads(restored["plan"])[1] == "next-family"


async def test_summary_keeps_position_delta_when_same_family_changes_elsewhere(bank_pool):
    """A later ordinary event must not become the personal session's reported change."""
    from app.adaptive.session import Session
    from app.adaptive.store import sync
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5)
    row = await session.current()
    assert await session.save(row, family, candidate(family, "personal"))
    row = await session.current()
    assert await session.act(row["problem"], None, "answer", raw="0", message_id=1) == "issued"
    assert await session.act(row["problem"], None, "finish") == "finished"
    external = candidate(family, "external")
    await bank_pool.execute(
        """INSERT INTO issued_problems(id,user_id,family_id,generator_version,
        fingerprint,snapshot,outcome) VALUES($1,$2,$3,'test',$4,'{}','solved')""",
        UUID(str(external["problem_id"])), row["owner"], family, external["fingerprint"],
    )
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute("SET LOCAL bop.adaptive='on'")
        await conn.execute(
            """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
            telegram_message_id) VALUES($1,$2,1,'1',true,99)""",
            row["owner"], UUID(str(external["problem_id"])),
        )
        await sync(conn, row["owner"], rebuild=True)
    deltas = await session.summary_deltas(row["id"])
    assert deltas
    stored = await bank_pool.fetchval(
        "SELECT to_jsonb(a) FROM adaptive_sessions a WHERE a.id=$1", row["id"],
    )
    result = await session.result_deltas(row["id"], 0, 1)
    assert result is not None and result.strategy == "personal"
    assert [{key: event[key] for key in delta.keys()}
            for event, delta in zip(result.deltas, deltas, strict=True)] == [
                dict(delta) for delta in deltas
            ]
    empty = await session.result_deltas(row["id"], 1, 5)
    assert empty is not None and not empty.deltas
    outsider = Session(PostgresRepository(bank_pool), 9999)
    assert await outsider.result_deltas(row["id"], 0, 1) is None
    assert await bank_pool.fetchval(
        "SELECT to_jsonb(a) FROM adaptive_sessions a WHERE a.id=$1", row["id"],
    ) == stored
    current = await bank_pool.fetchval(
        "SELECT state FROM adaptive_skills WHERE owner=$1 AND skill=$2", row["owner"], family
    )
    current = json.loads(current) if isinstance(current, str) else current
    personal_after = deltas[-1]["after_state"]
    if isinstance(personal_after, str):
        personal_after = json.loads(personal_after)
    assert personal_after != {key: current[key] for key in personal_after}


async def test_save_rechecks_freshness_across_mixed_history(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    family, fingerprint = "OGE09-L1", "already-in-mixed"
    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    mixed = await bank_pool.fetchval(
        "INSERT INTO mixed_training_sessions(user_id,state) VALUES($1,'{}') RETURNING id", owner
    )
    await bank_pool.execute(
        """INSERT INTO mixed_training_problems(id,session_id,number,family_id,fingerprint,
        snapshot,snapshot_sha256) VALUES($1,$2,9,$3,$4,'{}',$5)""",
        uuid4(), mixed, family, fingerprint, "0" * 64,
    )
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5)
    row = await session.current()
    assert not await session.save(row, family, candidate(family, fingerprint))
    assert (await session.current())["problem"] is None


async def test_similar_and_next_have_one_revision_winner(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family, "original-next", "a", "b", "c"])
    row = await session.current()
    assert await session.save(row, family, candidate(family, "race"))
    row = await session.current()
    assert await session.act(row["problem"], None, "skip", revision=0) == "skip"
    results = await asyncio.gather(
        session.choose_similar(row["id"], 0, row["problem"], revision=0),
        session.act(
            row["problem"], None, "next", session_id=row["id"], position=0, revision=0
        ),
    )
    assert results.count("stale") == 1 and results.count("next") == 1
    current = await session.current()
    assert current["position"] == 1 and current["revision"] == 1


async def test_personal_toggle_invalidates_old_session_actions(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    repo = PostgresRepository(bank_pool)
    session = Session(repo, 1)
    await session.start(["OGE09-L1"] * 5)
    row = await session.current()
    assert await session.save(row, "OGE09-L1", candidate("OGE09-L1", "toggle"))
    row = await session.current()
    await repo.set_personal_enabled(1, False)
    assert await session.act(row["problem"], None, "skip", revision=0) == "stale"
    assert (await session.current())["outcome"] == "issued"


async def test_router_resumes_short_session_after_repository_restart(bank_pool, monkeypatch):
    from unittest.mock import AsyncMock

    from app.adaptive.session import Session
    from app.bot import adaptive, router
    from app.config import get_settings
    from app.persistence.repository import PostgresRepository

    monkeypatch.setenv("OGE_ADAPTIVE_ENABLED", "true")
    get_settings.cache_clear()
    try:
        repo = PostgresRepository(bank_pool)
        await repo.save_user_state(1, "task9")
        session = Session(repo, 1)
        await session.start(["OGE09-L1"] * 5)
        row = await session.current()
        assert row and await repo.last_training_mode(1) == "adaptive"
        restarted = PostgresRepository(bank_pool)
        assert await router._has_resumable_session(restarted, 1)
        rendered = AsyncMock()
        monkeypatch.setattr(adaptive, "present", rendered)
        message = AsyncMock()
        message.from_user.id = 1
        await router.continue_session(message, restarted)
        rendered.assert_awaited_once_with(message, restarted, 1)
        assert (await Session(restarted, 1).current())["id"] == row["id"]
        assert await restarted.user_state(1) == "adaptive"
    finally:
        get_settings.cache_clear()


async def test_finished_short_session_restores_last_ordinary_resume(bank_pool):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    repo = PostgresRepository(bank_pool)
    await repo.save_user_state(1, "task9")
    session = Session(repo, 1)
    await session.start(["OGE09-L1"] * 5)
    row = await session.current()
    assert await session.act(None, None, "finish", session_id=row["id"], position=0) == "finished"
    assert await repo.last_training_mode(1) == "task9"


@pytest.mark.parametrize("action", ["skip", "solution"])
async def test_fifth_terminal_action_finishes_atomically(bank_pool, action):
    from app.adaptive.session import Session
    from app.persistence.repository import PostgresRepository

    session = Session(PostgresRepository(bank_pool), 1)
    family = "OGE09-L1"
    await session.start([family] * 5)
    for position in range(5):
        row = await session.current()
        assert await session.save(row, family, candidate(family, f"terminal-{position}"))
        row = await session.current()
        result = await session.act(row["problem"], None, action, revision=position)
        if position < 4:
            assert result == action
            assert await session.act(row["problem"], None, "next", revision=position) == "next"
        else:
            assert result == f"completed_{action}"
    assert await session.current() is None

@pytest.mark.parametrize("failures", [2, 5])
async def test_five_voluntary_similar_tasks_close_gap_or_report_five_failures(bank_pool, failures):
    from app.adaptive.session import Session
    from app.adaptive.store import sync
    from app.bot.adaptive import generate
    from app.bot.mixed_training import _is_correct
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5, strategy="family", scope={"family": family})
    for position in range(5):
        row = await session.current()
        assert row["position"] == position
        problem = generate(family, await session.seen(row["owner"], family))
        assert problem and await session.save(row, family, problem)
        row = await session.current()
        correct = position >= failures
        raw = str(problem["correct_answer"]) if correct else "-987654321"
        assert _is_correct(9, problem, raw) is correct
        for attempt in range(1 if correct else 2):
            result = await session.act(
                row["problem"], None, "answer", raw=raw, correct=correct,
                message_id=position * 2 + attempt + 100,
            )
        outcome = "solved" if correct else "failed"
        if position < 4:
            assert result == outcome
            assert await session.choose_similar(row["id"], position, row["problem"]) == "next"
        else:
            assert result == outcome
            assert await session.act(row["problem"], None, "finish") == "finished"
    assert await session.current() is None
    totals = await session.totals(row["id"])
    assert (totals["completed"], totals["independent"], totals["reviewed"]) == (
        5, 5 - failures, failures,
    )
    assert totals["wrong_tasks"] == failures
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, row["owner"], rebuild=True)
    deltas = await session.summary_deltas(row["id"])
    closures = [d["position"] for d in deltas if d["reason"] == "gap_closed"]
    assert closures == ([4] if failures == 2 else [])


@pytest.mark.parametrize("strategy", ["family", "number"])
async def test_open_practice_preserves_checkpoints_and_cumulative_results(bank_pool, strategy):
    from app.adaptive.session import Session, at_checkpoint
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    block = [family] * 5
    scope = {"family": family} if strategy == "family" else {"number": 9}
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start(block, strategy=strategy, scope=scope)
    for position in range(16):
        row = await session.current()
        assert row["position"] == position
        assert await session.save(row, family, candidate(family, f"task-{position}"))
        row = await session.current()
        solved = position % 5 != 4
        if solved:
            assert await session.act(
                row["problem"], None, "answer", raw="1", correct=True, message_id=position + 100,
            ) == "solved"
        else:
            assert await session.act(row["problem"], None, "skip") == "skip"
        row = await session.current()
        if solved and position < 15:
            assert await session.act(row["problem"], None, "next") == "next"
            continue
        if position == 15:
            assert await session.act(row["problem"], None, "finish") == "finished"
            break
        assert at_checkpoint(row)
        assert await session.act(row["problem"], None, "next") == "stale"
        totals = await session.totals(row["id"], from_position=position - 4)
        assert (totals["issued"], totals["solved"], totals["independent"], totals["skipped"]) == (
            5, 4, 4, 1,
        )
        assert totals["wrong_tasks"] == 0
        assert await session.act(row["problem"], None, "menu") == "paused"
        session = Session(PostgresRepository(bank_pool), 1)
        await session.start([])
        resumed = await session.current()
        assert resumed["id"] == row["id"] and at_checkpoint(resumed)
        results = await asyncio.gather(*(
            session.act(
                row["problem"], None, "continue", revision=row["revision"], next_block=block,
            )
            for _ in range(2)
        ))
        assert sorted(results) == ["next", "stale"]
    assert await session.current() is None
    totals = await session.totals(row["id"])
    assert (totals["issued"], totals["solved"], totals["independent"], totals["skipped"]) == (
        16, 13, 13, 3,
    )

async def test_continue_follows_last_mode_and_ignores_personal_toggle_for_mixed(
    bank_pool, monkeypatch,
):
    from app.adaptive.session import Session
    from app.bot.router import _resume_mode
    from app.config import get_settings
    from app.persistence.repository import PostgresRepository

    monkeypatch.setenv("OGE_ADAPTIVE_ENABLED", "true")
    get_settings.cache_clear()
    repo = PostgresRepository(bank_pool)
    try:
        await repo.save_user_state(1, "task6")
        store = Session(repo, 1)
        await store.start(["OGE09-L1"] * 5, strategy="mixed")
        await repo.set_personal_enabled(1, False)
        assert await _resume_mode(repo, 1) == "adaptive"
        await repo.save_user_state(1, "task9")
        assert await _resume_mode(repo, 1) == "task9"
        await store.start([])
        row = await store.current()
        await store.act(None, None, "finish", session_id=row["id"], position=0)
        assert await _resume_mode(repo, 1) == "task9"
    finally:
        get_settings.cache_clear()

@pytest.mark.parametrize("backfill", [False, True])
async def test_summary_records_delayed_review_and_drops_it_after_backfill(bank_pool, backfill):
    from datetime import UTC, datetime, timedelta

    from app.adaptive.session import Session
    from app.adaptive.store import sync
    from app.bot.adaptive import _practice_changes
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    store = Session(PostgresRepository(bank_pool), 1)
    await store.start([family] * 5)
    row = await store.current()
    owner = row["owner"]
    past = datetime.now(UTC) - timedelta(days=8)
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute("SET LOCAL bop.adaptive='on'")
        for i in range(3):
            p = await conn.fetchval(
                """INSERT INTO issued_problems(user_id,family_id,fingerprint,generator_version,
                snapshot,issued_at,outcome) VALUES($1,$2,$3,'b','{}',$4,'solved') RETURNING id""",
                owner, family, f"earlier-{i}", past + timedelta(minutes=i),
            )
            await conn.execute(
                """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
                used_hint,telegram_message_id,created_at) VALUES($1,$2,1,'1',true,false,$3,$4)""",
                owner, p, 100 + i, past + timedelta(minutes=i, seconds=1),
            )
    assert await store.save(row, family, candidate(family, "later-review"))
    row = await store.current()
    assert await store.act(
        row["problem"], None, "answer", raw="1", correct=True, message_id=200
    ) == "solved"
    assert await store.act(row["problem"], None, "finish") == "finished"
    # The generic bank fixture does not enable the production capture trigger.
    await bank_pool.execute(
        "INSERT INTO adaptive_dirty VALUES($1,'ordinary',$2) ON CONFLICT DO NOTHING",
        owner, str(row["problem"]),
    )
    before = await store.summary_deltas(row["id"])
    assert [delta["reason"] for delta in before] == ["independent_review"]
    assert _practice_changes(before)[0].status == "Подтвердил закрепление после перерыва"
    if backfill:
        async with bank_pool.acquire() as conn, conn.transaction():
            await conn.execute("SET LOCAL bop.adaptive='on'")
            await conn.execute(
                """INSERT INTO issued_problems(user_id,family_id,fingerprint,generator_version,
                snapshot,issued_at) VALUES($1,$2,'later-review','b','{}',$3)""",
                owner, family, past,
            )
        assert await store.summary_deltas(row["id"]) == []
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, owner, rebuild=True)
    after = await store.summary_deltas(row["id"])
    assert [delta["reason"] for delta in after] == ([] if backfill else ["independent_review"])


async def test_oge10_similar_keeps_saved_event_and_rotation_uses_issued_order(bank_pool):
    from app.adaptive.session import Session
    from app.math.oge10_scheduler import build_task10_candidate_batch
    from app.math.probability import EULER_MASSES, generate, snapshot_event_mask
    from app.persistence.repository import PostgresRepository

    family = EULER_MASSES
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5, strategy="family", scope={"family": family})
    row = await session.current()
    original = generate(family, 42, "0.1.0").to_snapshot()
    assert await session.save(row, family, original)
    row = await session.current()
    assert await session.act(row["problem"], None, "skip") == "skip"
    assert await session.choose_similar(row["id"], 0, row["problem"]) == "next"

    next_row = await session.current()
    scope = next_row["scope"]
    if isinstance(scope, str):
        scope = json.loads(scope)
    mask = snapshot_event_mask(original)
    assert scope["probability_event"] == mask
    seen = await session.seen(next_row["owner"], family)
    similar = build_task10_candidate_batch({
        "family_queue": [family], "recent_fingerprints": seen, "probability_event": mask,
    }, 2026)[0]
    assert snapshot_event_mask(similar) == mask
    assert await session.save(next_row, family, similar)
    latest = await session.current()
    assert "probability_event" not in latest["scope"]
    seen = await session.seen(next_row["owner"], family)
    assert seen == [original["fingerprint"], similar["fingerprint"]]
    following = build_task10_candidate_batch({
        "family_queue": [family], "recent_fingerprints": seen,
    }, 2027)[0]
    assert snapshot_event_mask(following) != mask


async def test_result_detail_groups_the_same_helped_retry_only_once(bank_pool):
    from app.adaptive.session import Session, SessionDifficulty
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5)
    row = await session.current()
    assert await session.save(row, family, candidate(family, "with-help-and-retry"))
    row = await session.current()
    pid = row["problem"]
    assert await session.act(pid, None, "hint") == "hint"
    assert await session.act(pid, None, "answer", raw="0", correct=False, message_id=11) == "issued"
    assert await session.act(pid, None, "answer", raw="1", correct=True, message_id=12) == "solved"
    counts = dict(await session.totals(row["id"], result_detail=True))
    assert counts["issued"] == counts["solved"] == counts["wrong_tasks"] == 1
    assert counts["retry_and_hint"] == 1
    assert counts["retry_only"] == counts["hint_only"] == counts["independent"] == 0
    assert await session.difficulties(row["id"]) == {
        family: SessionDifficulty(1, ("mistake", "hint", "retry")),
    }


async def test_result_detail_distinguishes_known_repeat_from_missing_attempt(bank_pool):
    from app.adaptive.session import Session
    from app.bot.adaptive import _result_card
    from app.persistence.repository import PostgresRepository

    family = "OGE09-L1"
    session = Session(PostgresRepository(bank_pool), 1)
    await session.start([family] * 5)
    row = await session.current()
    await bank_pool.execute(
        """INSERT INTO issued_problems(id,user_id,family_id,generator_version,fingerprint,snapshot)
           VALUES($1,$2,$3,'test','old-variant','{}')""",
        uuid4(), row["owner"], family,
    )
    assert await session.save(row, family, candidate(family, "old-variant"), repeat=True)
    row = await session.current()
    pid = row["problem"]
    assert await session.act(pid, None, "answer", raw="1", correct=True, message_id=15) == "solved"
    assert await session.act(pid, None, "next") == "next"
    row = await session.current()
    assert await session.save(row, family, candidate(family, "missing-attempt"))
    row = await session.current()
    await bank_pool.execute(
        "UPDATE issued_problems SET outcome='solved' WHERE id=$1", row["problem"],
    )
    totals = await session.totals(row["id"], result_detail=True)
    assert totals["solved"] == 2 and totals["known_repeat"] == 1
    card = _result_card("Итоги", totals, [])
    assert card.breakdown is not None
    assert {label: count for _, count, label in card.breakdown.groups()} == {
        "Верно при повторении": 1,
        "Верно, без деталей": 1,
    }
