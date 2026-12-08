import hmac
import json
import time
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import SecretStr

import app.main as runtime
from app.companion.runtime import Companion
from app.companion.storage import TestRepository
from app.config import Settings, get_settings
from app.config import test_settings as override_settings
from app.mini_app import PREFIX
from app.mini_app_pilot import PILOT_PREFIX, PILOT_STATIC

PRIMARY_TOKEN = "123456:unit-test-primary"
COMPANION_TOKEN = "345678:unit-test-companion"


def auth(user: int, token: str = COMPANION_TOKEN) -> dict[str, str]:
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user})}
    data = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), sha256).digest()
    return {"Authorization": "tma " + urlencode({
        **fields, "hash": hmac.new(secret, data.encode(), sha256).hexdigest(),
    })}


def configured_settings(**changes) -> Settings:
    return Settings(
        app_env="production",
        telegram_bot_token=PRIMARY_TOKEN,
        telegram_test_bot_token=SecretStr(COMPANION_TOKEN),
        telegram_test_owner_ids="42",
        webhook_base_url="https://pilot.example.test",
        mini_app_enabled=True,
        companion_mini_app_enabled=True,
        oge_grading_enabled=True,
        openai_api_key=SecretStr("unit-test-key"),
        _env_file=None,
    ).model_copy(update=changes)


def create_application(settings: Settings):
    token = override_settings.set(settings)
    try:
        return runtime.create_app()
    finally:
        override_settings.reset(token)


@pytest.fixture
async def repositories():
    return (
        TestRepository(AsyncMock(), "oge_test_bot_345678", bot_id=345678),
        runtime.PostgresRepository(AsyncMock(), bot_id=123456),
    )


@pytest.fixture
async def pilot(monkeypatch, tmp_path, repositories):
    (tmp_path / "next.html").write_text("bop Math pilot", encoding="utf-8")
    monkeypatch.setattr(runtime, "_PILOT_DIST", tmp_path)
    application = create_application(configured_settings())
    study, primary = repositories
    application.state.repository = primary
    application.state.companion = SimpleNamespace(
        status="ready", owner_ids=frozenset({42}), pilot_repository=study,
        bot=SimpleNamespace(id=345678),
    )

    @application.get(PILOT_PREFIX + "/boundary-check")
    @application.get(PREFIX + "/boundary-check")
    async def verify_request_context(request: Request) -> dict[str, object]:
        return {
            "learner": request.state.mini_app_learner,
            "bot": request.state.mini_app_repository.bot_id,
            "paid": get_settings().oge_grading_enabled,
        }

    # Keep Telegram and the database entirely offline for request-boundary tests.
    return TestClient(application), application.state.companion


def test_pilot_api_direct_access_checks_identity_before_json_validation(pilot):
    client, _ = pilot
    assert client.get(PILOT_STATIC + "/next.html").text == "bop Math pilot"
    assert client.get(PILOT_STATIC + "/concepts.html").status_code == 404
    route = PILOT_PREFIX + "/sessions"
    for header in ({}, {"Authorization": "local token"}, auth(42, PRIMARY_TOKEN)):
        assert client.post(route, content="{", headers=header).status_code == 401
    response = client.post(route, content="{", headers=auth(44))
    assert response.status_code == 403
    assert response.json()["detail"] == "pilot_access_denied"
    assert response.headers["Cache-Control"] == "private, no-store"
    assert client.post(route, content="{", headers=auth(42)).status_code == 422


def test_pilot_never_falls_through_to_primary_auth_storage_or_model(pilot):
    client, companion = pilot
    pilot_route = PILOT_PREFIX + "/boundary-check"
    primary_route = PREFIX + "/boundary-check"
    assert client.get(pilot_route, headers=auth(42)).json() == {
        "learner": 42, "bot": 345678, "paid": False,
    }
    assert client.get(primary_route, headers=auth(42)).status_code == 401
    assert client.get(primary_route, headers=auth(44, PRIMARY_TOKEN)).json()["bot"] == 123456
    companion.pilot_repository = client.app.state.repository
    response = client.get(pilot_route, headers=auth(42))
    assert response.status_code == 503
    companion.status = "starting"
    assert client.get(pilot_route, headers=auth(42)).status_code == 503


def test_pilot_flag_defaults_to_closed(monkeypatch, tmp_path):
    (tmp_path / "next.html").write_text("bop Math pilot", encoding="utf-8")
    monkeypatch.setattr(runtime, "_PILOT_DIST", tmp_path)
    client = TestClient(create_application(configured_settings(companion_mini_app_enabled=False)))
    assert client.get(PILOT_STATIC + "/next.html").status_code == 404
    assert client.get(PILOT_PREFIX + "/bootstrap", headers=auth(42)).status_code == 404


async def test_separate_companion_study_storage_never_falls_back_on_failure(
    monkeypatch, repositories,
):
    study, _ = repositories
    companion = Companion(
        configured_settings(companion_study_database_url=SecretStr("postgresql://test.invalid/pilot")),
        123456,
    )
    companion.bot = runtime.Bot(COMPANION_TOKEN)
    companion.repository = TestRepository(AsyncMock(), "oge_test_bot_345678", bot_id=345678)
    open_storage = AsyncMock(side_effect=[RuntimeError("fixture"), study])
    monkeypatch.setattr("app.companion.runtime.open_storage", open_storage)
    await companion._initialize_pilot_storage()
    assert companion.pilot_repository is None
    await companion._initialize_pilot_storage()
    assert companion.pilot_repository is study
    assert companion.repository is not study
    await companion.close_resources()
    study._pool.close.assert_awaited_once()
