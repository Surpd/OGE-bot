"""Measure the existing mathematical PNG mutex without changing lock ownership."""

from threading import local
from time import perf_counter, thread_time

from lesson_trace import TRACE, span


class ObservedLock:
    def __init__(self, lock):
        self.lock = lock
        self.thread = local()

    def __enter__(self):
        record = TRACE.get()
        queued = perf_counter()
        self.lock.acquire()
        if record is not None:
            span(record, "math_png_lock_wait", queued)
        self.thread.timing = (record, perf_counter(), thread_time())

    def __exit__(self, *_):
        record, entered, cpu = self.thread.timing
        try:
            if record is not None:
                span(record, "math_png_lock_held", entered, thread_time() - cpu)
        finally:
            self.lock.release()


def install():
    from app.bot import math_image

    math_image._RENDER_LOCK = ObservedLock(math_image._RENDER_LOCK)
