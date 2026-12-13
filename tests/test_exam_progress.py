"""Pedagogical regression cases for the read-only exam projection."""

from datetime import UTC, datetime

from app.adaptive.content_types import TYPES_BY_FAMILY
from app.adaptive.exam_progress import ACTION, DAY, ExamProgress, Observation, type_key
from app.adaptive.practice import practice_catalog
from app.bot.adaptive import catalog

AVAILABLE = practice_catalog(catalog())
NOW = datetime(2026, 12, 12, tzinfo=UTC).timestamp()
ROOT = "OGE07-C02"
INVERSE = "OGE07-C03"
PYTHAGORAS = "OGE15-F14"


def project(*records: tuple[str, str], days: int = 0) -> ExamProgress:
    return ExamProgress(AVAILABLE, [
        Observation(family, str(i), NOW - len(records) + i, outcome,
                    source_id=("323796", "463031")[i % 2] if family == "OGE17-T03" else "")
        for i, (family, outcome) in enumerate(records)
    ], NOW + DAY * days)


def test_coverage_is_by_exam_action_and_not_technical_variant():
    progress = project(*[(ROOT, "correct")] * 8)
    state = progress.types[type_key(ROOT)]
    assert state["missing"] == ["Выбрать корень из отрезка"]
    assert state["stage"] == "practice"
    assert progress.plan(AVAILABLE, 5, "a").slots[0] == INVERSE
    assert progress.plan({ROOT: 7}, 3, "a").slots == (ROOT,) * 3

    progress = project(*[(ROOT, "correct")] * 8, (INVERSE, "correct"))
    assert progress.types[type_key(ROOT)]["stage"] == "confirmed"
    assert progress.public()["numbers"]["7"]["confirmed"] == 1
    assert progress.public()["topics"]["oge07_topic_roots"]["stage"] == "practice"
    assert progress.types[type_key("OGE07-N01")]["stage"] == "unchecked"


def test_one_slip_preserves_mastery_then_two_errors_target_recovery():
    wins = [(PYTHAGORAS, "correct")] * 3
    errors = [(PYTHAGORAS, "wrong")] * 2
    state = project(*wins, errors[0]).types[type_key(PYTHAGORAS)]
    assert state["stage"] == "confirmed" and state["review_due"]
    gap = project(*wins, *errors)
    assert gap.public()["numbers"]["15"]["stage"] == "gap"
    plan = gap.plan(AVAILABLE, 5, "gaps")
    assert plan.slots[0] == PYTHAGORAS
    assert PYTHAGORAS not in plan.slots[1:3]
    assert set(plan.slots) & {"OGE16-A06", "OGE18-D05"}
    assert gap.types[type_key("OGE16-A06")]["stage"] == "unchecked"
    repaired = project(*wins, *errors, *wins)
    assert repaired.types[type_key(PYTHAGORAS)]["stage"] == "confirmed"
    assert repaired.changes({"0", "1", "2"})[0]["after"]["stage"] == "confirmed"
    assert repaired.changes({"3", "4"})[0]["after"]["stage"] == "gap"


def test_review_does_not_remove_credit_or_prompt_repetitions_too_soon():
    wins = [(PYTHAGORAS, "correct")] * 3
    assert PYTHAGORAS not in project(*wins).plan(AVAILABLE, 5, "a").slots
    due = project(*wins, days=15)
    assert due.types[type_key(PYTHAGORAS)]["review_due"]
    assert due.plan(AVAILABLE, 5, "a").slots.count(PYTHAGORAS) == 1
    assisted = project((PYTHAGORAS, "helped"), *wins[:2])
    assert assisted.types[type_key(PYTHAGORAS)]["practice"] == 2


def test_a_number_requires_every_available_type_and_no_diagnostic_or_authored_extra():
    assert set(ACTION) <= AVAILABLE.keys()
    empty = project()
    assert len(empty.public()["numbers"]) == 19
    assert empty.public()["numbers"]["19"]["total"] == 5
    assert "oge13_type_quadratic_full" not in empty.types
    assert "oge19_type_all" not in empty.types
    assert len(empty.public()["topics"]) == 41
    assert all(f in AVAILABLE for fs in empty.families.values() for f in fs)
    records = []
    for key, families in empty.families.items():
        labels = {ACTION.get(f) for f in families}
        assert None not in labels or len(labels) == 1
        assert len(labels) <= empty.types[key]["target"]
        for i in range(empty.types[key]["target"]):
            representatives = list({ACTION.get(f): f for f in families}.values())
            records.append((representatives[i % len(representatives)], "correct"))
    complete = project(*records)
    assert all(group["stage"] == "confirmed" for group in complete.public()["numbers"].values())
    assert all(group["stage"] == "confirmed" for group in complete.public()["topics"].values())
    assert all(type_key(f) in complete.types for f in TYPES_BY_FAMILY if f in AVAILABLE
               and f != "OGE19-MIXED")


def test_two_fresh_errors_can_reopen_one_action_despite_success_on_the_other():
    progress = project((INVERSE, "correct"), *[(ROOT, "correct")] * 3,
                       *[(INVERSE, "wrong")] * 2, *[(ROOT, "correct")] * 8)
    state = progress.types[type_key(ROOT)]
    assert state["stage"] == "practice" and state["missing"]
    assert progress.plan(AVAILABLE, 5, "review").slots[0] == INVERSE


def test_mixed_statements_prompt_a_check_without_inventing_a_thematic_error():
    progress = project(("OGE19-MIXED", "wrong"))
    assert progress.plan(AVAILABLE, 5, "claims").slots[0].startswith("OGE19-")
    assert progress.public()["numbers"]["19"]["stage"] == "unchecked"


async def test_archive_uses_first_exposure_and_never_awards_replays_or_help(bank_pool):
    from datetime import timedelta

    from app.adaptive.exam_progress import load_progress
    from app.adaptive.store import sync

    owner = await bank_pool.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
    now = datetime.fromtimestamp(NOW, UTC)
    issues = (
        (ROOT, "same", True, False),
        (INVERSE, "same", True, False),
        (ROOT, "hint", True, True),
        (ROOT, "old", True, None),
        (ROOT, "twice", False, False),
    )
    for index, (family, variant, correct, hint) in enumerate(issues, 1):
        issued = now - timedelta(minutes=10 - index)
        task = await bank_pool.fetchval(
            """INSERT INTO issued_problems(user_id,family_id,fingerprint,generator_version,
               snapshot,issued_at,outcome) VALUES($1,$2,$3,'test','{}',$4,'solved')
               RETURNING id""", owner, family, variant, issued,
        )
        for attempt in range(1, 2 if correct else 3):
            await bank_pool.execute(
                """INSERT INTO attempts(user_id,problem_id,attempt_no,raw_answer,is_correct,
                   telegram_message_id,created_at,used_hint) VALUES($1,$2,$3,'1',$4,$5,$6,$7)""",
                owner, task, attempt, correct or attempt == 2,
                None if hint is None else index * 10 + attempt,
                issued + timedelta(seconds=attempt), bool(hint),
            )
    legacy = await bank_pool.fetchval(
        """INSERT INTO issued_problems(user_id,family_id,fingerprint,generator_version,
           snapshot,issued_at,outcome) VALUES($1,$2,'terminal','test','{}',$3,'solved')
           RETURNING id""", owner, ROOT, now,
    )
    async with bank_pool.acquire() as conn, conn.transaction():
        await sync(conn, owner)
        before = await conn.fetch("SELECT * FROM adaptive_skills WHERE owner=$1", owner)
        exam = await load_progress(conn, owner, AVAILABLE, now)
        assert [x.outcome for x in exam.records[type_key(ROOT)]] == ["correct", "helped", "wrong"]
        historical, = exam.outcomes({str(legacy)})
        assert historical["solved"] and not historical["credited"]
        assert historical["reason"] == "unknown"
        assert exam.types[type_key(ROOT)]["practice"] == 1
        assert exam.types[type_key(ROOT)]["stage"] == "check"
        assert exam.types[type_key(ROOT)]["missing"] == ["Выбрать корень из отрезка"]
        assert before == await conn.fetch("SELECT * FROM adaptive_skills WHERE owner=$1", owner)


def test_feedback_distinguishes_a_retained_type_from_a_moving_window():
    wins = [(PYTHAGORAS, "correct")] * 3
    slip = project(*wins, (PYTHAGORAS, "wrong"))
    assert "остаётся закреплённым" in slip.outcomes({"3"})[0]["text"]
    assert slip.types[type_key(PYTHAGORAS)]["focus"] == [PYTHAGORAS]
    shifted = project((ROOT, "correct"), (ROOT, "wrong"), (ROOT, "helped"),
                      (ROOT, "correct"), (ROOT, "correct"), (INVERSE, "correct"))
    assert "вышло из последних 5" in shifted.outcomes({"5"})[0]["text"]
    assert shifted.types[type_key(ROOT)]["practice"] == 3


def test_large_numbers_keep_equivalent_variants_together_and_opposite_actions_separate():
    solved = project(*[("OGE16-A04", "correct")] * 3)
    assert solved.types[type_key("OGE16-A05")]["stage"] == "confirmed"
    assert solved.types[type_key("OGE16-A06")]["stage"] == "unchecked"
    assert solved.public()["numbers"]["16"]["confirmed"] == 1
    assert not set(solved.plan(AVAILABLE, 5, "a").slots) & {"OGE16-A04", "OGE16-A05"}
    lengths = project(*[("OGE16-C04", "correct"), ("OGE17-P07", "correct")] * 3)
    assert lengths.types[type_key("OGE16-D02")]["stage"] == "unchecked"
    assert lengths.types[type_key("OGE17-E03")]["stage"] == "unchecked"
