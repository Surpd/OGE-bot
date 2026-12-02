"""Summarize qualified or diagnostic outputs of the paced classroom Docker harness."""

import argparse
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from statistics import median

MIB = 1024**2
PROFILES = ("legacy", "control", "pilot")
LIMITS = ("536870912", "0", "10000 100000")
VISIBLE = {
    "sendMessage", "sendRichMessage", "sendPhoto", "editMessageText", "editMessageMedia",
    "editMessageCaption",
}
INTERFACE = {
    "main_menu", "training_menu", "families", "catalog", "catalog_written", "progress_catalog",
    "progress_overview", "progress_number", "history", "errors", "checkpoint", "full_result",
    "written_types", "written_history", "written_finish",
}
ANSWERS = {"answer_correct", "answer_wrong"}
NOT_USER_EXPECTED = {"rapid_stale", "redelivery"}


def read_json(path):
    return json.loads(path.read_text())


def read_rows(path):
    with path.open() as stream:
        return [json.loads(line) for line in stream]


def distribution(values):
    ranked = sorted(values)
    if not ranked:
        return None
    n = len(ranked)
    thresholds = (1, 2, 5, 10)
    counts = {str(x): sum(t > 1000*x for t in ranked) for x in thresholds}
    return {
        "n": n, "p50": round(median(ranked), 2), "p95": round(ranked[ceil(.95*n) - 1], 2),
        "p99": round(ranked[ceil(.99*n) - 1], 2) if n >= 100 else None,
        "max": round(ranked[-1], 2), "over_seconds": counts,
        "over_percent": {k: round(v/n*100, 2) for k, v in counts.items()},
    }


def has_control(event, prefix):
    markup = event.get("message", {}).get("reply_markup", {})
    return any(button.get("callback_data", "").startswith(prefix)
               for row in markup.get("inline_keyboard", [])
               for button in row)


def measure_request(row, profile):
    events = [event for event in row.get("events", []) if event["method"] in VISIBLE]
    op = "checkpoint" if any(has_control(event, "ad:continue:") for event in events) else row["op"]
    begins = row.get("wire_started", row["started"])
    stages = row.get("stages", {})
    uploads = [event for event in events if event["media"] == "upload"]
    interface = [event for event in uploads
                 if event["filename"].startswith("bop-") or event["filename"] == "progress.png"]
    prior = sum(event["media"] == "file_id" for event in events)
    new = int(any(stage in stages for stage in ("v3_raster_total", "legacy_overview")))
    packed = int(bool(interface) and bool(row.get("packaged_png")))
    if profile == "legacy" and interface and "legacy_card" in stages:
        new = max(new, int(not packed))
    failure = row["status"] != 200
    stale = op in NOT_USER_EXPECTED
    names = [event["filename"] for event in uploads]
    fallback = (
        profile == "pilot" and op in INTERFACE and not interface and not prior and bool(events)
        or any(sample.get("outcome") in {"queue_full", "queue_timeout"}
               for sample in row.get("renders", []))
    )
    selected = events[0] if events else None
    if events and op == "written_check":
        # The first visible message is just an acknowledgement.
        selected = events[-1] if events[-1]["text"] != "Проверяю решение…" else None
    elif op == "checkpoint":
        selected = next(event for event in events if has_control(event, "ad:continue:"))
    elif op in {"first_task", "next_task", "continue_training"}:
        selected = next((event for event in events if has_control(event, "ad:hint:")), selected)
    ack = next((event for event in events if event["text"] == "Проверяю решение…"), None)
    graph = next((event for event in events if event["filename"].startswith("oge")
                  or "tg://photo" in event["text"]), selected)
    detail = row.get("task", {})
    return {
        "op": op, "intent": row["op"], "t": round(row["t"], 4), "phase": row["phase"],
        "owner": row["owner"], "step": row["step"], "number": detail.get("number", row["number"]),
        "task": detail, "role": row["role"], "status": row["status"],
        "timeout": "timeout" in row.get("error", "").lower()
        or "timed out" in row.get("detail", "").lower(),
        "failure": failure, "missing_reply": not selected and not stale,
        "latency_ms": round(1000 * (selected["at"] - begins), 3) if selected else None,
        "last_ms": round(1000 * (events[-1]["at"] - begins), 3) if events else None,
        "ack_ms": round(1000 * (ack["at"] - begins), 3) if ack else None,
        "webhook_ms": row["webhook_ms"], "fallback": fallback, "new_png": new,
        "static_png": packed, "file_id": prior, "png_cache_hits": row.get("cache", []),
        "names": names, "stages": stages, "renders": row.get("renders", []),
        "server_entry_delay_ms": round(1000 * (row.get("backend_started", begins) - begins), 3),
        "driver_queue_ms": round(1000 * (begins - row["started"]), 3)
        if "wire_started" in row else None,
        "worker_nice": row.get("worker_nice"), "session_actions": row.get("session_actions", []),
        "diagram_ms": round(1000 * (graph["at"] - begins), 3) if graph else None,
        "diagram_bytes": row.get("diagram_bytes"),
    }


def category(rows):
    return {
        "requests": len(rows), "errors": sum(row["failure"] for row in rows),
        "missing_reply": sum(row["missing_reply"] for row in rows),
        "timeouts": sum(row["timeout"] for row in rows),
        "fallback": sum(bool(row["fallback"]) for row in rows),
        "delivery_ms": distribution(row["latency_ms"] for row in rows
                                    if row["latency_ms"] is not None),
        "last_delivery_ms": distribution(row["last_ms"] for row in rows
                                         if row["last_ms"] is not None),
        "webhook_ms": distribution(row["webhook_ms"] for row in rows),
        "driver_queue_ms": distribution(row["driver_queue_ms"] for row in rows
                                        if row["driver_queue_ms"] is not None),
        "server_entry_delay_ms": distribution(row["server_entry_delay_ms"] for row in rows),
        "ack_ms": distribution(row["ack_ms"] for row in rows if row["ack_ms"] is not None),
        "stage_ms": {
            name: {"elapsed": distribution(row["stages"][name][1] for row in rows
                                               if name in row["stages"]),
                   "thread_cpu": distribution(row["stages"][name][2] for row in rows
                                              if name in row["stages"] and row["stages"][name][2])}
            for name in sorted({name for row in rows for name in row["stages"]})
        },
    }


def divide(rows):
    ops = defaultdict(list)
    for row in rows:
        ops[row["op"]].append(row)
        if row["op"] in ANSWERS:
            ops["ordinary_answer"].append(row)
        if row["op"] in {"next_task", "continue_training"}:
            ops["next_task_combined"].append(row)
            if not row["diagram_bytes"]:
                ops["next_task_plain"].append(row)
        if row["op"] in {"first_task", "next_task", "continue_training"} and row["diagram_bytes"]:
            domain = "graph" if row["number"] == 11 else (
                "geometry" if row["number"] in {15, 16, 17, 18, 19} else "other_diagram"
            )
            ops[domain].append({**row, "latency_ms": row["diagram_ms"]})
    return {name: category(subset) for name, subset in sorted(ops.items())}


def delta(samples, key):
    return {name: last - samples[0][key].get(name, 0) for name, last in samples[-1][key].items()}


def cpu_by_phase(samples):
    partitions = defaultdict(Counter)
    for before, after in zip(samples, samples[1:], strict=False):
        partitions[after["phase"]].update(delta((before, after), "cpu_stat"))
    return partitions


def time_series(samples, resources, actions, start, duration):
    buckets = defaultdict(lambda: {"requests": 0, "slow": 0, "memory": 0, "anon": 0,
                                   "active": 0, "in_flight": 0, "queue": 0})
    for row in samples:
        offset = row["t"] - start
        if offset < 0:
            continue
        point = buckets[int(offset // 10) * 10]
        point["memory"] = max(point["memory"], row["memory_current"] / MIB)
        point["anon"] = max(point["anon"], row["memory_stat"]["anon"] / MIB)
    for row in resources:
        point = buckets[max(0, int((row["t"] - start) // 10) * 10)]
        for name in ("active", "in_flight", "queue"):
            point[name] = max(point[name], row[name])
    for row in actions:
        point = buckets[max(0, int(row["t"] // 10) * 10)]
        point["requests"] += 1
        point["slow"] += int(row["latency_ms"] is not None and row["latency_ms"] > 5000)
    return [dict(t=i, **buckets[i]) for i in range(0, max(10, ceil(duration/10)*10) + 10, 10)]


def occupancy(edges, start, end):
    """Time-weighted occupancy from actual arrivals and completions, without polling bias."""
    at = start
    active = maximum = 0
    duration = Counter()
    for when, change in sorted(edges):
        if when > end:
            break
        duration[active] += max(when - at, 0)
        active += change
        maximum = max(maximum, active)
        at = max(at, when)
    if end > at:
        duration[active] += end - at
    total = sum(duration.values())
    cumulative = 0
    p50 = p95 = maximum
    found_median = False
    for key, seconds in sorted(duration.items()):
        cumulative += seconds
        if not found_median and cumulative >= total * .5:
            p50 = key
            found_median = True
        if cumulative >= total * .95:
            p95 = key
            break
    return {"p50": p50, "p95": p95, "max": maximum,
            "seconds_by_count": {k: round(v, 2) for k, v in sorted(duration.items())}}


def profile(folder, name):
    config = read_json(folder / "cgroup-config.json")
    scenario = read_json(folder / "scenario.json")
    raw = read_rows(folder / "requests.jsonl")
    cgroup = read_rows(folder / "cgroup.jsonl")
    audit_file = folder / "audit.json"
    audit = read_json(audit_file) if audit_file.exists() else None
    resources = [row for row in raw if row.get("kind") == "resources"]
    operations = [measure_request(row, name) for row in raw if row.get("kind") == "action"]
    finish = next((row for row in raw if row.get("kind") == "complete"), None)
    clock = next(row for row in raw if row.get("kind") == "clock")
    planned_seconds = scenario["seconds"] * scenario["time_scale"]
    completed = {row["owner"]: row for row in raw if row.get("kind") == "learner_finish"}
    last_user_second = max((row["t"] - clock["start"] for row in completed.values()),
                           default=cgroup[-1]["t"] - clock["start"])
    seconds = round((finish or cgroup[-1])["t"] - clock["start"], 2)
    if not finish or finish.get("early_stop") or scenario["scenario"] == "smoke":
        lesson_seconds = max(last_user_second, 0.001)
    else:
        lesson_seconds = max(planned_seconds, last_user_second)
    state = read_json(folder / "container-state.json")
    valid = tuple(config[k] for k in ("memory_max", "swap_max", "cpu_max")) == LIMITS
    counts = Counter(action["kind"] for row in operations for action in row["session_actions"]
                     if not action["result"].startswith("stale"))
    accepted = {owner: sum(action["kind"] == "answer" and action["result"] != "stale"
                           for row in operations if row["owner"] == owner
                           for action in row["session_actions"])
                for owner in {row["owner"] for row in operations}}
    audits = {r["owner"]: r["attempts"] for r in audit} if audit is not None else None
    missed = ({owner: [n, audits.get(owner)] for owner, n in accepted.items()
               if n != audits.get(owner, 0)} if audits is not None else None)
    by_phase = {stage: divide([row for row in operations if row["phase"] == stage])
                for stage in sorted({row["phase"] for row in operations})}
    deltas = delta(cgroup, "cpu_stat")
    user_actions = [row for row in operations if row["op"] not in NOT_USER_EXPECTED]
    peak = round(max(row["memory_peak"] for row in cgroup) / MIB, 2)
    phases = defaultdict(list)
    for row in cgroup:
        phases[row["phase"]].append(row["memory_current"] / MIB)
    cache = Counter(key for row in operations for key in row["png_cache_hits"])
    samples = [sample for row in operations for sample in row["renders"]]
    throttled = 100 * deltas["nr_throttled"] / max(1, deltas["nr_periods"])
    slow = sorted(operations, key=lambda row: row["latency_ms"] or 0, reverse=True)
    sign = {"learner_start": 1, "learner_return": 1, "learner_pause": -1, "learner_finish": -1}
    activity = [(row["t"], sign[row["kind"]]) for row in raw if row.get("kind") in sign]
    request_intervals = [
        edge for row in operations for edge in (
            (row["t"], 1), (row["t"] + row["webhook_ms"]/1000, -1),
        )
    ]
    timeline = time_series(cgroup, resources, operations, clock["start"], seconds)
    buckets = sorted(row["requests"]/10 for row in timeline if row["t"] < lesson_seconds)
    return {
        "profile": name, "scenario": scenario, "qualified": config["qualified"] and valid,
        "complete": finish is not None and audit is not None,
        "wall_seconds": seconds, "lesson_seconds": lesson_seconds,
        "startup_ms": next(row["elapsed_ms"] for row in raw if row.get("phase") == "startup"),
        "user_actions": len(user_actions), "load_rps": len(user_actions) / lesson_seconds,
        "active_users": occupancy(activity, clock["start"], clock["start"] + lesson_seconds),
        "max_outstanding": occupancy(request_intervals, 0, seconds)["max"],
        "rps_10s": {
            "p50": median(buckets), "p95": buckets[ceil(.95 * len(buckets)) - 1],
            "max": max(buckets),
        },
        "duration_model_s": scenario["seconds"], "memory_peak_mib": peak,
        "memory_headroom_mib": round(512-peak, 2), "memory_per_phase_mib": {
            key: {"median": round(median(values), 2), "max": round(max(values), 2)}
            for key, values in phases.items()},
        "peak_anon_mib": round(max(row["memory_stat"]["anon"] for row in cgroup) / MIB, 2),
        "cgroup_oom": delta(cgroup, "memory_events"), "cgroup_cpu": deltas,
        "cgroup_cpu_by_phase": cpu_by_phase(cgroup),
        "throttled_period_pct": round(throttled, 2),
        "container_running": state["Running"], "oom_killed": state["OOMKilled"],
        "startup_flags": read_json(folder / "engine.json"), "any_delay_ms": category(user_actions),
        "database_attempt_differences": missed,
        "solved": sum(row["solved"] for row in audit) if audit is not None else None,
        "checked_written_db": sum(row["grades"] for row in audit) if audit is not None else None,
        "uploaded_written_db": (sum(row["written_uploads"] for row in audit)
                              if audit is not None else None),
        "attempt_count": sum(audits.values()) if audits is not None else None,
        "session_actions": counts, "errors": finish["errors"] if finish else None,
        "learner_errors": [row for row in raw if row.get("kind") == "learner_error"],
        "learner_finished": len(completed), "early_stop": (finish or {}).get("early_stop", ""),
        "written_safety_deltas": {
            "gradings_in_db_minus_acknowledged": sum(r["grades"] for r in audit)
            - sum(r["grades_received"] for r in completed.values()),
            "uploads_in_db_minus_webhook_calls": sum(r["written_uploads"] for r in audit)
            - sum(r["op"] == "written_upload" and not r["failure"] for r in operations),
        } if audit is not None else None,
        "recovery": [row for row in raw if row.get("kind") == "recovery"],
        "loop_lag_ms": distribution(ms for row in resources for ms in row["loop_ms"]),
        "resource_probe_ms": distribution(row["probe_ms"] for row in resources),
        "queue_peak_sampled": max((row["queue"] for row in resources), default=0),
        "queue_ms": distribution(sample["queue_ms"] for sample in samples if "queue_ms" in sample),
        "render_ms": distribution(sample["render_ms"] for sample in samples
                                  if "render_ms" in sample),
        "new_png": sum(row["new_png"] for row in operations),
        "static_png": sum(row["static_png"] for row in operations),
        "file_id": sum(row["file_id"] for row in operations), "png_cache": cache,
        "max_png_cache_bytes": max((r["png_cache_bytes"] for r in resources), default=0),
        "max_decoded_cache_bytes": max((r.get("decoded_cache_bytes", 0) for r in resources),
                                       default=0),
        "worker_nice": sorted({row["worker_nice"] for row in operations
                               if row["worker_nice"] is not None}),
        "slow_examples": slow[:12],
        "timeline": timeline,
        "per_operation": divide(operations), "per_phase": by_phase,
        "task_fingerprints": {f"{r['owner']}:{r['step']}": r["task"].get("fingerprint")
                              for r in operations if r["task"].get("fingerprint")},
    }


def same_inputs(results):
    base = results.get("control", {}).get("task_fingerprints", {})
    pairs = {}
    for name in ("legacy", "pilot"):
        other = results.get(name, {}).get("task_fingerprints", {})
        common = set(base) & set(other)
        pairs[name] = {"paired": len(common), "identical": sum(base[k] == other[k] for k in common)}
    return pairs


def assert_smoke(results):
    for name in PROFILES:
        item = results[name]
        assert item["complete"], name
        assert item["learner_finished"] == item["scenario"]["config"]["students"], item
        assert not item["errors"], item["learner_errors"]
        assert item["solved"] and item["checked_written_db"] >= 1, (name, item["session_actions"])
        assert not item["database_attempt_differences"], item["database_attempt_differences"]
        assert "checkpoint" in item["per_operation"] and "next_task" in item["per_operation"], name
        assert "graph" in item["per_operation"] and "geometry" in item["per_operation"], name
        if name == "control":
            assert item["new_png"] == item["static_png"] == item["file_id"] == 0, name
        if name == "pilot":
            assert item["new_png"] and item["file_id"], name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--require-smoke", action="store_true")
    options = parser.parse_args()
    results = {}
    errors = {}
    for name in PROFILES:
        try:
            results[name] = profile(options.root / name, name)
        except (FileNotFoundError, StopIteration, KeyError) as error:
            errors[name] = str(error) or type(error).__name__
    combined = {"profiles": results, "pairing": same_inputs(results), "incomplete": errors}
    (options.root / "summary.json").write_text(json.dumps(combined, ensure_ascii=False, indent=2))
    if options.require_smoke:
        assert not errors, errors
        assert_smoke(results)
    elif errors:
        raise SystemExit(errors)


if __name__ == "__main__":
    main()
