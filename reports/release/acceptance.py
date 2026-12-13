"""Run from the repo root: python -m reports.release.acceptance."""

import asyncio
import hmac
import json
import os
import sys
import time
import traceback
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.adaptive.exam_progress import ACTION, type_key
from app.bot.mixed_training import _is_correct
from app.config import get_settings
from app.main import create_app
from app.math.oge17_candidates import ANGLES
from app.mini_app import PREFIX
from app.persistence.part2_training import Part2Training
from scripts.mini_app_journey_db import run as age_history

TOKEN = "123456:release-acceptance-only"
ADDED = {
    "TARIFF-F02-MONTHS-GB", "OGE09-K1", "OGE17-T03", "OGE17-T10",
    "OGE17-R05", "OGE17-R06", "OGE17-P04", "OGE17-T09",
}
CLOSED = {"TARIFF-F06-COUNT-ONE-LIMIT", "OGE09-L5", "OGE09-L6"}
MULTIPLY = "OGE06-F002-MUL"
DIVIDE = "OGE06-F002-DIV"
LEGS = "oge16_type_legs"


@asynccontextmanager
async def deployment(enabled):
    os.environ["OGE_EXAM_PROGRESS_ENABLED"] = str(enabled).lower()
    get_settings.cache_clear()
    application = create_app()
    async with (
        application.router.lifespan_context(application),
        AsyncClient(
            transport=ASGITransport(app=application), base_url=f"http://localhost{PREFIX}/",
        ) as client,
    ):
        yield client, application.state.repository


class Learner:
    def __init__(self, resources, identity=None):
        self.client, self.repository = resources
        self.pool = self.repository._pool
        self.identity = identity if identity is not None else (1 << 40) + uuid4().int % (1 << 40)

    def headers(self):
        data = {"auth_date": str(int(time.time())), "user": json.dumps({"id": self.identity})}
        message = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
        secret = hmac.new(b"WebAppData", TOKEN.encode(), sha256).digest()
        data["hash"] = hmac.new(secret, message.encode(), sha256).hexdigest()
        return {"Authorization": f"tma {urlencode(data)}"}

    async def request(self, method, path, *, status=200, **options):
        response = await self.client.request(method, path, headers=self.headers(), **options)
        assert response.status_code == status, (method, response.status_code, status)
        if response.headers.get("content-type", "").startswith("image/"):
            return response.content
        return response.json()

    async def read(self, path, **options):
        return await self.request("GET", path, **options)

    async def start(self, mode, *, request_id=None, status=200, **choices):
        return await self.request("POST", "sessions", status=status, json={
            "request_id": request_id or str(uuid4()), "mode": mode, **choices,
        })

    async def act(self, session, verb, *, request_id=None, status=200, **data):
        return await self.request("POST", f"sessions/{session['id']}/{verb}", status=status, json={
            "request_id": request_id or str(uuid4()), "item_id": session["item"]["id"], **data,
        })

    async def snapshot(self, item):
        value = await self.pool.fetchval(
            """SELECT p.snapshot FROM issued_problems p JOIN users u ON u.id=p.user_id
               WHERE p.id=$1 AND u.telegram_user_id=$2""", item["id"], self.identity,
        )
        return json.loads(value)

    async def answer(self, session, *, wrong=False):
        item = session["item"]
        snapshot = await self.snapshot(item)
        correct = snapshot["correct_answer"]
        candidates = [
            correct[1:] + correct[:1], "0", "1", "2", "3", "123", "213", "1234", "2143",
        ]
        value = correct
        if wrong:
            value = next(v for v in candidates if _is_correct(item["number"], snapshot, v) is False)
        return await self.act(session, "answer", attempt=item["attempts"], answer=value)

    async def solve(self, session):
        return await self.act(await self.answer(session), "next")

    async def complete(self, mode, count, **choices):
        session = await self.start(mode, count=count, **choices)
        for _ in range(count):
            session = await self.solve(session)
        assert session["status"] == "completed"
        return session


def types(data):
    return data["progress"]["exam"]["types"]


def totals(result):
    return {key: result[key] for key in ("total", "correct", "independent", "xp")}


async def check_catalog(resources):
    learner = Learner(resources)
    home = await learner.read("bootstrap")
    numbers = {row["number"]: row for row in home["catalog"]["numbers"]}
    families = {row["id"]: n for n in range(6, 20) for row in numbers[n]["families"]}
    families.update({
        row["id"]: row["number"]
        for story in home["catalog"]["stories"] for row in story["families"] if row["available"]
    })
    assert len(families) == 237 and len(types(home)) == 154
    assert ADDED <= families.keys() and not CLOSED & families.keys()
    assert all(not CLOSED.intersection(row["focus"]) for row in types(home).values())
    for family, number in (("TARIFF-F06-COUNT-ONE-LIMIT", 3), ("OGE09-L5", 9), ("OGE09-L6", 9)):
        rejected = await learner.start("custom", number=number, family_ids=[family], status=422)
        assert rejected["detail"] == "family_unavailable"
    introduced = []
    for family in sorted(ADDED):
        session = await learner.start(
            "custom", number=families[family], count=1, family_ids=[family],
        )
        item = session["item"]
        assert item["family_id"] == family and item["number"] == families[family]
        assert item["title"]
        if item["number"] == 17:
            assert item["materials"]
        if item["materials"]:
            image = await learner.read("http://localhost" + item["materials"][0]["url"])
            assert image.startswith(b"\x89PNG\r\n\x1a\n")
        if item["number"] == 1:
            assert item["input"] == "code" and item["code_max_length"] == 8
        result = (await learner.solve(session))["result"]
        outcome, = result["exam_outcomes"]
        assert outcome["number"] == item["number"] and outcome["type_id"] == type_key(family)
        assert outcome["credited"] and result["correct"] == 1
        detail = await learner.read("journal/o:" + item["id"])
        assert detail["exam_outcome"] == outcome
        introduced.append({"number": item["number"], "title": item["title"]})
    return {"families": len(families), "goals": len(types(home)), "issued": introduced, "closed": 3}


async def newcomer(resources):
    learner = Learner(resources)
    initial = await learner.read("bootstrap")
    assert initial["active_session"] is None and not initial["progress"]["history_total"]
    assert {row["stage"] for row in types(initial).values()} == {"unchecked"}
    assert initial["arena"]["xp"] == 0
    requested = str(uuid4())
    starts = await asyncio.gather(*(
        learner.start("custom", request_id=requested, number=6, count=5, family_ids=[MULTIPLY])
        for _ in range(2)
    ))
    session = starts[0]
    assert session == starts[1]
    task_ids = []
    for reason in ("correct", "corrected", "helped", "solution", "skipped"):
        item = session["item"]
        task_ids.append(item["id"])
        if reason == "corrected":
            session = await learner.answer(session, wrong=True)
            assert session["item"]["exam_outcome"]["reason"] == "wrong"
            assert "answer" not in session["item"]["feedback"]
            reentry = Learner(resources, learner.identity)
            assert (await reentry.read("bootstrap"))["active_session"] == session
            assert session["item"]["attempts"] == 1
        if reason == "helped":
            session = await learner.act(session, "hint")
        if reason in {"solution", "skipped"}:
            session = await learner.act(session, "solution" if reason == "solution" else "skip")
        else:
            session = await learner.answer(session)
        assert session["item"]["exam_outcome"]["reason"] == reason
        if reason == "skipped":
            request_id = str(uuid4())
            finishes = await asyncio.gather(*(
                learner.act(session, "next", request_id=request_id) for _ in range(2)
            ))
            assert finishes[0] == finishes[1]
            session = finishes[0]
        else:
            session = await learner.act(session, "next")
    result = session["result"]
    assert totals(result) == {"total": 5, "correct": 3, "independent": 1, "xp": 20}
    assert len(set(task_ids)) == 5
    outcome_list = [entry["reason"] for entry in result["exam_outcomes"]]
    assert outcome_list == ["correct", "corrected", "helped", "solution", "skipped"]
    home = await learner.read("bootstrap")
    assert home["arena"]["daily_goal"]["progress"] == 3
    assert home["arena"]["xp"] == 20
    assert types(home)[type_key(MULTIPLY)]["practice"] == 1
    record_path = "journal/o:" + task_ids[1]
    detail = await learner.read(record_path)
    assert [entry["correct"] for entry in detail["attempts"]] == [False, True]
    assert detail["session_id"] == session["id"]
    assert detail["exam_outcome"] == result["exam_outcomes"][1]
    await Learner(resources).read(record_path, status=404)
    replay = await learner.start("mistakes", record_id="o:" + task_ids[1])
    repeated = (await learner.solve(replay))["result"]
    assert repeated["correct"] == 1 and repeated["xp"] == 0
    assert repeated["exam_outcomes"][0]["reason"] == "repeat" and not repeated["exam_changes"]
    assert (await learner.read("sessions/" + session["id"]))["result"] == result
    resumed = await learner.start("number", number=6, count=5)
    answered = await learner.solve(resumed)
    closed = await learner.act(answered, "abandon")
    assert closed["status"] == "abandoned" and closed["result"]["total"] == 2
    assert closed["result"]["exam_outcomes"][-1]["reason"] == "pending"
    return {
        "result": totals(result), "outcomes": outcome_list, "journal_attempts": 2,
        "replay_xp": 0, "abandoned_issued": 2, "resume": True, "idempotency": True,
    }


async def addressed_practice(resources):
    learner = Learner(resources)
    title = "Произведение и частное дробей"
    for index in range(4):
        work = await learner.complete("custom", 1, number=6, family_ids=[MULTIPLY])
        result = work["result"]
        before = result["exam_changes"][0]["after"]
        assert before["practice"] == index + 1 and before["stage"] == "practice"
        assert before["missing"] == ["Деление"]
        assert result["exam_next"]["focus"] == [DIVIDE]
    preview = (await learner.read("bootstrap"))["personal_plan"][0]
    assert preview["family_id"] == DIVIDE and "Деление" in preview["reason"]
    personal = await learner.start("personal", count=1)
    assert personal["item"]["family_id"] == DIVIDE
    assert personal["item"]["exam_reason"] == preview["reason"]
    completed = await learner.solve(personal)
    after = completed["result"]["exam_changes"][0]["after"]
    assert after["stage"] == "confirmed" and after["practice"] == 4 and not after["missing"]
    assert completed["result"]["exam_next"]["type_id"] != type_key(MULTIPLY)
    review = await learner.complete("custom", 1, number=6, family_ids=[DIVIDE])
    assert review["result"]["exam_outcomes"][0]["reason"] == "review"
    assert (await learner.read("sessions/" + work["id"]))["result"] == result

    weak = Learner(resources)
    for _ in range(2):
        card = await weak.start("custom", number=6, count=1, family_ids=[MULTIPLY])
        card = await weak.answer(await weak.answer(card, wrong=True), wrong=True)
        await weak.act(card, "next")
    home = await weak.read("bootstrap")
    state = types(home)[type_key(MULTIPLY)]
    plan = home["personal_plan"][0]
    assert state["stage"] == "gap" and plan["family_id"] == MULTIPLY
    assert plan["reason"] == "Разберём повторяющиеся ошибки"
    resumed = await weak.start("personal", count=2, number=6, family_ids=[MULTIPLY])
    for _ in range(2):
        assert resumed["item"]["family_id"] == MULTIPLY
        resumed = await weak.solve(resumed)
    recovered = types(await weak.read("bootstrap"))[type_key(MULTIPLY)]
    assert recovered["stage"] == "practice" and recovered["practice"] == 2
    assert recovered["missing"] == ["Деление"]
    return {
        "type": title, "before": 4, "missing": "Деление", "personal_reason": preview["reason"],
        "after": "confirmed", "next": completed["result"]["exam_next"]["next"],
        "weak_plan": plan["reason"], "weak_after": recovered["practice"], "archived": True,
    }


async def new_action_in_number_nine(resources):
    learner = Learner(resources)
    products = await learner.complete("custom", 3, number=9, family_ids=["OGE09-K5"])
    result = products["result"]
    before = types(await learner.read("bootstrap"))[type_key("OGE09-K5")]
    assert before["stage"] == "practice" and before["practice"] == 3
    assert before["missing"] == ["Вынести x за скобки"]
    assert result["exam_next"]["focus"] == ["OGE09-K1"]
    follow = await learner.start("personal", number=9, count=1)
    assert follow["item"]["family_id"] == "OGE09-K1"
    assert "Вынести x за скобки" in follow["item"]["exam_reason"]
    finished = await learner.solve(follow)
    after = types(await learner.read("bootstrap"))[type_key("OGE09-K5")]
    assert after["stage"] == "confirmed" and after["practice"] == 4 and not after["missing"]
    assert (await learner.read("sessions/" + products["id"]))["result"] == result
    assert finished["result"]["exam_outcomes"][0]["credited"]
    return {"before": 3, "missing": before["missing"][0], "after": 4, "archived": True}


async def finite_geometry(resources):
    learner = Learner(resources)
    family = "OGE17-P04"
    key = type_key(family)
    unused = len(ANGLES[family])
    fingerprints = []
    while unused:
        count = min(unused, 10)
        session = await learner.start("custom", number=17, family_ids=[family], count=count)
        for _ in range(count):
            assert session["item"]["family_id"] == family
            snapshot = await learner.snapshot(session["item"])
            fingerprints.append(snapshot["fingerprint"])
            session = await learner.act(await learner.act(session, "skip"), "next")
        unused -= count
    assert len(set(fingerprints)) == len(ANGLES[family])

    immediate = await learner.start("custom", number=17, family_ids=[family], count=1)
    title = immediate["item"]["title"]
    immediate_label = immediate["item"]["exam_reason"]
    assert "Знакомая задача" in immediate_label and "без зачёта и XP" in immediate_label
    assert (await learner.snapshot(immediate["item"]))["fingerprint"] == fingerprints[0]
    repeated = (await learner.solve(immediate))["result"]
    assert repeated["correct"] == 1 and repeated["xp"] == repeated["independent"] == 0
    assert repeated["exam_outcomes"][0]["reason"] == "repeat"

    for fresh_family in ("OGE17-P06", "OGE17-P02"):
        await learner.complete("custom", 1, number=17, family_ids=[fresh_family])
    before = types(await learner.read("bootstrap"))[key]
    assert before["practice"] == 2 and before["missing"] == [ACTION[family]]
    assert "через сутки" in before["next"]

    # Advance only the disposable learner's geometry history.
    owner = await learner.pool.fetchval(
        "SELECT id FROM users WHERE telegram_user_id=$1", learner.identity,
    )
    assert owner
    await learner.pool.execute(
        "UPDATE issued_problems SET issued_at=issued_at-interval '25 hours' WHERE user_id=$1",
        owner,
    )
    await learner.pool.execute(
        "UPDATE adaptive_evidence SET occurred=occurred-interval '25 hours' WHERE owner=$1",
        owner,
    )
    xp_before = (await learner.read("bootstrap"))["arena"]["xp"]
    rechecks = []
    for index in range(1, 4):
        delayed = await learner.start("personal", number=17, family_ids=[family], count=1)
        delayed_label = delayed["item"]["exam_reason"]
        assert delayed["item"]["family_id"] == family
        assert "Повторная проверка" in delayed_label and "без XP" in delayed_label
        assert (await learner.snapshot(delayed["item"]))["fingerprint"] == fingerprints[index]
        rechecked = (await learner.solve(delayed))["result"]
        assert rechecked["xp"] == 0 and rechecked["independent"] == 1
        assert rechecked["exam_outcomes"][0]["reason"] == "recheck"
        rechecks.append(totals(rechecked))
    home = await learner.read("bootstrap")
    after = types(home)[key]
    assert after["practice"] == after["target"] == 5
    assert after["stage"] == "confirmed" and not after["missing"]
    assert home["arena"]["xp"] == xp_before
    return {
        "type": title, "distinct_issued_then_skipped": len(fingerprints),
        "immediate_label": immediate_label, "immediate": totals(repeated),
        "before": before["practice"], "missing": before["missing"], "wait": before["next"],
        "elapsed_hours": 25, "delayed_label": delayed_label, "rechecks": rechecks,
        "after": after["practice"], "stage": after["stage"], "xp_unchanged": True,
    }


async def mixed_and_categories(resources):
    learner = Learner(resources)
    home = await learner.read("bootstrap")
    number = next(row for row in home["catalog"]["numbers"] if row["number"] == 17)
    topic = next(row for row in number["topics"] if row["id"] == "oge17_topic_rhombi")
    scope = {family for typ in topic["types"] for family in typ["family_ids"]}
    assert {"OGE17-R05", "OGE17-R06"} <= scope
    category = await learner.start("custom", number=17, topic_ids=[topic["id"]], count=5)
    category_types = set()
    for _ in range(5):
        family = category["item"]["family_id"]
        assert family in scope
        category_types.add(type_key(family))
        category = await learner.solve(category)
    assert len(category_types) >= 2
    assert all(row["number"] == 17 for row in category["result"]["exam_outcomes"])

    delivered = []
    for _ in range(3):
        mixed = await learner.start("mixed", count=5)
        batch = []
        for _ in range(5):
            batch.append(mixed["item"]["number"])
            assert mixed["item"]["family_id"] not in CLOSED
            mixed = await learner.solve(mixed)
        assert len(set(batch)) == 5
        delivered.extend(batch)
    assert len(set(delivered)) == len(delivered)
    return {
        "category": topic["title"], "category_types": len(category_types),
        "category_result": totals(category["result"]),
        "mixed_batches": [delivered[index:index + 5] for index in range(0, 15, 5)],
    }


async def returning_learner(resources):
    learner = Learner(resources)
    work = await learner.start("custom", number=16, type_ids=[LEGS], count=3)
    fingerprints = set()
    for index in range(3):
        item = work["item"]
        if index == 1:
            assert (await Learner(resources, learner.identity).read("bootstrap"))[
                "active_session"
            ] == work
        assert type_key(item["family_id"]) == LEGS and item["materials"]
        fingerprints.add((await learner.snapshot(item))["fingerprint"])
        work = await learner.solve(work)
    assert len(fingerprints) == 3
    old_result = work["result"]
    home = await learner.read("bootstrap")
    route = home["progress"]["exam"]["numbers"]["16"]
    assert route == {"confirmed": 1, "total": 21, "stage": "practice"}
    assert not types(home)[LEGS]["review_due"]

    await age_history(os.environ["DATABASE_URL"], learner.identity, None)
    after_break = types(await learner.read("bootstrap"))[LEGS]
    assert after_break["stage"] == "confirmed" and after_break["review_due"]
    assert "перерыва" in after_break["next"]
    review = await learner.start("custom", number=16, family_ids=after_break["focus"], count=1)
    assert (await learner.snapshot(review["item"]))["fingerprint"] not in fingerprints
    reviewed = await learner.solve(review)
    reason = reviewed["result"]["exam_outcomes"][0]["reason"]
    assert reason == "review", reason
    assert not types(await learner.read("bootstrap"))[LEGS]["review_due"]
    archived = (await learner.read("sessions/" + work["id"]))["result"]
    # Shifting the synthetic session date can reorder awards by their event dates.
    assert {**archived, "award_ids": sorted(archived["award_ids"])} == {
        **old_result, "award_ids": sorted(old_result["award_ids"]),
    }
    return {
        "route": route, "resumed": True, "break_days": 15, "reminder": after_break["next"],
        "review_was_fresh": True, "old_result": totals(old_result),
    }


async def story_written_and_exam(resources, learner):
    initial = await learner.read("bootstrap")
    assert initial["capabilities"]["written"] and not initial["progress"]["exams"]
    story = await learner.start("scenario", scenario_id="FLAT")
    same_setting = set()
    material_count = 0
    for number in range(1, 6):
        item = story["item"]
        assert item["number"] == number
        material_count += len(item["materials"])
        same_setting.add((await learner.snapshot(item))["scenario_digest"])
        story = await learner.solve(story)
    assert len(same_setting) == 1 and material_count > 0
    assert [row["number"] for row in story["result"]["exam_outcomes"]] == [1, 2, 3, 4, 5]
    home = await learner.read("bootstrap")
    for number in range(1, 6):
        assert home["progress"]["exam"]["numbers"][str(number)]["stage"] == "practice"
        assert len((await learner.read("journal", params={"number": number}))["entries"]) == 1
    focus = story["result"]["exam_next"]
    follow = await learner.start(
        "custom", number=focus["number"], family_ids=focus["focus"], count=1,
    )
    assert follow["item"]["number"] == focus["number"]
    assert follow["item"]["family_id"] in focus["focus"]
    await learner.solve(follow)

    written_bank = Part2Training(learner.pool, bot_id=learner.repository.bot_id)
    opened = await written_bank.open(learner.identity, 20)
    assert opened
    conflict = await learner.start("written", number=21, status=409)
    assert conflict["detail"] == "resume_current_written_work"
    written = await learner.start("written", number=20)
    item = written["item"]
    assert item["input"] == "written" and item["written"]["max_score"] == 2
    assert not item["written"]["allow_photo"]
    assert (await written_bank.current(learner.identity))["id"] == opened
    await learner.request("PUT", f"sessions/{written['id']}/draft", json={
        "item_id": item["id"], "revision": 1, "answer": "x = 5",
    })
    resumed = (await learner.read("bootstrap"))["active_session"]
    assert resumed["item"]["draft"] == "x = 5"
    assert (await learner.request(
        "POST", f"sessions/{written['id']}/written-check", status=503, content=b"test",
        params={"item_id": item["id"], "revision": item["written"]["revision"]},
    ))["detail"]
    explained = await learner.act(written, "solution")
    assert explained["item"]["feedback"]["solution"]
    written = await learner.act(explained, "next")
    assert written["result"]["written_score"] is None
    assert "exam_outcomes" not in written["result"]

    examination = await learner.start("exam", scenario_id="FLAT")
    assert examination["count"] == 19
    locked_path = "journal/o:" + examination["item"]["id"]
    scored = {1, 2, 3, 6, 9, 17, 19}
    for number in range(1, 20):
        item = examination["item"]
        assert item["number"] == number and item["family_id"] not in CLOSED
        if number in {11, 16, 17, 18}:
            assert item["materials"]
            image = await learner.read("http://localhost" + item["materials"][0]["url"])
            assert image.startswith(b"\x89PNG\r\n\x1a\n")
        if number in scored:
            examination = await learner.answer(examination)
            shown = examination["item"]
            assert shown["outcome"] == "submitted" and shown["feedback"] is None
            assert "exam_outcome" not in shown
        elif number == 4:
            examination = await learner.answer(examination, wrong=True)
            assert examination["item"]["outcome"] == "submitted"
        else:
            examination = await learner.act(examination, "skip")
        if number == 1:
            hidden = await learner.read(locked_path)
            assert hidden["attempts"][0]["correct"] is None
            assert not hidden["solution"] and hidden["correct_answer"] is None
            assert "exam_outcome" not in hidden and "session_id" not in hidden
            await learner.act(examination, "hint", status=409)
        examination = await learner.act(examination, "next")
    result = examination["result"]
    assert result["exam_score"] == len(scored) and result["exam_max"] == 19
    archive = (await learner.read("bootstrap"))["progress"]["exams"]
    assert len(archive) == 1 and archive[0]["score"] == len(scored)
    revealed = await learner.read(locked_path)
    assert revealed["attempts"][0]["correct"] is True and revealed["solution"]
    assert revealed["session_id"] == examination["id"]
    assert (await learner.read("sessions/" + examination["id"]))["result"] == result
    return ({
        "scenario": totals(story["result"]), "common_setting": True,
        "follow_number": focus["number"], "written_max": 2, "written_photo_disabled": True,
        "written_draft_resumed": True, "written_has_score": False,
        "exam_score": result["exam_score"], "exam_max": result["exam_max"],
        "exam_lock_and_archive": True,
    }, [story, written, examination])


async def long_history(resources, learner):
    result_history = []
    snapshots = []
    for _ in range(10):
        session = await learner.start("mixed", count=15)
        for _ in range(15):
            if not snapshots or len(snapshots) < 3:
                snapshots.append(session["item"]["id"])
            session = await learner.solve(session)
        result_history.append(session)
    started = time.perf_counter()
    data = await learner.read("bootstrap")
    elapsed = time.perf_counter() - started
    assert data["progress"]["history_total"] == 150
    assert data["progress"]["total"]["correct"] == 150
    params = {}
    sizes = []
    seen = set()
    while True:
        page = await learner.read("journal", params=params)
        keys = {row["record_id"] for row in page["entries"]}
        assert len(keys) == len(page["entries"]) and not (seen & keys)
        seen.update(keys)
        sizes.append(len(keys))
        if not page["next"]:
            break
        params = page["next"]
    assert len(seen) == 150 and len(sizes) >= 3
    oldest = await learner.read("journal/o:" + snapshots[0])
    assert oldest["attempts"][0]["correct"] is True and oldest["solution"]
    historical = result_history[0]
    assert await learner.read("sessions/" + historical["id"]) == historical
    await Learner(resources).read("journal/o:" + snapshots[0], status=404)
    return {
        "tasks": len(seen), "page_sizes": sizes, "xp": data["arena"]["xp"],
        "bootstrap_ms": round(elapsed * 1000), "oldest_result": totals(historical["result"]),
        "owner_isolation": True,
    }, result_history


async def ledger(learner):
    owner = await learner.pool.fetchval(
        "SELECT id FROM users WHERE telegram_user_id=$1", learner.identity,
    )
    tables = [
        ("mini_app_xp", "owner"), ("mini_app_awards", "owner"),
        ("attempts", "user_id"), ("sessions", "user_id"), ("issued_problems", "user_id"),
    ]
    return {
        table: await learner.pool.fetch(f"SELECT * FROM {table} WHERE {key}=$1 ORDER BY 1,2", owner)
        for table, key in tables
    }


def durable_projection(home):
    arena = home["arena"]
    progress = home["progress"]
    return {
        "xp": arena["xp"], "league": arena["league"], "level": arena["level"],
        "awards": [award for award in home["awards"] if award["earned"]],
        "journal_total": progress["history_total"], "written": progress["written"],
        "exams": progress["exams"],
    }


async def record_before(learner, results):
    home = await learner.read("bootstrap")
    projection = durable_projection(home)
    if home["active_session"]:
        active = home["active_session"]
        draft = (active["item"]["id"], active["item"]["draft"], active["item"]["attempts"])
    else:
        draft = None
    return {
        "identity": learner.identity, "rows": await ledger(learner),
        "results": results, "projection": projection, "draft": draft,
        "goals": types(home),
    }


async def compare_state(resources, controls, *, enabled):
    answer = []
    for before in controls:
        learner = Learner(resources, before["identity"])
        home = await learner.read("bootstrap")
        assert ("exam" in home["progress"]) == enabled
        if enabled:
            assert types(home) == before["goals"]
        assert durable_projection(home) == before["projection"]
        if before["draft"]:
            active = home["active_session"]["item"]
            assert (active["id"], active["draft"], active["attempts"]) == before["draft"]
        rows = await ledger(learner)
        assert rows == before["rows"]
        for session in before["results"]:
            old = await learner.read("sessions/" + session["id"])
            assert old["result"] == session["result"]
        answer.append({table: len(value) for table, value in rows.items()})
    return answer


async def flag_roundtrip(controls):
    async with deployment(False) as resources:
        counts = await compare_state(resources, controls, enabled=False)
        legacy = Learner(resources)
        completed = await legacy.complete("custom", 1, number=6, family_ids=[MULTIPLY])
        assert "learning_details" in completed["result"]
        assert "exam_outcomes" not in completed["result"]
    async with deployment(True) as resources:
        assert await compare_state(resources, controls, enabled=True) == counts
        reopened = Learner(resources, legacy.identity)
        old = await reopened.read("sessions/" + completed["id"])
        assert old["result"] == completed["result"]
        assert types(await reopened.read("bootstrap"))[type_key(MULTIPLY)]["practice"] == 1
    return {"unchanged_records": counts, "legacy_result_retained": True, "draft_retained": True}


async def run(selected):
    database = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        database.scheme not in {"postgres", "postgresql"}
        or database.hostname not in {"127.0.0.1", "localhost", "::1"}
        or not database.path.startswith(("/release_", "/review_")) or database.query
    ):
        raise SystemExit("Set DATABASE_URL to a disposable loopback DB named release_… or review_…")
    os.environ.update({
        "TELEGRAM_BOT_TOKEN": TOKEN, "APP_ENV": "development", "MINI_APP_ENABLED": "true",
        "OGE13_PRACTICE_ENABLED": "true", "OGE_PART2_ENABLED": "true",
        "OGE_GRADING_ENABLED": "false", "COMPANION_MINI_APP_ENABLED": "false",
        "TELEGRAM_TEST_BOT_TOKEN": "", "WEBHOOK_BASE_URL": "", "OPENAI_API_KEY": "",
    })
    report = {}
    failures = []

    async def record(label, case, *args):
        begin = time.perf_counter()
        try:
            result = await case(*args)
        except Exception:
            failures.append(label)
            print(f"FAIL {label}", flush=True)
            traceback.print_exc()
            return None
        print(f"PASS {label} ({time.perf_counter() - begin:.1f}s)", flush=True)
        return result

    controls = []
    async with deployment(True) as resources:
        for case in (
            check_catalog, newcomer, addressed_practice, new_action_in_number_nine,
            finite_geometry, mixed_and_categories, returning_learner,
        ):
            if selected and case.__name__ not in selected:
                continue
            if summary := await record(case.__name__, case, resources):
                report[case.__name__] = summary
        for case in (story_written_and_exam, long_history):
            if selected and case.__name__ not in selected:
                continue
            learner = Learner(resources)
            if checked := await record(case.__name__, case, resources, learner):
                report[case.__name__], results = checked
                controls.append(await record_before(learner, results))
        if not selected or "flag_roundtrip" in selected:
            draft_learner = Learner(resources)
            home = await draft_learner.read("bootstrap")
            await draft_learner.request("PUT", "league/membership", json={
                "participate": True, "ends_on": home["arena"]["league"]["ends_on"],
            })
            completed = await draft_learner.complete("number", 3, number=6)
            active = await draft_learner.start("number", number=6, count=3)
            await draft_learner.request("PUT", f"sessions/{active['id']}/draft", json={
                "item_id": active["item"]["id"], "revision": 2, "answer": "321",
            })
            controls.append(await record_before(draft_learner, [completed]))
    if not selected or "flag_roundtrip" in selected:
        if roundtrip := await record("flag_roundtrip", flag_roundtrip, controls):
            report["flag_roundtrip"] = roundtrip
    report["failed"] = failures
    if not selected:
        Path(__file__).with_name("acceptance-results.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(set(sys.argv[1:]))))
