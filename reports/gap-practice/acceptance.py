"""Run separately with #145 on disposable PostgreSQL. Exercises real signed API requests."""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from gap_trial import install, trial
from test_exam_journey import act, answer, read, start
from test_mini_app_api import api as api
from test_mini_app_api import auth, learner

from app.adaptive.exam_progress import ExamProgress, Observation, type_key
from app.adaptive.practice import practice_catalog
from app.bot.adaptive import catalog
from app.bot.mixed_training import _is_correct
from app.config import get_settings, test_settings


@pytest.fixture(autouse=True)
def require_local_db():
    if urlsplit(os.environ["DATABASE_URL"]).hostname not in {"127.0.0.1", "localhost"}:
        pytest.fail("Use a disposable local PostgreSQL database")


def profile(data, key):
    exam = data["progress"]["exam"]
    item = exam["types"][key]
    return {
        "stage": item["stage"], "successes": item["practice"], "target": item["target"],
        "missing": item["missing"], "types": len(exam["types"]),
        "by_number": {n: exam["numbers"][n] for n in ("1", "3", "9", "17")},
        "history": data["progress"]["history_total"], "xp": data["arena"]["xp"],
    }


async def ledger(pool, uid):
    owner = await pool.fetchval("SELECT id FROM users WHERE telegram_user_id=$1", uid)
    return {
        table: await pool.fetch(f"SELECT * FROM {table} WHERE {key}=$1 ORDER BY 1,2", owner)
        for table, key in [
            ("mini_app_xp", "owner"), ("mini_app_awards", "owner"),
            ("attempts", "user_id"), ("sessions", "user_id"), ("issued_problems", "user_id"),
        ]
    }


async def complete(j, count, number, ids):
    session = await start(j, count=count, number=number, family_ids=ids)
    for _ in range(count):
        session = await act(j, await answer(j, session), "next")
    return session


@pytest.mark.asyncio
async def test_acceptance(api):  # noqa: F811
    token = test_settings.set(get_settings().model_copy(update={"oge_exam_progress_enabled": True}))
    try:
        await acceptance(api)
    finally:
        test_settings.reset(token)


async def acceptance(resources):
    client, pool, _ = resources
    report = {"same_history": [], "individual": [], "series": []}
    controls = []
    for family, count, number in [
        ("OGE09-K5", 2, 9), ("OGE09-K5", 3, 9), ("TARIFF-F01-MONTHS-MINUTES", 3, 1),
    ]:
        uid = learner()
        j = client, pool, auth(uid)
        session = await complete(j, count, number, [family])
        data = await read(j, "bootstrap")
        before = profile(data, type_key(family))
        assert before["types"] == 153
        controls.append((j, uid, family, before, session, await ledger(pool, uid)))
    install()
    available = practice_catalog(catalog())
    assert len(available) == 240
    key = type_key("OGE17-T03")
    for first, second in [("323796", "463031"), ("463031", "323796")]:
        rows = [Observation("OGE17-T03", str(i), i, "correct", source_id=first)
                for i in range(5)]
        state = ExamProgress(available, rows, 5).types[key]
        assert len(state["missing"]) == 1 and state["stage"] != "confirmed"
        rows.append(Observation("OGE17-T03", "6", 6, "correct", source_id=second))
        assert ExamProgress(available, rows, 7).types[key]["stage"] == "confirmed"
    report["thresholds"] = []
    for sequence in [
        "R02 R03 R05 R05 R05 R06", "P06 P02 P06 P02 P06 P04", "T01 T10 T10 T10 T01 T09",
        "T03 T03 T03 T03",
    ]:
        j = client, pool, auth(learner())
        states = []
        for suffix in sequence.split():
            session = await complete(j, 1, 17, ["OGE17-" + suffix])
            state = session["result"]["exam_changes"][0]["after"]
            states.append(state)
        assert states[-1]["stage"] == "confirmed"
        assert states[-2]["stage"] != "confirmed"
        if len(states) > 4:
            assert states[-2]["practice"] == 5 and len(states[-2]["missing"]) == 1
        report["thresholds"].append({
            "sequence": sequence, "before_last": states[-2], "final": states[-1],
        })
    for j, uid, family, before, saved, old in controls:
        after = profile(await read(j, "bootstrap"), type_key(family))
        assert after["types"] == 155
        assert before["history"] == after["history"] and before["xp"] == after["xp"]
        assert (await read(j, "sessions/" + saved["id"]))["result"] == saved["result"]
        now = await ledger(pool, uid)
        for table in old:
            assert old[table] == now[table], table
        assert after["successes"] == before["successes"]
        if family == "OGE09-K5":
            assert after["stage"] == "practice" and after["missing"] == [trial.ACTIONS["OGE09-K1"]]
        else:
            assert before["stage"] == after["stage"] == "confirmed"
        report["same_history"].append({
            "family": family, "before": before, "after": after,
            "unchanged_rows": {k: len(v) for k, v in old.items()},
        })
    # The newly required common factor is now a real, reachable personal recommendation.
    j = controls[1][0]
    personal = await start(j, mode="personal", number=9, family_ids=[], count=1)
    assert personal["item"]["family_id"] == "OGE09-K1"
    follow = await act(j, await answer(j, personal), "next")
    assert follow["result"]["exam_changes"][0]["after"]["stage"] == "confirmed"
    report["personal"] = {"first": "OGE09-K1", "after": "confirmed"}
    for family, n in trial.NUMBERS.items():
        j = client, pool, auth(learner())
        session = await start(j, count=1, number=n, family_ids=[family])
        item = session["item"]
        assert item["number"] == n and item["family_id"] == family
        session = await act(j, await answer(j, session), "next")
        result = session["result"]
        outcome, = result["exam_outcomes"]
        assert outcome["number"] == n and outcome["type_id"] == type_key(family)
        assert outcome["credited"] and result["correct"] == 1
        detail = await read(j, "journal/o:" + item["id"])
        assert detail["exam_outcome"] == outcome
        state = (await read(j, "bootstrap"))["progress"]["exam"]["types"][type_key(family)]
        assert state["practice"] == 1
        if family == "OGE17-T03":
            assert len(state["missing"]) == 1
        if family == "TARIFF-F02-MONTHS-GB":
            assert item["input"] == "code" and item["code_max_length"] == 8
        if family == "TARIFF-F06-COUNT-ONE-LIMIT":
            assert not item["allow_minus"] and not item["allow_decimal"]
        report["individual"].append([family, n, type_key(family), state["missing"]])
    for n, types in [(9, ["oge09_type_quadratic_product"]),
                     (17, ["oge17_type_rhombus_angles", "oge17_type_trapezoid_45"]),
                     (9, []), (17, []), (1, []), (3, [])]:
        j = client, pool, auth(learner())
        session = await start(j, number=n, mode="custom" if types else "number",
                              family_ids=[], type_ids=types, count=10)
        issued = []
        for i in range(10):
            item = session["item"]
            assert item["number"] == n
            issued.append(item["family_id"])
            if i == 1:
                snap = json.loads(await pool.fetchval(
                    "SELECT snapshot FROM issued_problems WHERE id=$1", item["id"],
                ))
                correct = snap["correct_answer"]
                options = [correct[1:] + correct[:1], "0", "1", "2", "123", "213", "1234", "2143"]
                wrong = next(s for s in options if _is_correct(n, snap, s) is False)
                session = await act(j, session, "answer", attempt=item["attempts"], answer=wrong)
            if i == 2:
                session = await act(j, session, "hint")
            session = await act(j, await answer(j, session), "next")
        result = session["result"]
        outcomes = result["exam_outcomes"]
        assert [x["reason"] for x in outcomes[1:3]] == ["corrected", "helped"]
        assert all(x["number"] == n for x in outcomes)
        assert len({x["task"] for x in outcomes}) == 10
        assert result["independent"] == 8
        if types:
            assert set(types) == {type_key(f) for f in issued}
        report["series"].append({
            "number": n, "types": types, "sequence": issued,
            "independent": result["independent"], "correct": result["correct"],
            "xp": result["xp"], "next": result["exam_next"],
        })
    j = client, pool, auth(learner())
    exhausted = "OGE17-R05"
    for batch in (10, 8, 1):
        run = await complete(j, batch, 17, [exhausted])
        if batch != 1:
            assert run["result"]["independent"] == batch
    repeat = run["result"]
    assert repeat["xp"] == 0 and repeat["exam_outcomes"][0]["reason"] == "repeat"
    assert not repeat["exam_changes"]
    report["finite_repeat"] = {"family": exhausted, "unique": 18, "next": "repeat", "xp": 0}
    Path(__file__).with_name("journey-results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
