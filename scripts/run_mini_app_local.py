"""Serve a built Mini App and real API together on loopback for local review."""

import argparse
import os
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from pydantic import SecretStr
from starlette.staticfiles import StaticFiles

from app.config import Settings, test_settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("MINI_APP_REVIEW_DATABASE_URL"),
                        help="Disposable loopback PostgreSQL URL (or MINI_APP_REVIEW_DATABASE_URL)")
    parser.add_argument("--port", type=int, default=8019)
    parser.add_argument(
        "--exam-progress", action="store_true", help="Enable the exam-type progress pilot",
    )
    parser.add_argument("--dist", type=Path, default=ROOT / "mini-app" / "dist")
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Provide a disposable local PostgreSQL URL.")
    database = urlsplit(args.database_url)
    if (
        database.scheme not in {"postgresql", "postgres"}
        or database.hostname not in {"127.0.0.1", "localhost", "::1"}
        or database.query
    ):
        parser.error("Use a disposable local PostgreSQL database on loopback.")
    if not (args.dist / "next.html").is_file():
        parser.error("Build mini-app first. The build directory must include next.html.")
    settings = Settings(
        _env_file=None, app_env="development", database_url=args.database_url,
        telegram_bot_token="123456:local-fixture",
        telegram_webhook_secret=None, webhook_base_url=None, telegram_test_bot_token=None,
        openai_api_key=None, oge_grading_enabled=False, oge_part2_enabled=True,
        mini_app_enabled=True, mini_app_local_token=SecretStr("oge-mini-local-qa"),
    )
    if args.exam_progress:
        settings.oge_exam_progress_enabled = True
    override = test_settings.set(settings)
    try:
        api = create_app()
        api.mount("/", StaticFiles(directory=args.dist, html=True), name="mini-app-review")
        uvicorn.run(api, host="127.0.0.1", port=args.port, access_log=False)
    finally:
        test_settings.reset(override)


if __name__ == "__main__":
    main()
