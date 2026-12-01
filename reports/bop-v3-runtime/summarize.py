"""Summarize the two full-backend profiles from a GitHub Actions artifact."""

import argparse
import json
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from zipfile import ZipFile

MIB = 1024**2
WAVES = ("burst-3", "burst-5", "burst-10-only", "burst-10", "burst-10-repeat-1",
         "burst-10-repeat-2", "burst-14")
LEARNING = ("mixed-graph", "mixed-written", "mixed-answer", "math-answer")


def stats(values):
    values = sorted(values)
    if not values:
        return None
    return dict(n=len(values), p50=round(median(values), 2),
                p95=round(values[ceil(.95 * len(values)) - 1], 2), max=round(values[-1], 2))


def request_metrics(rows, *, batch=False):
    renders = [sample for row in rows for sample in row.get("renders", [])]
    pngs = [sample for sample in renders if sample.get("outcome") == "png"]
    uploads = file_ids = texts = 0
    filenames = Counter()
    for row in rows:
        cards = [event for event in row.get("events", []) if event["media"]]
        uploads += any(event["media"] == "upload" for event in cards)
        file_ids += any(event["media"] == "file_id" for event in cards)
        texts += not cards and any(event["text"] for event in row.get("events", []))
        filenames.update(event["filename"] for event in cards if event["filename"])
    wall = None
    if batch and rows:
        end = max(row["started"] + row["elapsed_ms"] / 1000 for row in rows)
        wall = round(1000 * (end - min(row["started"] for row in rows)), 2)
    return dict(requests=len(rows), uploads=uploads, file_ids=file_ids, text_only=texts,
                filenames=filenames, wave_ms=wall, render_ms=stats(p["render_ms"] for p in pngs),
                queue_ms=stats(p["queue_ms"] for p in pngs if "queue_ms" in p),
                png_bytes=stats(p["png_bytes"] for p in pngs),
                elapsed_ms=stats(r["elapsed_ms"] for r in rows if "elapsed_ms" in r),
                outcomes=Counter(s.get("outcome", "unknown") for s in renders))


def counters(rows, field):
    return {key: value - rows[0][field].get(key, 0) for key, value in rows[-1][field].items()}


def memory(rows):
    return dict(peak_mib=round(max(row["memory_peak"] for row in rows) / MIB, 2),
                current_mib=stats(row["memory_current"] / MIB for row in rows),
                anon_start_mib=round(rows[0]["memory_stat"]["anon"]/MIB, 2),
                anon_end_mib=round(rows[-1]["memory_stat"]["anon"]/MIB, 2),
                duration_s=round(rows[-1]["t"] - rows[0]["t"], 2))


def phase_memory(samples, phase):
    rows = [row for row in samples if row["phase"] == phase]
    return memory(rows) if rows else None


def profile(source, role):
    def read(name):
        key = f"{role}/{name}"
        return source.read(key).decode() if key in source.namelist() else ""

    def jsonl(name):
        return [json.loads(line) for line in read(name).splitlines()]

    limits = json.loads(read("cgroup-config.json") or "{}")
    assert (limits.get("memory_max"), limits.get("swap_max"), limits.get("cpu_max"),
            limits.get("qualified")) == ("536870912", "0", "10000 100000", True)
    requests = jsonl("requests.jsonl")
    samples = jsonl("cgroup.jsonl")
    group = (*WAVES, *LEARNING, "startup", "cold", "static", "cache", "png-cache",
             "sequential", "checkpoint", "result", "soak", "render-error", "render-recovery",
             "stale-navigation", "overflow")
    return dict(
        config=limits,
        image=json.loads(read("image.json") or "{}"),
        state=json.loads(read("container-state.json") or "{}"),
        complete=any(row["phase"] == "resources" for row in requests),
        whole=memory(samples),
        headroom_mib=round(512 - memory(samples)["peak_mib"], 2),
        idle=phase_memory(samples, "idle-before"),
        idle_after=phase_memory(samples, "idle-after"),
        soak=phase_memory(samples, "soak"),
        cpu=counters(samples, "cpu_stat"),
        events=counters(samples, "memory_events"),
        render=request_metrics([row for row in requests
                                if row["phase"] in (*WAVES[:-1], "sequential", "soak")]),
        health_ms=stats(row["elapsed_ms"] for row in requests
                        if row["phase"] == "health" and row["under"] in WAVES),
        phases={p: request_metrics([r for r in requests if r["phase"] == p], batch=p in WAVES)
                for p in group},
        caches=[row for row in requests if row["phase"] in {"soak-cache", "resources"}],
        mixed_operations=[{key: row[key] for key in ("phase", "owner", "elapsed_ms")}
                          for row in requests if row["phase"] in LEARNING],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with ZipFile(args.archive) as source:
        payload = {"commit": source.read("commit.txt").decode().strip()}
        payload.update({role: profile(source, role) for role in ("control", "pilot")})
        print(json.dumps(payload, ensure_ascii=False, indent=2))
