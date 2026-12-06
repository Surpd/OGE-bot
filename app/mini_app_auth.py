"""Telegram Web App authentication and an opt-in loopback-only learner."""

import hmac
import json
import re
import time
from hashlib import sha256
from urllib.parse import parse_qsl

from fastapi import HTTPException, Request

from app.config import Settings

LOCAL_LEARNER = (1 << 63) - 1
AUTH_MAX_AGE_SECONDS = 12 * 60 * 60


def telegram_learner(init_data: str, token: str, now: float) -> int:
    if not init_data or len(init_data) > 8192:
        raise ValueError("Invalid initData size")
    pairs = parse_qsl(
        init_data, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=32
    )
    fields = dict(pairs)
    if len(fields) != len(pairs) or any(
        not re.fullmatch(r"[a-zA-Z0-9_]+", key) or "\n" in value or "\r" in value
        for key, value in pairs
    ):
        raise ValueError("Invalid initData fields")
    digest = fields.pop("hash", "")
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid initData hash")
    message = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), sha256).digest()
    expected = hmac.new(secret, message.encode(), sha256).hexdigest()
    if not hmac.compare_digest(expected, digest):
        raise ValueError("Invalid initData hash")
    timestamp = fields.get("auth_date", "")
    if not re.fullmatch(r"[0-9]{1,12}", timestamp):
        raise ValueError("Invalid authentication date")
    age = now - int(timestamp)
    if age < -30 or age > AUTH_MAX_AGE_SECONDS:
        raise ValueError("Expired initData")
    user = json.loads(fields.get("user", "null"))
    if not isinstance(user, dict) or type(user.get("id")) is not int:
        raise ValueError("Invalid Telegram user")
    learner: int = user["id"]
    if not 0 < learner < (1 << 52) or user.get("is_bot"):
        raise ValueError("Invalid Telegram user")
    return learner


def authenticate(request: Request, settings: Settings) -> int:
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "tma" and settings.telegram_bot_token:
        try:
            return telegram_learner(credential, settings.telegram_bot_token, time.time())
        except ValueError:
            pass
    if (
        scheme.lower() == "local"
        and settings.app_env == "development"
        and settings.mini_app_local_token
        and request.client
        and request.client.host in {"127.0.0.1", "::1"}
        and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
        and hmac.compare_digest(
            credential.encode(), settings.mini_app_local_token.get_secret_value().encode()
        )
    ):
        return LOCAL_LEARNER
    raise HTTPException(401, detail="invalid_telegram_session")
