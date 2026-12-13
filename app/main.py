import asyncio
import hmac
import logging
import re
import traceback
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

import asyncpg
from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from app.admin.identities import LearnerProfiles
from app.admin.repository import AdminRepository
from app.bot.presentation import MathDeliveryUncertain
from app.bot.router import build_router
from app.config import GRADING_REASONING, get_settings, test_settings
from app.mini_app_pilot import (
    PILOT_PREFIX,
    MiniAppCORSMiddleware,
    companion_learning_settings,
    https_launch_url,
    is_pilot_path,
    pilot_launch_url,
    pilot_origin,
)
from app.persistence.repository import PostgresRepository, Repository, read_migration
from app.persistence.scenario_repository import ScenarioPostgresRepository

logger = logging.getLogger("oge_trainer")
_MIGRATION_PATTERN = re.compile(r"(?P<number>\d{4})_[a-z0-9_]+\.sql\Z")
_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
_MIGRATION_LOCK_ID = 74120608


def _safe_traceback(error: BaseException) -> str:
    """Stack locations/types only: no exception text, source lines or locals.

    Telegram/DB exception strings can contain tokens, payloads and SQL arguments.
    Even file paths are reduced to basenames to avoid disclosing host/user paths.
    """
    chains: list[str] = []
    seen: set[int] = set()
    while id(error) not in seen and len(chains) < 3:
        seen.add(id(error))
        frames = list(traceback.walk_tb(error.__traceback__))[-40:]
        locations = " -> ".join(
            f"{Path(frame.f_code.co_filename).name}:{line}:{frame.f_code.co_name}"
            for frame, line in frames
        )
        chains.append(f"{type(error).__name__} [{locations}]")
        parent = error.__cause__ or error.__context__
        if parent is None:
            break
        error = parent
    return " caused_by ".join(chains)


def _migration_files() -> list[Path]:
    migrations = sorted(_MIGRATIONS_DIR.glob("*.sql"))
    seen: dict[int, str] = {}
    for migration in migrations:
        match = _MIGRATION_PATTERN.fullmatch(migration.name)
        if match is None:
            raise RuntimeError(f"Invalid migration filename: {migration.name}")
        number = int(match.group("number"))
        previous = seen.get(number)
        if previous is not None:
            raise RuntimeError(
                f"Duplicate migration number {number:04d}: {previous}, {migration.name}"
            )
        seen[number] = migration.name
    return migrations


async def _assert_no_duplicate_active_sessions(connection: asyncpg.Connection, mode: str) -> None:
    duplicate = await connection.fetchrow(
        """SELECT mode, user_id, count(*) AS session_count
           FROM sessions
           WHERE finished_at IS NULL
             AND mode = $1
           GROUP BY mode, user_id
           HAVING count(*) > 1
           ORDER BY mode, user_id
           LIMIT 1""",
        mode,
    )
    if duplicate is not None:
        raise RuntimeError(
            "Cannot apply session uniqueness migrations: duplicate active "
            f"{duplicate['mode']} sessions exist for user {duplicate['user_id']} "
            f"({duplicate['session_count']} rows). Resolve them manually before retrying."
        )


async def _run_schema_migrations(
    pool: asyncpg.Pool, *, lock_id: int = _MIGRATION_LOCK_ID
) -> None:
    async with pool.acquire() as connection:
        await connection.execute("SELECT pg_advisory_lock($1)", lock_id)
        try:
            await connection.execute(
                """CREATE TABLE IF NOT EXISTS app_schema_migrations (
                       version text PRIMARY KEY,
                       applied_at timestamptz NOT NULL DEFAULT now()
                   )"""
            )
            await connection.execute("ALTER TABLE app_schema_migrations ENABLE ROW LEVEL SECURITY")
            await connection.execute("REVOKE ALL ON app_schema_migrations FROM PUBLIC")
            await connection.execute(
                """DO $$
                   BEGIN
                       IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                           REVOKE ALL ON app_schema_migrations FROM anon;
                       END IF;
                       IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                           REVOKE ALL ON app_schema_migrations FROM authenticated;
                       END IF;
                   END $$"""
            )
            for migration in _migration_files():
                version = migration.name
                applied = await connection.fetchval(
                    "SELECT EXISTS (SELECT 1 FROM app_schema_migrations WHERE version=$1)",
                    version,
                )
                if applied:
                    continue
                sql = await read_migration(str(migration))
                session_index = re.search(
                    r"CREATE\s+UNIQUE\s+INDEX[\s\S]+?\bON\s+sessions\b"
                    r"[\s\S]+?\bWHERE\s+mode\s*=\s*'(?P<mode>[^']+)'",
                    sql,
                    re.IGNORECASE,
                )
                if session_index is not None:
                    await _assert_no_duplicate_active_sessions(
                        connection, session_index.group("mode")
                    )
                await connection.execute(sql)
                await connection.execute(
                    "INSERT INTO app_schema_migrations (version) VALUES ($1)", version
                )
                logging.getLogger("uvicorn.error").info(
                    "schema_migration_applied version=%s", version
                )
        finally:
            await connection.execute("SELECT pg_advisory_unlock($1)", lock_id)


def create_app(
    *,
    repository: Repository | None = None,
    bot: Bot | None = None,
    scenario_repository: ScenarioPostgresRepository | None = None,
    run_schema_migrations: bool = True,
) -> FastAPI:
    settings = get_settings()
    pilot_url = pilot_launch_url(settings)
    pilot_settings = companion_learning_settings(settings, pilot_url)
    if settings.companion_mini_app_enabled and pilot_url is None:
        logger.warning("companion_mini_app_unavailable invalid_configuration")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        repo = repository
        telegram_bot = bot
        pool: asyncpg.Pool | None = None
        if repo is None:
            if not settings.database_url:
                raise RuntimeError("DATABASE_URL is required")
            pool = await asyncpg.create_pool(
                settings.database_url, min_size=1, max_size=5,
            )
            if run_schema_migrations:
                try:
                    await _run_schema_migrations(pool)
                    if settings.oge_part2_enabled:
                        from app.bot.api_diagnostics import model_status
                        from app.persistence.part2_bank import import_bank

                        async with pool.acquire() as conn:
                            await import_bank(conn)
                            counts = await conn.fetchrow(
                                "SELECT count(*) cards,count(DISTINCT subtype_id) subtypes,"
                                "count(*) FILTER(WHERE reviewed) reviewed FROM part2_versions "
                                "JOIN part2_cards USING(task_id) WHERE available"
                            )
                            logging.getLogger("uvicorn.error").info(
                                "part2_bank_ready cards=%d subtypes=%d reviewed=%d "
                                "key_configured=%s "
                                "grading_enabled=%s monthly_usd=%s",
                                *counts.values(),
                                bool(settings.openai_api_key),
                                settings.oge_grading_enabled,
                                settings.oge_grading_monthly_budget_usd,
                            )
                        logging.getLogger("uvicorn.error").info(
                            "part2_api_status model=%s reasoning=%s metadata=%s daily=%d "
                            "monthly=%d photos=%d per_request_usd=%s input_limit=%d",
                            settings.oge_grading_model,
                            GRADING_REASONING,
                            await model_status(settings),
                            settings.oge_grading_daily_user_limit,
                            settings.oge_grading_monthly_user_limit,
                            settings.oge_grading_max_images,
                            settings.oge_grading_request_budget_usd,
                            settings.oge_grading_context_tokens,
                        )
                except BaseException:
                    await pool.close()
                    raise
        if telegram_bot is None:
            if not settings.telegram_bot_token:
                raise RuntimeError("TELEGRAM_BOT_TOKEN is required")
            telegram_bot = Bot(settings.telegram_bot_token)
        if repo is None and pool is not None:
            repo = PostgresRepository(pool, bot_id=telegram_bot.id)
        oge15_repo = scenario_repository
        if oge15_repo is None and pool is not None:
            oge15_repo = ScenarioPostgresRepository(pool, bot_id=telegram_bot.id)
        if settings.app_env == "production":
            if not settings.telegram_webhook_secret:
                raise RuntimeError("TELEGRAM_WEBHOOK_SECRET is required in production")
            if not settings.webhook_base_url or not settings.webhook_base_url.startswith(
                "https://"
            ):
                raise RuntimeError("WEBHOOK_BASE_URL must be an HTTPS origin in production")
        if settings.webhook_base_url and settings.telegram_webhook_secret:
            primary_webhook = await telegram_bot.set_webhook(
                url=f"{settings.webhook_base_url.rstrip('/')}/telegram/webhook",
                secret_token=settings.telegram_webhook_secret,
                drop_pending_updates=False,
                allowed_updates=[
                    *(field for field in Update.model_fields if field != "update_id"),
                    "widget_query",
                ],
            )
            if primary_webhook:
                logging.getLogger("uvicorn.error").info("primary_webhook_ready")
        dispatcher = Dispatcher()
        dispatcher.include_router(build_router())
        application.state.repository = repo
        application.state.oge15_repository = oge15_repo
        application.state.bot = telegram_bot
        application.state.bot_id = telegram_bot.id
        application.state.dispatcher = dispatcher
        maintenance = None
        if pool is not None and await pool.fetchval(
            "SELECT to_regclass('part2_grades') IS NOT NULL"
        ):
            from app.persistence.part2_grades import maintain_work

            maintenance = asyncio.create_task(maintain_work(pool))
        game_maintenance = None
        game_pool = repo._pool if isinstance(repo, PostgresRepository) else None
        if settings.mini_app_enabled and game_pool is not None:
            from app.mini_app_awards import season_activation
            from app.mini_app_economy import maintain_game

            try:
                async with game_pool.acquire() as conn:
                    await season_activation(conn, await conn.fetchval("SELECT clock_timestamp()"))
            except Exception as error:
                logger.warning("game_startup_unavailable type=%s", type(error).__name__)
            game_maintenance = asyncio.create_task(maintain_game(game_pool))
        from app.companion.runtime import Companion

        analytics = AdminRepository(repo._pool) if isinstance(repo, PostgresRepository) else None
        profiles = LearnerProfiles(analytics, telegram_bot.get_chat) if analytics else None
        companion = Companion(
            settings, telegram_bot.id, analytics_repository=analytics, learner_profiles=profiles,
            pilot_url=pilot_url,
        )
        application.state.companion = companion
        companion.start()  # Optional background startup never gates primary readiness.
        try:
            yield
        finally:
            await companion.close()
            if game_maintenance:
                game_maintenance.cancel()
                with suppress(asyncio.CancelledError):
                    await game_maintenance
            if maintenance:
                maintenance.cancel()
                with suppress(asyncio.CancelledError):
                    await maintenance
            if bot is None:
                await telegram_bot.session.close()
            if pool is not None:
                await pool.close()

    application = FastAPI(title="OGE Trainer", lifespan=lifespan)

    @application.get("/atlas/training-06-15", include_in_schema=False)
    async def training_gallery() -> FileResponse:
        gallery = Path(__file__).resolve().parent.parent / "atlas" / "training-06-15.html"
        return FileResponse(gallery, media_type="text/html")

    @application.get("/atlas/training-16-19", include_in_schema=False)
    async def geometry_training_gallery() -> FileResponse:
        gallery = Path(__file__).resolve().parent.parent / "atlas" / "training-16-19.html"
        return FileResponse(gallery, media_type="text/html")

    if settings.mini_app_enabled or pilot_url:
        from app.companion.storage import TestRepository
        from app.mini_app import PREFIX, router
        from app.mini_app_auth import authenticate

        if settings.mini_app_enabled:
            application.include_router(router(settings))
        if pilot_url:
            application.include_router(router(pilot_settings, prefix=PILOT_PREFIX))

        @application.middleware("http")
        async def protect_mini_app(
            request: Request, call_next: Callable[[Request], Awaitable[Response]],
        ) -> Response:
            response: Response
            is_pilot = bool(pilot_url and is_pilot_path(request.url.path))
            is_primary = settings.mini_app_enabled and request.url.path.startswith(PREFIX + "/")
            if not (is_pilot or is_primary):
                return await call_next(request)
            try:
                # Authenticate before reading any JSON or photo bytes.
                learner = authenticate(request, pilot_settings if is_pilot else settings)
                if is_pilot:
                    companion = getattr(request.app.state, "companion", None)
                    if companion is None or companion.status != "ready":
                        raise HTTPException(503, detail="pilot_unavailable")
                    if learner not in companion.owner_ids:
                        raise HTTPException(403, detail="pilot_access_denied")
                    pilot_repo = companion.pilot_repository
                    if (not isinstance(pilot_repo, TestRepository) or companion.bot is None
                            or pilot_repo.bot_id != companion.bot.id):
                        raise HTTPException(503, detail="pilot_unavailable")
                    request.state.mini_app_repository = pilot_repo
                else:
                    request.state.mini_app_repository = getattr(
                        request.app.state, "repository", None,
                    )
                request.state.mini_app_learner = learner
                length = request.headers.get("content-length", "")
                maximum = 4_000_000 if request.url.path.endswith("/written-check") else 96_000
                if length and (not length.isascii() or not length.isdecimal()
                               or len(length) > 10 or int(length) > maximum):
                    raise HTTPException(413, detail="request_too_large")
                if is_pilot:
                    token = test_settings.set(pilot_settings)
                    try:
                        response = await call_next(request)
                    finally:
                        test_settings.reset(token)
                else:
                    response = await call_next(request)
            except HTTPException as error:
                response = JSONResponse({"detail": error.detail}, status_code=error.status_code)
            except Exception as error:
                logger.error("mini_app_request_failed traceback=%s", _safe_traceback(error))
                response = JSONResponse({"detail": "backend_unavailable"}, status_code=500)
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response

        public_url = https_launch_url(settings.mini_app_public_url)
        if settings.mini_app_enabled and public_url:
            application.add_middleware(
                MiniAppCORSMiddleware, prefix=PREFIX, origin=pilot_origin(public_url),
            )
        if pilot_url:
            application.add_middleware(
                MiniAppCORSMiddleware, prefix=PILOT_PREFIX, origin=pilot_origin(pilot_url),
            )

    @application.get("/health")
    async def health(response: Response) -> dict[str, str]:
        response.headers["X-Bop-Exam-Progress"] = "1" if settings.oge_exam_progress_enabled else "0"
        return {"status": "ok"}

    @application.post("/telegram/test-webhook")
    async def test_webhook(
        request: Request,
        x_telegram_bot_api_secret_token: str | None = Header(default=None),
    ) -> Response:
        companion = getattr(request.app.state, "companion", None)
        if companion is None or not companion.accepts(x_telegram_bot_api_secret_token):
            raise HTTPException(status_code=403, detail="Forbidden")
        try:
            payload = await request.json()
            if (not isinstance(payload, dict) or type(payload.get("update_id")) is not int
                    or payload["update_id"] < 0):
                raise ValueError("Invalid update")
            await companion.feed(payload)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid update") from None
        except Exception as exc:
            logger.warning("companion_update_failed type=%s", type(exc).__name__)
            # An explicit retry from the owner is safe; automatic replay may double-send.
        return Response(status_code=200)

    @application.post("/telegram/webhook")
    async def telegram_webhook(
        request: Request,
        x_telegram_bot_api_secret_token: str | None = Header(default=None),
    ) -> Response:
        expected = settings.telegram_webhook_secret
        if (
            not expected
            or not x_telegram_bot_api_secret_token
            or not hmac.compare_digest(x_telegram_bot_api_secret_token, expected)
        ):
            raise HTTPException(status_code=403, detail="Forbidden")
        try:
            payload: Any = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid update") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid update")
        update_id = payload.get("update_id")
        if type(update_id) is not int or update_id < 0:
            raise HTTPException(status_code=400, detail="Invalid update")
        repo: Repository = request.app.state.repository
        telegram_bot: Bot = request.app.state.bot
        bot_id: int = request.app.state.bot_id
        if not await repo.claim_update(update_id, bot_id=bot_id):
            return Response(status_code=200)
        try:
            widget_query = payload.get("widget_query")
            if isinstance(widget_query, dict):
                from app.bot.progress_widget import handle_widget_query

                widget_bot = request.app.state.bot
                await handle_widget_query(widget_bot, repo, widget_query)
                await repo.finish_update(update_id, bot_id=bot_id)
                return Response(status_code=200)
            update = Update.model_validate(payload)
            dispatcher: Dispatcher = request.app.state.dispatcher
            from app.bot.bop_v3.priority import observe
            from app.bot.bop_v3.visits import track

            with observe(update), track(update, bot_id):
                await dispatcher.feed_update(
                    telegram_bot,
                    update,
                    repository=repo,
                    oge15_repository=request.app.state.oge15_repository,
                )
            await repo.finish_update(update_id, bot_id=bot_id)
        except MathDeliveryUncertain as exc:
            # Telegram can redeliver a failed webhook. Replaying the same update
            # after a lost send response could show the committed task twice.
            logger.warning("math_delivery_uncertain cause=%s", type(exc.__cause__).__name__)
            await repo.finish_update(update_id, bot_id=bot_id)
        except Exception as exc:
            logger.error(
                "telegram_update_failed error_type=%s traceback=%s",
                type(exc).__name__,
                _safe_traceback(exc),
            )
            try:
                await repo.finish_update(update_id, bot_id=bot_id, failed=True)
            except Exception as cleanup_error:
                logger.error(
                    "telegram_update_cleanup_failed error_type=%s traceback=%s",
                    type(cleanup_error).__name__,
                    _safe_traceback(cleanup_error),
                )
            raise HTTPException(status_code=500, detail="Update processing failed") from None
        return Response(status_code=200)

    return application


app = create_app()
