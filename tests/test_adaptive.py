from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.adaptive.engine import CURRENT, Evidence, Stage, State, apply
from app.adaptive.planner import plan, unlocked
from app.adaptive.skills import adaptive_skill_id

DAY = 86400


def ev(task, day, outcome="correct", attempt=1, helped=False, fresh=True):
    return Evidence(str(task), str(task), day * DAY, outcome, attempt, helped, fresh)


def trajectory(*events):
    state = State()
    for e in events:
        state, _ = apply(state, e)
    return state


def test_gradual_ordinary_only_closure_and_relapse():
    start = [ev(1, 0, "wrong"), ev(1, 0, "wrong", 2)]
    # Two inputs against one unchanged condition remain one observation.
    assert trajectory(*start).stage == Stage.CHECK
    detected = [*start, ev(2, 1, "wrong")]
    assert trajectory(*detected).stage == Stage.GAP
    practice = [*detected, ev(3, 1), ev(4, 1)]
    assert trajectory(*practice).practice == 2
    closed = trajectory(*practice, ev(5, 1))
    assert closed.stage == Stage.CONFIRMED and closed.closed == 1
    suspect, _ = apply(closed, ev(7, 50, "wrong"))
    assert suspect.opened == suspect.closed
    reopened, reason = apply(suspect, ev(8, 52, "wrong"))
    assert reason == "gap_reopened" and reopened.opened == 2


def test_strong_learner_rare_errors_and_old_errors():
    assert trajectory(ev(1, 0, "wrong"), ev(2, 40, "wrong")).stage == Stage.CHECK
    strong = trajectory(ev(1, 0, "wrong"), ev(2, 0), ev(3, 0), ev(4, 2), ev(5, 7))
    assert strong.stage == Stage.CONFIRMED and strong.closed == 0


def test_guess_help_replay_and_duplicate_variants():
    for outcome in ("skip", "invalid", "ungraded", "revision", "replay"):
        assert trajectory(ev(1, 0, outcome)) == State()
    for e in (ev(1, 1, helped=True), ev(1, 0, "solution")):
        assert trajectory(e).stage == Stage.CHECK
    assert trajectory(ev(2, 1, helped=None)).stage == Stage.UNCHECKED
    assert trajectory(ev(1, 0, "wrong"), ev(1, 0, attempt=2)).stage == Stage.CHECK
    assert trajectory(ev(1, 0), ev(2, 1, fresh=False)).practice == 1
    assert trajectory(ev(1, 0, "wrong"), replace(ev(2, 0, "wrong"), variant="1")).opened == 0


def test_personal_selection():
    keys = {f"f{i}": 6 + i for i in range(8)}
    at = datetime(2026, 1, 1, tzinfo=UTC)
    history = [
        (6, "f0", State(stage=Stage.CHECK), at),
        (7, "f1", State(stage=Stage.GAP, opened=1), at),
    ]
    assert unlocked(history) and not unlocked([])
    slots = plan(history, keys)
    assert slots[0] == "f1" and "f0" in slots and len(slots) == 5
    assert len(set(slots)) >= 3
    assert "written" not in plan(history, {**keys, "written": 20})
    assert "f1" not in plan(history, keys, excluded=["f1"])


def test_diagnostic_slots_spread_story_reading_load_without_quota():
    from app.bot.adaptive import catalog
    choices = catalog()
    at = datetime(2026, 1, 1, tzinfo=UTC)
    h = [(9, "OGE09-L1", State(stage=Stage.PRACTICE, practice=1), at)]
    picked = plan(h, choices)
    assert len(set(picked)) == 5 and sum(choices[k] <= 5 for k in picked) == 1
    weak = [k for k, n in choices.items() if n <= 5][:5]
    h = [(choices[k], k, State(stage=Stage.GAP, opened=1), at) for k in weak]
    assert set(plan(h, choices)) == set(weak)


async def test_pg_evidence_rebuild_session_resume_and_concurrent_updates(bank_pool):
    import asyncio
    import json

    from app.adaptive.session import Session
    from app.adaptive.store import overview, sync
    from app.bot.adaptive import generate
    from app.persistence.repository import PostgresRepository

    repo = PostgresRepository(bank_pool)
    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    family = "OGE09-L1"
    from app.persistence.rotation_history import enabled

    family = enabled(9)[0]
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute("SET LOCAL bop.adaptive='on'")
        pid = uuid4()
        await conn.execute(
            """INSERT INTO issued_problems(id,user_id,family_id,generator_version,
            fingerprint,snapshot) VALUES($1,$2,$3,'v','variant-a','{}')""",
            pid,
            owner,
            family,
        )
        for attempt in (1, 2):
            await conn.execute(
                """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,
                is_correct,telegram_message_id) VALUES($1,$2,$3,'0',false,$3::smallint)""",
                owner,
                pid,
                attempt,
            )
    first, second = await asyncio.gather(overview(repo, 1), overview(repo, 1))
    assert first == second and first[0][2].stage == Stage.CHECK
    assert await overview(repo, 2) == []
    session = Session(repo, 1)
    await session.start([family] * 5)
    row = await session.current()
    candidate = generate(family, [])
    assert candidate
    assert await session.save(row, family, candidate)
    assert not await session.save(row, family, candidate)
    reopened = Session(PostgresRepository(bank_pool), 1)
    saved = await reopened.current()
    assert json.loads(saved["snapshot"])["fingerprint"] == candidate["fingerprint"]
    await reopened.set_prompt(1, str(saved["problem"]), 123)
    results = await asyncio.gather(
        *(
            reopened.act(saved["problem"], 123, "answer", raw="1", correct=True, message_id=400)
            for _ in range(2)
        )
    )
    assert sorted(results) == ["solved", "stale"]
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, owner, rebuild=True)
    assert (await overview(repo, 1))[0][2].practice == 1
    assert (
        await bank_pool.fetchval("SELECT count(*) FROM adaptive_evidence WHERE owner=$1", owner)
        == 5
    )
    assert await reopened.act(saved["problem"], 123, "next") == "next"
    assert (await reopened.current())["position"] == 1


def test_alternating_evidence_and_broken_streak():
    events = [ev(1, 0, "wrong"), ev(2, 0), ev(3, 0, "wrong")]
    assert trajectory(*events).stage == Stage.GAP
    streak = trajectory(*events, ev(4, 0), ev(5, 0))
    for interruption in (
        ev(6, 0, helped=True),
        ev(6, 0, "solution"),
        ev(6, 0, "wrong"),
        ev(6, 0, attempt=2),
    ):
        reset, _ = apply(streak, interruption)
        assert reset.practice == 0 and reset.opened > reset.closed
    assert apply(streak, ev(6, 0, helped=None))[0].practice == 2
    assert apply(streak, ev(6, 90))[0].closed == 1


async def test_written_progress_uses_validated_initial_grade_and_preserves_revisions(bank_pool):
    from app.adaptive.sources import item

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    card = await bank_pool.fetchrow("""SELECT c.task_id,c.subtype_id,v.version FROM part2_cards c
        JOIN part2_versions v USING(task_id) WHERE v.reviewed AND v.available LIMIT 1""")
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute("SET LOCAL bop.adaptive='on'")
        for status, score, want in [
            ("graded", 0, "wrong"),
            ("graded", 1, "wrong"),
            ("graded", 2, "correct"),
            ("unreadable", None, "ungraded"),
            ("uncertain", None, "ungraded"),
            ("error", None, "ungraded"),
        ]:
            issue = await conn.fetchval(
                """INSERT INTO part2_issues(
                owner,number,task_id,version,subtype_id,closed)
                VALUES(1,20,$1,$2,$3,true) RETURNING id""",
                card["task_id"],
                card["version"],
                card["subtype_id"],
            )
            for rev in (1, 2):
                await conn.execute(
                    """INSERT INTO part2_grades(issue_id,revision,model,prompt_version,
                    rubric_version,status,score,result,reserved_usd) VALUES($1,$2,'mock','test',
                    1,$3,$4,jsonb_build_object('status',$3::text,'score',$4::smallint) ||
                    '{"criterion_evidence":[{"criterion":"answer","student_evidence":"x=2"}],
                    "needs_review":false}'::jsonb,0)""",
                    issue,
                    rev,
                    status,
                    score,
                )
            got = await item(conn, owner, "written", str(issue))
            assert [(f.outcome, f.assisted) for f in got.facts[1:]] == [
                (want, False),
                ("revision", False),
            ]
            assert all(f.score == score for f in got.facts[1:])


async def test_mixed_and_scenario_share_variant_and_only_fresh_results_count(bank_pool):
    import json

    from app.adaptive.sources import item, scenario_variant
    from app.adaptive.store import sync
    from app.bot.adaptive import generate
    from app.math.scenario_engine import ScenarioSnapshot, snapshot_digest

    p = generate("PAPER-F06", [])
    scene = ScenarioSnapshot.from_snapshot(p["scenario_snapshot"])
    pos = p["number"]
    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute("SET LOCAL bop.adaptive='on'")
        sid = await conn.fetchval(
            """INSERT INTO oge15_scenarios(user_id,story_code,seed,generator_version,
            snapshot_schema_version,snapshot,snapshot_sha256)
            VALUES($1,$2,$3,$4,1,$5,$6) RETURNING id""",
            owner,
            scene.story_code,
            scene.seed,
            scene.generator_version,
            json.dumps(scene.to_snapshot()),
            snapshot_digest(scene),
        )
        session = await conn.fetchval(
            """INSERT INTO oge15_sessions(user_id,scenario_id,mode,story_code,
            current_position) VALUES($1,$2,'single',$3,$4) RETURNING id""",
            owner,
            sid,
            scene.story_code,
            pos,
        )
        await conn.execute(
            """INSERT INTO oge15_question_progress(session_id,position,status)
            VALUES($1,$2,'solved')""",
            session,
            pos,
        )
        await conn.execute(
            """INSERT INTO oge15_attempts(session_id,position,attempt_no,telegram_message_id,
            raw_answer,is_correct) VALUES($1,$2,1,1,'a',true)""",
            session,
            pos,
        )
        mix = await conn.fetchval(
            """INSERT INTO mixed_training_sessions(user_id,state) VALUES($1,'{}') RETURNING id""",
            owner,
        )
        for n in (1, pos):
            uid = uuid4()
            fp = f"{scene.story_code}:{scene.seed}:{n}"
            snap = scene.questions[n - 1].to_snapshot()
            if n == 1:
                snap["_original_scenario_snapshot"] = scene.to_snapshot()
            await conn.execute(
                """INSERT INTO mixed_training_problems(id,session_id,number,family_id,
                fingerprint,snapshot,snapshot_sha256) VALUES($1,$2,$3,$4,$5,$6,repeat('0',64))""",
                uid,
                mix,
                n,
                snap["family_id"],
                fp,
                json.dumps(snap),
            )
        await conn.execute(
            """INSERT INTO mixed_training_attempts(problem_id,attempt_no,telegram_message_id,
            raw_answer,is_correct) VALUES($1,1,2,'answer',true)""",
            uid,
        )
        first = await item(conn, owner, "scenario", f"{session}:{pos}")
        second = await item(conn, owner, "mixed", str(uid))
        assert first.skill == second.skill and first.variant == second.variant == p["fingerprint"]
        await sync(conn, owner)
        before_snapshot = await conn.fetchval(
            "SELECT snapshot FROM oge15_scenarios WHERE id=$1", sid
        )
        # Simulate legacy adaptive evidence written with a stale semantic key.
        await conn.execute(
            "UPDATE adaptive_evidence SET variant='legacy-stale' WHERE owner=$1 AND skill=$2",
            owner,
            first.skill,
        )
        from pathlib import Path

        migration = Path("migrations/0035_story_variant_inputs.sql").read_text()
        # Already inside the fixture transaction.
        await conn.execute(migration.removeprefix("BEGIN;").removesuffix("COMMIT;\n"))
        await sync(conn, owner)
        canonical = scenario_variant(scene, pos)
        assert await conn.fetchval(
            "SELECT count(DISTINCT variant) FROM adaptive_evidence WHERE owner=$1 AND skill=$2",
            owner,
            first.skill,
        ) == 1
        assert await conn.fetchval(
            "SELECT bool_and(variant=$3) FROM adaptive_evidence WHERE owner=$1 AND skill=$2",
            owner,
            first.skill,
            canonical,
        )
        assert await conn.fetchval(
            "SELECT snapshot FROM oge15_scenarios WHERE id=$1", sid
        ) == before_snapshot
        practice = await conn.fetchval(
            "SELECT state->>'practice' FROM adaptive_skills WHERE owner=$1 AND skill=$2",
            owner,
            first.skill,
        )
        # Same transaction timestamp for both exposures. No proof either was independent.
        assert practice == "0"
        from app.mini_app_economy import sync_game
        from app.mini_app_math import story_question

        mini = await conn.fetchval(
            """INSERT INTO sessions(user_id,mode,state)
               VALUES($1,'mini_app','{"mode":"scenario"}') RETURNING id""", owner,
        )
        snapshot = story_question(scene.to_snapshot(), pos)
        problem = await conn.fetchval(
            """INSERT INTO issued_problems(user_id,session_id,family_id,generator_version,
               fingerprint,snapshot) VALUES($1,$2,$3,$4,$5,$6) RETURNING id""",
            owner, mini, snapshot["family_id"], snapshot["generator_version"],
            snapshot["fingerprint"], json.dumps(snapshot),
        )
        await conn.execute(
            """INSERT INTO attempts(problem_id,user_id,attempt_no,raw_answer,is_correct)
               VALUES($1,$2,1,'answer',true)""", problem, owner,
        )
        await sync_game(conn, owner)
        assert await conn.fetchval(
            """SELECT count(DISTINCT source_type) FROM mini_app_activity
               WHERE owner=$1 AND variant=$2""", owner, f"{first.skill}:{canonical}",
        ) == 3
        assert await conn.fetchval(
            "SELECT sum(points) FROM mini_app_xp WHERE owner=$1", owner,
        ) == 10


@pytest.mark.parametrize(("selection", "independent_count"), [("strategy", "1"), ("repeat", "0")])
async def test_story_upgrade_reprojects_solved_personal_pr115_snapshot(
    bank_pool, monkeypatch, selection, independent_count,
):
    import json
    from pathlib import Path

    from app.adaptive import sources
    from app.adaptive.store import sync
    from app.math.scenario_engine import ScenarioSnapshot
    from app.math.scenarios.recent_questions import signature_fingerprint

    archive = Path(__file__).parent / "fixtures" / "story_diversity" / "FLAT.json"
    original = json.loads(archive.read_text(encoding="utf-8"))
    scene = ScenarioSnapshot.from_snapshot(original)
    question = scene.questions[1]
    family = "FLAT-02-TILE-PACK"
    assert question.family_id == family
    model = question.math_model
    legacy_key = signature_fingerprint((family, "math-v2", json.dumps([
        scene.context["grid_cell_m"], [model["room_cells"], model["tile_cells"], model["pack"]],
    ])))
    new_key = sources.scenario_variant(scene, 2)
    assert legacy_key != new_key

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    async with bank_pool.acquire() as conn, conn.transaction():
        problem = await conn.fetchval(
            """INSERT INTO issued_problems(user_id,family_id,fingerprint,
               generator_version,snapshot,issued_at,outcome)
               VALUES($1,$2,$3,$4,$5,now()-interval '1 minute','solved') RETURNING id""",
            owner, family, legacy_key, scene.generator_version,
            json.dumps({"number": 2, "scenario_snapshot": original}),
        )
        session = await conn.fetchval(
            """INSERT INTO adaptive_sessions(owner,plan,strategy)
               VALUES($1,$2,'personal') RETURNING id""",
            owner, json.dumps([family]),
        )
        await conn.execute(
            """INSERT INTO adaptive_slots(session_id,position,problem,selection)
               VALUES($1,1,$2,$3)""",
            session, problem, selection,
        )
        await conn.execute(
            """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,
               is_correct,used_hint,telegram_message_id)
               VALUES($1,$2,1,$3,true,false,23)""",
            owner, problem, question.canonical_answer,
        )
        await conn.execute(
            """INSERT INTO adaptive_dirty VALUES($1,'ordinary',$2) ON CONFLICT DO NOTHING""",
            owner, str(problem),
        )
        with monkeypatch.context() as legacy:
            legacy.setattr(sources, "scenario_variant", lambda _, __: legacy_key)
            await sync(conn, owner)
        assert await conn.fetchval(
            """SELECT bool_and(variant=$3) FROM adaptive_evidence
               WHERE owner=$1 AND source='personal' AND task=$2""",
            owner, str(problem), legacy_key,
        )
        assert await conn.fetchval(
            "SELECT state->>'independent_count' FROM adaptive_skills WHERE owner=$1 AND skill=$2",
            owner, family,
        ) == independent_count
        assert not await conn.fetchval(
            "SELECT EXISTS(SELECT FROM adaptive_dirty WHERE owner=$1)", owner
        )
        migration = Path("migrations/0035_story_variant_inputs.sql").read_text()
        await conn.execute(migration.removeprefix("BEGIN;").removesuffix("COMMIT;\n"))
        dirty = await conn.fetch(
            "SELECT source,task FROM adaptive_dirty WHERE owner=$1", owner,
        )
        assert [(row["source"], row["task"]) for row in dirty] == [("ordinary", str(problem))]
        await sync(conn, owner)
        await sync(conn, owner)

        evidence = await conn.fetch(
            """SELECT source,variant,outcome,policy FROM adaptive_evidence
               WHERE owner=$1 AND task=$2 ORDER BY ordinal""",
            owner, str(problem),
        )
        assert [(row["source"], row["variant"], row["outcome"], row["policy"])
                for row in evidence] == [
            ("personal", new_key, "issued", CURRENT.version),
            ("personal", new_key, "correct", CURRENT.version),
        ]
        assert await conn.fetchval(
            "SELECT state->>'independent_count' FROM adaptive_skills WHERE owner=$1 AND skill=$2",
            owner, family,
        ) == independent_count
        restored = await conn.fetchrow(
            """SELECT fingerprint,snapshot->'scenario_snapshot' AS scene,
               (SELECT count(*) FROM attempts WHERE problem_id=$1) AS attempts
               FROM issued_problems WHERE id=$1""",
            problem,
        )
        assert (restored["fingerprint"], json.loads(restored["scene"]), restored["attempts"]) == (
            legacy_key, original, 1,
        )


async def test_explicit_repeat_slot_cannot_supply_independent_adaptive_evidence(bank_pool):
    import json

    from app.adaptive.store import sync

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    problem = uuid4()
    session = uuid4()
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute(
            """INSERT INTO issued_problems(id,user_id,family_id,generator_version,
            fingerprint,snapshot) VALUES($1,$2,'OGE09-L1','test','same-math',
            '{"number":9}'::jsonb)""",
            problem,
            owner,
        )
        await conn.execute(
            """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
               used_hint,telegram_message_id) VALUES($1,$2,1,'answer',true,false,23)""",
            owner,
            problem,
        )
        await conn.execute(
            """INSERT INTO adaptive_sessions(id,owner,plan,strategy)
            VALUES($1,$2,'["OGE09-L1"]'::jsonb,'personal')""",
            session,
            owner,
        )
        await conn.execute(
            """INSERT INTO adaptive_slots(session_id,position,problem,selection)
            VALUES($1,1,$2,'repeat')""",
            session,
            problem,
        )
        await conn.execute(
            "INSERT INTO adaptive_dirty(owner,source,task) VALUES($1,'ordinary',$2) "
            "ON CONFLICT DO NOTHING",
            owner,
            str(problem),
        )
        await sync(conn, owner)
    state = await bank_pool.fetchval(
        "SELECT state FROM adaptive_skills WHERE owner=$1 AND skill=$2",
        owner, adaptive_skill_id("OGE09-L1"),
    )
    assert json.loads(state)["independent_count"] == 0
    # The archived answer remains available to ordinary number statistics.
    assert await bank_pool.fetchval(
        "SELECT count(*) FROM attempts WHERE user_id=$1 AND problem_id=$2", owner, problem
    ) == 1


async def test_variant_reprojection_migration_clears_temporary_exclusions(bank_pool):
    from pathlib import Path

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    await bank_pool.execute(
        "INSERT INTO adaptive_unavailable(owner,skill,retry_after) "
        "VALUES($1,'STOVE-F04-FLOOR-AREA',now()+interval '1 hour')",
        owner,
    )
    await bank_pool.execute(Path("migrations/0033_adaptive_variant_reprojection.sql").read_text())
    assert await bank_pool.fetchval(
        "SELECT count(*) FROM adaptive_unavailable WHERE owner=$1", owner
    ) == 0


async def test_companion_dispatcher_personal_path_and_repeated_callbacks(monkeypatch, bank_pool):
    import json
    import os

    import asyncpg
    from test_companion_qa import Harness, config

    from app.adaptive.session import Session
    from app.companion.storage import open_storage
    from app.config import get_settings
    from app.persistence.scenario_repository import ScenarioPostgresRepository

    monkeypatch.setenv("OGE_COMPANION_ADAPTIVE_CAPTURE_ONLY", "true")
    get_settings.cache_clear()
    bot_id = 200000000 + int(uuid4().hex[:7], 16)
    url = os.environ["DATABASE_URL"]
    repo = await open_storage(url, bot_id)
    h = Harness(repo, config(), ScenarioPostgresRepository(repo._pool))
    try:
        await h.message("/start")
        await h.click("exit")
        await h.message("№6 · Вычисления")
        ordinary = await repo.task6_state(42)
        await h.message("7654321")
        await h.message("7654321")
        await h.message("/start")
        assert await repo._pool.fetchval("SELECT count(*) FROM adaptive_dirty") > 0
        assert not any(
            b.callback_data and b.callback_data.startswith("nav:adaptive")
            for m in h.transport.messages.values()
            if m.reply_markup and hasattr(m.reply_markup, "inline_keyboard")
            for row in m.reply_markup.inline_keyboard
            for b in row
        )
        from app.adaptive.store import sync

        async with repo._pool.acquire() as c, c.transaction():
            owner = await c.fetchval("SELECT id FROM users WHERE telegram_user_id=42")
            await sync(c, owner, rebuild=True)
        next_mid = h.transport.next_message_id + 100
        await h.bot.session.close()
        h = Harness(
            repo,
            config(oge_companion_adaptive_enabled=True),
            ScenarioPostgresRepository(repo._pool),
        )
        h.transport.next_message_id = next_mid
        await h.message("/start")
        await h.click("nav:trainings")
        await h.click("train:personal")
        session = Session(repo, 42)
        row = await session.current()
        assert row and row["problem"] and row["position"] == 0
        first = row["problem"]
        await h.click(f"ad:menu:{first}")
        await h.click("nav:display")
        await h.click("nav:personal:off")
        assert not await repo.personal_enabled(42) and await repo.personal_enabled(43)
        await h.click("nav:math:png")
        assert await repo.math_display(42) == "png" and not await repo.personal_enabled(42)
        await h.click("nav:personal:on")
        await h.click("nav:math:auto")
        assert await repo.personal_enabled(42)
        from app.bot.adaptive import present

        await session.start([])
        await present(next(reversed(h.transport.messages.values())), repo, 42)
        assert (await session.current())["problem"] == first
        await h.message(json.loads(row["snapshot"])["correct_answer"])
        assert (await session.current())["outcome"] == "solved"
        previous = await h.click(f"ad:next:{first}")
        await h.click(saved=previous)
        assert (await session.current())["position"] == 1
        for pos in range(1, 5):
            current = await session.current()
            assert current["position"] == pos
            await h.click(f"ad:skip:{current['problem']}")
            if pos < 4:
                await h.click(f"ad:next:{current['problem']}")
        assert await session.current() is None
        done, _ = h.button("train:personal")
        assert "Решено верно: 1 из 5" in done.text
        assert "Самостоятельно: 1 из 5" in done.text
        await h.message("/start")
        await h.click("nav:trainings")
        await h.click("train:personal")
        new = await session.current()
        assert new["id"] != row["id"] and new["position"] == 0 and new["problem"]
        assert (await repo.task6_state(42))["problem"] == ordinary["problem"]
        await h.message("/start")
        await h.message("/progress")
        message, detail = h.button("progress:details")
        revision = detail.partition("~")[2]
        await h.click(saved=(message, f"nav:gaps:0~{revision}"))
        assert any(
            "Подробнее по номерам" in (m.text or "") for m in h.transport.messages.values()
        )
        await h.click("progress:number:6")
        assert any(
            "Новых вариантов самостоятельно:" in (m.text or "")
            for m in h.transport.messages.values()
        )
        assert await bank_pool.fetchval("SELECT count(*) FROM adaptive_sessions") == 0
    finally:
        await h.bot.session.close()
        await repo._pool.close()
        conn = await asyncpg.connect(url)
        await conn.execute(f'DROP SCHEMA "{repo.schema}" CASCADE')
        await conn.close()
        get_settings.cache_clear()


async def test_backfilled_ordinary_and_mixed_same_day_streak(bank_pool):
    from datetime import timedelta

    from app.adaptive.store import overview, sync
    from app.persistence.repository import PostgresRepository

    t = datetime(2026, 1, 1, tzinfo=UTC)
    family = "OGE09-L1"
    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    mix = await bank_pool.fetchval(
        "INSERT INTO mixed_training_sessions(user_id,state) VALUES($1,'{}') RETURNING id", owner
    )
    async with bank_pool.acquire() as conn, conn.transaction():
        for ix, (channel, _day, passes) in enumerate(
            [
                ("ordinary", 0, False),
                ("mixed", 1, False),
                ("ordinary", 1, True),
                ("mixed", 2, True),
                ("ordinary", 3, True),
                ("mixed", 7, True),
                ("ordinary", 12, True),
            ]
        ):
            at = t + timedelta(seconds=ix)
            pid = uuid4()
            if channel == "mixed":
                await conn.execute(
                    """INSERT INTO mixed_training_problems(id,session_id,number,
                    family_id,fingerprint,snapshot,snapshot_sha256,issued_at)
                    VALUES($1,$2,9,$3,$4,'{}',repeat('0',64),$5)""",
                    pid,
                    mix,
                    family,
                    str(ix),
                    at,
                )
                await conn.execute(
                    """INSERT INTO mixed_training_attempts(problem_id,attempt_no,
                    telegram_message_id,raw_answer,is_correct,created_at)
                    VALUES($1,1,$2,'0',$3,$4)""",
                    pid,
                    ix + 1,
                    passes,
                    at,
                )
            else:
                await conn.execute(
                    """INSERT INTO issued_problems(id,user_id,family_id,fingerprint,
                    generator_version,snapshot,issued_at) VALUES($1,$2,$3,$4,'v','{}',$5)""",
                    pid,
                    owner,
                    family,
                    str(ix),
                    at,
                )
                await conn.execute(
                    """INSERT INTO attempts(problem_id,user_id,attempt_no,
                    telegram_message_id,raw_answer,is_correct,created_at)
                    VALUES($1,$2,1,$3,'0',$4,$5)""",
                    pid,
                    owner,
                    ix + 1,
                    passes,
                    at,
                )
        await sync(conn, owner, rebuild=True)
    history = await overview(PostgresRepository(bank_pool), 1)
    assert history[0][2].closed == 1 and history[0][2].stage == Stage.CONFIRMED
    assert (
        await bank_pool.fetchval(
            """SELECT source FROM adaptive_evidence WHERE reason='gap_closed'
        AND owner=$1""",
            owner,
        )
        == "ordinary"
    )


async def test_upgrade_queues_existing_archive_and_pool_reset_keeps_triggers(bank_pool):
    """Upgrade recovery must use source history; callers never seed projections."""
    import os
    from pathlib import Path

    import asyncpg

    from app.adaptive.session import Session
    from app.adaptive.store import overview
    from app.bot.adaptive import generate
    from app.persistence.repository import PostgresRepository

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    schema = await bank_pool.fetchval("SELECT current_schema()")
    old_problem = uuid4()

    # Model the production upgrade: source progress exists while the adaptive
    # queue/projection is empty.  Running the migration is the only recovery act.
    await bank_pool.execute("TRUNCATE adaptive_evidence, adaptive_skills CASCADE")
    await bank_pool.execute(
        """INSERT INTO issued_problems(id,user_id,family_id,fingerprint,
        generator_version,snapshot,outcome) VALUES($1,$2,'OGE09-L1','old','v','{}','solved')""",
        old_problem,
        owner,
    )
    await bank_pool.execute(
        """INSERT INTO attempts(problem_id,user_id,attempt_no,telegram_message_id,
        raw_answer,is_correct) VALUES($1,$2,1,9001,'1',true)""",
        old_problem,
        owner,
    )
    # Model the deployed missed trigger outcome without manufacturing any
    # adaptive row: authoritative source rows remain, the derived queue is empty.
    await bank_pool.execute("TRUNCATE adaptive_dirty")
    assert await bank_pool.fetchval("SELECT count(*) FROM adaptive_dirty") == 0

    source_counts = await bank_pool.fetchrow(
        "SELECT (SELECT count(*) FROM issued_problems), (SELECT count(*) FROM attempts)"
    )
    migration = Path("migrations/0032_adaptive_archive_recovery.sql").read_text()
    await bank_pool.execute(migration)
    await bank_pool.execute(migration)
    assert await bank_pool.fetchval("SELECT count(*) FROM adaptive_dirty") == 1
    assert await bank_pool.fetchval("SELECT count(*) FROM adaptive_evidence") == 0
    assert await bank_pool.fetchrow(
        "SELECT (SELECT count(*) FROM issued_problems), (SELECT count(*) FROM attempts)"
    ) == source_counts

    history = await overview(PostgresRepository(bank_pool), 1)
    assert history and history[0][0:2] == (9, adaptive_skill_id("OGE09-L1"))
    assert history[0][2].practice == 1

    # Transaction-pool backends need not keep custom startup GUCs. Capture must
    # work after reset without bop.adaptive.
    production_pool = await asyncpg.create_pool(
        os.environ["DATABASE_URL"],
        min_size=1,
        max_size=5,
        server_settings={"search_path": schema},
    )
    try:
        repo = PostgresRepository(production_pool)
        session = Session(repo, 1)
        family = "OGE09-L1"
        await session.start([family] * 5)
        backend = await production_pool.fetchval("SELECT pg_backend_pid()")
        seen = ["old"]
        for index in range(3):
            assert await production_pool.fetchval("SELECT pg_backend_pid()") == backend
            assert (
                await production_pool.fetchval(
                    "SELECT current_setting('bop.adaptive',true)"
                )
                != "on"
            )
            candidate = generate(family, seen)
            assert candidate is not None
            seen.append(candidate["fingerprint"])
            slot = await session.current()
            assert await session.save(slot, family, candidate)
            issued = await session.current()
            problem_id = issued["problem"]
            prompt_id = 9200 + index
            assert await session.set_prompt(1, str(problem_id), prompt_id)
            outcome = await session.act(
                problem_id, prompt_id, "answer", raw=str(candidate["correct_answer"]),
                correct=True, message_id=9300 + index,
            )
            assert outcome == "solved"
            assert await production_pool.fetchval(
                "SELECT count(*) FROM adaptive_dirty WHERE owner=$1", owner,
            ) == 1
            history = await overview(repo, 1)
            assert history[0][2].independent_count == index + 2
            assert await session.act(problem_id, prompt_id, "next") == "next"
        assert await production_pool.fetchval(
            """SELECT count(*) FROM adaptive_evidence
               WHERE owner=$1 AND source='personal' AND outcome='correct'""",
            owner,
        ) == 3
    finally:
        await production_pool.close()


async def test_archive_recovery_read_does_not_mutate_written_history_or_budget(bank_pool):
    """Queue reconstruction and projection are read-only for paid grading data."""
    from pathlib import Path

    from app.adaptive.store import overview
    from app.persistence.repository import PostgresRepository

    card = await bank_pool.fetchrow(
        """SELECT c.task_id,c.subtype_id,v.version FROM part2_cards c
        JOIN part2_versions v USING(task_id)
        WHERE v.reviewed AND v.available ORDER BY c.task_id LIMIT 1"""
    )
    issue = await bank_pool.fetchval(
        """INSERT INTO part2_issues(owner,number,task_id,version,subtype_id,closed)
        VALUES(1,20,$1,$2,$3,true) RETURNING id""",
        card["task_id"],
        card["version"],
        card["subtype_id"],
    )
    await bank_pool.execute(
        """INSERT INTO part2_grades(issue_id,revision,model,prompt_version,
        rubric_version,status,score,result,reserved_usd,cost_usd,input_tokens,
        output_tokens,dispatched_at)
        VALUES($1,1,'fixture','v1',1,'graded',1,
        '{"status":"graded","score":1,"needs_review":false,
        "criterion_evidence":[{"criterion":"answer","student_evidence":"x=2"}]}'::jsonb,
        0.025,0.017,120,30,clock_timestamp())""",
        issue,
    )
    await bank_pool.execute("TRUNCATE adaptive_dirty,adaptive_evidence,adaptive_skills")

    snapshot_sql = """SELECT jsonb_build_object(
      'issues',(SELECT jsonb_agg(to_jsonb(i) ORDER BY i.id)
                FROM part2_issues i WHERE i.owner=1),
      'grades',(SELECT jsonb_agg(to_jsonb(g) ORDER BY g.issue_id,g.revision)
                FROM part2_grades g JOIN part2_issues i ON i.id=g.issue_id
                WHERE i.owner=1),
      'work',(SELECT jsonb_agg(to_jsonb(w) ORDER BY w.issue_id,w.message_id)
              FROM part2_work w JOIN part2_issues i ON i.id=w.issue_id
              WHERE i.owner=1),
      'reviews',(SELECT jsonb_agg(to_jsonb(r) ORDER BY r.issue_id,r.revision)
                 FROM adaptive_grade_reviews r JOIN part2_issues i ON i.id=r.issue_id
                 WHERE i.owner=1),
      'api_tests',(SELECT jsonb_agg(to_jsonb(t) ORDER BY t.confirmation)
                   FROM part2_api_tests t WHERE t.owner=1))"""
    before = await bank_pool.fetchval(snapshot_sql)
    migration = Path("migrations/0032_adaptive_archive_recovery.sql").read_text()

    await bank_pool.execute(migration)
    await bank_pool.execute(migration)
    assert await bank_pool.fetchval(
        "SELECT count(*) FROM adaptive_dirty WHERE source='written' AND task=$1",
        str(issue),
    ) == 1
    assert await bank_pool.fetchval("SELECT count(*) FROM adaptive_evidence") == 0
    assert await bank_pool.fetchval(snapshot_sql) == before

    history = await overview(PostgresRepository(bank_pool), 1)
    assert any(number == 20 and skill == card["subtype_id"] for number, skill, *_ in history)
    assert await bank_pool.fetchval(snapshot_sql) == before


async def test_mixed_oge19_correct_answers_do_not_claim_broad_family_success(bank_pool):
    from app.adaptive.store import overview, sync
    from app.persistence.repository import PostgresRepository

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    async with bank_pool.acquire() as conn, conn.transaction():
        await conn.execute("SET LOCAL bop.adaptive='on'")
        for index in range(3):
            pid = uuid4()
            await conn.execute(
                """INSERT INTO issued_problems(id,user_id,family_id,fingerprint,
                generator_version,snapshot) VALUES($1,$2,'OGE19-MIXED',$3,'test','{}')""",
                pid,
                owner,
                f"oge19-triple-{index}",
            )
            await conn.execute(
                """INSERT INTO attempts(problem_id,user_id,attempt_no,telegram_message_id,
                raw_answer,is_correct) VALUES($1,$2,1,$3,'1',true)""",
                pid,
                owner,
                900 + index,
            )
        await sync(conn, owner, rebuild=True)
    state = (await overview(PostgresRepository(bank_pool), 1))[0][2]
    assert state.stage == Stage.UNCHECKED and state.independent_count == 0


def test_expanded_family_offers_a_fresh_area_problem():
    from app.bot.adaptive import generate

    assert generate("unsupported", []) is None
    f = "FLAT-03-RECT-AREA"
    first = generate(f, [])
    assert first
    second = generate(f, [first["fingerprint"]])
    assert second and second["fingerprint"] != first["fingerprint"]
    assert trajectory(ev(1, 0, "ambiguous"), ev(1, 0, "ambiguous", 2)).stage == Stage.CHECK


async def test_teacher_confirmed_written_advice_is_scoped_idempotent_and_rebuildable(bank_pool):
    from datetime import timedelta

    import pytest

    from app.adaptive.store import overview, sync
    from app.persistence.repository import PostgresRepository
    from scripts.adaptive_confirm_grade import confirm

    subtype = await bank_pool.fetchval("""SELECT c.subtype_id FROM part2_cards c
        JOIN part2_versions v
        USING(task_id) WHERE v.available AND NOT v.reviewed GROUP BY c.subtype_id HAVING count(*)>=6
        ORDER BY c.subtype_id LIMIT 1""")
    cards = await bank_pool.fetch(
        """SELECT c.task_id,v.version,f.number FROM part2_cards c
        JOIN part2_versions v USING(task_id) JOIN part2_subtypes s USING(subtype_id)
        JOIN part2_families f USING(family_id) WHERE c.subtype_id=$1
        AND v.available AND NOT v.reviewed
        ORDER BY c.task_id LIMIT 6""",
        subtype,
    )
    base = datetime(2026, 1, 1, tzinfo=UTC)
    async with bank_pool.acquire() as conn:
        for i, (card, day) in enumerate(zip(cards, (0, 1, 2, 3, 5, 10), strict=True)):
            time = base + timedelta(days=day, seconds=i)
            score = 0 if i < 2 else 2
            async with conn.transaction():
                await conn.execute("SET LOCAL bop.adaptive='on'")
                issue = await conn.fetchval(
                    """INSERT INTO part2_issues(owner,number,task_id,version,
                    subtype_id,closed,issued_at) VALUES(1,$1,$2,$3,$4,true,$5) RETURNING id""",
                    card["number"],
                    card["task_id"],
                    card["version"],
                    subtype,
                    time,
                )
                await conn.execute(
                    """INSERT INTO part2_grades(issue_id,revision,model,prompt_version,
                    rubric_version,status,score,reserved_usd,created_at)
                    VALUES($1,1,'fixture','v1',1,'graded',$2,0,$3)""",
                    issue,
                    score,
                    time,
                )
            with pytest.raises(ValueError):
                await confirm(conn, 2, issue, 1, score, [])
            reasons = ["justification"] if score == 0 else []
            await confirm(conn, 1, issue, 1, score, reasons)
            await confirm(conn, 1, issue, 1, score, reasons)
            if i == 1:
                advice = await overview(PostgresRepository(bank_pool), 1)
                assert advice[0][2].stage == Stage.CHECK and not unlocked(advice)
        repo = PostgresRepository(bank_pool)
        before = await overview(repo, 1)
        assert before[0][2] == State() and not unlocked(before)
        owner = await conn.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
        async with conn.transaction():
            await sync(conn, owner, rebuild=True)
        assert before == await overview(repo, 1)
        assert (
            await conn.fetchval("""SELECT count(*) FROM adaptive_learning_events
            WHERE grade_status='teacher_confirmed'
            AND confirmed_error_reasons @> ARRAY['justification']""")
            == 2
        )


async def test_resume_keeps_issued_task_and_replans_after_ordinary_training(bank_pool, monkeypatch):
    from datetime import timedelta

    from aiogram import Bot
    from aiogram.types import Chat, Message, User
    from test_inline_dispatcher_postgres import TelegramSession

    from app.adaptive.session import Session
    from app.adaptive.store import sync
    from app.bot.adaptive import generate, start
    from app.config import get_settings
    from app.persistence.repository import PostgresRepository
    from app.persistence.rotation_history import enabled

    monkeypatch.setenv("OGE_ADAPTIVE_ENABLED", "true")
    get_settings.cache_clear()
    bot = Bot("123456:TEST", session=TelegramSession())
    try:
        repo = PostgresRepository(bank_pool)
        store = Session(repo, 1)
        family = enabled(9)[0]
        await store.start([family] * 5)
        row = await store.current()
        candidate = generate(family, [])
        assert await store.save(row, family, candidate)
        owner = row["owner"]
        at = datetime.now(UTC) - timedelta(days=12)
        async with bank_pool.acquire() as c, c.transaction():
            for i, day in enumerate((0, 1, 4, 10)):
                stamp = at + timedelta(days=day)
                pid = await c.fetchval(
                    """INSERT INTO issued_problems(user_id,family_id,fingerprint,
                    generator_version,snapshot,issued_at)
                    VALUES($1,$2,$3,'v','{}',$4) RETURNING id""",
                    owner,
                    family,
                    str(i),
                    stamp,
                )
                await c.execute(
                    """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,
                    is_correct,telegram_message_id,created_at) VALUES($1,$2,1,'x',true,$3,$4)""",
                    owner,
                    pid,
                    i + 15,
                    stamp,
                )
            await sync(c, owner, rebuild=True)
        await repo.save_user_state(1, "main_menu")
        msg = Message(
            message_id=42,
            date=datetime.now(UTC),
            chat=Chat(id=1, type="private"),
            from_user=User(id=1, is_bot=False, first_name="QA"),
        ).as_(bot)
        await start(msg, repo)
        resumed = await store.current()
        assert str(resumed["problem"]) == candidate["problem_id"] and resumed["position"] == 0
        import json

        updated = json.loads(resumed["plan"])
        assert len(updated) == 5 and updated[0] == family and family not in updated[1:]
        assert (
            await bank_pool.fetchval(
                "SELECT outcome FROM issued_problems WHERE id=$1", candidate["problem_id"]
            )
            == "issued"
        )
    finally:
        await bot.session.close()
        get_settings.cache_clear()


def test_help_after_confirmation_requests_check_without_opening_gap():
    state = trajectory(ev(1, 0), ev(2, 1), ev(3, 3), ev(4, 8))
    checked, _ = apply(state, ev(5, 9, "solution"))
    assert checked.stage == Stage.CHECK and checked.practice == 0 and not checked.opened
    assert apply(checked, ev(6, 10))[0].practice == 1


async def test_upgrade_archives_old_closures_and_reprojects_without_new_attempt(bank_pool):
    from pathlib import Path

    from app.adaptive.store import menu_available, overview, sync
    from app.persistence.repository import PostgresRepository

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    pid = await bank_pool.fetchval(
        """INSERT INTO issued_problems(user_id,family_id,fingerprint,
        generator_version,snapshot) VALUES($1,'OGE09-L1','v','test','{}') RETURNING id""",
        owner,
    )
    await bank_pool.execute(
        """INSERT INTO attempts(user_id,problem_id,attempt_no,telegram_message_id,
        raw_answer,is_correct) VALUES($1,$2,1,1,'0',false)""",
        owner,
        pid,
    )
    async with bank_pool.acquire() as c, c.transaction():
        await sync(c, owner, rebuild=True)
    await bank_pool.execute(
        """UPDATE adaptive_skills SET policy=1,
        state='{"stage":"wait","due":1,"practice":2,"checks":1}'"""
    )
    await bank_pool.execute(
        """UPDATE adaptive_evidence SET policy=1,reason='gap_closed' WHERE ordinal=1"""
    )
    migration = Path("migrations/0030_adaptive_on_demand.sql").read_text()
    await bank_pool.execute(migration)
    await bank_pool.execute(migration)
    repo = PostgresRepository(bank_pool)
    assert await menu_available(repo, 1)
    assert (await overview(repo, 1))[0][2].stage == Stage.CHECK
    assert await bank_pool.fetchval("SELECT policy FROM adaptive_skills") == CURRENT.version
    async with bank_pool.acquire() as c, c.transaction():
        await sync(c, owner, rebuild=True)
    assert (
        await bank_pool.fetchval(
            "SELECT count(*) FROM adaptive_past_milestones WHERE owner=$1", owner
        )
        == 1
    )
    # Cold start is intentionally available without diagnostic history.
    assert await menu_available(repo, 2)


@pytest.mark.parametrize("strategy", ["personal", "mixed", "number"])
async def test_generation_attempts_are_bounded_and_leave_unissued_cursor(
    bank_pool, monkeypatch, strategy
):
    from aiogram import Bot
    from aiogram.types import Chat, Message, User
    from test_inline_dispatcher_postgres import TelegramSession

    from app.adaptive.session import Session
    from app.bot import adaptive
    from app.persistence.repository import PostgresRepository

    repo = PostgresRepository(bank_pool)
    session = Session(repo, 1)
    candidates = {f"f{i}": 6 for i in range(10)}
    tried = []
    monkeypatch.setattr(adaptive, "catalog", lambda: candidates)

    def unavailable(skill, seen):
        tried.append(skill)
        return None

    monkeypatch.setattr(adaptive, "generate", unavailable)
    bot = Bot("123456:TEST", session=TelegramSession())
    try:
        msg = Message(
            message_id=2,
            date=datetime.now(UTC),
            chat=Chat(id=1, type="private"),
            from_user=User(id=1, is_bot=False, first_name="QA"),
        ).as_(bot)
        await session.start(
            list(candidates)[:5], strategy=strategy,
            scope={"number": 6} if strategy == "number" else {},
        )
        original = await session.current()
        for _ in range(2):
            tried.clear()
            await adaptive.present(msg, repo, 1)
            pending = await session.current()
            assert pending["id"] == original["id"] and pending["position"] == 0
            assert pending["problem"] is None
            assert len(tried) == len(set(tried)) == 8
        assert await bank_pool.fetchval("SELECT count(*) FROM adaptive_slots") == 0
    finally:
        await bot.session.close()


def test_progress_signals_use_sample_accuracy_and_assistance():
    from app.bot.adaptive import _family_support, catalog
    from app.bot.progress import _recommendation, _summary_action
    from app.bot.progress_image import _recommendation as image_tip

    family = next(k for k,n in catalog().items() if n == 9)
    scores = {"answered_tasks": 10, "correct": 8, "unassisted_correct": 6}
    data = {"numbers": {9: scores}, "families": []}
    base = _family_support(data).get(family, 0)
    data["families"] = [dict(scores, family_id=family, answered_tasks=4)]
    assert _family_support(data)[family] == base
    data["families"] = [dict(scores, family_id=family)]
    assert _family_support(data)[family] > base == 0
    data["personal_tip"] = "Для практики · №9"
    assert _recommendation(data) == image_tip(data) == data["personal_tip"]
    data["personal_action"] = ("Пять задач №9", "train:number:9")
    assert _summary_action(data)[1] == "train:number:9"
