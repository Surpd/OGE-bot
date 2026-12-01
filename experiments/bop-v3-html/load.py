"""External Docker workload driver. The measured cgroup contains only the backend."""

import argparse
import asyncio
import json
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from itertools import count
from pathlib import Path

from lessons import SCENARIOS, TUNING, Classroom


class Meter:
    def __init__(self, path, output):
        self.path = path
        self.output = output
        self.phase = "startup"
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def counters(self, name):
        return {key: int(value) for key, value in
                (row.split() for row in (self.path / name).read_text().splitlines())}

    def integer(self, name):
        return int((self.path / name).read_text())

    def row(self):
        return {
            "t": time.monotonic(),
            "phase": self.phase,
            "memory_current": self.integer("memory.current"),
            "memory_peak": self.integer("memory.peak"),
            "memory_stat": {k: v for k, v in self.counters("memory.stat").items()
                            if k in {"anon", "file", "shmem", "kernel", "slab"}},
            "memory_events": self.counters("memory.events"),
            "cpu_stat": self.counters("cpu.stat"),
            "pids": self.integer("pids.current"),
        }

    def sample(self):
        with self.output.open("w") as stream:
            while not self.done.is_set():
                try:
                    row = self.row()
                except OSError:
                    break
                print(json.dumps(row), file=stream, flush=True)
                self.done.wait(.2)
            try:
                print(json.dumps(self.row()), file=stream, flush=True)
            except OSError:
                pass


class BotLab:
    def __init__(self, base, raw):
        self.base = base
        self.ids = count(1000)
        self.raw = raw

    async def http(self, path, *, data=None, method=None, extra=None, timing=None):
        def send():
            headers = {"X-Telegram-Bot-Api-Secret-Token": "synthetic-secret",
                       "Content-Type": "application/json", **(extra or {})}
            body = json.dumps(data).encode() if data is not None else None
            request = urllib.request.Request(self.base+path, body, headers, method=method)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            if timing is not None:
                # This is the send boundary, after the workload driver's thread scheduling.
                timing["wire_started"] = time.perf_counter()
            with opener.open(request, timeout=100) as response:
                return json.loads(content) if (content := response.read()) else None

        return await asyncio.to_thread(send)

    async def webhook(self, phase, owner, payload, *, fault="", update_id=None):
        update_id = next(self.ids) if update_id is None else update_id
        body = {"update_id": update_id, **payload}
        started = time.monotonic()
        status = 200
        try:
            await self.http("/telegram/webhook", data=body, extra={"X-Lab-Fault": fault})
        except urllib.error.HTTPError as error:
            status = error.code
        latency_ms = (time.monotonic() - started) * 1000
        trace = await self.http(f"/lab/trace/{update_id}")
        row = dict(phase=phase, owner=owner, update=update_id, status=status,
                   started=started, elapsed_ms=latency_ms, fault=fault, **trace)
        print(json.dumps(row, ensure_ascii=False), file=self.raw, flush=True)
        assert status == 200, row
        return row

    @staticmethod
    def user(owner):
        return {"id": owner, "is_bot": False, "first_name": "Синтетический ученик"}

    def message(self, owner, **args):
        return {"date": int(datetime.now(UTC).timestamp()), "from": self.user(owner),
                "chat": {"id": owner, "type": "private"}, **args}

    async def command(self, owner):
        await self.webhook("setup", owner, {"message": self.message(
            owner, message_id=1, text="/start",
            entities=[{"type": "bot_command", "offset": 0, "length": 6}],
        )})

    async def payload(self, owner, action):
        messages = await self.http(f"/lab/messages/{owner}")
        for msg in reversed(messages):
            for row in msg.get("reply_markup", {}).get("inline_keyboard", []):
                for button in row:
                    code = button.get("callback_data", "")
                    if ((action.endswith("*") and code.startswith(action[:-1]))
                            or code.partition("~")[0] == action):
                        return {"callback_query": {
                            "id": f"lab-{next(self.ids)}", "from": self.user(owner),
                            "chat_instance": f"lab-{owner}", "message": msg, "data": code,
                        }}
        actions = [b.get("callback_data") for msg in messages
                   for row in msg.get("reply_markup", {}).get("inline_keyboard", []) for b in row]
        raise AssertionError((action, actions))

    async def click(self, owner, action, phase="setup"):
        return await self.webhook(phase, owner, await self.payload(owner, action))

    async def progress_ready(self, owner):
        await self.click(owner, "progress:details")
        return await self.payload(owner, "progress:number:6")

    async def initial_progress(self, owner, count):
        await self.http(f"/lab/seed/{owner}/0/{count}", method="POST")
        await self.command(owner)
        await self.click(owner, "nav:progress")

    async def written_ready(self, owner):
        issue = await self.http(f"/lab/written/{owner}", method="POST")
        bot_from = {"id": 123456, "is_bot": True, "first_name": "Bot"}
        prompt = {"message_id": 1, "date": 1760000000, "from": bot_from,
                  "chat": {"id": owner, "type": "private"}, "text": "Задание"}
        await self.webhook("setup-written", owner, {"message": self.message(
            owner, message_id=2, reply_to_message=prompt,
            photo=[{"file_id": "synthetic-work", "file_unique_id": "synthetic-work",
                    "file_size": 30000, "width": 1920, "height": 1440}],
        )})
        return await self.payload(owner, f"p2:check:{issue['issue']}:*")

    async def graph_ready(self, owner):
        await self.http(f"/lab/ordinary/{owner}", method="POST")
        try:
            task = await self.payload(owner, "nav:task:11")
        except AssertionError:
            await self.click(owner, "nav:numbers:1")
            task = await self.payload(owner, "nav:task:11")
        await self.webhook("setup", owner, task)
        await self.click(owner, "nav:family:11:0")
        return await self.payload(owner, "nav:begin:11")

    async def graph_answer(self, owner):
        task = (await self.http(f"/lab/records/{owner}"))["task11"]
        prompt = task["state"]["problem_prompt_message_id"]
        messages = await self.http(f"/lab/messages/{owner}")
        condition = next(msg for msg in messages if msg["message_id"] == prompt)
        return {"message": self.message(
            owner, message_id=40000, text=str(task["problem"]["correct_answer"]),
            reply_to_message=condition,
        )}

    async def result(self, owner):
        await self.command(owner)
        await self.click(owner, "nav:trainings")
        await self.click(owner, "train:areas", "static")
        await self.click(owner, "train:area:6")
        await self.click(owner, "train:number:6")
        for position in range(5):
            row = await self.http(f"/lab/adaptive/{owner}")
            assert row["position"] == position, row
            problem = row["problem"]
            phase = "checkpoint" if position == 4 else "setup"
            await self.click(owner, f"ad:skip:{problem}", phase)
            if position < 4:
                await self.click(owner, f"ad:next:{problem}")
        finish = await self.payload(owner, f"ad:finish:{problem}")
        complete = await self.webhook("result", owner, finish)
        assert any(e["media"] or "Тренировка" in e["text"] for e in complete["events"]), complete
        duplicate = await self.webhook("duplicate-result", owner, finish,
                                       update_id=complete["update"])
        assert not duplicate["events"], duplicate
        assert await self.http(f"/lab/adaptive/{owner}") is None

    async def health_under_load(self, meter, stop):
        while not stop.is_set():
            start = time.monotonic()
            await self.http("/health")
            print(json.dumps({
                "phase": "health", "under": meter.phase, "started": start,
                "elapsed_ms": (time.monotonic() - start) * 1000,
            }), file=self.raw, flush=True)
            try:
                await asyncio.wait_for(stop.wait(), 1)
            except TimeoutError:
                pass


async def workload(lab, meter, option):
    stop = asyncio.Event()
    health = asyncio.create_task(lab.health_under_load(meter, stop))
    try:
        # Distinct counters for each member of each burst, and across bursts.
        owners = list(range(100, 114 if option.runtime else 110))
        for index, owner in enumerate(owners):
            await lab.initial_progress(owner, 5 + index)
        written = await lab.written_ready(500)
        static_owner = 501
        await lab.command(static_owner)
        await lab.click(static_owner, "nav:trainings")
        await lab.click(static_owner, "train:areas", "static")
        graph = await lab.graph_ready(502)
        if option.comparison:
            answer_graph = await lab.graph_ready(504)
            await lab.webhook("setup", 504, answer_graph)
            mixed_answer = await lab.graph_answer(504)
        meter.phase = "idle-before"
        await asyncio.sleep(option.idle + 2 if option.idle else 3)
        meter.phase = "cold"
        cold = await lab.webhook("cold", owners[0], await lab.progress_ready(owners[0]))
        if option.mode != "baseline" or option.runtime == "pilot":
            assert cold["renders"], cold

        meter.phase = "cache"
        for _ in range(5):
            await lab.webhook("cache", owners[0], await lab.progress_ready(owners[0]))
        # Simulate eviction of only the Telegram ID while retaining ready PNG bytes.
        await lab.http("/lab/file-cache", method="DELETE")
        png_cache = await lab.webhook("png-cache", owners[0], await lab.progress_ready(owners[0]))
        if cold["renders"] and cold["renders"][0]["outcome"] == "png":
            assert not png_cache["renders"] and any(
                event["media"] == "upload" and event["filename"] == "bop-number-progress.png"
                for event in png_cache["events"]
            ), png_cache
        meter.phase = "sequential"
        for owner in owners[1:5]:
            await lab.webhook("sequential", owner, await lab.progress_ready(owner))

        waves = [(3, False), (5, False)]
        if option.comparison:
            waves.append((10, False))
        waves.append((10, True))
        if option.runtime:
            waves += [(10, True), (10, True), (14, False)]
        for sequence, (size, mixed) in enumerate(waves, 1):
            meter.phase = f"prepare-{sequence}"
            batch = owners[:size]
            payloads = []
            offset = (1700 + 100 * sequence if option.runtime else
                      800 if option.comparison and mixed else sequence * 30)
            for owner in batch:
                await lab.http(f"/lab/seed/{owner}/{offset}/{sequence*13}", method="POST")
                payloads.append(await lab.progress_ready(owner))
            meter.phase = "burst-10-only" if size == 10 and not mixed else f"burst-{size}"
            graph_owner, written_owner, answer_owner = 502, 500, 504
            if mixed and option.runtime and sequence > 4:
                meter.phase += f"-repeat-{sequence - 4}"
                graph_owner, written_owner, answer_owner = (
                    510 + sequence * 3, 511 + sequence * 3, 512 + sequence * 3
                )
                written = await lab.written_ready(written_owner)
                graph = await lab.graph_ready(graph_owner)
                first = await lab.graph_ready(answer_owner)
                await lab.webhook("setup", answer_owner, first)
                mixed_answer = await lab.graph_answer(answer_owner)
            jobs = [lab.webhook(meter.phase, owner, payload)
                    for owner, payload in zip(batch, payloads, strict=True)]
            if mixed:
                jobs += [lab.webhook("mixed-graph", graph_owner, graph),
                         lab.webhook("mixed-written", written_owner, written)]
                if option.comparison:
                    jobs.append(lab.webhook("mixed-answer", answer_owner, mixed_answer))
            outcomes = await asyncio.gather(*jobs)
            if mixed:
                graph_result, written_result = outcomes[size:size+2]
                if option.comparison:
                    assert (await lab.http(f"/lab/records/{answer_owner}"))["attempts"] == 1
                assert any(event["filename"] == "oge11.png"
                           for event in graph_result["events"]), graph_result
                written_data = await lab.http(f"/lab/records/{written_owner}")
                assert written_data["grade_count"] == 1, written_result
                assert written_data["work_count"] == 1
                await lab.webhook("duplicate-written", written_owner, written,
                                  update_id=written_result["update"])
                assert (await lab.http(f"/lab/records/{written_owner}"))["grade_count"] == 1
                answer = await lab.graph_answer(graph_owner)
                answered = await lab.webhook("math-answer", graph_owner, answer)
                await lab.webhook("duplicate-answer", graph_owner, answer,
                                  update_id=answered["update"])
                # Also redeliver the same student message under a fresh update id.
                await lab.webhook("duplicate-message", graph_owner, answer)
                assert (await lab.http(f"/lab/records/{graph_owner}"))["attempts"] == 1

        meter.phase = "result"
        await lab.result(503)

        if option.mode != "baseline" and option.faults:
            for index, fault in enumerate(("disconnect", "timeout")):
                meter.phase = fault
                owner = owners[index]
                await lab.http(f"/lab/seed/{owner}/{130 + index}/1", method="POST")
                failed = await lab.webhook(fault, owner, await lab.progress_ready(owner),
                                           fault=fault)
                assert any("Решено правильно:" in e["text"] for e in failed["events"]), failed
                recovered = await lab.webhook(f"{fault}-recovery", owner,
                                              await lab.progress_ready(owner))
                assert any(e["media"] == "upload" and e["filename"] == "bop-number-progress.png"
                           for e in recovered["events"]), recovered

        if option.runtime == "pilot":
            owner = owners[-1]
            await lab.http(f"/lab/seed/{owner}/3599/1", method="POST")
            overflow = await lab.progress_ready(owner)
            meter.phase = "overflow"
            try:
                head = await lab.http("/lab/hold-queue", method="POST")
                assert head["admitted"] == head["capacity"] == 10, head
                denied = await lab.webhook("overflow", owner, overflow)
                assert [render["outcome"] for render in denied["renders"]] == ["queue_full"]
                assert any("Решено правильно:" in event["text"] for event in denied["events"])
            finally:
                await lab.http("/lab/hold-queue", method="DELETE")
            await lab.http(f"/lab/seed/{owner}/3600/1", method="POST")
            failed = await lab.webhook(
                "render-error", owner, await lab.progress_ready(owner), fault="v3-render-error",
            )
            assert any("Решено правильно:" in event["text"] for event in failed["events"]), failed
            ready = await lab.progress_ready(owner)
            recovered = await lab.webhook("render-recovery", owner, ready)
            assert any(sample["outcome"] == "png" for sample in recovered["renders"]), recovered
            await lab.http(f"/lab/seed/{owner}/3601/1", method="POST")
            pending = await lab.progress_ready(owner)
            previous = asyncio.create_task(lab.webhook(
                "stale-navigation", owner, pending, fault="v3-hold",
            ))
            assert (await lab.http("/lab/armed-faults/v3-hold"))["armed"]
            await lab.command(owner)
            stale = await previous
            assert not any(event["media"] or event["text"] for event in stale["events"]), stale

        ensure_new = option.soak >= 250 and option.comparison and (
            option.mode != "baseline" or option.runtime == "pilot"
        )
        if ensure_new:
            # Start above all previous visible totals, then increase the issued count
            # on every request. Round-robin users can produce equal visual data.
            meter.phase = "prepare-soak"
            await lab.http(f"/lab/seed/{owners[0]}/950/200", method="POST")
        meter.phase = "soak"
        for index in range(option.soak):
            owner = owners[0] if ensure_new else owners[index % len(owners)]
            start = (4200 if option.runtime else 1200) + index if ensure_new else 250 + index
            count = 1 if ensure_new else 1 + index % 2
            await lab.http(f"/lab/seed/{owner}/{start}/{count}", method="POST")
            if option.runtime and index % 3:
                # The menu provides a fresh valid revision without asking any other dynamic card.
                await lab.command(owner)
                dashboard = await lab.payload(owner, "nav:progress")
                if index % 3 == 2:
                    await lab.webhook("soak-preparation", owner, dashboard)
                    dashboard = await lab.payload(owner, "progress:history:0")
                row = await lab.webhook("soak", owner, dashboard)
            else:
                if option.runtime:
                    # Restore the overview keyboard after a preceding history visit.
                    await lab.command(owner)
                    await lab.click(owner, "nav:progress")
                row = await lab.webhook("soak", owner, await lab.progress_ready(owner))
            if ensure_new:
                assert [render["outcome"] for render in row["renders"]] == ["png"], row
            if index % 10 == 0:
                print(json.dumps({"phase": "soak-cache", "index": index,
                                  **await lab.http("/lab/resources")}), file=lab.raw, flush=True)
        meter.phase = "idle-after"
        for wait in (0, option.idle + 3 if option.idle else 4):
            await asyncio.sleep(wait)
            print(json.dumps({"phase": "resources", "wait": wait,
                              **await lab.http("/lab/resources")}), file=lab.raw, flush=True)
        if option.idle:
            assert (await lab.http("/lab/resources"))["worker"] is None
            meter.phase = "cold-after-idle"
            await lab.http(f"/lab/seed/{owners[0]}/700/1", method="POST")
            await lab.webhook("cold-after-idle", owners[0], await lab.progress_ready(owners[0]))
    finally:
        stop.set()
        await health


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cgroup", type=Path, required=True)
    parser.add_argument("--started-at", type=float, required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", required=True)
    parser.add_argument("--idle", type=float, default=0)
    parser.add_argument("--soak", type=int, default=12)
    parser.add_argument("--faults", action="store_true")
    parser.add_argument("--local-smoke", action="store_true")
    parser.add_argument("--comparison", action="store_true")
    parser.add_argument("--runtime", choices=("pilot", "control", "legacy"))
    parser.add_argument("--lesson", choices=SCENARIOS)
    parser.add_argument("--time-scale", type=float, default=1)
    parser.add_argument("--seed", type=int, default=126)
    parser.add_argument("--minutes", type=float)
    parser.add_argument("--students", type=int)
    parser.add_argument("--admission", type=int)
    parser.add_argument("--roles")
    parser.add_argument("--written", type=float)
    parser.add_argument("--driver-workers", type=int)
    option = parser.parse_args()
    if option.lesson and not option.runtime:
        parser.error("--lesson requires --runtime")
    if not 0 < option.time_scale <= 1:
        parser.error("--time-scale must be in (0, 1]")
    if option.students is not None and not 1 <= option.students <= 150:
        parser.error("--students must be in [1, 150]")
    if option.roles and not set(option.roles.split(",")).issubset(TUNING):
        parser.error("--roles must list fast, regular, struggling or browse")
    if option.written is not None and not 0 <= option.written <= 1:
        parser.error("--written must be in [0, 1]")
    if option.driver_workers is not None and not 1 <= option.driver_workers <= 200:
        parser.error("--driver-workers must be in [1, 200]")
    if option.minutes is not None and option.minutes <= 0 or (
        option.admission is not None and option.admission < 0
    ):
        parser.error("duration must be positive and admission window nonnegative")
    if option.runtime:
        option.comparison = True
    option.out.mkdir(parents=True, exist_ok=True)
    path = option.cgroup
    limit = (path / "memory.max").read_text().strip()
    swap = (path / "memory.swap.max").read_text().strip()
    cpu = (path / "cpu.max").read_text().strip()
    meta = {"memory_max": limit, "swap_max": swap, "cpu_max": cpu,
            "qualified": not option.local_smoke, "mode": option.mode}
    (option.out / "cgroup-config.json").write_text(json.dumps(meta, indent=2))
    if not option.local_smoke:
        assert (limit, swap, cpu) == ("536870912", "0", "10000 100000"), meta
    meter = Meter(path, option.out / "cgroup.jsonl")
    meter.thread.start()
    start = time.monotonic()

    async def run(lab):
        if option.lesson:
            people = option.students or SCENARIOS[option.lesson].students
            workers = option.driver_workers or max(24, people + 8)
            asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(
                max_workers=workers, thread_name_prefix="student-http",
            ))
            option.driver_workers = workers
        while True:
            try:
                await lab.http("/health")
                break
            except OSError:
                elapsed = time.monotonic() - start
                populated = (path / "cgroup.events").read_text().splitlines()[0]
                if elapsed > 120 or populated == "populated 0":
                    raise
                await asyncio.sleep(.25)
        elapsed_ms = (time.time() - option.started_at) * 1000
        print(json.dumps({"phase": "startup", "elapsed_ms": elapsed_ms}), file=lab.raw, flush=True)
        meter.phase = "setup"
        if option.comparison:
            metadata = await lab.http("/lab/engine")
            (option.out / "engine.json").write_text(json.dumps(metadata, indent=2))
        if option.lesson:
            await Classroom(lab, meter, option).run()
        else:
            await workload(lab, meter, option)

    try:
        with (option.out / "requests.jsonl").open("w") as raw:
            asyncio.run(run(BotLab(option.url, raw)))
    finally:
        meter.done.set()
        meter.thread.join()


if __name__ == "__main__":
    main()
