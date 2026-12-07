"""Cross the real answer handlers, PostgreSQL and authenticated Mini App API."""

import asyncio
from contextlib import suppress
from types import SimpleNamespace
from uuid import UUID

import pytest
from test_mini_app_api import api as api
from test_mini_app_api import auth, learner
from test_navigation_postgres import telegram_message

from app.bot.menu import main_menu
from app.bot.router import choose_task6, task6_answer, task6_next
from app.config import Settings, test_settings
from app.mini_app_economy import maintain_game


async def bot_solution(repo, user, *, first):
    message = telegram_message(user, "№6" if first else "Следующее")
    if first:
        await choose_task6(message, repo)
    else:
        await task6_next(message, repo)
    state = await repo.task6_state(user)
    problem = state["problem"]
    answer = telegram_message(user, str(problem["correct_answer"]))
    answer.reply_to_message = SimpleNamespace(
        message_id=state["state"]["problem_prompt_message_id"],
    )
    await task6_answer(answer, repo)
    assert (await repo.task6_state(user))["state"]["status"] != "active"
    return UUID(problem["problem_id"])


def test_configured_private_menu_launch():
    for enabled, url, expected in [
        (False, "https://example.test/next.html", False),
        (True, None, False),
        (True, "http://example.test", False),
        (True, "https://example.test/next.html", True),
    ]:
        token = test_settings.set(Settings(_env_file=None, mini_app_enabled=enabled,
                                           mini_app_public_url=url))
        try:
            for chat_type in ("private", "group"):
                message = telegram_message(100, "/start")
                message.chat.type = chat_type
                message.business_connection_id = None
                rows = main_menu(message=message).inline_keyboard
                links = [b.web_app.url for row in rows for b in row if b.web_app]
                assert links == ([url] if expected and chat_type == "private" else [])
        finally:
            test_settings.reset(token)


@pytest.mark.asyncio
async def test_bot_history_first_open_weekly_entry_and_background_credit(api):  # noqa: F811
    client, pool, repo = api
    user = learner()
    headers = auth(user)
    # Produce real bot responses, then move their timestamps to two historical days.
    for days in (2, 1):
        pid = await bot_solution(repo, user, first=days == 2)
        await pool.execute(
            "UPDATE attempts SET created_at=now()-make_interval(days=>$2) WHERE problem_id=$1",
            pid, days,
        )
    boot = await client.get("bootstrap", headers=headers)
    assert boot.status_code == 200
    before = boot.json()
    assert before["arena"]["xp"] == 20
    assert before["arena"]["streak"] == 2
    assert before["arena"]["daily_goal"]["progress"] == 0
    assert before["progress"]["history_total"] >= 2
    assert not before["arena"]["league"]["opted_in"]
    earned = next(a for a in before["awards"] if a["id"] == "streak-2")
    assert earned["earned"] and earned["seen_at"] is None
    again = (await client.get("bootstrap", headers=headers)).json()
    assert again["arena"] == before["arena"]
    assert again["progress"]["activity"] == before["progress"]["activity"]
    membership = {"participate": True, "ends_on": before["arena"]["league"]["ends_on"]}
    stale = await client.put("league/membership", headers=headers,
                             json={**membership, "ends_on": "2000-01-03"})
    assert stale.status_code == 409
    for _ in range(2):
        assert (await client.put("league/membership", headers=headers, json=membership)).is_success
    await bot_solution(repo, user, first=False)
    owner = await pool.fetchval("SELECT id FROM users WHERE telegram_user_id=$1", user)
    # The worker must commit its result before any request can refresh the app.
    worker = asyncio.create_task(maintain_game(pool))
    try:
        async with asyncio.timeout(30):
            while await pool.fetchval(  # noqa: ASYNC110 - observe the independent worker in SQL
                "SELECT coalesce(sum(points),0) FROM mini_app_xp WHERE owner=$1", owner,
            ) != 30:
                await asyncio.sleep(.1)
        assert await pool.fetchval(
            "SELECT count(*) FROM mini_app_awards WHERE owner=$1 AND award_id='streak-3'", owner,
        ) == 1
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
    after = (await client.get("bootstrap", headers=headers)).json()
    assert after["arena"]["league"]["xp"] == 10
    assert after["arena"]["daily_goal"]["progress"] == 1
    assert after["arena"]["streak"] == 3
    assert after["arena"]["daily_challenge"]["played"] is False
    for _ in range(2):
        viewed_response = await client.post(
            "awards/seen", headers=headers, json={"ids": ["streak-2"]},
        )
        assert viewed_response.is_success
    received = (await client.get("bootstrap", headers=headers)).json()["awards"]
    viewed = next(a for a in received if a["id"] == "streak-2")
    assert viewed["earned_at"] == earned["earned_at"] and viewed["seen_at"] is not None
