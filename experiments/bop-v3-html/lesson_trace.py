"""Passive spans and reproducible task entropy for the classroom harness."""

import asyncio
import os
import secrets
from contextvars import ContextVar, copy_context
from functools import wraps
from inspect import iscoroutinefunction
from random import Random
from time import perf_counter, thread_time

TRACE: ContextVar[dict | None] = ContextVar("lesson_trace", default=None)
ENTROPY: ContextVar[Random | None] = ContextVar("lesson_entropy", default=None)


class TaskEntropy:
    def randbelow(self, upper):
        rng = ENTROPY.get()
        return rng.randrange(upper) if rng is not None else secrets.randbelow(upper)

    def randbits(self, bits):
        rng = ENTROPY.get()
        return rng.getrandbits(bits) if rng is not None else secrets.randbits(bits)

    def token_hex(self, size):
        rng = ENTROPY.get()
        return rng.randbytes(size).hex() if rng is not None else secrets.token_hex(size)


def observe(namespace, name, label, *, describe=None, after=None):
    original = getattr(namespace, name)
    if iscoroutinefunction(original):
        @wraps(original)
        async def measured(*args, **kwargs):
            record = TRACE.get()
            if record is None:
                return await original(*args, **kwargs)
            start = perf_counter()
            try:
                if describe:
                    describe(record, *args, **kwargs)
                result = await original(*args, **kwargs)
                if after:
                    after(record, result, *args, **kwargs)
                return result
            finally:
                span(record, label, start)
    else:
        @wraps(original)
        def measured(*args, **kwargs):
            record = TRACE.get()
            if record is None:
                return original(*args, **kwargs)
            start, cpu = perf_counter(), thread_time()
            try:
                if describe:
                    describe(record, *args, **kwargs)
                result = original(*args, **kwargs)
                if after:
                    after(record, result, *args, **kwargs)
                return result
            finally:
                span(record, label, start, thread_time() - cpu)
    setattr(namespace, name, measured)


def span(record, label, start, cpu=None):
    end = perf_counter()
    entry = record["stages"].setdefault(label, [0, 0.0, 0.0, None, 0.0])
    entry[0] += 1
    entry[1] += round((end - start) * 1000, 3)
    entry[2] += round(cpu * 1000, 3) if cpu is not None else 0
    offset = round((start - record["backend_started"]) * 1000, 3)
    entry[3] = min(entry[3], offset) if entry[3] is not None else offset
    entry[4] = max(entry[4], round((end - record["backend_started"]) * 1000, 3))


def task(record, *args, **kwargs):
    problem = args[3]
    record["task"] = {key: problem.get(key) for key in (
        "number", "family_id", "seed", "fingerprint", "correct_answer", "outcome",
    )}


def attempt(record, result, *args, **kwargs):
    record["session_actions"].append({
        "kind": args[3], "result": result, "correct": kwargs.get("correct"),
    })


def lookup(record, result, *args):
    if result:
        record["media_lookup_hits"] += 1


def memory_cache(record, cache, key, _render):
    value = "ram_png" if key in cache._ready else "deduplicated" if key in cache._pending else None
    if value:
        record["cache"].append(value)


def raster(record, scene):
    del scene
    if hasattr(os, "getpriority"):
        record["worker_nice"] = os.getpriority(os.PRIO_PROCESS, 0)


def picture(record, result, *_):
    if result:
        record["diagram_bytes"] = len(result)


def install():
    import asyncpg

    from app.adaptive.session import Session
    from app.bot import (
        adaptive,
        card_media,
        math_image,
        mixed_training,
        part2_check,
        progress,
        progress_image,
        router,
        similar_practice,
        training_engine,
        visual_delivery,
    )
    from app.bot.bop_v3 import raster as graphics
    from app.bot.bop_v3 import service

    entropy = TaskEntropy()
    for module in (adaptive, similar_practice, router, mixed_training, training_engine):
        module.secrets = entropy
    for name in ("execute", "executemany", "fetch", "fetchrow", "fetchval"):
        observe(asyncpg.Connection, name, "postgres")
    observe(asyncpg.Pool, "_acquire", "postgres_pool")
    observe(Session, "act", "commit_answer", after=attempt)
    observe(adaptive, "generate", "generate_task")
    observe(adaptive, "_is_correct", "check_math")
    observe(adaptive, "_send_problem", "issue_task", describe=task)
    observe(mixed_training, "_render_image", "math_diagram", after=picture)
    observe(math_image, "render_math_image", "math_png")
    observe(progress_image, "load_progress_page", "progress_data")
    observe(progress, "training_insights", "progress_queries")
    observe(adaptive, "_learner_inputs", "adaptive_inputs")
    observe(progress_image, "render_progress_image", "legacy_overview")
    observe(visual_delivery, "_card_png", "legacy_card", describe=lambda r, card: r.update(
        packaged_png=visual_delivery.prebuilt_path(card) is not None,
    ))
    observe(service, "project", "scene_data")
    observe(service, "prepare", "media_prepare", describe=lambda r, card, _: r.update(
        packaged_png=service.is_static(card),
    ))
    observe(service, "render", "v3_raster_total", describe=raster)
    observe(graphics.Canvas, "png", "v3_png_encode")
    observe(card_media.PngCache, "get", "png_cache_wait", describe=memory_cache)
    observe(card_media, "_lookup", "file_id_lookup", after=lookup)
    for name, label in (
        ("clean_photo", "written_photo"), ("image_bytes", "written_references"),
        ("inputs", "written_prepare"), ("check_size", "written_count_tokens"),
        ("assess", "written_assess_validate"), ("finish", "written_commit"),
        ("reserve", "written_reserve"), ("grading_reply", "written_feedback"),
    ):
        observe(part2_check, name, label)

    # run_in_executor does not copy context. Keep the real worker and queue, but
    # carry the passive trace through the isolated lab submission boundary.
    to_thread = asyncio.to_thread
    thread_stages = {
        "generate", "_is_correct", "_render_image", "render_math_image", "clean_photo", "inputs",
    }

    @wraps(to_thread)
    async def dispatch(fn, /, *args, **kwargs):
        record = TRACE.get()
        name = getattr(fn, "__name__", "")
        if record is None or name not in thread_stages:
            return await to_thread(fn, *args, **kwargs)
        queued = perf_counter()

        def execute():
            span(record, f"executor_wait:{name}", queued)
            return fn(*args, **kwargs)

        return await to_thread(execute)

    asyncio.to_thread = dispatch
    queue = service.render_queue()
    submit = queue.worker.submit

    def submit_with_trace(fn, /, *args, **kwargs):
        record = TRACE.get()
        if record is None:
            return submit(fn, *args, **kwargs)
        queued = perf_counter()

        def execute():
            span(record, "v3_submit_to_worker", queued)
            return fn(*args, **kwargs)

        return submit(copy_context().run, execute)

    queue.worker.submit = submit_with_trace


async def monitor_loop(samples):
    while True:
        due = perf_counter() + .2
        await asyncio.sleep(.2)
        samples.append(round(max(0, perf_counter() - due) * 1000, 3))
