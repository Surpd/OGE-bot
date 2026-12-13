"""Regression coverage for skill-scoped planning and cross-channel mastery."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.adaptive.content_types import TYPES_BY_FAMILY, TYPES_BY_ID
from app.adaptive.engine import CURRENT, Evidence, Stage, State, apply
from app.adaptive.planner import plan_scoped
from app.adaptive.skills import adaptive_skill_id
from app.adaptive.store import restore, sync
from app.math.first_rotation import construction

INCOMPLETE = ("OGE13-Q01", "OGE13-Q02", "OGE13-Q03")
OTHER = ("OGE13-L01", "OGE13-S01", "OGE09-L1")
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_number_sessions_rotate_grid_area_methods_within_the_same_skill():
    available = {f: 18 for f in TYPES_BY_FAMILY if f.startswith("OGE18-A")}
    for seed in range(20):
        recently_issued: list[str] = []
        for batch in range(10):
            plan = plan_scoped([], available, size=1, seed=seed + batch,
                               recent_families=recently_issued)
            recently_issued.insert(0, plan.slots[0])
        assert {TYPES_BY_FAMILY[f].id for f in recently_issued} == {
            TYPES_BY_FAMILY[f].id for f in available
        }


def test_explicit_types_share_slots_even_when_family_counts_differ():
    types = ("oge07_type_point_value", "oge07_type_rational_order")
    available = {family: 7 for key in types for family in TYPES_BY_ID[key].family_ids}
    sequences = set()
    for seed in range(20):
        plan = plan_scoped([], available, balance_types=True, size=9, seed=seed)
        sequence = tuple(TYPES_BY_FAMILY[family].id for family in plan.slots)
        sequences.add(sequence)
        assert sorted(Counter(sequence).values()) == [4, 5]
        assert [reason.position for reason in plan.reasons] == list(range(9))
        assert tuple(reason.family for reason in plan.reasons) == plan.slots
    assert len(sequences) > 2


def test_two_constructions_in_a_type_do_not_reveal_each_other_in_strict_alternation():
    key = "oge07_type_root_bounds"
    available = dict.fromkeys(TYPES_BY_ID[key].family_ids, 7)
    sequences = {plan_scoped([], available, balance_types=True, size=10, seed=i).slots
                 for i in range(20)}
    assert len(sequences) > 2
    for sequence in sequences:
        assert sorted(Counter(sequence).values()) == [5, 5]
        assert all(len(set(sequence[i:i + 3])) > 1 for i in range(8))


def test_scoped_plan_varies_order_and_keeps_diagnostic_coverage():
    available = dict.fromkeys((*INCOMPLETE, *OTHER[:2]), 13)
    results = [plan_scoped([], available, seed=seed, size=3) for seed in range(100)]
    assert len({result.slots for result in results}) > 15
    for result in results:
        assert len({adaptive_skill_id(family) for family in result.slots}) == 3
        assert all(family in available for family in result.slots)
        operations = [construction(family) for family in result.slots]
        assert all(a != b for a, b in zip(operations, operations[1:], strict=False))
        assert tuple(reason.family for reason in result.reasons) == result.slots
    assert results[42] == plan_scoped([], available, seed=42, size=3)
    scoped = plan_scoped([], {family: 13 for family in INCOMPLETE}, seed=2)
    assert set(scoped.slots) <= set(INCOMPLETE)
    assert set(scoped.slots) == set(INCOMPLETE)


def test_scoped_simulation_balances_skills_not_family_counts():
    available = {**dict.fromkeys((*INCOMPLETE, *OTHER[:2]), 13), OTHER[2]: 9}
    skill_keys = {family: adaptive_skill_id(family) for family in available}
    history = [
        (13, skill_keys[OTHER[1]], State(stage=Stage.CONFIRMED), NOW - timedelta(days=40)),
        (9, skill_keys[OTHER[2]], State(stage=Stage.CONFIRMED), NOW),
    ]
    assert len({skill_keys[family] for family in INCOMPLETE}) == 1
    counts: Counter[str] = Counter()
    sequences = set()
    family_orders = set()
    for seed in range(1200):
        result = plan_scoped(history, available, seed=seed, as_of=NOW,
                             recent_families=INCOMPLETE)
        skills = tuple(skill_keys[family] for family in result.slots)
        sequences.add(skills)
        family_orders.add(result.slots)
        counts.update(skills)
        operations = [construction(family) for family in result.slots]
        assert all(a != b for a, b in zip(operations, operations[1:], strict=False))
    review = counts[skill_keys[OTHER[1]]] + counts[skill_keys[OTHER[2]]]
    assert 0.28 <= review / 6000 <= 0.32
    assert abs(counts[skill_keys[INCOMPLETE[0]]] - counts[skill_keys[OTHER[0]]]) < 100
    assert counts[skill_keys[OTHER[1]]] > counts[skill_keys[OTHER[2]]]
    assert len(sequences) > 100
    assert len(family_orders) > 300
    confirmed = [(13, skill, State(stage=Stage.CONFIRMED), NOW)
                 for skill in set(skill_keys.values())]
    assert len({skill_keys[family] for family in plan_scoped(confirmed, available).slots}) == 4


def test_single_unconfirmed_construction_uses_review_to_avoid_adjacent_repeats():
    available = dict.fromkeys(("OGE13-Q01", "OGE13-Q04", "OGE13-Q06", "OGE13-Q07"), 13)
    known = {adaptive_skill_id(variant) for variant in available if variant != "OGE13-Q01"}
    history = [(13, skill, State(stage=Stage.CONFIRMED), NOW) for skill in sorted(known)]
    practice_count = 0
    for seed in range(1200):
        result = plan_scoped(history, available, seed=seed, as_of=NOW)
        operations = [construction(family) for family in result.slots]
        assert all(a != b for a, b in zip(operations, operations[1:], strict=False))
        practice_count += result.slots.count("OGE13-Q01")
    assert .5 < practice_count / 6000 <= .6


def test_five_eventual_solves_can_leave_a_one_task_independent_streak():
    attempts = ((False, True), (True,), (True,), (False, True), (True,))
    state = State()
    practice = []
    for task, results in enumerate(attempts):
        for attempt, correct in enumerate(results, 1):
            evidence = Evidence(
                str(task), f"variant-{task}", float(task * 10 + attempt),
                "correct" if correct else "wrong", attempt, False, True,
            )
            state, _ = apply(state, evidence)
        practice.append(state.practice)
    assert practice == [0, 1, 2, 0, 1]
    assert state.independent_count == 3
    assert state.opened == 1 and state.closed == 0


async def test_five_fresh_first_answers_confirm_the_same_skill_after_three(bank_pool):
    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    app_session = await bank_pool.fetchval(
        "INSERT INTO sessions(user_id,mode) VALUES($1,'mini_app') RETURNING id", owner
    )
    skill = adaptive_skill_id(INCOMPLETE[0])
    assert skill != INCOMPLETE[0]
    assert all(adaptive_skill_id(family) == skill for family in INCOMPLETE)
    for position, family in enumerate((*INCOMPLETE, *INCOMPLETE[:2]), 1):
        in_app = position % 2 == 1
        issued_at = NOW + timedelta(minutes=position)
        pid = await bank_pool.fetchval(
            """INSERT INTO issued_problems(user_id,session_id,family_id,fingerprint,
               generator_version,snapshot,issued_at,outcome)
               VALUES($1,$2,$3,$4,'test','{}',$5,'solved') RETURNING id""",
            owner, app_session if in_app else None, family, f"variant-{position}", issued_at,
        )
        await bank_pool.execute(
            """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
               telegram_message_id,created_at) VALUES($1,$2,1,'1',true,$3,$4)""",
            owner, pid, None if in_app else position, issued_at + timedelta(seconds=1),
        )
        async with bank_pool.acquire() as conn, conn.transaction():
            await sync(conn, owner)
        state = restore(await bank_pool.fetchval(
            "SELECT state FROM adaptive_skills WHERE owner=$1 AND skill=$2", owner, skill
        ))
        assert state.practice == min(position, 3)
        assert state.independent_count == position
        assert (state.stage == Stage.CONFIRMED) == (position >= 3)

    records = await bank_pool.fetch(
        """SELECT reason,mini_app_delta FROM adaptive_evidence
           WHERE owner=$1 AND outcome='correct' ORDER BY occurred""", owner
    )
    assert [row["reason"] for row in records] == [
        "independent_success", "independent_success", "skill_confirmed", None, None,
    ]
    assert json.loads(records[2]["mini_app_delta"])["after"]["practice"] == 3
    assert await bank_pool.fetchval(
        "SELECT count(*) FROM adaptive_skills WHERE owner=$1", owner
    ) == 1

    # Simulate the legacy projection storing the historical events under their
    # individual generator identifiers and re-read it without a new attempt.
    await bank_pool.execute(
        """UPDATE adaptive_evidence e SET skill=p.family_id, policy=$2
           FROM issued_problems p WHERE e.owner=$1 AND e.task=p.id::text""",
        owner, CURRENT.version - 1,
    )
    await bank_pool.execute("DELETE FROM adaptive_skills WHERE owner=$1", owner)
    await bank_pool.execute(
        """INSERT INTO adaptive_skills(owner,skill,number,state,latest,policy)
           SELECT owner,skill,number,'{"stage":"practice","practice":1}',max(occurred),$2
           FROM adaptive_evidence WHERE owner=$1 GROUP BY owner,skill,number""",
        owner, CURRENT.version - 1,
    )
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, owner)
        await sync(conn, owner)
    states = await bank_pool.fetch("SELECT skill,state,policy FROM adaptive_skills WHERE owner=$1",
                                   owner)
    assert len(states) == 1 and states[0]["skill"] == skill
    assert restore(states[0]["state"]) == state
    assert states[0]["policy"] == CURRENT.version


async def test_exact_repeat_across_two_families_credits_only_first_issue(bank_pool):
    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    for pos, family in enumerate(INCOMPLETE[:2]):
        pid = await bank_pool.fetchval(
            """INSERT INTO issued_problems(user_id,family_id,fingerprint,generator_version,
               snapshot,issued_at,outcome) VALUES($1,$2,'identical','test','{}',$3,'solved')
               RETURNING id""", owner, family, NOW + timedelta(seconds=pos),
        )
        await bank_pool.execute(
            """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
               telegram_message_id,created_at) VALUES($1,$2,1,'1',true,$3,$4)""",
            owner, pid, pos + 1, NOW + timedelta(seconds=10 + pos),
        )
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, owner)
    state = restore(await bank_pool.fetchval(
        "SELECT state FROM adaptive_skills WHERE owner=$1", owner
    ))
    assert state.practice == state.independent_count == 1
    assert [row["reason"] for row in await bank_pool.fetch(
        """SELECT reason FROM adaptive_evidence
           WHERE owner=$1 AND outcome='correct' ORDER BY occurred""", owner
    )] == ["independent_success", None]


async def test_telegram_quadratic_scope_resumes_pinned_version_and_checkpoints(
    bank_pool, monkeypatch,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.adaptive.session import Session, at_checkpoint
    from app.adaptive.taxonomy import skills_for_number, topics_for_number
    from app.bot import adaptive
    from app.config import get_settings
    from app.math.inequalities import EXAM_PRACTICE_VERSION, PRACTICE_GENERATOR_VERSION
    from app.persistence.repository import PostgresRepository

    monkeypatch.setenv("OGE_ADAPTIVE_ENABLED", "true")
    monkeypatch.setenv("OGE13_PRACTICE_ENABLED", "true")
    get_settings.cache_clear()
    try:
        topics = topics_for_number(13)
        quadratic = next(i for i, t in enumerate(topics) if t.id.endswith("quadratic_inequalities"))
        skills = skills_for_number(13, include_practice=True)
        incomplete = next(i for i, sk in enumerate(skills) if sk.id == "oge13_q_incomplete")
        choice = (1 << quadratic, 1 << incomplete, 3, 0)
        scope = adaptive._curriculum_scope(13, choice)
        assert set(scope["eligible_families"]) == set(INCOMPLETE)
        assert "generator_version" not in scope
        assert set(scope["practice_versions"].values()) == {EXAM_PRACTICE_VERSION}
        basic = adaptive._curriculum_scope(13, (*choice[:3], 1))
        assert basic["eligible_families"] == ["OGE13-Q01"]
        assert basic["generator_version"] == PRACTICE_GENERATOR_VERSION

        repo = PostgresRepository(bank_pool)
        present = AsyncMock()
        monkeypatch.setattr(adaptive, "present", present)
        message = SimpleNamespace(from_user=SimpleNamespace(id=1))
        await adaptive.start(message, repo, strategy="number", number=13, practice=choice)
        await adaptive.start(message, repo, strategy="number", number=13, practice=choice)
        assert present.await_count == 2

        store = Session(repo, 1)
        row = await store.current()
        plan = json.loads(row["plan"])
        assert len(plan) == 3 and set(plan) <= set(INCOMPLETE)
        assert len(json.loads(row["scope"])["selection_reasons"]) == 3
        assert json.loads((await Session(repo, 1).current())["plan"]) == plan
        for position in range(3):
            current = await store.current()
            issued = await adaptive._issue_task(message, repo, store, current, plan, repeat=False)
            snapshot = json.loads(issued["snapshot"])
            assert snapshot["generator_version"] == EXAM_PRACTICE_VERSION
            assert snapshot["family_id"] == plan[position]
            assert await store.act(
                issued["problem"], None, "answer", raw="1", correct=True, message_id=position + 1,
            ) == "solved"
            finished = await store.current()
            assert at_checkpoint(finished) == (position == 2)
            if position < 2:
                assert await store.act(issued["problem"], None, "next") == "next"

        assert await store.act(
            finished["problem"], None, "continue", next_block=plan,
            next_reasons=["повторение"] * 3, next_seed="continued",
        ) == "next"
        continued = await store.current()
        persisted_scope = json.loads(continued["scope"])
        assert continued["position"] == 3
        assert json.loads(continued["plan"]) == plan * 2
        assert persisted_scope["plan_seed"] == "continued"
        assert persisted_scope["selection_reasons"][3:] == ["повторение"] * 3
    finally:
        get_settings.cache_clear()


async def test_exact_visible_inequality_repeat_keeps_legacy_snapshot_and_game_identity(bank_pool):
    from app.adaptive.sources import item
    from app.math.inequalities import PRACTICE_GENERATOR_VERSION, generate

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    legacy = generate("OGE13-Q01", 174)
    modern = generate("OGE13-Q02", 3, generator_version=PRACTICE_GENERATOR_VERSION)
    assert legacy.fingerprint != modern.fingerprint
    snapshot = json.dumps(legacy.to_snapshot())

    async def record(problem, data, position):
        issued = NOW + timedelta(minutes=position)
        pid = await bank_pool.fetchval(
            """INSERT INTO issued_problems(user_id,family_id,fingerprint,generator_version,
               snapshot,issued_at,outcome) VALUES($1,$2,$3,$4,$5,$6,'solved') RETURNING id""",
            owner, problem.family_id, problem.fingerprint, problem.generator_version, data, issued,
        )
        await bank_pool.execute(
            """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
               telegram_message_id,created_at) VALUES($1,$2,1,'1',true,$3,$4)""",
            owner, pid, position, issued + timedelta(seconds=1),
        )
        return pid

    pid = await record(legacy, snapshot, 1)
    async with bank_pool.acquire() as conn, conn.transaction():
        result = await item(conn, owner, "ordinary", str(pid))
        assert result.variant == legacy.fingerprint
        assert result.learning_variant == modern.fingerprint
        await sync(conn, owner)
        await conn.execute(
            "UPDATE adaptive_evidence SET variant=$2,policy=3 WHERE owner=$1",
            owner, legacy.fingerprint,
        )
        await conn.execute(
            "UPDATE adaptive_skills SET skill=$2,policy=3 WHERE owner=$1", owner, legacy.family_id,
        )
        await conn.execute(
            "UPDATE adaptive_evidence SET skill=$2 WHERE owner=$1", owner, legacy.family_id,
        )

    await record(modern, json.dumps(modern.to_snapshot()), 2)
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, owner)
    assert json.loads(await bank_pool.fetchval(
        "SELECT snapshot FROM issued_problems WHERE id=$1", pid
    )) == json.loads(snapshot)
    state = restore(await bank_pool.fetchval(
        "SELECT state FROM adaptive_skills WHERE owner=$1", owner
    ))
    assert state.practice == state.independent_count == 1
    assert await bank_pool.fetchval(
        """SELECT count(*) FROM adaptive_evidence
           WHERE owner=$1 AND variant=$2 AND outcome='correct'""", owner, modern.fingerprint
    ) == 2


def test_geometry_catalog_topics_match_between_clients():
    from app.adaptive.taxonomy import topics_for_number
    from app.bot.adaptive import _curriculum_scope
    from app.mini_app_math import public_catalog

    catalog = {item["number"]: item for item in public_catalog(set())["numbers"]}
    for number in range(16, 20):
        categories = {
            item["id"]: {family for kind in item["types"] for family in kind["family_ids"]}
            for item in catalog[number]["topics"]
        }
        for index, topic in enumerate(topics_for_number(number)):
            if topic.id in categories:
                selection = _curriculum_scope(number, (1 << index, 0, 5, 0))
                assert set(selection["eligible_families"]) == categories[topic.id]


def test_legacy_geometry_skill_callbacks_preserve_scope_after_topic_split():
    from app.adaptive.taxonomy import skills_for_number, topics_for_number
    from app.bot.adaptive import _curriculum_scope

    topics = {item.id: 1 << i for i, item in enumerate(topics_for_number(18))}
    skills = {item.id: 1 << i for i, item in enumerate(
        skills_for_number(18, include_practice=True),
    )}
    grid_lengths = skills["oge18_grid_lengths"]
    legacy = _curriculum_scope(18, (topics["oge18_topic_lengths"], grid_lengths, 5, 0))
    assert set(legacy["eligible_families"]) == {
        "OGE18-D05", "OGE18-D06", "OGE18-H02", "OGE18-L01", "OGE18-L02",
    }
    distances = _curriculum_scope(18, (topics["oge18_topic_distances"], grid_lengths, 5, 0))
    assert set(distances["eligible_families"]) == {"OGE18-D05", "OGE18-D06"}
