"""Bound the subprocess, active renders, queue time, and browser lifetime in the lab."""

import asyncio
import base64
import hashlib
import itertools
import json
import os
import signal
from contextlib import suppress
from contextvars import ContextVar
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
SAMPLES: ContextVar[list | None] = ContextVar("render_samples", default=None)


def html_document(markup: str) -> str:
    return ('<!doctype html><html lang="ru"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<link href="/cards.css" rel="stylesheet">'
            f'<body class="oswald">{markup}</body></html>')


def kill_worker(pid: int) -> None:
    """Kill Chromium's detached descendants as well as the Node process group."""
    children: dict[int, list[int]] = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            parent = int(stat.read_text().rsplit(")", 1)[1].split()[1])
            children.setdefault(parent, []).append(int(stat.parent.name))
        except (OSError, ValueError, IndexError):
            continue
    tree = [pid]
    for process in tree:
        tree.extend(children.get(process, ()))
    for process in reversed(tree[1:]):
        with suppress(ProcessLookupError):
            os.kill(process, signal.SIGKILL)
    with suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


class Renderer:
    def __init__(
        self, *, slots: int = 1, capacity: int = 4, width: int = 1200, idle: float = 0,
        queue_timeout: float = 12, render_timeout: float = 22,
    ) -> None:
        self.width = width
        self.limit = asyncio.Semaphore(slots)
        self.capacity = capacity
        self.idle = idle
        self.queue_timeout = queue_timeout
        self.render_timeout = render_timeout
        self.env = {**os.environ, "BOP_SLOTS": str(slots), "BOP_WIDTH": str(width)}
        self.lock = asyncio.Lock()
        self.process: asyncio.subprocess.Process | None = None
        self.reader: asyncio.Task | None = None
        self.requests: dict[int, asyncio.Future] = {}
        self.counter = itertools.count()
        self.idle_task: asyncio.Task | None = None
        self.admitted = 0
        self.launches = 0

    async def read_responses(self, process: asyncio.subprocess.Process) -> None:
        try:
            while line := await process.stdout.readline():
                data = json.loads(line)
                future = self.requests.pop(data["id"], None)
                if future is not None and not future.done():
                    future.set_result(data)
        finally:
            kill_worker(process.pid)
            for future in self.requests.values():
                if not future.done():
                    future.set_exception(RuntimeError("renderer exited"))
            self.requests.clear()

    async def _process(self) -> asyncio.subprocess.Process:
        async with self.lock:
            if self.process is not None and not self.reader.done():
                return self.process
            self.process = await asyncio.create_subprocess_exec(
                "node", str(HERE / "worker.mjs"), stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, env=self.env, start_new_session=True,
                limit=16 * 1024 * 1024,
            )
            self.reader = asyncio.create_task(self.read_responses(self.process))
            self.launches += 1
            return self.process

    async def _stop(self, process: asyncio.subprocess.Process | None = None) -> None:
        async with self.lock:
            if self.process is None or (process is not None and process is not self.process):
                return
            worker = self.process
            worker.stdin.close()
            try:
                await asyncio.wait_for(worker.wait(), 3)
            except TimeoutError:
                kill_worker(worker.pid)
                await worker.wait()
            await self.reader
            self.process = None
            self.reader = None

    async def _idle_close(self) -> None:
        await asyncio.sleep(self.idle)
        if not self.admitted:
            await self._stop()

    async def control(self, action: str) -> dict:
        return await self._request(action)

    async def _request(self, action: str, html: str = "") -> dict:
        request_id = next(self.counter)
        process = None
        try:
            async with asyncio.timeout(self.render_timeout):
                process = await self._process()
                future = asyncio.get_running_loop().create_future()
                self.requests[request_id] = future
                data = json.dumps({"id": request_id, "action": action, "html": html},
                                  ensure_ascii=False).encode()
                process.stdin.write(data + b"\n")
                await process.stdin.drain()
                return await future
        except (TimeoutError, BrokenPipeError, ConnectionResetError):
            if process is not None:
                async with self.lock:
                    if process is self.process:
                        kill_worker(process.pid)
                        await process.wait()
                        await self.reader
                        self.process = None
                        self.reader = None
            raise
        finally:
            self.requests.pop(request_id, None)

    async def render(self, html: str) -> bytes:
        start = perf_counter()
        sample = {"html_bytes": len(html.encode()), "queue_ms": 0.0}
        if (samples := SAMPLES.get()) is not None:
            samples.append(sample)
        if self.admitted >= self.capacity:
            sample["outcome"] = "queue_full"
            raise RuntimeError("renderer queue full")
        self.admitted += 1
        if self.idle_task is not None and not self.lock.locked():
            self.idle_task.cancel()
            self.idle_task = None
        try:
            try:
                async with asyncio.timeout(self.queue_timeout):
                    await self.limit.acquire()
            except TimeoutError:
                sample.update(outcome="queue_timeout", queue_ms=(perf_counter() - start) * 1000)
                raise
            try:
                sample["queue_ms"] = (perf_counter() - start) * 1000
                started = perf_counter()
                try:
                    reply = await self._request("render", html)
                finally:
                    sample["render_ms"] = (perf_counter() - started) * 1000
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                png = base64.b64decode(reply["png"], validate=True)
                sample.update(outcome="png", worker_ms=reply["ms"], png_bytes=len(png),
                              assets=reply["assets"])
                return png
            finally:
                self.limit.release()
        except TimeoutError:
            sample.setdefault("outcome", "render_timeout")
            raise
        except Exception:
            sample["outcome"] = "error"
            raise
        finally:
            self.admitted -= 1
            if self.idle and not self.admitted:
                self.idle_task = asyncio.create_task(self._idle_close())

    async def close(self) -> None:
        if self.idle_task is not None:
            if not self.lock.locked():
                self.idle_task.cancel()
            await asyncio.gather(self.idle_task, return_exceptions=True)
        await self._stop()


def create_renderer(**options):
    if os.environ.get("BOP_DIRECT") == "1":
        from direct import DirectRenderer

        return DirectRenderer(**options)
    return Renderer(**options)


def fingerprint(*paths: Path) -> str:
    key = hashlib.sha256()
    for path in sorted(paths):
        key.update(path.name.encode())
        key.update(hashlib.sha256(path.read_bytes()).digest())
    return key.hexdigest()
