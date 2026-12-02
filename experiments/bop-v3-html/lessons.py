"""Seeded, paced classroom and public sessions through the existing Docker lab."""

import asyncio
import json
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import count
from pathlib import Path
from random import Random
from time import perf_counter
from urllib.error import URLError


@dataclass(frozen=True)
class Scenario:
    students: int
    minutes: float
    admission: int
    roles: tuple[str, ...]
    written: float = 0
    teacher: bool = False
    public: bool = False


SCENARIOS = {
    "smoke": Scenario(9, 8, 2, ("fast", "regular", "struggling", "regular", "fast", "browse"),
                      2 / 9),
    "individual": Scenario(1, 15, 0, ("regular",)),
    "group": Scenario(5, 20, 15, ("fast", "regular", "struggling", "browse")),
    "class15": Scenario(15, 45, 28, ("fast", "regular", "struggling", "regular", "fast"),
                        teacher=True),
    "class30": Scenario(30, 45, 28, ("fast", "regular", "struggling", "regular", "fast"),
                        teacher=True),
    "public": Scenario(50, 60, 3600, ("fast", "regular", "struggling", "browse", "regular"),
                       .16, public=True),
    "limit50": Scenario(50, 30, 25, ("fast", "regular", "struggling", "regular", "fast"),
                        teacher=True),
    "written": Scenario(15, 26, 22, ("fast", "regular", "struggling", "regular"), .4,
                        teacher=True),
    "collision": Scenario(13, 2.5, 0, ("regular",)),
    "collision_png": Scenario(13, 2.5, 0, ("regular",)),
}
NUMBERS = (6, 9, 10, 11, 16, 18, 8, 12, 14, 15, 17)
THINK = {6: (10, 40), 11: (60, 180), 15: (60, 180), 16: (60, 180), 18: (60, 180)}
TUNING = {"fast": (.7, .07, .04), "regular": (1, .23, .15),
          "struggling": (1.35, .50, .40), "browse": (1, .23, .12)}


def controls(message):
    return [button.get("callback_data", "")
            for row in message.get("reply_markup", {}).get("inline_keyboard", []) for button in row]


def bare(code):
    return code.partition("~")[0]


def wrong_answer(answer):
    try:
        return str(Decimal(str(answer).replace(",", ".")) + 1)
    except InvalidOperation:
        return "1" if str(answer) != "1" else "2"


class Classroom:
    def __init__(self, lab, meter, option):
        self.lab = lab
        self.meter = meter
        self.option = option
        selected = SCENARIOS[option.lesson]
        self.config = Scenario(
            option.students or selected.students, option.minutes or selected.minutes,
            selected.admission if option.admission is None else option.admission,
            selected.roles if not option.roles else tuple(option.roles.split(",")),
            selected.written if option.written is None else option.written,
            selected.teacher, selected.public,
        )
        self.scale = option.time_scale
        self.fast = option.lesson == "smoke"
        self.collision = option.lesson in {"collision", "collision_png"}
        self.ids = count(1000)
        self.active = set()
        self.pending = set()
        self.intake = asyncio.Event()
        self.stop_reason = ""
        self.origin = perf_counter()
        self.cases = []
        self.advertised = self.config.minutes * 60
        self.smoke_limit = 6
        self.errors = 0

    def scenario_time(self):
        return (perf_counter() - self.origin) / self.scale

    def phase(self):
        elapsed = self.scenario_time()
        if self.config.public:
            return "public_active"
        if elapsed < min(self.advertised * .16, 95):
            return "entry"
        if elapsed >= self.advertised * .80:
            return "end"
        if self.advertised * .44 <= elapsed <= self.advertised * .56:
            return "middle"
        return "work"

    def write(self, row):
        print(json.dumps(row, ensure_ascii=False, separators=(",", ":")),
              file=self.lab.raw, flush=True)

    async def until(self, t):
        await self.rest(max(0, t - self.scenario_time()))

    async def rest(self, seconds):
        try:
            async with asyncio.timeout(seconds * self.scale):
                await self.intake.wait()
        except TimeoutError:
            pass

    def learners(self):
        rng = Random(self.option.seed)
        order = list(range(self.config.students))
        rng.shuffle(order)
        written = set(order[:round(self.config.students * self.config.written)])
        if self.option.lesson == "smoke":
            written = set(range(self.config.students - len(written), self.config.students))
        written_index = 0
        for index in range(self.config.students):
            roles = self.config.roles
            role = "written" if index in written else roles[index % len(roles)]
            number = NUMBERS[index % len(NUMBERS)]
            if self.collision:
                role = ("regular", "regular", "written")[index] if index < 3 else "browse"
                number = (6, 11, 20)[index] if index < 3 else number
            if self.config.public:
                segment = self.config.admission / self.config.students
                arrival = index * segment + rng.uniform(0, segment * .8)
                leave = arrival + rng.uniform(510, 1200)
            else:
                arrival = 0 if index == 0 else rng.uniform(min(10, self.config.admission),
                                                           self.config.admission)
                leave = self.advertised
            entry = dict(index=index, owner=10000 + index, role=role, arrival=arrival,
                         leave=min(leave, self.advertised),
                         number=(20 + written_index % 6) if role == "written" else number)
            written_index += role == "written"
            self.cases.append(entry)
        return self.cases

    async def resource_watch(self):
        overloaded_at = None
        while not self.intake.is_set():
            started = perf_counter()
            try:
                resource = await self.lab.http("/lab/lesson/resources")
            except OSError as error:
                self.write({
                    "kind": "probe_error", "error": type(error).__name__, "started": started,
                })
                await asyncio.sleep(2)
                continue
            if self.meter.phase != "recovery":
                self.meter.phase = self.phase()
            self.write({"kind": "resources", "t": started, "phase": self.meter.phase,
                        "probe_ms": round(1000 * (perf_counter() - started), 3),
                        "active": len(self.active), "in_flight": len(self.pending), **resource})
            saturated = resource["queue"] >= 8 or len(self.pending) >= 15
            overloaded_at = (overloaded_at or started) if saturated else None
            if self.option.lesson == "limit50" and self.meter.phase != "recovery":
                memory = self.meter.integer("memory.current") if not self.option.local_smoke else 0
                if memory >= 480 * 1024**2:
                    self.stop_reason = "memory_480_mib"
                elif overloaded_at is not None and started - overloaded_at >= 60:
                    self.stop_reason = "sustained_backlog_60_s"
                if self.stop_reason:
                    self.write({"kind": "stop", "t": started, "reason": self.stop_reason})
                    self.intake.set()
                    break
            await asyncio.sleep(2)

    async def run(self):
        entries = self.learners()
        self.write({"kind": "clock", "start": self.origin, "scale": self.scale,
                    "duration_model_s": self.advertised})
        metadata = {"scenario": self.option.lesson, "profile": self.option.runtime,
                    "seed": self.option.seed, "time_scale": self.scale, "learners": entries,
                    "driver_workers": self.option.driver_workers,
                    "seconds": self.advertised, "config":vars(self.config)}
        (Path(self.option.out) / "scenario.json").write_text(json.dumps(metadata, indent=2))
        watcher = asyncio.create_task(self.resource_watch())
        try:
            async with asyncio.TaskGroup() as group:
                for plan in entries:
                    group.create_task(Student(self, **plan).run())
            if not self.fast:
                await self.until(self.advertised)
            self.meter.phase = "recovery"
            self.intake.set()
            started = perf_counter()
            for _ in range(3):
                await self.lab.http("/health")
                self.write({"kind": "recovery", "t": perf_counter(),
                            "since_s": perf_counter() - started,
                            **await self.lab.http("/lab/lesson/resources")})
                await asyncio.sleep(.2 if self.fast else 3)
            audit = await self.lab.http("/lab/lesson/audit")
            (Path(self.option.out) / "audit.json").write_text(json.dumps(audit, indent=2))
            self.write({"kind": "complete", "t": perf_counter(), "errors": self.errors,
                        "early_stop": self.stop_reason})
        finally:
            self.intake.set()
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)

class RouteError(RuntimeError):
    pass


class StopLesson(Exception):
    pass


class Student:
    def __init__(self, room, index, owner, role, number, arrival, leave):
        self.room = room
        self.lab = room.lab
        self.owner = owner
        self.index = index
        self.role = role
        self.number = number
        self.arrival = arrival
        self.leave = leave
        self.rng = Random(f"{room.option.seed}:{owner}")
        self.operation = count()
        self.messages = OrderedDict()
        self.screen = ()
        self.input_ids = count(1_000_000)
        self.task = None
        self.task_count = 0
        self.graded = 0
        self.progress_done = False

    def button(self, pattern):
        prefix = pattern.endswith("*")
        for message in reversed(self.screen):
            for code in controls(message):
                matches = bare(code).startswith(pattern[:-1]) if prefix else bare(code) == pattern
                if matches:
                    return message, code
        return None

    def required(self, pattern):
        if (button := self.button(pattern)) is None:
            available = [bare(code) for msg in self.screen for code in controls(msg)]
            raise RouteError((pattern, available))
        return button

    async def action(self, label, payload, *, update=None, sample=None):
        if self.room.intake.is_set():
            raise StopLesson
        update = next(self.room.ids) if update is None else update
        logical = next(self.operation) if sample is None else sample
        begin = perf_counter()
        row = {"kind": "action", "owner": self.owner, "role": self.role,
               "op": label, "step": logical, "number": self.number, "started": begin,
               "t": begin - self.room.origin, "phase": self.room.phase(), "update": update}
        self.room.pending.add(update)
        try:
            trace = await self.lab.http("/telegram/webhook", data={"update_id": update, **payload},
                                        extra={"X-Lab-Seed": str(self.owner * 10_000_000
                                               + self.room.option.seed * 1000 + logical)},
                                        timing=row)
            row.update(status=200, **trace)
        except (URLError, OSError, TimeoutError) as error:
            row.update(
                status=getattr(error, "code", 0), error=type(error).__name__, detail=str(error),
            )
            self.room.errors += 1
            return row
        finally:
            row["webhook_ms"] = (perf_counter() - begin) * 1000
            self.room.pending.discard(update)
            self.room.write(row)
        new_screen = []
        for event in row.get("events", []):
            if event.get("deleted") is not None:
                self.messages.pop(event["deleted"], None)
            if message := event.get("message"):
                self.messages[message["message_id"]] = message
                self.messages.move_to_end(message["message_id"])
                if len(self.messages) > 24:
                    self.messages.popitem(last=False)
                if controls(message) and event["method"] != "editMessageReplyMarkup":
                    new_screen.append(message["message_id"])
        current = new_screen or [message["message_id"] for message in self.screen]
        self.screen = tuple(self.messages[mid] for mid in current
                            if mid in self.messages and controls(self.messages[mid]))
        if row.get("task"):
            self.task = row["task"]
        return row

    async def click(self, label, pattern):
        message, code = self.required(pattern)
        payload = {"callback_query": {"id": f"class-{next(self.room.ids)}", "from": self.lab.user(
            self.owner), "chat_instance": f"class-{self.owner}", "message": message, "data": code}}
        return await self.action(label, payload)

    async def start(self):
        await self.action("main_menu", {"message": self.lab.message(
            self.owner, message_id=next(self.input_ids), text="/start",
            entities=[{"type": "bot_command", "offset": 0, "length": 6}],
        )})

    async def use_math_png(self):
        await self.click("display_settings", "nav:display")
        await self.click("display_settings", "nav:math:png")
        await self.menu()

    async def menu(self):
        if self.button("ad:menu:*") and self.task is not None:
            await self.click("main_menu", "ad:menu:*")
        elif self.button("nav:main"):
            await self.click("main_menu", "nav:main")
        else:
            await self.start()
        if not self.button("nav:progress"):
            await self.start()

    async def overview(self):
        if self.button("progress:summary"):
            await self.click("progress_overview", "progress:summary")
        else:
            await self.click("progress_overview", "nav:progress")

    async def progress(self, *, number=False, history=False, errors=False, repeat=False):
        await self.menu()
        await self.click("progress_overview", "nav:progress")
        if number:
            await self.click("progress_catalog", "progress:details")
            await self.click("progress_number", f"progress:number:{self.number}")
            await self.overview()
        if history:
            await self.click("history", "progress:history:0")
            if errors:
                await self.click("errors", "progress:errors:0")
                if self.button("progress:item:*"):
                    await self.click("history_entry", "progress:item:*")
                if self.button("progress:replay:*"):
                    await self.click("error_review", "progress:replay:*")
                    if self.button("er:menu:*"):
                        await self.click("main_menu", "er:menu:*")
        if repeat:
            if self.button("progress:summary"):
                await self.overview()
            else:
                await self.start()
                await self.click("progress_overview", "nav:progress")

    async def choose(self, *, written=False, subsequent=False, ready_at=None, strategy=None):
        if subsequent:
            await self.menu()
        await self.click("training_menu", "nav:trainings")
        if strategy is not None:
            await self.click("first_task", strategy)
            return
        await self.click("catalog", "train:areas")
        if written:
            if self.button("train:areas:1"):
                await self.click("catalog_written", "train:areas:1")
            await self.click("written_types", f"p2:menu:{self.number}")
            return
        await self.click("families", f"train:area:{self.number}")
        if ready_at is not None:
            await self.room.until(ready_at)
        if self.index % 8 == 3 and self.role != "browse":
            await self.click("first_task", f"train:number:{self.number}")
        else:
            message, _ = self.required("train:family:*")
            family_buttons = [bare(code) for code in controls(message) if code.startswith(
                "train:family:")]
            family = family_buttons[self.index % len(family_buttons)]
            await self.click("first_task", family)

    async def think(self, low, high):
        wait = self.rng.uniform(low, high)
        if not self.room.fast and self.room.scenario_time() + wait >= self.leave - 100:
            return False
        await self.room.rest(wait)
        return True

    async def submit(self, good):
        if not self.task or self.task.get("correct_answer") is None:
            raise RouteError(("No offered task snapshot", self.task))
        prompt, _ = self.required("ad:hint:*")
        key = self.task["correct_answer"]
        text = str(key) if good else wrong_answer(key)
        payload = {"message": self.lab.message(self.owner, message_id=next(self.input_ids),
                                               text=text, reply_to_message=prompt)}
        row = await self.action("answer_correct" if good else "answer_wrong", payload)
        if self.index == 0 and self.task_count == 0 and not good and row.get("session_actions"):
            await self.action("redelivery", payload, update=row["update"], sample=row["step"])
        return row

    async def rapid_press(self):
        message, code = self.required("nav:progress")
        payload = {"callback_query": {"id": f"fast-{self.owner}", "from": self.lab.user(self.owner),
                   "chat_instance": f"class-{self.owner}", "message": message, "data": code}}
        first = asyncio.create_task(self.action("progress_overview", payload))
        await asyncio.sleep(.035)
        await self.action("rapid_stale", payload)
        await first

    async def practice(self):
        multiplier, error_rate, help_rate = TUNING[self.role]
        await self.choose()
        solo = self.room.option.lesson == "individual"
        end = self.leave * .84 if self.room.config.teacher else self.leave - 65
        if self.room.config.teacher:
            end += self.rng.uniform(-25, 30)
        switched = False
        for index in range(100):
            if ((not self.room.fast and self.room.scenario_time() >= end)
                or (self.room.fast and index >= self.room.smoke_limit)):
                break
            if self.button("ad:retry:*") and not self.button("ad:hint:*"):
                await self.click("next_task", "ad:retry:*")
            if not self.button("ad:hint:*"):
                break
            number = (self.task or {}).get("number") or self.number
            low, high = (10, 40) if solo else THINK.get(number, (30, 120))
            if not await self.think(low * multiplier, high * multiplier):
                break
            help_used = self.rng.random() < help_rate or (solo and index == 2)
            if help_used:
                await self.click("hint", "ad:hint:*")
            bad = self.rng.random() < error_rate or (
                index == 0 and (solo or self.room.fast and self.index == 0)
            )
            outcome = self.rng.random()
            if self.role == "struggling" and outcome < .09:
                await self.click("skip", "ad:skip:*")
            elif self.role == "struggling" and outcome < .20:
                await self.click("solution", "ad:solution:*")
            else:
                await self.submit(not bad)
                if bad and self.button("ad:hint:*") and not self.button("ad:continue:*"):
                    if not await self.think(5, 22):
                        break
                    await self.submit(self.role != "struggling" or outcome > .48)
            self.task_count += 1
            if (not self.room.fast and not switched and self.index % 3 != 0 and index >= 6
                    and self.role in {"fast", "struggling"}
                    and self.room.scenario_time() < end - 180 and self.button("ad:finish:*")):
                await self.click("full_result", "ad:finish:*")
                if self.role == "struggling":
                    await self.progress(history=True, errors=True)
                    self.number = NUMBERS[(self.index + 1) % len(NUMBERS)]
                await self.choose(subsequent=True, strategy="train:mixed"
                                  if self.role == "fast" else None)
                switched = True
                continue
            if (not self.progress_done and ((solo and index >= 5) or (
                    self.index % 4 == 2 and self.room.scenario_time() > self.leave * .44))):
                await self.progress(number=True, history=True, repeat=True)
                await self.menu()
                if self.button("nav:resume"):
                    await self.click("resume", "nav:resume")
                self.progress_done = True
            if self.button("ad:continue:*"):
                await self.room.rest(self.rng.uniform(3, 10))
                await self.click("continue_training", "ad:continue:*")
            elif self.button("ad:next:*"):
                await self.room.rest(self.rng.uniform(2, 8))
                await self.click("next_task", "ad:next:*")
            elif self.button("nav:trainings"):
                await self.choose(subsequent=True)
        if self.button("ad:finish:*"):
            await self.click("full_result", "ad:finish:*")
        if self.room.config.teacher:
            await self.room.until(self.leave - 45 + self.rng.uniform(0, 7))
            await self.progress(number=self.index % 3 == 0, history=self.index % 5 == 0,
                                errors=self.role == "struggling" and self.index % 5 == 0)
        elif not self.room.config.public or self.index % 3 == 0:
            await self.progress(number=True, history=True, errors=self.role == "struggling",
                                repeat=self.role == "fast" or solo)

    async def browse(self):
        for index in range(3 if self.room.fast else 14):
            await self.click("training_menu", "nav:trainings")
            await self.click("catalog", "train:areas")
            await self.click("families", f"train:area:{self.number}")
            await self.start()
            if index == 0:
                await self.rapid_press()
            await self.progress(number=True, history=True, repeat=index % 2 == 0)
            if not await self.think(30, 90):
                break
            await self.start()

    async def written(self):
        await self.choose(written=True)
        for n in range(1 if self.room.fast else 3):
            await self.click("written_task", f"p2:open:{self.number}")
            prompt, _ = self.required("p2:check:*")
            if self.room.option.lesson == "written" and n == 0:
                await self.room.until(360 + (self.index % 5) * 1.5)
            elif not self.room.collision and not await self.think(180, 600):
                break
            await self.action("written_upload", {"message": self.lab.message(
                self.owner, message_id=next(self.input_ids), reply_to_message=prompt,
                photo=[{"file_id": "synthetic-work", "file_unique_id": "synthetic-work",
                        "file_size": 30000, "width": 1920, "height": 1440}],
            )})
            if self.room.collision:
                await self.room.until(90)
            checked = await self.click("written_check", "p2:check:*")
            if "written_commit" in checked.get("stages", {}):
                self.graded += 1
            if self.button("p2:finish:*"):
                await self.click("written_finish", "p2:finish:*")
            if self.room.collision:
                return
            await self.start()
            await self.click("progress_overview", "nav:progress")
            await self.click("written_history", "progress:works:0")
            if not await self.think(12, 30):
                break
            if n < 2:
                await self.start()
                await self.choose(written=True)

    async def collision(self):
        if self.index == 2:
            self.leave = 900
            # The diagnostic preloads the photo before the synchronized check.
            await self.written()
        elif self.index == 1:
            await self.choose(ready_at=90)
        elif self.index == 0:
            await self.choose()
            await self.room.until(90)
            await self.submit(True)
        else:
            await self.click("progress_overview", "nav:progress")
            await self.click("progress_catalog", "progress:details")
            await self.room.until(90)
            await self.click("progress_number", f"progress:number:{self.number}")

    async def run(self):
        await self.room.until(self.arrival)
        self.room.active.add(self.owner)
        self.room.write({"kind": "learner_start", "owner": self.owner, "t": perf_counter(),
                         "role": self.role})
        try:
            await self.start()
            if (self.room.option.lesson == "collision_png" and self.index < 3
                    or not self.room.collision and self.index % 10 == 3):
                await self.use_math_png()
            if self.room.collision:
                await self.collision()
            elif self.role == "written":
                await self.written()
            elif self.role == "browse":
                await self.browse()
            else:
                await self.practice()
            if self.room.config.public and self.index % 5 == 0:
                comeback = self.leave + self.rng.uniform(300, 540)
                if comeback < self.room.advertised - 40:
                    self.room.active.discard(self.owner)
                    self.room.write({"kind": "learner_pause", "owner": self.owner,
                                     "t": perf_counter()})
                    await self.room.until(comeback)
                    self.room.active.add(self.owner)
                    self.room.write({"kind": "learner_return", "owner": self.owner,
                                     "t": perf_counter()})
                    await self.start()
                    await self.progress(number=self.role != "written", history=True)
        except StopLesson:
            pass
        except (RouteError, ValueError, KeyError) as error:
            self.room.errors += 1
            self.room.write({"kind": "learner_error", "owner": self.owner, "role": self.role,
                             "t": perf_counter(), "error": str(error)})
        finally:
            self.room.active.discard(self.owner)
            self.room.write({"kind": "learner_finish", "owner": self.owner, "t": perf_counter(),
                             "tasks_visited": self.task_count, "grades_received": self.graded})
