"""Run the standard FastAPI/aiogram backend with local synthetic providers."""

import asyncio
import json
import os
from collections import OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from time import perf_counter
from types import SimpleNamespace
from uuid import UUID

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Chat, File, InlineKeyboardMarkup, Message, PhotoSize, User
from components import HERE, LINKED_ASSETS, catalogue, catalogue_v3, progress_card, result_card
from fastapi import Request
from fastapi.responses import JSONResponse
from lesson_trace import ENTROPY, TRACE, install, monitor_loop, span
from PIL import Image
from runtime import SAMPLES, create_renderer, fingerprint, html_document

from app.adaptive.session import Session
from app.bot import (
    adaptive,
    menu,
    part2_check,
    progress,
    router,
    scenario_training,
    visual_delivery,
)
from app.bot.card_media import PngCache, png_cache
from app.bot.visual_models import VisualCard
from app.main import create_app
from app.math.generator import generate
from app.part2_grading import Assessment
from app.persistence.part2_training import Part2Training
from app.persistence.rotation_history import enabled

MODE = os.environ.get("BOP_MODE", "baseline")
LESSON = bool(os.environ.get("BOP_LESSON"))
STATIC = Path(os.environ.get("BOP_STATIC", "/tmp/bop-static"))
ARTIFACTS = Path(os.environ.get("BOP_ARTIFACTS", "/tmp/bop-artifacts"))
ARTIFACTS.mkdir(parents=True, exist_ok=True)
EVENTS: ContextVar[list | None] = ContextVar("telegram_events", default=None)
PROGRESS: ContextVar[tuple | None] = ContextVar("progress_snapshot", default=None)
FAULT: ContextVar[str] = ContextVar("render_fault", default="")
SYNTHETIC_PHOTO = "synthetic-work"
BOT_USER = User(id=123456, is_bot=True, first_name="Bot", username="BopLabBot")

image = BytesIO()
Image.new("RGB", (1920, 1440), "#faf8ef").save(image, format="JPEG")
JPEG = image.getvalue()
LOOP_LAG: list[float] = []


class Telegram(BaseSession):
    def __init__(self):
        super().__init__()
        self.counter = 100
        self.messages = defaultdict(OrderedDict)

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield JPEG

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109
        arrived = perf_counter()
        name = method.__api_method__
        if name == "getMe":
            return BOT_USER
        if name == "getFile":
            assert method.file_id == SYNTHETIC_PHOTO
            return File(file_id=SYNTHETIC_PHOTO, file_unique_id=SYNTHETIC_PHOTO,
                        file_size=len(JPEG), file_path="synthetic.jpg")
        if name == "answerCallbackQuery":
            if LESSON and (events := EVENTS.get()) is not None:
                events.append({"method": name, "at": arrived, "text": method.text or "",
                               "media": "", "bytes": 0, "filename": ""})
            return True
        if name == "sendChatAction":
            return True
        assert name in {
            "sendMessage", "sendPhoto", "sendRichMessage", "editMessageText",
            "editMessageReplyMarkup", "editMessageCaption", "editMessageMedia", "deleteMessage",
        }, name
        chat = int(method.chat_id)
        messages = self.messages[chat]
        message_id = getattr(method, "message_id", None)
        previous = messages.get(message_id)
        if name == "deleteMessage":
            messages.pop(message_id, None)
            if LESSON and (events := EVENTS.get()) is not None:
                events.append({"method": name, "deleted": message_id, "at": arrived,
                               "media": "", "bytes": 0, "filename": "", "text": ""})
            return True
        if name == "editMessageText" and previous and previous.photo:
            raise TelegramBadRequest(
                method=method, message="there is no text in the message to edit",
            )
        if message_id is None:
            self.counter += 1
            message_id = self.counter
        photo = None
        filename = ""
        text = getattr(method, "text", None)
        caption = getattr(method, "caption", None)
        if name == "editMessageMedia":
            media = method.media.media
            caption = method.media.caption
        else:
            media = getattr(method, "photo", None)
        source = ""
        size = 0
        if media is not None:
            if isinstance(media, str):
                file_id, source = media, "file_id"
            else:
                filename = media.filename
                file_id, source = "photo-" + sha256(media.data).hexdigest(), "upload"
                size = len(media.data)
                if EVENTS.get() is not None and filename in {
                    "bop-number-progress.png", "bop-training-result.png",
                }:
                    # One image per screen at each width for the display comparison.
                    target = ARTIFACTS / (
                        "progress.png" if filename == "bop-number-progress.png" else "result.png"
                    )
                    if not target.exists():
                        target.write_bytes(media.data)
                assert media.data[:8] == b"\x89PNG\r\n\x1a\n", filename
            photo = [PhotoSize(file_id=file_id, file_unique_id=file_id, width=1200, height=1260)]
        if name in {"editMessageReplyMarkup", "editMessageCaption"} and previous is not None:
            photo, text = previous.photo, previous.text
        if name == "sendRichMessage":
            text = method.rich_message.html
        markup = getattr(method, "reply_markup", None)
        reply = getattr(method, "reply_parameters", None)
        message = Message(
            message_id=message_id, date=datetime.now(UTC), chat=Chat(id=chat, type="private"),
            from_user=BOT_USER, text=text, caption=caption, photo=photo,
            reply_markup=markup if isinstance(markup, InlineKeyboardMarkup) else None,
            reply_to_message=(messages.get(reply.message_id) if reply is not None else
                              previous.reply_to_message if previous else None),
        ).as_(bot)
        messages[message_id] = message
        messages.move_to_end(message_id)
        if len(messages) > 24:
            messages.popitem(last=False)
        if (events := EVENTS.get()) is not None:
            event = {"method": name, "media": source, "bytes": size, "filename": filename,
                     "text": text or caption or ""}
            if LESSON:
                event.update(
                    at=arrived, media_id=file_id if media is not None else "",
                    message=message.model_dump(
                        mode="json", exclude={"entities", "caption_entities"}, exclude_none=True,
                    ),
                )
            events.append(event)
        return message


async def fake_tokens(**request):
    start = perf_counter()
    assert request["input"][-1]["content"][-1]["image_url"].startswith("data:image/jpeg;base64,")
    await asyncio.sleep(.075)
    if (record := TRACE.get()) is not None:
        span(record, "stub_ai_tokens", start)
    return SimpleNamespace(input_tokens=4000)


async def fake_assessment(**request):
    start = perf_counter()
    await asyncio.sleep(.4)
    if (record := TRACE.get()) is not None:
        span(record, "stub_ai_model", start)
    context = json.loads(request["input"][0]["content"][0]["text"])
    evidence = [{"criterion": context["rubric"]["levels"]["1"]["rule"],
                 "student_evidence": "Преобразование уравнения на учебном образце."}]
    assessment = Assessment(
        status="graded", score=1, max_score=2, criterion_evidence=evidence,
        correct_steps=[r"Верно получено \(x=2\)."], errors=["Нет проверки корня."],
        feedback="Промежуточный результат верен.", next_step="Проверьте корень.",
        needs_review=False, confidence=.9,
    )
    return SimpleNamespace(
        status="completed", model=request["model"], service_tier="default",
        output_text=assessment.model_dump_json(),
        usage=SimpleNamespace(input_tokens=4000, output_tokens=150, input_tokens_details=
                              SimpleNamespace(cached_tokens=0, cache_write_tokens=0,
                                              cache_write_tokens_details=None)),
    )


@asynccontextmanager
async def fake_client(_settings):
    yield SimpleNamespace(responses=SimpleNamespace(
        create=fake_assessment, input_tokens=SimpleNamespace(count=fake_tokens),
    ))


part2_check.open_client = fake_client
# Startup diagnostics are the only other consumer of the fake API key.
import app.bot.api_diagnostics as diagnostics  # noqa: E402


async def model_status(_settings):
    return "synthetic"


diagnostics.model_status = model_status
telegram = Telegram()
app = create_app(bot=Bot("123456:SYNTHETIC", session=telegram))
V3_RUNTIME = os.environ.get("BOP_RUNTIME")
if V3_RUNTIME == "control" and not LESSON:
    from app.bot import progress_image

    async def no_overview(*args, **kwargs):
        return False

    progress_image.send_progress_image = no_overview

armed_faults: defaultdict[str, asyncio.Event] = defaultdict(asyncio.Event)
if V3_RUNTIME == "pilot" and not LESSON:
    from app.bot.bop_v3 import service as v3_service

    real_prepare = v3_service.prepare
    real_priority = v3_service.prefer_learning

    async def hold_first_slot():
        if FAULT.get() == "v3-overflow":
            armed_faults["v3-overflow"].set()
            await asyncio.Future()
        await real_priority()

    v3_service.prefer_learning = hold_first_slot

    def v3_fault_adapter(card, owner):
        key, renderer, cache = real_prepare(card, owner)
        mode = FAULT.get()
        if mode not in {"v3-render-error", "v3-hold"} or card.screen != "number_progress":
            return key, renderer, cache

        async def injected():
            armed_faults[mode].set()
            if mode == "v3-render-error":
                raise ValueError("Synthetic V3 rendering failure")
            await asyncio.sleep(6)
            return await renderer()

        return key, injected, cache

    v3_service.prepare = v3_fault_adapter


@app.get("/lab/armed-faults/{mode}")
async def get_armed_faults(mode: str):
    async with asyncio.timeout(12):
        await armed_faults[mode].wait()
    return {"armed": True}


held_slots: list[asyncio.Task] = []


@app.post("/lab/hold-queue")
async def hold_queue():
    from app.bot.bop_v3.scene import project
    from app.bot.bop_v3.service import render_queue

    queue = render_queue()
    scene = project(menu.main_menu_card())
    token = FAULT.set("v3-overflow")
    try:
        held_slots.extend(asyncio.create_task(queue.render(scene))
                          for _ in range(queue.capacity))
    finally:
        FAULT.reset(token)
    async with asyncio.timeout(5):
        await armed_faults["v3-overflow"].wait()
    return {"admitted": queue.admitted, "capacity": queue.capacity}


@app.delete("/lab/hold-queue")
async def release_queue():
    for item in held_slots:
        item.cancel()
    await asyncio.gather(*held_slots, return_exceptions=True)
    held_slots.clear()
    return {"released": True}


renderer = create_renderer(
    slots=int(os.environ.get("BOP_SLOTS", 1)), capacity=int(os.environ.get("BOP_CAPACITY", 4)),
    width=int(os.environ.get("BOP_WIDTH", 1200)), idle=float(os.environ.get("BOP_IDLE", 0)),
    queue_timeout=float(os.environ.get("BOP_QUEUE_TIMEOUT", 12)),
) if MODE != "baseline" else None
assets = Path("/opt/bop/assets")
cache = PngCache(max_bytes=8 * 1024 * 1024)
traces = {}


def prepare_backend(card: VisualCard):
    token = LINKED_ASSETS.set(True)
    try:
        if card.screen == "numbers" and card.v3:
            markup = catalogue(card)
        elif card.screen == "number_progress" and card.v3 and (data := PROGRESS.get()):
            markup = progress_card(card, *data)
        elif card.screen == "training_result" and card.v3 and card.breakdown is not None:
            markup = result_card(card)
        else:
            return None
    finally:
        LINKED_ASSETS.reset(token)

    html = html_document(markup)
    markup_key = sha256(html.encode()).hexdigest()
    static = card.screen == "numbers"
    key = sha256(f"{ART_VERSION}:{1200 if static else renderer.width}:{markup_key}".encode()
                 ).hexdigest()

    async def render():
        if static:
            return await asyncio.to_thread((STATIC / f"{markup_key}.png").read_bytes)
        try:
            fault = FAULT.get()
            if fault == "timeout":
                # Block a real request and use the standard hard deadline and cleanup.
                await renderer.control("stall")
            elif fault == "disconnect":
                await renderer.control("disconnect")
                raise RuntimeError("injected browser disconnect")
            return await renderer.render(html)
        except OSError as error:
            # Timeouts are OSError subclasses. The legacy transport retries missing artwork
            # with a reduced composition. A browser outage should cause immediate text fallback.
            raise RuntimeError("browser request failed") from error

    return key, render, cache


def progress_builder(insights, number, *, families_only=False, offset=0, limit=progress.PAGE_SIZE):
    card = original_progress(insights, number, families_only=families_only, offset=offset,
                             limit=limit)
    if families_only:
        return card
    PROGRESS.set((
        insights["numbers"].get(number, {}),
        progress._visible_families(insights, number, offset=offset, limit=limit),
        tuple(insights.get(key, 0) for key in ("open_gaps", "in_practice", "closed_gaps")),
    ))
    return replace(card, v3=True)


original_progress = progress._number_card
original_numbers = menu.number_card
original_areas = adaptive.area_card
original_delivery = visual_delivery.try_send_visual
original_png = visual_delivery._card_png


def v3_areas(page=0):
    card, keyboard = original_areas(page)
    return catalogue_v3(card), keyboard


def timed_pillow(card):
    samples = SAMPLES.get()
    if card.screen not in {"number_progress", "training_result"} or samples is None:
        return original_png(card)
    start = perf_counter()
    png = original_png(card)
    samples.append({"outcome": "png", "render_ms": (perf_counter() - start) * 1000,
                    "png_bytes": len(png), "renderer": "pillow"})
    return png


async def deliver(message, repository, card, *args, **kwargs):
    if card.screen == "training_result":
        card = replace(card, v3=True)
    return await original_delivery(message, repository, card, *args, **kwargs)


if renderer is not None:
    ART_VERSION = fingerprint(
        HERE / "components.py", HERE / "layout.cjs",
        *(HERE.glob("*.mjs") if os.environ.get("BOP_DIRECT") != "1" else [HERE / "direct.py"]),
        *assets.rglob("*.png"), *assets.rglob("*.ttf"), assets / "cards.css",
    )
    progress._number_card = progress_builder
    adaptive.area_card = v3_areas
    menu.number_card = lambda **kwargs: original_numbers(**(kwargs | {"v3": True}))
    visual_delivery.try_send_visual = deliver
    scenario_training.try_send_visual = deliver
    visual_delivery.card_backend = prepare_backend
else:
    visual_delivery._card_png = timed_pillow


@asynccontextmanager
async def lifespan(application):
    if threads := int(os.environ.get("BOP_WORKER_THREADS", 0)):
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=threads))
    async with real_lifespan(application):
        watcher = asyncio.create_task(monitor_loop(LOOP_LAG)) if LESSON else None
        try:
            if MODE == "eager":
                reply = await renderer.control("start")
                assert "error" not in reply, reply
            yield
        finally:
            if watcher is not None:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
            if renderer is not None:
                await renderer.close()
            await telegram.close()


real_lifespan = app.router.lifespan_context
app.router.lifespan_context = lifespan


@app.middleware("http")
async def instrument(request: Request, call_next):
    if request.url.path != "/telegram/webhook":
        return await call_next(request)
    if LESSON:
        return await trace_lesson(request, call_next)
    events, samples = [], []
    from app.bot.bop_v3.service import measurements

    a, b = EVENTS.set(events), SAMPLES.set(samples)
    v3 = measurements.set(samples if V3_RUNTIME == "pilot" else None)
    c = FAULT.set(request.headers.get("X-Lab-Fault", ""))
    update = await request.json()
    try:
        return await call_next(request)
    finally:
        traces[update["update_id"]] = {"events": events, "renders": samples}
        if len(traces) > 512:
            traces.pop(next(iter(traces)))
        EVENTS.reset(a)
        SAMPLES.reset(b)
        FAULT.reset(c)
        measurements.reset(v3)


async def trace_lesson(request, call_next):
    from app.bot.bop_v3.service import measurements

    record = {
        "backend_started": perf_counter(), "events": [], "renders": [], "stages": {},
        "media_lookup_hits": 0, "cache": [], "session_actions": [],
    }
    trace_token = TRACE.set(record)
    events_token = EVENTS.set(record["events"])
    render_token = measurements.set(record["renders"] if V3_RUNTIME == "pilot" else None)
    seed_token = ENTROPY.set(Random(int(request.headers["X-Lab-Seed"])))
    try:
        response = await call_next(request)
        return JSONResponse(record, status_code=response.status_code)
    finally:
        ENTROPY.reset(seed_token)
        measurements.reset(render_token)
        EVENTS.reset(events_token)
        TRACE.reset(trace_token)


@app.get("/lab/trace/{update}")
async def trace(update: int):
    return traces.pop(update, {"events": [], "renders": []})


@app.get("/lab/messages/{owner}")
async def messages(owner: int):
    return [message.model_dump(mode="json", exclude_none=True)
            for message in telegram.messages[owner].values()]


@app.get("/lab/resources")
async def resources():
    if V3_RUNTIME == "pilot":
        from app.bot.bop_v3.raster import layers
        from app.bot.bop_v3.service import png_cache as v3_png_cache

        return {
            "worker": None, "launches": 0, "png_cache_bytes": v3_png_cache.size_bytes,
            "decoded_cache_bytes": layers.bytes,
        }
    native_comparison = os.environ.get("BOP_COMPARE") in {"svg", "layers"}
    current = cache if renderer or native_comparison else png_cache
    return {
        "worker": renderer.process.pid if renderer and renderer.process else None,
        "launches": renderer.launches if renderer else 0,
        "png_cache_bytes": current._bytes,
        "png_cache_items": len(current._ready),
    }


if V3_RUNTIME:
    @app.get("/lab/engine")
    async def engine_configuration():
        return {"engine": V3_RUNTIME, "width": 1000, "slots": 1, "capacity": 10}


if LESSON:
    install()
    if os.environ.get("BOP_MATH_LOCK_TRACE") == "1":
        from math_lock_trace import install as observe_math_lock

        observe_math_lock()

    @app.get("/lab/lesson/resources")
    async def lesson_resources():
        from app.bot.bop_v3.service import render_queue

        current = await resources()
        current.update(queue=render_queue().admitted if V3_RUNTIME == "pilot" else 0,
                       loop_ms=LOOP_LAG[:])
        LOOP_LAG.clear()
        return current

    @app.get("/lab/lesson/audit")
    async def lesson_audit():
        pool = app.state.repository._pool
        rows = await pool.fetch("""
            SELECT u.telegram_user_id owner,
                   (SELECT count(*) FROM attempts a WHERE a.user_id=u.id) attempts,
                   (SELECT count(*) FROM issued_problems p WHERE p.user_id=u.id
                      AND p.outcome='solved') solved,
                   (SELECT count(*) FROM adaptive_sessions s WHERE s.owner=u.id) sessions,
                   (SELECT count(*) FROM part2_work w JOIN part2_issues i ON w.issue_id=i.id
                      WHERE i.owner=u.telegram_user_id AND NOT w.superseded) written_uploads,
                   (SELECT count(*) FROM part2_grades g JOIN part2_issues i ON g.issue_id=i.id
                      WHERE i.owner=u.telegram_user_id AND g.score IS NOT NULL) grades
            FROM users u WHERE u.telegram_user_id BETWEEN 10000 AND 10149
            ORDER BY u.telegram_user_id
        """)
        return [dict(row) for row in rows]


@app.delete("/lab/file-cache")
async def evict_files():
    # This database is private to the lab. Clear all synthetic bot references so
    # either pose chosen by the next real callback must use the in-memory PNG cache.
    pool = app.state.repository._pool
    return {"deleted": await pool.execute(
        "DELETE FROM telegram_card_files WHERE bot_id=$1", BOT_USER.id,
    )}


@app.post("/lab/seed/{owner}/{start}/{count}")
async def seed(owner: int, start: int, count: int):
    repo = app.state.repository
    await repo.register_user(owner)
    families = enabled(6)[:3]
    assert len(families) == 3
    timestamp = datetime(2026, 11, 26, 10, tzinfo=UTC)
    async with repo._pool.acquire() as connection, connection.transaction():
        learner = await connection.fetchval("SELECT id FROM users WHERE telegram_user_id=$1", owner)
        for index in range(start, start + count):
            problem = generate(families[index % 3], 10_000 * owner + index)
            snapshot = problem.to_snapshot()
            pid = UUID(problem.problem_id)
            ok = index % 4 != 3
            date = timestamp + (
                timedelta(days=index - 4195) if V3_RUNTIME and index >= 4200
                else timedelta(minutes=index)
            )
            await connection.execute(
                """INSERT INTO issued_problems
                   (id,user_id,family_id,generator_version,seed,fingerprint,snapshot,outcome,
                    issued_at,hints_used,solution_viewed_at)
                   VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9,$10,$11) ON CONFLICT DO NOTHING""",
                pid, learner, problem.family_id, problem.generator_version, problem.seed,
                problem.fingerprint, json.dumps(snapshot), "solved" if ok else "failed",
                date, int(index % 3 == 2), None if ok else date,
            )
            answer = str(snapshot["correct_answer"])
            outcomes = (False, ok) if index % 3 == 1 or not ok else (ok,)
            for attempt, correct in enumerate(outcomes, 1):
                await connection.execute(
                    """INSERT INTO attempts
                       (problem_id,user_id,attempt_no,raw_answer,is_correct,used_hint,created_at)
                       VALUES($1,$2,$3,$4,$5,$6,$7) ON CONFLICT DO NOTHING""",
                    pid, learner, attempt, answer if correct else "99999",
                    correct, index % 3 == 2, date + timedelta(seconds=attempt),
                )
    return {"count": count}


@app.post("/lab/written/{owner}")
async def open_written(owner: int):
    repo = app.state.repository
    await repo.register_user(owner)
    await repo.set_math_display(owner, "png")
    bank = Part2Training(repo._pool, bot_id=BOT_USER.id)
    issue = await bank.open(owner, 20)
    assert issue is not None
    row = await bank.current(owner, issue)
    assert row is not None
    await repo.save_user_state(owner, "part2")
    await bank.bind_prompt(owner, issue, 1)
    return {"issue": issue}


@app.post("/lab/ordinary/{owner}")
async def open_ordinary(owner: int):
    repo = app.state.repository
    await repo.register_user(owner)
    await repo.set_math_display(owner, "png")
    source = Message(
        message_id=1, date=datetime.now(UTC), chat=Chat(id=owner, type="private"),
        from_user=User(id=owner, is_bot=False, first_name="Synthetic"),
    ).as_(app.state.bot)
    await router.choose_number(source, repo, app.state.oge15_repository)
    return {"ok": True}


@app.get("/lab/adaptive/{owner}")
async def current_adaptive(owner: int):
    store = Session(app.state.repository, owner)
    row = await store.current()
    if row is None:
        return None
    return {"problem": str(row["problem"]), "position": row["position"],
            "answer": json.loads(row["snapshot"])["correct_answer"]}


@app.get("/lab/records/{owner}")
async def records(owner: int):
    pool = app.state.repository._pool
    state = await app.state.repository.task11_state(owner)
    return {
        "grade_count": await pool.fetchval(
            """SELECT count(*) FROM part2_grades g JOIN part2_issues i ON i.id=g.issue_id
               WHERE i.owner=$1 AND g.score=1""", owner,
        ),
        "work_count": await pool.fetchval(
            """SELECT count(*) FROM part2_work w JOIN part2_issues i ON i.id=w.issue_id
               WHERE i.owner=$1 AND NOT w.superseded""", owner,
        ),
        "attempts": await pool.fetchval(
            """SELECT count(*) FROM attempts a JOIN users u ON a.user_id=u.id
               WHERE u.telegram_user_id=$1""", owner,
        ),
        "task11": state,
    }
