"""PostgreSQL journeys across the attempt log, journal and exam projection."""

from uuid import uuid4

import pytest
from test_mini_app_api import action, auth, learner
from test_mini_app_api import api as api

from app.adaptive.exam_progress import type_key
from app.config import get_settings, test_settings

MULTIPLY = "OGE06-F002-MUL"
DIVIDE = "OGE06-F002-DIV"


@pytest.fixture
async def journey(api):  # noqa: F811
    client, pool, _ = api
    token = test_settings.set(get_settings().model_copy(update={"oge_exam_progress_enabled": True}))
    try:
        yield client, pool, auth(learner())
    finally:
        test_settings.reset(token)


async def start(journey, **overrides):
    client, _, headers = journey
    body = {"mode": "custom", "number": 6, "family_ids": [MULTIPLY], "count": 1}
    response = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), **body, **overrides,
    })
    assert response.status_code == 200, response.text
    return response.json()


async def act(journey, session, verb, **data):
    client, _, headers = journey
    response = await client.post(
        f"sessions/{session['id']}/{verb}", headers=headers,
        json=action(session["item"]["id"], **data),
    )
    assert response.status_code == 200, response.text
    return response.json()


async def answer(journey, session, *, wrong=False):
    item = session["item"]
    correct = await journey[1].fetchval(
        "SELECT snapshot->>'correct_answer' FROM issued_problems WHERE id=$1", item["id"],
    )
    return await act(
        journey, session, "answer", attempt=item["attempts"],
        answer=("1" if correct == "0" else "0") if wrong else correct,
    )


async def read(journey, path):
    client, _, headers = journey
    response = await client.get(path, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_attempt_explanations_survive_next_session_and_mistake_replay(journey):
    client, _, headers = journey
    session = await start(journey, count=5)
    reasons = ["correct", "corrected", "helped", "solution", "skipped"]
    cards = []
    for reason in reasons:
        item = session["item"]
        cards.append(item["id"])
        if reason == "corrected":
            session = await answer(journey, session, wrong=True)
            assert session["item"]["exam_outcome"]["reason"] == "wrong"
            assert "answer" not in session["item"]["feedback"]
            active = (await read(journey, "bootstrap"))["active_session"]
            assert active["item"]["id"] == item["id"]
            assert active["item"]["attempts"] == 1
        if reason == "helped":
            session = await act(journey, session, "hint")
            assert session["item"]["attempts"] == 0
        if reason in {"solution", "skipped"}:
            session = await act(journey, session, "skip" if reason == "skipped" else "solution")
        else:
            session = await answer(journey, session)
        assert session["item"]["exam_outcome"]["reason"] == reason
        session = await act(journey, session, "next")

    result = session["result"]
    outcomes = result["exam_outcomes"]
    assert [o["reason"] for o in outcomes] == reasons
    assert [o["task"] for o in outcomes] == cards
    assert sum(o["solved"] for o in outcomes) == result["correct"] == 3
    assert sum(o["credited"] for o in outcomes) == result["independent"] == 1
    assert result["total"] == 5 and result["xp"] == 20
    state = result["exam_changes"][0]["after"]
    assert state["practice"] == 1 and state["missing"] == ["Деление"]
    assert result["exam_next"]["focus"] == [MULTIPLY]
    bootstrap = await read(journey, "bootstrap")
    assert bootstrap["arena"]["daily_goal"]["progress"] == 3
    assert bootstrap["progress"]["exam"]["types"][type_key(MULTIPLY)] == state
    detail = await read(journey, f"journal/o:{cards[1]}")
    assert detail["session_id"] == session["id"]
    assert detail["exam_outcome"] == outcomes[1]
    assert detail["family_name"] == outcomes[1]["title"]
    assert (await client.get(f"journal/o:{cards[1]}", headers=auth(learner()))).status_code == 404

    replay = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "mistakes", "record_id": f"o:{cards[1]}",
    })
    assert replay.status_code == 200, replay.text
    solved = await answer(journey, replay.json())
    repeat = (await act(journey, solved, "next"))["result"]
    assert repeat["exam_outcomes"][0]["reason"] == "repeat"
    assert repeat["exam_changes"] == [] and repeat["correct"] == 1
    assert repeat["xp"] == 0
    assert (await read(journey, "sessions/" + session["id"]))["result"] == result
    refreshed = await read(journey, "bootstrap")
    assert refreshed["progress"]["exam"]["types"][type_key(MULTIPLY)] == state


async def test_exact_focus_before_threshold_and_frozen_review(journey):
    for i in range(4):
        session = await start(journey)
        session = await act(journey, await answer(journey, session), "next")
        follow = session["result"]["exam_next"]
        assert follow["focus"] == [DIVIDE] and "Деление" in follow["next"]
        after = session["result"]["exam_changes"][0]["after"]
        assert after["practice"] == i + 1 and after["stage"] == "practice"
    missing = session["id"]
    direct = await start(journey, number=follow["number"], family_ids=follow["focus"])
    assert direct["item"]["family_id"] == DIVIDE
    solved = await act(journey, await answer(journey, direct), "next")
    assert solved["result"]["exam_changes"][0]["after"]["stage"] == "confirmed"
    assert solved["result"]["exam_next"]["type_id"] != type_key(MULTIPLY)
    review = await start(journey, family_ids=[DIVIDE])
    reviewed = await act(journey, await answer(journey, review), "next")
    assert reviewed["result"]["exam_outcomes"][0]["reason"] == "review"
    previous = await read(journey, f"sessions/{missing}")
    assert previous["result"]["exam_changes"][0]["after"]["stage"] == "practice"
    assert previous["result"]["exam_next"] == follow


async def test_abandon_counts_only_presented_cards_and_preserves_a_legacy_result(journey):
    previous = get_settings().model_copy(update={"oge_exam_progress_enabled": False})
    token = test_settings.set(previous)
    try:
        old = await start(journey)
        task = old["item"]["id"]
        completed = await act(journey, await answer(journey, old), "next")
        assert "learning_details" in completed["result"]
    finally:
        test_settings.reset(token)
    journal = await read(journey, "journal/o:" + task)
    assert journal["session_id"] == old["id"]
    assert journal["exam_outcome"]["reason"] == "correct"
    assert (await read(journey, "sessions/" + old["id"]))["result"] == completed["result"]

    training = await start(journey, count=5)
    answered = await answer(journey, training)
    second = await act(journey, answered, "next")
    done = await act(journey, second, "abandon")
    assert done["status"] == "abandoned" and done["count"] == 5
    assert done["result"]["total"] == 2 and done["result"]["correct"] == 1
    assert [r["reason"] for r in done["result"]["exam_outcomes"]] == ["correct", "pending"]
    task = second["item"]["id"]
    record = await read(journey, "journal/o:" + task)
    assert record["exam_outcome"]["reason"] == "pending"
    assert record["outcome"] == "unfinished"
    rows = (await read(journey, "journal"))["entries"]
    assert next(r for r in rows if r["record_id"] == "o:" + task)["outcome"] == "unfinished"
    assert done["result"]["exam_changes"][0]["after"]["practice"] == 2
    wrong = await answer(journey, await start(journey), wrong=True)
    closed = await act(journey, wrong, "abandon")
    outcome = closed["result"]["exam_outcomes"][0]
    assert outcome["reason"] == "pending" and "Первая ошибка учтена" in outcome["text"]
    assert "пропущена" not in outcome["text"]


async def test_locked_exam_does_not_disclose_a_grade_through_the_journal(journey):
    exam = await start(journey, mode="exam", number=None, family_ids=[], scenario_id="FLAT")
    graded = await answer(journey, exam)
    assert graded["item"]["outcome"] == "submitted"
    assert "exam_outcome" not in graded["item"]
    record = await read(journey, "journal/o:" + graded["item"]["id"])
    assert "exam_outcome" not in record and "session_id" not in record
    assert record["attempts"][0]["correct"] is None


async def test_story_position_can_be_opened_and_continued_from_its_own_number(journey):
    session = await start(journey, mode="scenario", number=None, family_ids=[], scenario_id="FLAT")
    items = []
    for position in range(1, 6):
        item = session["item"]
        assert item["number"] == position
        items.append(item)
        session = await act(journey, await answer(journey, session), "next")
    assert session["result"]["correct"] == 5
    assert [o["number"] for o in session["result"]["exam_outcomes"]] == [1, 2, 3, 4, 5]
    progress = (await read(journey, "bootstrap"))["progress"]["exam"]
    for item in items:
        family, number = item["family_id"], item["number"]
        assert progress["numbers"][str(number)]["stage"] == "practice"
        state = progress["types"][family]
        assert state["practice"] == 1 and state["focus"] == [family]
        detail = await read(journey, "journal/o:" + item["id"])
        assert detail["exam_outcome"]["title"] == item["title"]
    focus = session["result"]["exam_next"]
    next_card = await start(journey, number=focus["number"], family_ids=focus["focus"])
    assert next_card["item"]["family_id"] in focus["focus"]
    assert next_card["item"]["number"] == focus["number"]


async def test_personal_reason_tracks_the_actual_card_and_disappears_after_recovery(journey):
    first = await start(journey)
    await act(journey, await answer(journey, first), "next")
    preview = (await read(journey, "bootstrap"))["personal_plan"][0]
    assert preview["family_id"] == DIVIDE and "Деление" in preview["reason"]
    session = await start(journey, mode="personal", number=None, family_ids=[])
    item = session["item"]
    assert item["family_id"] == DIVIDE and item["exam_reason"] == preview["reason"]
    assert (await read(journey, "bootstrap"))["active_session"]["item"] == item
    await act(journey, await answer(journey, session), "next")
    refreshed = await read(journey, "bootstrap")
    assert refreshed["progress"]["exam"]["types"][type_key(MULTIPLY)]["missing"] == []
    assert preview["reason"] not in [row["reason"] for row in refreshed["personal_plan"]]
