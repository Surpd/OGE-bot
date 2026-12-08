"""Configuration of the optional Mini App for the existing Companion bot."""

from urllib.parse import urlsplit

from app.config import Settings

PILOT_PREFIX = "/api/mini-app/pilot/v1"
PILOT_STATIC = "/mini-app-pilot"


def pilot_launch_url(settings: Settings) -> str | None:
    if not settings.companion_mini_app_enabled or not settings.telegram_test_bot_token:
        return None
    try:
        origin = urlsplit(settings.webhook_base_url or "")
        if (origin.scheme != "https" or not origin.hostname or origin.username is not None
                or origin.path not in {"", "/"} or origin.query or origin.fragment):
            return None
    except ValueError:
        return None
    return f"{origin.geturl().rstrip('/')}{PILOT_STATIC}/next.html"


def companion_learning_settings(settings: Settings, pilot_url: str | None) -> Settings:
    token = settings.telegram_test_bot_token
    return settings.model_copy(update={
        "telegram_bot_token": token.get_secret_value() if pilot_url and token else None,
        "mini_app_enabled": pilot_url is not None,
        "mini_app_public_url": pilot_url,
        "mini_app_local_token": None,
        "oge_part2_enabled": True,
        "oge_adaptive_enabled": settings.oge_companion_adaptive_enabled,
        "oge_visual_companion_only": False,
        "oge_grading_enabled": False,
        "openai_api_key": None,
    })
