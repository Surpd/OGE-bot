"""PostgreSQL acceptance coverage for exam-oriented personal progress."""

from uuid import UUID, uuid4

import pytest
from test_mini_app_api import action, auth, learner
from test_mini_app_api import api as api

from app.config import Settings, test_settings


async def _solve_family(
    client, pool, headers, family: str, *, wrong_first=False, wrong_only=False,
):
    number = int(family[3:5])
    started = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "custom", "number": number,
        "family_ids": [family], "count": 1,
    })
    assert started.status_code == 200, started.text
    session = started.json()
    item = session["item"]
    assert item["family_id"] == family
    correct = await pool.fetchval(
        "SELECT snapshot->>'correct_answer' FROM issued_problems WHERE id=$1",
        UUID(item["id"]),
    )
    path = f"sessions/{session['id']}"
    if wrong_first:
        wrong = next(value for value in ("0", "1", "2", "3", "4") if value != correct)
        response = await client.post(
            f"{path}/answer", headers=headers,
            json=action(item["id"], answer=wrong, attempt=0),
        )
        assert response.status_code == 200, response.text
        if wrong_only:
            second_wrong = next(
                value for value in ("0", "1", "2", "3", "4")
                if value not in {correct, wrong}
            )
            response = await client.post(
                f"{path}/answer", headers=headers,
                json=action(item["id"], answer=second_wrong, attempt=1),
            )
            assert response.status_code == 200, response.text
            attempt = None
        else:
            attempt = 1
    else:
        attempt = 0
    if attempt is not None:
        response = await client.post(
            f"{path}/answer", headers=headers,
            json=action(item["id"], answer=correct, attempt=attempt),
        )
        assert response.status_code == 200, response.text
    finished = await client.post(
        f"{path}/next", headers=headers, json=action(item["id"]),
    )
    assert finished.status_code == 200, finished.text
    result = finished.json()
    result["_fingerprint"] = await pool.fetchval(
        "SELECT fingerprint FROM issued_problems WHERE id=$1", UUID(item["id"]),
    )
    return result


async def _personal_five(client, headers):
    bootstrap_response = await client.get("bootstrap", headers=headers)
    assert bootstrap_response.status_code == 200, bootstrap_response.text
    preview = [part["family_id"] for part in bootstrap_response.json()["personal_plan"]]
    assert len(preview) == 5
    started = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "personal", "count": 5,
    })
    assert started.status_code == 200, started.text
    session = started.json()
    actual = [session["item"]["family_id"]]
    reopened = await client.get(f"sessions/{session['id']}", headers=headers)
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["item"]["id"] == session["item"]["id"]
    for _ in range(4):
        item_id = session["item"]["id"]
        skipped = await client.post(
            f"sessions/{session['id']}/skip", headers=headers,
            json=action(item_id),
        )
        assert skipped.status_code == 200, skipped.text
        following = await client.post(
            f"sessions/{session['id']}/next", headers=headers,
            json=action(item_id),
        )
        assert following.status_code == 200, following.text
        session = following.json()
        actual.append(session["item"]["family_id"])
    assert actual == preview
    return preview, actual, session["id"]


@pytest.mark.asyncio
async def test_exam_progress_personal_preview_real_sessions_and_resume(api):  # noqa: F811
    client, pool, _ = api
    token = test_settings.set(Settings(
        telegram_bot_token="123456:unit-test-only", mini_app_enabled=True,
        oge_part2_enabled=True, oge_exam_progress_enabled=True,
    ))
    try:
        user = learner()
        headers = auth(user)

        # A partial №7 history must retain the C03 gap instead of confirming the
        # shared skill, while real №15 attempts remain local to their own type.
        c02_results = [
            await _solve_family(client, pool, headers, "OGE07-C02")
            for _ in range(3)
        ]
        f14_results = [
            await _solve_family(client, pool, headers, "OGE15-F14", wrong_first=True)
            for _ in range(2)
        ]
        f14_results.extend([
            await _solve_family(client, pool, headers, "OGE15-F14")
            for _ in range(3)
        ])
        assert f14_results[0]["_fingerprint"] != f14_results[1]["_fingerprint"]

        bootstrap_response = await client.get("bootstrap", headers=headers)
        assert bootstrap_response.status_code == 200, bootstrap_response.text
        bootstrap = bootstrap_response.json()
        exam = bootstrap["progress"]["exam"]
        assert set(exam) == {"numbers", "topics", "types"}

        # C02 and C03 are two OGE07 root-bound variants. Three C02 successes
        # leave the unpracticed segment visible and do not transfer to №15.
        root_bounds = exam["types"]["oge07_type_root_bounds"]
        assert root_bounds["stage"] == "practice"
        assert root_bounds["practice"] == 3
        assert "Выбрать корень из отрезка" in root_bounds["missing"]
        assert exam["numbers"]["7"]["stage"] == "practice"
        assert exam["numbers"]["15"]["stage"] == "practice"
        assert exam["numbers"]["15"]["confirmed"] == 1
        assert exam["types"]["oge15_type_pythagoras"]["stage"] == "confirmed"

        # The last real answer response records the exam-level transition.
        changes = c02_results[-1]["result"]["exam_changes"]
        assert any(
            change["number"] == 7 and change["before"]["practice"] == 2
            and change["after"]["stage"] == "practice"
            for change in changes
        )

        _, actual, session_id = await _personal_five(client, headers)
        assert actual[0] == "OGE07-C03"

        # Feature-off bootstrap remains compatible with the legacy response,
        # and a persisted game balance is unaffected by reading exam progress.
        xp_before = bootstrap["arena"]["xp"]
        test_settings.set(Settings(
            telegram_bot_token="123456:unit-test-only", mini_app_enabled=True,
            oge_part2_enabled=True, oge_exam_progress_enabled=False,
        ))
        legacy = await client.get("bootstrap", headers=headers)
        assert legacy.status_code == 200, legacy.text
        assert "exam" not in legacy.json()["progress"]
        assert legacy.json()["arena"]["xp"] == xp_before
        resumed = await client.get(f"sessions/{session_id}", headers=headers)
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["id"] == session_id
    finally:
        test_settings.reset(token)


@pytest.mark.asyncio
@pytest.mark.parametrize("history", ["f14_wrong", "f14_success", "multiply_only"])
async def test_personal_plan_real_five_families_for_distinct_histories(api, history):  # noqa: F811
    client, pool, _ = api
    token = test_settings.set(Settings(
        telegram_bot_token="123456:unit-test-only", mini_app_enabled=True,
        oge_part2_enabled=True, oge_exam_progress_enabled=True,
    ))
    try:
        headers = auth(learner())
        if history == "f14_wrong":
            wrong_results = [
                await _solve_family(
                    client, pool, headers, "OGE15-F14", wrong_first=True, wrong_only=True,
                )
                for _ in range(2)
            ]
            assert wrong_results[0]["_fingerprint"] != wrong_results[1]["_fingerprint"]
        elif history == "f14_success":
            for _ in range(3):
                await _solve_family(client, pool, headers, "OGE15-F14")
        else:
            for _ in range(5):
                await _solve_family(client, pool, headers, "OGE06-F002-MUL")

        bootstrap_response = await client.get("bootstrap", headers=headers)
        assert bootstrap_response.status_code == 200, bootstrap_response.text
        exam = bootstrap_response.json()["progress"]["exam"]
        if history == "f14_wrong":
            assert exam["types"]["oge15_type_pythagoras"]["stage"] == "gap"
        elif history == "f14_success":
            assert exam["types"]["oge15_type_pythagoras"]["stage"] == "confirmed"
        else:
            multiplication = exam["types"]["oge06_type_multiply_divide"]
            assert multiplication["stage"] == "practice"
            assert "Деление" in multiplication["missing"]

        preview, actual, _ = await _personal_five(client, headers)
        assert len(preview) == len(actual) == 5
        if history == "f14_wrong":
            assert actual[0] == "OGE15-F14"
            assert set(actual[:3]) & {"OGE16-A06", "OGE18-D05"}
        elif history == "f14_success":
            assert "OGE15-F14" not in actual
        else:
            assert actual[0] == "OGE06-F002-DIV"
    finally:
        test_settings.reset(token)
