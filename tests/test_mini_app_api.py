import asyncio
import hmac
import json
import os
import time
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from statistics import median
from urllib.parse import urlencode
from uuid import UUID, uuid4

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import ImageFont

from app import mini_app_awards, mini_app_sessions
from app.adaptive.content_types import TYPES_BY_FAMILY
from app.adaptive.practice import confirmed_versions, practice_catalog
from app.adaptive.skills import adaptive_skill_id
from app.bot.adaptive import catalog
from app.config import Settings, get_settings, test_settings
from app.main import _run_schema_migrations, create_app
from app.math.diagram_font import diagram_font
from app.math.oge07_graph import FONT_GENERATOR_VERSION
from app.mini_app import PREFIX
from app.mini_app_auth import AUTH_MAX_AGE_SECONDS, telegram_learner
from app.mini_app_awards import achievement_progress, earn, mark_seen
from app.mini_app_economy import arena, periods, try_sync_game
from app.mini_app_league import honours, join, project_league, standings, withdraw
from app.mini_app_sessions import owner_id
from app.persistence.part2_bank import import_bank
from app.persistence.part2_training import Part2Training
from app.persistence.repository import PostgresRepository
from app.persistence.training_insights import training_insights

TOKEN = "123456:unit-test-only"


def init_data(user: int, timestamp: int | None = None) -> str:
    fields = {
        "auth_date": str(timestamp if timestamp is not None else int(time.time())),
        "user": json.dumps({"id": user, "first_name": "Иван"}, ensure_ascii=False),
        "signature": "opaque-test-signature",
    }
    data = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), sha256).digest()
    return urlencode({**fields, "hash": hmac.new(secret, data.encode(), sha256).hexdigest()})


def auth(user: int) -> dict[str, str]:
    return {"Authorization": f"tma {init_data(user)}"}


def test_telegram_init_data() -> None:
    now = int(time.time())
    valid = init_data(1234, now)
    assert telegram_learner(valid, TOKEN, now) == 1234
    with pytest.raises(ValueError):
        telegram_learner(valid.replace("1234", "4321"), TOKEN, now)
    with pytest.raises(ValueError):
        telegram_learner(valid + "&auth_date=20", TOKEN, now)
    with pytest.raises(ValueError):
        telegram_learner(valid, TOKEN, now + AUTH_MAX_AGE_SECONDS + 1)


def test_arena_periods_switch_at_moscow_midnight() -> None:
    sunday = datetime(2026, 12, 6, 20, 59, 59, tzinfo=UTC)
    day, daily_start, monday_start, quarter_start = periods(sunday)
    next_day, next_daily, next_monday, next_quarter = periods(sunday + timedelta(seconds=1))
    assert day.isoformat() == "2026-12-06"
    assert next_day.isoformat() == "2026-12-07"
    assert next_daily - daily_start == timedelta(days=1)
    assert next_monday - monday_start == timedelta(days=7)
    assert next_quarter == quarter_start


def test_diagram_font_uses_bundled_dejavu_when_os_font_is_missing(monkeypatch) -> None:
    load = ImageFont.truetype

    def missing_system_font(font, size, *args, **kwargs):
        if font == "DejaVuSans.ttf":
            raise OSError("No system font")
        return load(font, size, *args, **kwargs)

    monkeypatch.setattr(ImageFont, "truetype", missing_system_font)
    assert diagram_font(28).getname()[0] == "DejaVu Sans"


@pytest.fixture
async def api():
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not configured")
    pool = await asyncpg.create_pool(url, min_size=1, max_size=5)
    try:
        await _run_schema_migrations(pool)
        settings = test_settings.set(Settings(
            telegram_bot_token=TOKEN, mini_app_enabled=True, oge_part2_enabled=True,
        ))
        try:
            application = create_app()
        finally:
            test_settings.reset(settings)
        application.state.repository = PostgresRepository(pool)
        async with AsyncClient(
            transport=ASGITransport(app=application), base_url=f"http://localhost{PREFIX}/"
        ) as client:
            yield client, pool, application.state.repository
    finally:
        await pool.close()


def learner() -> int:
    return 1 + uuid4().int % (2**51 - 1)


def action(item: str, **values: object) -> dict[str, object]:
    return {"item_id": item, "request_id": str(uuid4()), **values}


@pytest.mark.asyncio
async def test_training_idempotency_archive_and_isolation(api) -> None:
    client, pool, repository = api
    user = learner()
    headers = auth(user)
    initial = await client.get("bootstrap", headers=headers)
    assert initial.status_code == 200, initial.text
    assert initial.headers["Cache-Control"] == "private, no-store"
    assert initial.json()["arena"]["xp"] == 0
    assert len(initial.json()["catalog"]["stories"]) >= 6
    assert (await client.put(
        "league/membership", headers=headers,
        json={"participate": True, "ends_on": initial.json()["arena"]["league"]["ends_on"]},
    )).status_code == 200
    start = {"request_id": str(uuid4()), "mode": "number", "number": 6, "count": 1}
    starts = await asyncio.gather(
        *(client.post("sessions", json=start, headers=headers) for _ in range(2))
    )
    assert [r.status_code for r in starts] == [200, 200], [r.text for r in starts]
    session = starts[0].json()
    assert starts[1].json()["id"] == session["id"]
    path = f"sessions/{session['id']}"
    item = session["item"]["id"]
    assert session["item"]["feedback"] is None
    assert "correct_answer" not in json.dumps(session)
    assert (await client.get(path, headers=auth(learner()))).status_code == 404
    for rev, value in ((2, "321"), (1, "123")):
        draft = await client.put(
            f"{path}/draft", json={"item_id": item, "revision": rev, "answer": value},
            headers=headers,
        )
        assert draft.status_code == 200, draft.text
        assert draft.json()["item"]["draft"] == "321"
    stale = await client.put(
        f"{path}/draft", headers=headers,
        json={"item_id": item, "revision": 100, "answer": "old attempt", "attempt": 1},
    )
    assert stale.status_code == 409
    boot = await client.get("bootstrap", headers=headers)
    assert boot.json()["active_session"]["item"]["draft"] == "321"
    invalid = await client.post(
        f"{path}/answer", json=action(item, answer="текст", attempt=0), headers=headers
    )
    assert invalid.status_code == 422
    snapshot = json.loads(await pool.fetchval(
        "SELECT snapshot FROM issued_problems WHERE id=$1", item,
    ))
    right = snapshot["correct_answer"]
    responses = await asyncio.gather(
        *(client.post(f"{path}/answer", json=action(item, answer=right, attempt=0),
                      headers=headers) for _ in range(2))
    )
    assert sorted(r.status_code for r in responses) == [200, 409], [r.text for r in responses]
    assert await pool.fetchval("SELECT count(*) FROM attempts WHERE problem_id=$1", item) == 1
    next_action = action(item)
    finishes = await asyncio.gather(
        *(client.post(f"{path}/next", json=next_action, headers=headers) for _ in range(2))
    )
    assert all(r.status_code == 200 for r in finishes), [r.text for r in finishes]
    assert all(r.json()["result"]["correct"] == 1 for r in finishes)
    shared = await training_insights(repository, user, "numbers")
    assert shared["numbers"][6]["first_correct"] == 1
    updated = (await client.get("bootstrap", headers=headers)).json()
    assert updated["arena"]["xp"] == 10
    assert updated["arena"]["league"]["xp"] == 10
    assert updated["progress"]["families"][snapshot["family_id"]]["attempts"] == 1
    assert updated["active_session"] is None
    assert updated["progress"]["activity"][0]["independent"] == 1
    earned = next(award for award in updated["awards"] if award["id"] == "independent-1")
    assert earned["earned"] is True
    prefs = {"favorites": ["independent-1"], "haptics": False, "alias": "Комета"}
    response = await client.put("preferences", headers=headers, json=prefs)
    assert response.status_code == 200, response.text
    owner_preferences = response.json()["preferences"]
    assert all(owner_preferences[key] == value for key, value in prefs.items())
    stranger = auth(learner())
    assert (
        await client.put("preferences", headers=stranger, json={"favorites": ["independent-1"]})
    ).status_code == 422
    other_preferences = (await client.get("bootstrap", headers=stranger)).json()["preferences"]
    assert other_preferences["alias"] == ""
    assert other_preferences["haptics"] is True
    assert other_preferences["favorites"] == []


@pytest.mark.asyncio
async def test_grouped_inequality_practice_keeps_plan_and_confirms_skill(api, monkeypatch):
    from app.adaptive.taxonomy import validate_current_catalog

    validate_current_catalog()
    monkeypatch.setenv("OGE13_PRACTICE_ENABLED", "true")
    get_settings.cache_clear()
    try:
        client, pool, _ = api
        headers = auth(learner())
        boot = await client.get("bootstrap", headers=headers)
        assert boot.is_success, boot.text
        number = next(n for n in boot.json()["catalog"]["numbers"] if n["number"] == 13)
        assert [t["title"] for t in number["topics"]] == [
            "Линейные неравенства", "Квадратные неравенства", "Системы неравенств",
        ]
        assert "levels" not in number
        families = {family["id"] for family in number["families"]}
        assert {"OGE13-Q04", "OGE13-Q05", "OGE13-Q06", "OGE13-S04"} <= families
        assert "OGE13-Q07" not in families
        reverse = next(
            item for topic in number["topics"] for item in topic["types"]
            if item["id"] == "oge13_type_quadratic_reverse"
        )
        assert reverse["family_ids"] == ["OGE13-Q05"]
        scope = {"mode": "number", "number": 13, "count": 5,
                 "skill_ids": ["oge13_q_incomplete"]}
        start = await client.post("sessions", headers=headers,
                                  json={"request_id": str(uuid4()), **scope})
        assert start.is_success, start.text
        current = start.json()
        path = f"sessions/{current['id']}"
        stored = "SELECT state FROM sessions WHERE id=$1"
        session_id = UUID(current["id"])
        plan = json.loads(await pool.fetchval(stored, session_id))["plan"]
        assert len(plan) == 5
        assert set(slot[0] for slot in plan) == {"OGE13-Q01", "OGE13-Q02", "OGE13-Q03"}

        seen = set()
        for position in range(5):
            item = current["item"]
            assert item["family_id"] == plan[position][0]
            snap = json.loads(await pool.fetchval(
                "SELECT snapshot FROM issued_problems WHERE id=$1", UUID(item["id"]),
            ))
            assert snap["generator_version"] == "0.4.0"
            seen.add(snap["fingerprint"])
            resolved = await client.post(f"{path}/answer", headers=headers,
                                         json=action(item["id"], answer=snap["correct_answer"],
                                                     attempt=0))
            assert resolved.is_success, resolved.text
            resumed = await client.get(path, headers=headers)
            assert resumed.json()["item"]["id"] == item["id"]
            assert json.loads(await pool.fetchval(stored, session_id))["plan"] == plan
            next_step = await client.post(f"{path}/next", headers=headers,
                                          json=action(item["id"]))
            assert next_step.is_success, next_step.text
            current = next_step.json()
        result = current["result"]
        assert len(seen) == result["correct"] == result["independent"] == 5
        assert len(result["learning_details"]) == 1
        steps = result["learning_details"][0]["steps"]
        assert steps[2]["reason"] == "skill_confirmed"
        restored = (await client.get("bootstrap", headers=headers)).json()
        assert restored["progress"]["skills"]["oge13_q_incomplete"]["stage"] == "confirmed"
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_authored_practice_version_is_saved_with_the_plan(api, monkeypatch):
    from app.math.generator import FRACTION_ADDITION_PRACTICE_VERSION

    client, pool, _ = api
    headers = auth(learner())
    try:
        monkeypatch.setenv("OGE_PRACTICE_VARIANTS_ENABLED", "true")
        get_settings.cache_clear()
        response = await client.post("sessions", headers=headers, json={
            "request_id": str(uuid4()), "mode": "number", "number": 6, "count": 2,
            "family_ids": ["OGE06-F001-ADD"],
        })
        assert response.is_success, response.text
        session = response.json()
        session_id = UUID(session["id"])
        path = f"sessions/{session_id}"
        item = session["item"]["id"]
        snapshot = json.loads(await pool.fetchval(
            "SELECT snapshot FROM issued_problems WHERE id=$1", UUID(item),
        ))
        assert snapshot["generator_version"] == FRACTION_ADDITION_PRACTICE_VERSION
        answered = await client.post(
            f"{path}/answer", headers=headers,
            json=action(item, answer=snapshot["correct_answer"], attempt=0),
        )
        assert answered.is_success, answered.text

        monkeypatch.setenv("OGE_PRACTICE_VARIANTS_ENABLED", "false")
        get_settings.cache_clear()
        continued = await client.post(f"{path}/next", headers=headers, json=action(item))
        assert continued.is_success, continued.text
        other = json.loads(await pool.fetchval(
            "SELECT snapshot FROM issued_problems WHERE id=$1",
            UUID(continued.json()["item"]["id"]),
        ))
        assert other["generator_version"] == FRACTION_ADDITION_PRACTICE_VERSION
        assert other["fingerprint"] != snapshot["fingerprint"]
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_delayed_game_projection_reconciles_result_and_award_origin(api, monkeypatch) -> None:
    client, pool, _ = api
    headers = auth(learner())
    boot = await client.get("bootstrap", headers=headers)
    assert boot.status_code == 200, boot.text
    ends_on = boot.json()["arena"]["league"]["ends_on"]
    joined = await client.put(
        "league/membership", headers=headers, json={"participate": True, "ends_on": ends_on},
    )
    assert joined.status_code == 200, joined.text
    started = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "number", "number": 6, "count": 1,
    })
    assert started.status_code == 200, started.text
    sid, item = started.json()["id"], started.json()["item"]["id"]
    path = f"sessions/{sid}"
    owner, snapshot = await pool.fetchrow(
        "SELECT user_id,snapshot FROM issued_problems WHERE id=$1", item,
    )
    await pool.execute(
        """INSERT INTO mini_app_awards(owner,award_id,earned_at)
           SELECT $1,'streak-30',started_at-interval '1 day' FROM mini_app_season_epoch""", owner,
    )

    async def unavailable(conn, *_):
        # A PostgreSQL error after projection writes exercises the savepoint.
        await conn.execute("SELECT 1 / 0")

    next_action = action(item)
    with monkeypatch.context() as game_failure:
        game_failure.setattr(mini_app_awards, "earn", unavailable)
        answer = await client.post(f"{path}/answer", headers=headers, json=action(
            item, attempt=0, answer=json.loads(snapshot)["correct_answer"],
        ))
        assert answer.status_code == 200, answer.text
        finish = await client.post(f"{path}/next", headers=headers, json=next_action)
        assert finish.status_code == 200, finish.text
        result = finish.json()["result"]
        assert finish.json()["status"] == "completed"
        assert result["correct"] == result["independent"] == 1
        assert (result["xp"], result["xp_pending"], result["award_ids"]) == (0, True, [])
        assert result["learning_details"][0]["steps"][0]["after"]["practice"] == 1
        assert await pool.fetchval("SELECT count(*) FROM mini_app_xp WHERE owner=$1", owner) == 0

    async def worker():
        async with pool.acquire() as conn:
            return await try_sync_game(conn, owner)

    _, first, second = await asyncio.gather(
        client.post(f"{path}/next", headers=headers, json=next_action), worker(), worker(),
    )
    assert int(first) + int(second) == 1
    reloaded = await client.get(path, headers=headers)
    assert reloaded.status_code == 200, reloaded.text
    result = reloaded.json()["result"]
    assert result["xp"] == 10 and result["xp_pending"] is False
    expected = {"runs-1", "independent-1"}
    # A learner who joins on Sunday can complete the one-day weekly goal immediately.
    weekly = boot.json()["arena"]["weekly_challenges"]
    if any(goal["id"] == "active_one" for goal in weekly):
        expected.add(f"weekly:{ends_on}:active_one")
    assert set(result["award_ids"]) == expected
    assert await pool.fetchval("SELECT count(*) FROM mini_app_xp WHERE owner=$1", owner) == 1
    profile = (await client.get("bootstrap", headers=headers)).json()
    assert profile["arena"]["xp"] == profile["arena"]["league"]["xp"] == 10
    assert profile["arena"]["season"]["progress"] == 10
    assert profile["progress"]["activity"][0]["independent"] == 1
    restored = next(a for a in profile["awards"] if a["id"] == "streak-30")
    assert restored["earned"] and restored["seen_at"] is None and restored["origin"] == "restored"
    origins = {a["id"]: a["origin"] for a in profile["awards"]}
    assert origins["runs-1"] == origins["independent-1"] == "session"
    seen = await client.post("awards/seen", headers=headers, json={"ids": ["runs-1"]})
    assert seen.status_code == 200, seen.text
    reviewed = (await client.get(path, headers=headers)).json()["result"]
    assert set(reviewed["award_ids"]) == expected - {"runs-1"}


@pytest.mark.asyncio
async def test_training_result_keeps_interrupted_and_rebuilt_streak(api) -> None:
    client, pool, _ = api
    headers = auth(learner())

    async def practice(correctness):
        started = await client.post("sessions", headers=headers, json={
            "request_id": str(uuid4()), "mode": "number", "number": 6,
            "count": len(correctness), "family_ids": ["OGE06-F004-DEC-ADD"],
        })
        assert started.status_code == 200, started.text
        session = started.json()
        for correct in correctness:
            item = session["item"]["id"]
            snapshot = json.loads(await pool.fetchval(
                "SELECT snapshot FROM issued_problems WHERE id=$1", item,
            ))
            path = f"sessions/{session['id']}"
            value = snapshot["correct_answer"] if correct else "99999"
            answer = await client.post(
                f"{path}/answer", headers=headers, json=action(item, answer=value, attempt=0),
            )
            assert answer.status_code == 200, answer.text
            if not correct:
                skipped = await client.post(f"{path}/skip", headers=headers, json=action(item))
                assert skipped.status_code == 200, skipped.text
            advance = await client.post(f"{path}/next", headers=headers, json=action(item))
            assert advance.status_code == 200, advance.text
            session = advance.json()
        return session["result"]["learning_details"][0]

    await practice([True, True])
    interrupted = await practice([False, True, True])
    assert [(s["before"]["practice"], s["after"]["practice"]) for s in interrupted["steps"]] == [
        (2, 0), (0, 1), (1, 2),
    ]
    assert interrupted["without_hint"] == 2
    mastered = await practice([True])
    assert mastered["steps"][0]["reason"] == "skill_confirmed"
    assert mastered["steps"][0]["after"]["stage"] == "confirmed"


@pytest.mark.asyncio
async def test_numeric_training_does_not_replace_active_bot_session(api) -> None:
    client, pool, repository = api
    user = learner()
    await repository.register_user(user)
    bot_session = await repository.ensure_task6_session(user)
    await repository.save_user_state(user, "task6")
    response = await client.post(
        "sessions", headers=auth(user),
        json={"request_id": str(uuid4()), "mode": "number", "number": 6, "count": 1},
    )
    assert response.status_code == 200, response.text
    assert response.json()["id"] != bot_session
    assert await repository.user_state(user) == "task6"
    assert await repository.ensure_task6_session(user) == bot_session
    assert await pool.fetchval("SELECT finished_at FROM sessions WHERE id=$1", bot_session) is None


@pytest.mark.asyncio
async def test_same_daily_snapshot_and_first_result(api) -> None:
    client, pool, _ = api
    a, b = auth(learner()), auth(learner())

    async def begin(headers):
        response = await client.post(
            "sessions", json={"request_id": str(uuid4()), "mode": "challenge"}, headers=headers
        )
        assert response.status_code == 200, response.text
        return response.json()

    left, right = await asyncio.gather(begin(a), begin(b))
    assert left["item"]["prompt"] == right["item"]["prompt"]
    assert left["item"]["id"] != right["item"]["id"]
    answer = await pool.fetchval(
        "SELECT snapshot->>'correct_answer' FROM issued_problems WHERE id=$1", left["item"]["id"],
    )

    async def play(session, accepted):
        item = session["item"]["id"]
        path = f"sessions/{session['id']}"
        submitted = await client.post(
            f"{path}/answer", json=action(item, answer=accepted, attempt=0), headers=a
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["item"]["outcome"] == "submitted"
        assert submitted.json()["item"]["feedback"] is None
        finished = await client.post(f"{path}/next", json=action(item), headers=a)
        assert finished.status_code == 200, finished.text
        return finished.json()

    options = {
        "choice": list(left["item"].get("allowed_digits") or "1234"),
        "matching": ["123", "132"],
        "code": ["1", "2"],
        "numeric": ["0", "1"],
    }[left["item"]["input"]]
    wrong = next(value for value in options if value != answer)
    assert (await play(left, wrong))["result"]["correct"] == 0
    assert (await play(await begin(a), answer))["result"]["correct"] == 1
    assert (await client.get("bootstrap", headers=a)).json()["arena"]["daily_challenge"] == {
        "played": True, "correct": False,
    }


def test_daily_rotation_balances_numbers_and_mathematical_types() -> None:
    available = practice_catalog(catalog())
    mathematical_types = {
        family: (
            TYPES_BY_FAMILY[family].id if family in TYPES_BY_FAMILY else adaptive_skill_id(family)
        )
        for family in available
    }
    types_by_number = {
        number: {mathematical_types[family] for family, n in available.items() if n == number}
        for number in range(6, 20)
    }
    days = 14 * max(map(len, types_by_number.values()))
    start = date(2026, 12, 1)
    history: list[tuple[date, str]] = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        family = mini_app_sessions.challenge_order(day, available, history)[0]
        history.append((day, family))
    for offset in range(0, days, 14):
        assert {available[family] for _, family in history[offset:offset + 14]} == set(range(6, 20))
    for number, expected in types_by_number.items():
        played = [mathematical_types[f] for _, f in history if available[f] == number]
        assert set(played[:len(expected)]) == expected
    new_number = {"OGE06-OLD": 6, "OGE07-NEW": 7}
    assert mini_app_sessions.challenge_order(
        start, new_number, [(start - timedelta(days=1), "OGE06-OLD")],
    )[0] == "OGE07-NEW"


@pytest.mark.asyncio
@pytest.mark.parametrize(("family", "input_type", "png_count"), [
    ("OGE06-F010-MIXED-NOTATION", "numeric", 0),
    ("OGE07-N02", "choice", 1),
    ("OGE11-F10", "matching", 1),
    ("OGE13-S04", "choice", 5),
    ("OGE16-A01", "numeric", 1),
    ("OGE18-D06", "numeric", 1),
])
async def test_daily_challenge_materials_are_frozen(
    api, monkeypatch, family, input_type, png_count,
):
    client, pool, _ = api
    expected_version = confirmed_versions(practice_catalog(catalog())).get(family)
    day = date(2200, 1, 1) + timedelta(days=uuid4().int % 2_000_000)
    monkeypatch.setattr(
        mini_app_sessions, "challenge_order",
        lambda _day, available, _history: [family] if family in available else [],
    )
    monkeypatch.setattr(mini_app_sessions, "periods", lambda _: (day,))
    a, b = auth(learner()), auth(learner())

    async def begin(headers):
        response = await client.post(
            "sessions", json={"request_id": str(uuid4()), "mode": "challenge"}, headers=headers,
        )
        assert response.status_code == 200, response.text
        return response.json()["item"]

    async def image(url, headers):
        response = await client.get("http://localhost" + url, headers=headers)
        assert response.status_code == 200, response.text if not response.is_success else ""
        assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
        return response.content

    def material_urls(item):
        return [
            *(material["url"] for material in item["materials"]),
            *(option["image"] for option in item.get("answer_options", []) if "image" in option),
        ]

    first = await begin(a)
    assert first["input"] == input_type
    assert not first["has_hint"]
    original = [await image(url, a) for url in material_urls(first)]
    assert len(original) == png_count

    def unavailable(*_args):
        raise AssertionError("The saved daily snapshot must survive a catalog or renderer change")

    monkeypatch.setattr(mini_app_sessions, "catalog", lambda: {})
    monkeypatch.setattr(mini_app_sessions, "saved_materials", unavailable)
    monkeypatch.setattr("app.mini_app.saved_materials", unavailable)
    second = await begin(b)
    assert second["display_prompt"] == first["display_prompt"]
    assert [await image(url, b) for url in material_urls(second)] == original
    saved = json.loads(await pool.fetchval(
        "SELECT snapshot FROM mini_app_daily_challenges WHERE day=$1", day,
    ))
    assert saved["family_id"] == family
    if expected_version:
        assert saved["generator_version"] == expected_version


@pytest.mark.asyncio
async def test_saved_apartment_png_requires_owner(api) -> None:
    client, _, _ = api
    headers = auth(learner())
    response = await client.post(
        "sessions", headers=headers,
        json={"request_id": str(uuid4()), "mode": "scenario", "scenario_id": "FLAT"},
    )
    assert response.status_code == 200, response.text
    session = response.json()
    assert session["count"] == 5
    assert session["story"]["id"] == "FLAT"
    url = "http://localhost" + session["item"]["materials"][0]["url"]
    image = await client.get(url, headers=headers)
    assert image.status_code == 200, image.text[:150] if image.status_code != 200 else ""
    assert image.content.startswith(bytes.fromhex("89504e470d0a1a0a"))
    assert (await client.get(url, headers=auth(learner()))).status_code == 404
    page = (await client.get("journal?story=FLAT&number=1", headers=headers)).json()
    assert page["total"] == 1
    entry = page["entries"][0]
    assert entry["family_name"] != "Тип из прежней версии"
    journal = (await client.get(f"journal/{entry['record_id']}", headers=headers)).json()
    assert journal["display_prompt"] == session["item"]["display_prompt"]
    assert journal["materials"] and journal["context"]
    original_url = "http://localhost" + journal["materials"][0]["url"]
    original = await client.get(original_url, headers=headers)
    assert original.content == image.content
    resumed = (await client.get(f"sessions/{session['id']}", headers=headers)).json()
    assert resumed == session


@pytest.mark.asyncio
async def test_written_bank_draft_and_score_contract(api) -> None:
    client, pool, repository = api
    async with pool.acquire() as conn:
        await import_bank(conn)
    user = learner()
    await repository.register_user(user)
    headers = auth(user)
    bank = Part2Training(pool)
    telegram_issue = await bank.open(user, 20)
    assert telegram_issue
    conflicting_issue = await client.post(
        "sessions", headers=headers,
        json={"request_id": str(uuid4()), "mode": "written", "number": 21},
    )
    assert conflicting_issue.status_code == 409
    assert conflicting_issue.json()["detail"] == "resume_current_written_work"
    response = await client.post(
        "sessions", headers=headers,
        json={"request_id": str(uuid4()), "mode": "written", "number": 20},
    )
    assert response.status_code == 200, response.text
    session = response.json()
    item = session["item"]
    path = f"sessions/{session['id']}"
    assert (await bank.current(user))["id"] == telegram_issue
    assert (await client.get(path, headers=auth(learner()))).status_code == 404
    assert item["input"] == "written"
    assert item["written"]["max_score"] == 2
    assert item["written"]["allow_photo"] is False
    assert item["feedback"] is None
    draft = await client.put(
        f"{path}/draft", headers=headers,
        json={"item_id": item["id"], "revision": 1, "answer": "x = 5"},
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["item"]["draft"] == "x = 5"
    check = await client.post(
        f"{path}/written-check", headers=headers, content=b"arbitrary",
        params={"item_id": item["id"], "revision": item["written"]["revision"]},
    )
    assert check.status_code == 503, check.text
    solution = await client.post(f"{path}/solution", headers=headers, json=action(item["id"]))
    assert solution.status_code == 200, solution.text
    assert solution.json()["item"]["feedback"]["solution"]
    completed = await client.post(f"{path}/next", headers=headers, json=action(item["id"]))
    assert completed.status_code == 200, completed.text
    assert completed.json()["result"]["written_score"] is None
    assert completed.json()["result"]["correct"] == 0


@pytest.mark.asyncio
async def test_exam_withholds_grades_while_active(api) -> None:
    client, pool, repository = api
    user = learner()
    headers = auth(user)
    response = await client.post(
        "sessions", headers=headers,
        json={"request_id": str(uuid4()), "mode": "exam", "scenario_id": "FLAT"},
    )
    assert response.status_code == 200, response.text
    session = response.json()
    assert session["count"] == 19
    path = f"sessions/{session['id']}"
    item = session["item"]["id"]
    answer = await pool.fetchval(
        "SELECT snapshot->>'correct_answer' FROM issued_problems WHERE id=$1", item,
    )
    graded = await client.post(
        f"{path}/answer", headers=headers, json=action(item, answer=answer, attempt=0),
    )
    assert graded.status_code == 200, graded.text
    assert graded.json()["item"]["outcome"] == "submitted"
    assert graded.json()["item"]["feedback"] is None
    journal_page = (await client.get("journal", headers=headers)).json()
    assert journal_page["entries"][0]["outcome"] == "submitted"
    archived = (await client.get(f"journal/o:{item}", headers=headers)).json()
    assert not archived["solution"] and archived["correct_answer"] is None
    assert archived["attempts"][0]["answer"] == answer
    assert archived["attempts"][0]["correct"] is None
    assert (await training_insights(repository, user, "numbers"))["total"]["correct"] == 0
    assert (await client.post(
        f"{path}/hint", headers=headers, json=action(item),
    )).status_code == 409
    forwarded = await client.post(f"{path}/next", headers=headers, json=action(item))
    assert forwarded.status_code == 200, forwarded.text
    assert forwarded.json()["item"]["number"] == 2
    current = forwarded.json()
    for number in range(2, 20):
        task = current["item"]
        assert task["number"] == number
        if number in {11, 16, 17, 18}:
            assert task["materials"], f"Missing material for №{number}"
            image = await client.get("http://localhost" + task["materials"][0]["url"],
                                     headers=headers)
            assert image.status_code == 200, image.text[:150]
            assert image.content.startswith(bytes.fromhex("89504e470d0a1a0a"))
        skipped = await client.post(f"{path}/skip", headers=headers, json=action(task["id"]))
        assert skipped.status_code == 200, skipped.text
        forwarded = await client.post(f"{path}/next", headers=headers, json=action(task["id"]))
        assert forwarded.status_code == 200, forwarded.text
        current = forwarded.json()
    assert current["result"]["exam_score"] == 1
    assert current["result"]["exam_max"] == 19
    assert (await training_insights(repository, user, "numbers"))["total"]["correct"] == 1
    exams = (await client.get("bootstrap", headers=headers)).json()["progress"]["exams"]
    assert len(exams) == 1
    assert exams[0]["id"] == session["id"]
    assert exams[0]["score"] == 1
    assert exams[0]["max_points"] == 19


@pytest.mark.asyncio
async def test_concurrent_bootstraps(api) -> None:
    if not os.environ.get("MINI_APP_LOAD_CHECK"):
        pytest.skip("Set MINI_APP_LOAD_CHECK=1 for the isolated concurrency probe")
    client, _, _ = api

    async def open_new_user() -> float:
        started = time.perf_counter()
        response = await client.get("bootstrap", headers=auth(learner()))
        assert response.status_code == 200, response.text
        assert response.json()["arena"]["xp"] == 0
        return (time.perf_counter() - started) * 1000

    samples = sorted(await asyncio.gather(*(open_new_user() for _ in range(24))))
    print(f"bootstrap concurrency=24 p50={median(samples):.0f}ms p95={samples[22]:.0f}ms")


@pytest.mark.asyncio
async def test_league_closed_week_minimum_and_promotion(api) -> None:
    _, pool, _ = api
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            users = [learner() for _ in range(5)]
            owners = [await owner_id(conn, user) for user in users]
            sparse_week = date(2025, 1, 6)
            eligible = sparse_week + timedelta(days=7)
            following = eligible + timedelta(days=7)
            sparse_join = datetime(2025, 1, 6, 9, tzinfo=UTC)
            entered = sparse_join + timedelta(days=7)
            new = await standings(conn, owners[0], users[0], sparse_week)
            assert new["tier"] == "bronze" and not new["opted_in"]
            assert new["rank"] is None
            for owner, user in zip(owners[:2], users[:2], strict=True):
                await join(conn, owner, user, sparse_join)
                await project_league(conn, owner, sparse_join + timedelta(minutes=1), 20)
            sparse = await standings(conn, owners[0], users[0], sparse_week)
            assert sparse["participants"] == 2
            assert sparse["rank"] is None and sparse["promotion_boundary"] is None
            assert sparse["entries"] == []

            monday_moscow = entered - timedelta(hours=12)
            await project_league(conn, owners[0], monday_moscow - timedelta(seconds=1), 10)
            assert (await standings(conn, owners[0], users[0], sparse_week))["xp"] == 30
            for owner, user in zip(owners[2:], users[2:], strict=True):
                await join(conn, owner, user, monday_moscow)
            for points, owner, user in zip((40, 50, 20, 10), owners[:4], users[:4], strict=True):
                initial = await standings(conn, owner, user, eligible)
                assert initial["opted_in"] and initial["xp"] == 0 and initial["rank"] is None
                assert not await conn.fetchval(
                    "SELECT EXISTS(SELECT FROM mini_app_league_entries WHERE owner=$1 AND week=$2)",
                    owner, eligible,
                )
                await project_league(conn, owner, monday_moscow, points)
                await join(conn, owner, user, entered)
                assert (await standings(conn, owner, user, eligible))["xp"] == points
            assert (await standings(conn, owners[-1], users[-1], eligible))["rank"] is None
            trailing = await standings(conn, owners[2], users[2], eligible)
            assert trailing["promotion_target_xp"] == 50 and trailing["xp_to_promotion"] == 30
            assert trailing["participants"] == 4
            assert await honours(conn, owners[0]) == []
            await withdraw(conn, owners[0], entered + timedelta(minutes=3))
            assert not (await standings(conn, owners[0], users[0], eligible))["opted_in"]
            await join(conn, owners[0], users[0], entered + timedelta(minutes=5))
            await project_league(conn, owners[0], entered + timedelta(minutes=4), 10)
            await project_league(conn, owners[0], entered + timedelta(minutes=6), 10)
            live = await standings(conn, owners[0], users[0], eligible)
            assert live["rank"] == 1 and live["xp"] == 50
            assert live["promotion_boundary"] == 1
            assert live["promotion_tier"] == "silver"
            assert [entry["rank"] for entry in live["entries"]] == [1, 1, 3, 4]
            assert all(set(entry) == {"name", "rank", "xp", "is_you"} for entry in live["entries"])
            assert all(
                entry["name"].startswith("Игрок ")
                for entry in live["entries"] if not entry["is_you"]
            )
            pending_id = await conn.fetchval(
                """INSERT INTO mini_app_game_dirty(owner,source,task)
                   VALUES($1,'ordinary','pending-answer') RETURNING id""", owners[0],
            )
            assert (await standings(conn, owners[0], users[0], following))["tier"] == "bronze"
            assert await honours(conn, owners[0]) == []
            await conn.execute("DELETE FROM mini_app_game_dirty WHERE id=$1", pending_id)
            promoted = await standings(conn, owners[0], users[0], following)
            assert promoted["tier"] == "silver"
            assert promoted["opted_in"]
            assert promoted["rank"] is None and promoted["participants"] == 0
            expected = {"league-win-bronze", "league-promotion-silver"}
            assert {award_id for award_id, _ in await honours(conn, owners[0])} == expected
            assert (await standings(conn, owners[1], users[1], following))["tier"] == "silver"
            assert (await standings(conn, owners[2], users[2], following))["tier"] == "bronze"
            await project_league(conn, owners[0], entered + timedelta(days=7), 5)
            renewed = await standings(conn, owners[0], users[0], following)
            assert renewed["tier"] == "silver" and renewed["xp"] == 5
            await withdraw(conn, owners[0], entered + timedelta(days=7, minutes=1))
            next_week = entered + timedelta(days=14)
            await project_league(conn, owners[0], next_week, 5)
            opted_out = await standings(conn, owners[0], users[0], next_week.date())
            assert not opted_out["opted_in"] and opted_out["xp"] == 0
            await project_league(conn, owners[0], entered + timedelta(minutes=7), 10)
            assert await conn.fetchval(
                "SELECT points FROM mini_app_league_standings WHERE owner=$1 AND week=$2",
                owners[0], eligible,
            ) == 50
        finally:
            await tx.rollback()


@pytest.mark.asyncio
async def test_legacy_league_membership_expires_without_persistent_consent(api) -> None:
    _, pool, _ = api
    entered = datetime(2025, 3, 10, 9, tzinfo=UTC)
    week = entered.date()
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            user = learner()
            owner = await owner_id(conn, user)
            await conn.execute(
                """INSERT INTO mini_app_league_entries(owner,week,tier,local,points)
                   VALUES($1,$2,0,false,5)""",
                owner, week,
            )
            await conn.execute(
                """INSERT INTO mini_app_league_windows(owner,week,joined_at) VALUES($1,$2,$3)""",
                owner, week, entered,
            )
            await project_league(conn, owner, entered + timedelta(minutes=1), 10)
            legacy = await standings(conn, owner, user, week)
            assert legacy["legacy_participation"] and not legacy["opted_in"]
            assert legacy["xp"] == 15
            following = entered + timedelta(days=7)
            await project_league(conn, owner, following, 10)
            expired = await standings(conn, owner, user, following.date())
            assert not expired["legacy_participation"] and not expired["opted_in"]
            assert expired["xp"] == 0 and expired["last_result"]["xp"] == 15
        finally:
            await tx.rollback()


@pytest.mark.asyncio
async def test_league_closure_waits_for_concurrent_credit(api) -> None:
    _, pool, _ = api
    entered = datetime(2000, 1, 3, 10, tzinfo=UTC)
    week = entered.date()
    following = week + timedelta(days=7)
    user = learner()
    async with pool.acquire() as projection, pool.acquire() as closure:
        async with projection.transaction():
            owner = await owner_id(projection, user)
            await join(projection, owner, user, entered)

        async def close_board():
            async with closure.transaction():
                return await standings(closure, owner, user, following)

        final = None
        try:
            async with projection.transaction():
                await project_league(projection, owner, entered + timedelta(minutes=1), 10)
                final = asyncio.create_task(close_board())
                async with asyncio.timeout(5):
                    while not await projection.fetchval(
                        "SELECT $1::integer = ANY(pg_blocking_pids($2))",
                        projection.get_server_pid(), closure.get_server_pid(),
                    ):
                        assert not final.done()
                        await asyncio.sleep(0.01)
            result = await asyncio.wait_for(final, timeout=5)
            assert result["last_result"]["xp"] == 10
            assert result["last_result"]["rank"] is None
        finally:
            if final is not None and not final.done():
                final.cancel()
                await asyncio.gather(final, return_exceptions=True)
            async with projection.transaction():
                await projection.execute("DELETE FROM users WHERE id=$1", owner)
                await projection.execute("DELETE FROM mini_app_league_closed WHERE week=$1", week)


@pytest.mark.asyncio
async def test_historical_awards_keep_original_dates_and_acknowledge_separately(api) -> None:
    _, pool, _ = api
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            user = learner()
            owner = await owner_id(conn, user)
            await conn.execute(
                """INSERT INTO mini_app_season_epoch(started_at) VALUES('2025-01-06 09:00+00')
                   ON CONFLICT (singleton) DO UPDATE SET started_at=excluded.started_at""",
            )
            await conn.execute(
                """INSERT INTO mini_app_xp
                       (owner,source,variant,points,independent,corrected,occurred)
                   SELECT $1,n::text,n::text,10,true,false,
                          '2025-01-06 09:00:00+00'::timestamptz+
                          make_interval(days=>n/10,mins=>n%10)
                   FROM generate_series(0,51) n""",
                owner,
            )
            await conn.execute(
                """INSERT INTO mini_app_activity(
                     owner,source_type,source,ordinal,variant,number,outcome,attempt,mode,channel,
                     occurred
                   )
                   SELECT $1,'ordinary',n::text,1,n::text,6,'correct',1,'ordinary','bot',
                          '2025-01-06 09:00:00+00'::timestamptz+make_interval(days=>n)
                   FROM generate_series(0,3) n""",
                owner,
            )
            now = datetime(2025, 4, 5, 12, 0, tzinfo=UTC)
            await earn(conn, owner, now)
            assert await conn.fetchval(
                "SELECT earned_at FROM mini_app_awards WHERE owner=$1 AND award_id='streak-3'",
                owner,
            ) == datetime(2025, 1, 8, 9, tzinfo=UTC)
            game = await arena(conn, owner, user, {}, now)
            game["territories"] = []
            first = await achievement_progress(conn, owner, game, now)
            pending = {row["id"]: row for row in first if row["earned"]}
            award_id = "daily:2025-01-06:independent_three"
            assert pending[award_id]["earned_at"] == datetime(2025, 1, 6, 9, 2, tzinfo=UTC)
            assert pending[award_id]["seen_at"] is None
            assert "season:2025-Q1" in pending and "season:2025-Q2" not in pending
            assert "corrections-1" not in pending
            await conn.execute(
                """INSERT INTO mini_app_activity
                       (owner,source_type,source,ordinal,variant,number,outcome,attempt,mode,
                        channel,occurred)
                   VALUES
                     ($1,'ordinary','miss',1,'error-1',6,'wrong',1,'ordinary',
                      'bot','2025-01-06 09:00+00'),
                     ($1,'replay','too-early',1,'error-1',6,'correct',1,'replay',
                      'bot','2025-01-06 10:00+00'),
                     ($1,'ordinary','linked-review',1,'error-1',6,'correct',1,'mistakes',
                      'mini_app','2025-01-07 10:00+00'),
                     ($1,'replay','later',1,'error-1',6,'correct',1,'replay',
                      'bot','2025-01-08 10:00+00')""",
                owner,
            )
            await earn(conn, owner, now)
            correction = await conn.fetchval(
                "SELECT earned_at FROM mini_app_awards WHERE owner=$1 AND award_id='corrections-1'",
                owner,
            )
            assert correction == datetime(2025, 1, 7, 10, tzinfo=UTC)
            await mark_seen(conn, owner, [award_id, "xp-2500"], now)
            await mark_seen(conn, owner, [award_id], now + timedelta(hours=1))
            second = await achievement_progress(conn, owner, game, now)
            earned = {row["id"]: row for row in second if row["earned"]}
            assert earned.keys() == pending.keys() | {"corrections-1"}
            assert earned[award_id]["seen_at"] == now
            assert earned[award_id]["earned_at"] == pending[award_id]["earned_at"]
        finally:
            await tx.rollback()


@pytest.mark.asyncio
async def test_confirmed_territory_award_is_earned_during_background_projection(api) -> None:
    from app.bot.adaptive import catalog
    from app.mini_app_economy import sync_game

    _, pool, _ = api
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            owner = await owner_id(conn, learner())
            at = datetime(2025, 1, 7, 10, tzinfo=UTC)
            await conn.executemany(
                """INSERT INTO adaptive_skills(owner,skill,number,state,latest,policy)
                   VALUES($1,$2,$3,jsonb_build_object('stage','confirmed',
                          'confirmed_at',extract(epoch FROM $4::timestamptz)),$4,1)""",
                [(owner, skill, number, at) for skill, number in catalog().items() if number <= 5],
            )
            assert await sync_game(conn, owner)
            row = await conn.fetchrow(
                """SELECT earned_at,seen_at FROM mini_app_awards
                   WHERE owner=$1 AND award_id='territory-scenarios'""", owner,
            )
            assert row["earned_at"] == at and row["seen_at"] is None
        finally:
            await tx.rollback()

@pytest.mark.asyncio
async def test_verified_rational_graph_persists_in_number_practice(api):
    client, pool, _ = api
    headers = auth(learner())
    start = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "number", "number": 7,
        "count": 3, "family_ids": ["OGE07-N02"],
    })
    assert start.is_success, start.text
    session = start.json()
    item = session["item"]
    assert item["family_id"] == "OGE07-N02"
    graph_url = "http://localhost" + item["materials"][0]["url"]
    graph = await client.get(graph_url, headers=headers)
    assert graph.is_success and graph.content.startswith(b"\x89PNG")
    snapshot = json.loads(await pool.fetchval(
        "SELECT snapshot FROM issued_problems WHERE id=$1", UUID(item["id"]),
    ))
    assert snapshot["generator_version"] == FONT_GENERATOR_VERSION
    route = f"sessions/{session['id']}"
    answered = await client.post(
        f"{route}/answer", headers=headers,
        json=action(item["id"], answer=snapshot["correct_answer"], attempt=0),
    )
    assert answered.is_success, answered.text
    resumed = await client.get(route, headers=headers)
    assert resumed.is_success and resumed.json()["item"]["id"] == item["id"]
    replayed_image = await client.get(graph_url, headers=headers)
    assert replayed_image.content == graph.content


@pytest.mark.asyncio
async def test_mixed_cycle_counts_only_delivered_questions_across_sessions(api):
    client, _, _ = api
    headers = auth(learner())
    families = ["OGE06-F001-ADD", "OGE06-F001-SUB", "OGE09-L1", "OGE09-L2",
                "OGE12-R001", "OGE12-R002"]
    deliveries = []
    for batch, count in enumerate([3, 2, 3]):
        response = await client.post("sessions", headers=headers, json={
            "request_id": str(uuid4()), "mode": "mixed", "count": count, "family_ids": families,
        })
        assert response.is_success, response.text
        session = response.json()
        path = f"sessions/{session['id']}"
        for _ in range(count):
            item = session["item"]
            deliveries.append((item["number"], item["family_id"]))
            resumed = await client.get(path, headers=headers)
            assert resumed.json()["item"]["id"] == item["id"]
            if batch == 0:
                finished = await client.post(
                    path + "/abandon", headers=headers, json=action(item["id"]),
                )
                assert finished.is_success
                break
            skipped = await client.post(path + "/skip", headers=headers, json=action(item["id"]))
            assert skipped.is_success
            response = await client.post(path + "/next", headers=headers, json=action(item["id"]))
            assert response.is_success, response.text
            session = response.json()
    assert {number for number, _ in deliveries[:3]} == {6, 9, 12}
    assert {number for number, _ in deliveries[3:]} == {6, 9, 12}
    assert {family for _, family in deliveries} == set(families)


@pytest.mark.asyncio
@pytest.mark.parametrize(("number", "type_id", "skill_id"), [
    (7, "oge07_type_point_value", "oge07_compare_rational_numbers"),
    (9, "oge09_type_linear", "oge09_linear_equations"),
])
async def test_task_type_statistics_and_skill_streak_are_distinct(
    api, number, type_id, skill_id,
):
    client, pool, _ = api
    headers = auth(learner())
    started = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "number", "number": number,
        "type_ids": [type_id], "count": 1,
    })
    assert started.is_success, started.text
    session = started.json()
    item = session["item"]
    canonical = await pool.fetchval(
        "SELECT snapshot->>'correct_answer' FROM issued_problems WHERE id=$1", UUID(item["id"]),
    )
    answered = await client.post(
        f"sessions/{session['id']}/answer", headers=headers,
        json=action(item["id"], answer=canonical, attempt=0),
    )
    assert answered.is_success, answered.text
    loaded = await client.get("bootstrap", headers=headers)
    assert loaded.is_success, loaded.text
    progress = loaded.json()["progress"]
    assert progress["types"] == {type_id: {"answered_tasks": 1, "correct": 1}}
    assert progress["skills"][skill_id]["practice"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["personal", "mixed", "number"])
@pytest.mark.parametrize("position", [9, 18])
async def test_confirmed_bank_version_is_issued_and_resumed(api, monkeypatch, mode, position):
    from app import mini_app_sessions
    from app.math.equations import EQUATION_CANDIDATE_VERSION, EQUATION_VARIATION_VERSION
    from app.math.oge18 import GRID_EXAM_VERSION, GRID_REVIEW_VERSION

    stock = {9: {"OGE09-L1": 9}, 18: {"OGE18-D06": 18}}[position]
    versions = (
        {"OGE09-L1": EQUATION_VARIATION_VERSION, "OGE09-K1": EQUATION_CANDIDATE_VERSION}
        if position == 9 else {"OGE18-D06": GRID_REVIEW_VERSION, "OGE18-H02": GRID_EXAM_VERSION}
    )
    monkeypatch.setattr(mini_app_sessions, "catalog", lambda: stock)
    client, pool, _ = api
    headers = auth(learner())
    data = {"request_id": str(uuid4()), "mode": mode, "count": 1}
    if mode == "number":
        type_id = "oge09_type_linear" if position == 9 else "oge18_type_point_line"
        data.update(number=position, type_ids=[type_id])
    started = await client.post("sessions", headers=headers, json=data)
    assert started.is_success, started.text
    session = started.json()
    item = session["item"]
    assert item["family_id"] in (set(stock) if mode == "number" else set(versions))
    snapshot = json.loads(await pool.fetchval(
        "SELECT snapshot FROM issued_problems WHERE id=$1", UUID(item["id"]),
    ))
    assert snapshot["generator_version"] == versions[item["family_id"]]
    saved = await client.get(f"sessions/{session['id']}", headers=headers)
    assert saved.is_success and saved.json()["item"]["id"] == item["id"]
    submitted = await client.post(
        f"sessions/{session['id']}/answer", headers=headers,
        json=action(item["id"], answer=snapshot["correct_answer"], attempt=0),
    )
    assert submitted.is_success, submitted.text


@pytest.mark.asyncio
async def test_journal_filters_the_archive_and_reads_original_graph(api) -> None:
    client, pool, _ = api
    user = learner()
    headers = auth(user)
    other = auth(learner())
    started = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "custom", "number": 7,
        "family_ids": ["OGE07-N03"], "count": 1,
    })
    assert started.status_code == 200, started.text
    session = started.json()
    item = session["item"]
    item_id = item["id"]
    task = f"journal/o:{item_id}"
    issued = (await client.get(task, headers=headers)).json()
    assert issued["correct_answer"] is None and not issued["solution"]
    assert item["display_prompt"] == issued["display_prompt"]
    live_image = await client.get("http://localhost" + item["materials"][0]["url"], headers=headers)
    saved_url = "http://localhost" + issued["materials"][0]["url"]
    saved_image = await client.get(saved_url, headers=headers)
    assert live_image.content == saved_image.content and saved_image.content.startswith(b"\x89PNG")
    assert (await client.get(task, headers=other)).status_code == 404
    assert (await client.get(saved_url, headers=other)).status_code == 404

    owner = await pool.fetchval("SELECT id FROM users WHERE telegram_user_id=$1", user)
    snapshot = json.loads(await pool.fetchval(
        "SELECT snapshot FROM issued_problems WHERE id=$1", UUID(item_id),
    ))
    correct = snapshot["correct_answer"]
    wrong = next(value for value in ("1", "2", "3", "4") if value != correct)
    path = f"sessions/{session['id']}"
    for index, submitted in enumerate((wrong, correct)):
        answer = await client.post(
            path + "/answer", headers=headers,
            json=action(item_id, answer=submitted, attempt=index),
        )
        assert answer.status_code == 200, answer.text

    await pool.execute(
        """INSERT INTO issued_problems(user_id,family_id,generator_version,fingerprint,snapshot)
           SELECT $1,'OGE07-N05','test','newer-'||i,'{}' FROM generate_series(1,7) i""",
        owner,
    )
    first = (await client.get("journal", headers=headers)).json()
    assert first["total"] == 8 and len(first["entries"]) == 6 and first["next"]
    rest = (await client.get("journal", headers=headers, params=first["next"])).json()
    assert rest["total"] == 8 and len(rest["entries"]) == 2 and rest["next"] is None
    ids = {row["record_id"] for row in first["entries"] + rest["entries"]}
    assert len(ids) == 8 and f"o:{item_id}" in ids
    filtered = (await client.get(
        "journal", headers=headers, params=[("number", 7), ("family", "OGE07-N03")],
    )).json()
    assert filtered["total"] == 1 and filtered["entries"][0]["record_id"] == f"o:{item_id}"
    assert filtered["entries"][0]["family_name"] != "Тип из прежней версии"
    typed = await client.get(
        "journal", headers=headers, params={
            "number": 7, "topic": TYPES_BY_FAMILY["OGE07-N03"].topic_id,
            "type_id": TYPES_BY_FAMILY["OGE07-N03"].id,
        },
    )
    assert typed.status_code == 200 and typed.json()["total"] == 8
    errors = (await client.get("journal?section=errors", headers=headers)).json()
    assert errors["total"] == 1 and errors["entries"][0]["record_id"] == f"o:{item_id}"
    details = (await client.get(task, headers=headers)).json()
    assert details["outcome"] == "solved" and details["has_error"]
    assert [attempt["answer"] for attempt in details["attempts"]] == [wrong, correct]
    assert [attempt["correct"] for attempt in details["attempts"]] == [False, True]
    assert details["correct_answer"] and details["solution"]
    assert (await client.get("journal", headers=other)).json()["total"] == 0
    advance = await client.post(path + "/next", headers=headers, json=action(item_id))
    assert advance.status_code == 200, advance.text
    replayed = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "mistakes", "record_id": f"o:{item_id}",
    })
    assert replayed.status_code == 200, replayed.text
    assert replayed.json()["item"]["display_prompt"] == item["display_prompt"]


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["daily_limit", "repeat"])
async def test_real_session_explains_zero_xp_without_changing_learning_result(api, reason):
    from app.adaptive.sources import item as learning_item
    from app.mini_app_economy import xp_variant

    client, pool, _ = api
    headers = auth(learner())
    started = await client.post("sessions", headers=headers, json={
        "request_id": str(uuid4()), "mode": "number", "number": 6, "count": 1,
    })
    assert started.status_code == 200, started.text
    session = started.json()
    item_id = session["item"]["id"]
    owner, snapshot = await pool.fetchrow(
        "SELECT user_id,snapshot FROM issued_problems WHERE id=$1", UUID(item_id),
    )
    async with pool.acquire() as db:
        source = await learning_item(db, owner, "ordinary", item_id)
        variant = xp_variant(source) if reason == "repeat" else "previous-variant"
        await db.execute("""INSERT INTO mini_app_xp
            (owner,source,variant,points,independent,corrected,occurred)
            VALUES($1,$2,$3,$4,true,false,now())""",
            owner, str(uuid4()), variant, 10 if reason == "repeat" else 100)
    path = f"sessions/{session['id']}"
    answered = await client.post(f"{path}/answer", headers=headers, json=action(
        item_id, attempt=0, answer=json.loads(snapshot)["correct_answer"],
    ))
    assert answered.status_code == 200, answered.text
    finished = await client.post(f"{path}/next", headers=headers, json=action(item_id))
    assert finished.status_code == 200, finished.text
    reopened = await client.get(path, headers=headers)
    for result in (finished.json()["result"], reopened.json()["result"]):
        assert result["correct"] == 1 and result["xp"] == 0
        assert result["xp_reasons"] == [reason]
