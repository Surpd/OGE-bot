import hmac
import json
import time
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr

import app.main as runtime
from app.companion.runtime import Companion
from app.companion.storage import TestRepository
from app.config import Settings, get_settings
from app.config import test_settings as override_settings
from app.mini_app import PREFIX
from app.mini_app_pilot import PILOT_PREFIX, pilot_launch_url, pilot_origin

PRIMARY_TOKEN = "123456:unit-test-primary"
COMPANION_TOKEN = "345678:unit-test-companion"
PILOT_ORIGIN = "https://bop.example.test"
PILOT_URL = PILOT_ORIGIN + "/next.html"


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
        companion_mini_app_url=PILOT_URL,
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
async def pilot(repositories):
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
    assert client.get("/mini-app-pilot/next.html").status_code == 404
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


def test_pilot_cors_preflight_only_allows_the_static_origin_and_supported_requests(pilot):
    client, _ = pilot
    route = PILOT_PREFIX + "/sessions"
    preflight = {
        "Origin": PILOT_ORIGIN,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization, content-type",
    }
    response = client.options(route, headers=preflight)
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == PILOT_ORIGIN
    assert response.headers["Vary"] == "Origin"
    assert "Access-Control-Allow-Credentials" not in response.headers
    for unsupported in (
        {"Origin": "https://pilot.example.test"},
        {"Origin": PILOT_ORIGIN + ".attacker.test"},
        {"Origin": "null"},
        {"Access-Control-Request-Method": "DELETE"},
        {"Access-Control-Request-Headers": "x-unsupported"},
    ):
        response = client.options(route, headers=preflight | unsupported)
        assert response.status_code == 400
        if "Origin" in unsupported:
            assert "Access-Control-Allow-Origin" not in response.headers
    for outside in (PREFIX + "/bootstrap", PILOT_PREFIX + "2/sessions", "/telegram/test-webhook"):
        response = client.options(outside, headers=preflight)
        assert "Access-Control-Allow-Origin" not in response.headers


def test_public_cors_and_companion_keep_separate_routes_and_signatures():
    public_origin = "https://public-bop.example.test"
    application = create_application(
        configured_settings(mini_app_public_url=public_origin + "/public.html"),
    )
    client = TestClient(application)
    cross_origins = ((PREFIX, public_origin, PILOT_ORIGIN),
                     (PILOT_PREFIX, PILOT_ORIGIN, public_origin))
    for prefix, origin, other in cross_origins:
        path = prefix + "/sessions"
        preflight = {"Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "authorization, content-type"}
        allowed = client.options(path, headers=preflight | {"Origin": origin})
        assert allowed.status_code == 200
        assert allowed.headers["Access-Control-Allow-Origin"] == origin
        denied = client.options(path, headers=preflight | {"Origin": other})
        assert denied.status_code == 400
        assert "Access-Control-Allow-Origin" not in denied.headers

    path = PREFIX + "/sessions"
    headers = {"Origin": public_origin}
    for signature in ({}, auth(42)):
        denied = client.post(path, headers=headers | signature, content="{")
        assert denied.status_code == 401
        assert denied.headers["Access-Control-Allow-Origin"] == public_origin
        assert denied.headers["Cache-Control"] == "private, no-store"
    accepted = client.post(path, headers=headers | auth(42, PRIMARY_TOKEN), content="{")
    assert accepted.status_code == 422


def test_public_kill_switch_keeps_companion_cors():
    client = TestClient(create_application(configured_settings(
        mini_app_enabled=False, mini_app_public_url=PILOT_ORIGIN + "/public.html",
    )))
    assert client.get(PREFIX + "/bootstrap").status_code == 404
    response = client.get(PILOT_PREFIX + "/bootstrap", headers={"Origin": PILOT_ORIGIN})
    assert response.status_code == 401
    assert response.headers["Access-Control-Allow-Origin"] == PILOT_ORIGIN
    assert client.get("/health").is_success


def test_pilot_cors_preserves_authorization_and_error_responses(pilot):
    client, _ = pilot
    route = PILOT_PREFIX + "/boundary-check"
    for headers, status in (({}, 401), (auth(44), 403), (auth(42), 200)):
        response = client.get(route, headers={"Origin": PILOT_ORIGIN} | headers)
        assert response.status_code == status
        assert response.headers["Access-Control-Allow-Origin"] == PILOT_ORIGIN
        assert response.headers["Cache-Control"] == "private, no-store"
    response = client.get(route, headers={"Origin": "https://other.example.test"} | auth(42))
    assert "Access-Control-Allow-Origin" not in response.headers


def test_pilot_material_is_readable_cross_origin_by_owner_only(pilot, monkeypatch):
    client, companion = pilot
    with BytesIO() as image:
        Image.new("RGB", (2, 2), "white").save(image, format="PNG")
        png = image.getvalue()
    monkeypatch.setattr("app.mini_app.saved_materials", lambda *_: ("", (png,)))
    pool = companion.pilot_repository._pool
    pool.fetchrow.return_value = {"snapshot": '{"number": 15}', "user_id": 1, "material_pngs": None}
    route = f"{PILOT_PREFIX}/sessions/{uuid4()}/items/{uuid4()}/materials/0"
    headers = {"Origin": PILOT_ORIGIN}
    denied = client.get(route, headers=headers | auth(44))
    assert denied.status_code == 403
    pool.fetchrow.assert_not_awaited()
    response = client.get(route, headers=headers | auth(42))
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == PILOT_ORIGIN
    assert response.headers["Content-Type"] == "image/png"
    assert response.content == png


def test_pilot_flag_defaults_to_closed():
    client = TestClient(create_application(configured_settings(companion_mini_app_enabled=False)))
    assert client.get(PILOT_PREFIX + "/bootstrap", headers=auth(42)).status_code == 404


@pytest.mark.parametrize("invalid", [
    None, "http://bop.example.test", "https://account:secret@bop.example.test",
    "https://bop.example.test:invalid", "https://bop.example.test/next.html#fragment",
])
def test_pilot_requires_an_explicit_valid_https_launch_url(invalid):
    settings = configured_settings(companion_mini_app_url=invalid)
    assert pilot_launch_url(settings) is None


def test_pilot_origin_matches_browser_url_serialization():
    url = pilot_launch_url(configured_settings(
        companion_mini_app_url="https://BOP.example.test:443/next.html",
    ))
    assert url == PILOT_URL
    assert pilot_origin(url) == PILOT_ORIGIN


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
