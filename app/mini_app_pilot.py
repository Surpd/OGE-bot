"""Configuration of the optional Mini App for the existing Companion bot."""

from urllib.parse import urlsplit

from pydantic import HttpUrl, ValidationError
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import Settings

PILOT_PREFIX = "/api/mini-app/pilot/v1"


def is_pilot_path(path: str) -> bool:
    return path == PILOT_PREFIX or path.startswith(PILOT_PREFIX + "/")


class MiniAppCORSMiddleware(CORSMiddleware):
    def __init__(self, app: ASGIApp, *, prefix: str, origin: str) -> None:
        super().__init__(
            app,
            allow_origins=[origin],
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Authorization", "Content-Type"],
        )
        self.prefix = prefix

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (
            scope["path"] == self.prefix or scope["path"].startswith(self.prefix + "/")
        ):
            await super().__call__(scope, receive, send)
        else:
            await self.app(scope, receive, send)


def pilot_launch_url(settings: Settings) -> str | None:
    if not settings.companion_mini_app_enabled or not settings.telegram_test_bot_token:
        return None
    return https_launch_url(settings.companion_mini_app_url)


def https_launch_url(value: str | None) -> str | None:
    try:
        url = HttpUrl(value or "")
        if (url.scheme != "https" or url.username is not None or url.password is not None
                or url.query is not None or url.fragment is not None):
            return None
    except ValidationError:
        return None
    return str(url)


def pilot_origin(launch_url: str) -> str:
    url = urlsplit(launch_url)
    return f"{url.scheme}://{url.netloc}"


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
