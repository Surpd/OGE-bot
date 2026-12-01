"""Single-page Headless Shell runtime for the resource-constrained experiment."""

import asyncio
import json
import math
import os
import shutil
import tempfile
from pathlib import Path
from time import perf_counter

from aiohttp import web
from runtime import HERE, Renderer, kill_worker
from websockets.asyncio.client import connect

ASSETS = Path("/opt/bop/assets")
CSP = "default-src 'none'; img-src 'self'; font-src 'self'; style-src 'self' 'unsafe-inline'"
LAYOUT = (HERE / "layout.cjs").read_text().partition("module.exports = ")[2].strip().rstrip(";")


class DirectRenderer(Renderer):
    def __init__(self, *, slots=1, **options):
        if slots != 1:
            raise ValueError("The direct browser uses a single isolated page")
        super().__init__(slots=slots, **options)
        self.browser = None
        self.profile = None
        self.http = None
        self.origin = ""
        self.page = None
        self.document = None
        self.asset_requests = {}
        self.asset_paths = {
            f"/{path.relative_to(ASSETS)}": path for path in ASSETS.rglob("*") if path.is_file()
        }

    async def serve(self, request):
        if self.document and request.path == self.document[0]:
            return web.Response(text=self.document[1], content_type="text/html", headers={
                "Cache-Control": "no-store", "Content-Security-Policy": CSP,
            })
        path = self.asset_paths.get(request.path)
        if path is None:
            raise web.HTTPNotFound
        kind = {".ttf": "fonts", ".png": "art", ".css": "css"}[path.suffix]
        self.asset_requests[kind] += 1
        return web.FileResponse(path, headers={
            "Cache-Control": "public, max-age=31536000, immutable",
        })

    async def cdp(self, method, params=None, *, target=True):
        call = {"id": next(self.counter), "method": method}
        if params:
            call["params"] = params
        if target:
            call["sessionId"] = self.page
        await self.browser.send(json.dumps(call))
        while True:
            result = json.loads(await self.browser.recv())
            if result.get("id") != call["id"]:
                continue
            if "error" in result:
                raise RuntimeError(f"{method}: {result['error']['message']}")
            return result["result"]

    async def _process(self):
        async with self.lock:
            if self.process is not None and self.process.returncode is None and self.page:
                return
            await self._close_locked()
            self.asset_requests = {"css": 0, "fonts": 0, "art": 0}
            server = web.Application()
            server.router.add_get("/{path:.*}", self.serve)
            self.http = web.AppRunner(server, access_log=None)
            await self.http.setup()
            site = web.TCPSite(self.http, "127.0.0.1", 0)
            await site.start()
            self.origin = f"http://127.0.0.1:{self.http.addresses[0][1]}"
            self.profile = Path(tempfile.mkdtemp(prefix="bop-browser-"))
            executable = next(Path("/ms-playwright").glob(
                "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
            ))
            experiment = (
                ("--single-process", "--in-process-gpu")
                if os.environ.get("BOP_SINGLE_PROCESS") == "1" else ()
            )
            self.process = await asyncio.create_subprocess_exec(
                str(executable), *experiment, "--no-sandbox", "--no-zygote", "--disable-gpu",
                "--disable-dev-shm-usage", "--disable-breakpad", "--disable-background-networking",
                "--no-first-run", "--disk-cache-size=4194304", "--remote-debugging-port=0",
                "--remote-debugging-address=127.0.0.1", f"--user-data-dir={self.profile}",
                "about:blank", stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
            )
            self.launches += 1
            address = self.profile / "DevToolsActivePort"
            while not address.is_file():
                if self.process.returncode is not None:
                    raise RuntimeError(f"Shell exited with status {self.process.returncode}")
                await asyncio.sleep(.05)
            port, path = address.read_text().splitlines()
            self.browser = await connect(f"ws://127.0.0.1:{port}{path}", max_size=16 * 1024 * 1024,
                                         open_timeout=10, close_timeout=1, proxy=None)
            targets = await self.cdp("Target.getTargets", target=False)
            first = next(t for t in targets["targetInfos"] if t["type"] == "page")
            session = await self.cdp("Target.attachToTarget", {
                "targetId": first["targetId"], "flatten": True,
            }, target=False)
            self.page = session["sessionId"]
            await self.cdp("Emulation.setDeviceMetricsOverride", {
                "width": 400, "height": 900, "mobile": False,
                "deviceScaleFactor": self.width / 400,
            })
            await self.cdp("Emulation.setLocaleOverride", {"locale": "ru-RU"})
            await self.cdp("Emulation.setScriptExecutionDisabled", {"value": True})

    async def _close_locked(self):
        if self.browser is not None:
            await self.browser.close()
        if self.process is not None and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), 1)
            except TimeoutError:
                kill_worker(self.process.pid)
                await self.process.wait()
        if self.http is not None:
            await self.http.cleanup()
        if self.profile is not None:
            shutil.rmtree(self.profile, ignore_errors=True)
        self.browser = self.process = self.http = self.profile = self.page = None

    async def _stop(self, process=None):
        async with self.lock:
            if process is None or self.process is process:
                await self._close_locked()

    async def capture(self, html):
        started = perf_counter()
        self.document = (f"/card/{next(self.counter)}", html)
        url = self.origin + self.document[0]
        try:
            navigation = await self.cdp("Page.navigate", {"url": url})
            if "errorText" in navigation:
                raise RuntimeError(navigation["errorText"])
            expression = (
                f"location.href === {json.dumps(url)} && "
                "document.readyState === 'complete' && document.fonts.status === 'loaded' "
                f"? ({LAYOUT})(document.querySelector('article.card')) : null"
            )
            while True:
                ready = await self.cdp("Runtime.evaluate", {
                    "expression": expression, "returnByValue": True, "silent": True,
                })
                if "exceptionDetails" in ready:
                    raise RuntimeError("Card page could not be evaluated")
                if box := ready["result"].get("value"):
                    break
                await asyncio.sleep(.05)
            clip = box.pop("box")
            if clip["width"] != 400 or not 0 < clip["height"] <= 1600 or any(box.values()):
                raise ValueError(f"Invalid card layout: {clip}, {box}")
            prepared = perf_counter()
            result = await self.cdp("Page.captureScreenshot", {
                "format": "png", "fromSurface": True, "captureBeyondViewport": True,
                "clip": {**clip, "width": 400, "height": math.ceil(clip["height"]), "scale": 1},
            })
            captured = perf_counter()
            self.capture_timing = {
                "page_ms": 1000*(prepared-started),
                "capture_and_encode_ms": 1000*(captured-prepared),
            }
            # Drop the previous DOM and offscreen surfaces. HTTP assets stay in the profile.
            await self.cdp("Page.navigate", {"url": "about:blank"})
            return result["data"]
        finally:
            self.document = None

    async def _request(self, action, html=""):
        start = perf_counter()
        try:
            async with asyncio.timeout(self.render_timeout):
                await self._process()
                if action == "stall":
                    await asyncio.Future()
                if action == "disconnect":
                    await self._stop()
                png = await self.capture(html) if action == "render" else None
                return {"png": png, "ms": (perf_counter() - start) * 1000,
                        "assets": dict(self.asset_requests)}
        except Exception:
            await self._stop()
            raise
