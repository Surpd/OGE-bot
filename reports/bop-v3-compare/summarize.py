"""Summarize qualified Docker measurements and per-family PNG benchmarks."""

import argparse
import json
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from zipfile import ZipFile

MIB = 1024**2
WAVES = ("burst-3", "burst-5", "burst-10-only", "burst-10")
PERSONAL = ("cold", "sequential", *WAVES, "checkpoint", "result", "soak", "cold-after-idle")
HEALTH = ("mixed-graph", "mixed-written", "mixed-answer", "math-answer")


def distribution(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return dict(n=len(ordered), p50=round(median(ordered), 2),
                p95=round(ordered[ceil(.95 * len(ordered)) - 1], 2),
                max=round(ordered[-1], 2))


def samples(rows):
    return [sample for row in rows for sample in row.get("renders", [])]


def values(rows, key):
    return distribution([row[key] for row in rows if key in row])


def request_stats(rows):
    measured = [row for row in rows if "started" in row]
    renders = samples(rows)
    pngs = [sample for sample in renders if sample["outcome"] == "png"]
    uploads = sum(any(event["media"] == "upload" for event in row.get("events", []))
                  for row in rows)
    file_ids = sum(any(event["media"] == "file_id" for event in row.get("events", []))
                   for row in rows)
    text = sum(any(event["text"] for event in row.get("events", []))
               and not any(event["media"] for event in row.get("events", [])) for row in rows)
    batch_ms = None
    if measured:
        end = max(row["started"] + row["elapsed_ms"] / 1000 for row in measured)
        batch_ms = round((end - min(row["started"] for row in measured)) * 1000, 2)
    return dict(requests=len(rows), uploads=uploads, file_ids=file_ids, text_only=text,
                outcomes=Counter(sample["outcome"] for sample in renders),
                wall_ms=batch_ms, elapsed_ms=values(rows, "elapsed_ms"),
                render_ms=values(pngs, "render_ms"), queue_ms=values(pngs, "queue_ms"),
                render_cpu_ms=values(pngs, "cpu_ms"), png_bytes=values(pngs, "png_bytes"))


def counter_delta(first, last, name):
    return {key: value - first[name].get(key, 0) for key, value in last[name].items()}


def memory_stats(samples):
    if not samples:
        return None

    def phase_stats(rows):
        if not rows:
            return None
        current = [row["memory_current"] / MIB for row in rows]
        anonymous = [row["memory_stat"]["anon"] / MIB for row in rows]
        return dict(first_mib=round(current[0], 2), median_mib=round(median(current), 2),
                    last_mib=round(current[-1], 2), peak_sample_mib=round(max(current), 2),
                    first_anon_mib=round(anonymous[0], 2),
                    last_anon_mib=round(anonymous[-1], 2),
                    wall_s=round(rows[-1]["t"] - rows[0]["t"], 2),
                    cpu=counter_delta(rows[0], rows[-1], "cpu_stat"))

    first, last = samples[0], samples[-1]
    peak = max(row["memory_peak"] for row in samples) / MIB
    phases = {name: phase_stats([row for row in samples if row["phase"] == name])
              for name in ("idle-before", "soak", "idle-after", *WAVES)}
    return dict(peak_mib=round(peak, 2), headroom_mib=round(512 - peak, 2),
                wall_s=round(last["t"] - first["t"], 2),
                events=counter_delta(first, last, "memory_events"),
                cpu=counter_delta(first, last, "cpu_stat"), phases=phases)


def container(path):
    with ZipFile(path) as archive:
        def read(name):
            return archive.read(name).decode().strip() if name in archive.namelist() else ""

        def parse(name):
            return json.loads(read(name) or "{}")

        config = parse("cgroup-config.json")
        assert (config.get("memory_max"), config.get("swap_max"), config.get("cpu_max"),
                config.get("qualified")) == ("536870912", "0", "10000 100000", True), path
        entries = [json.loads(line) for line in read("requests.jsonl").splitlines()]
        memory = memory_stats([json.loads(line) for line in read("cgroup.jsonl").splitlines()])
        grouped = {phase: request_stats([row for row in entries if row["phase"] == phase])
                   for phase in (*PERSONAL, *HEALTH, "startup", "static", "cache", "png-cache",
                                 "disconnect", "disconnect-recovery", "timeout",
                                 "timeout-recovery")}
        health = values([row for row in entries if row["phase"] == "health"
                         and row["under"] in WAVES], "elapsed_ms")
        return dict(profile=read("profile.txt"), commit=read("commit.txt"),
                    complete=any(row["phase"] == "resources" for row in entries),
                    config=config, engine=parse("engine.json"), image=parse("image.json"),
                    container_state=parse("container-state.json"), memory=memory,
                    fresh=request_stats([row for row in entries if row["phase"] in PERSONAL]),
                    warm=request_stats([row for row in entries
                                        if row["phase"] in PERSONAL[1:-1]]),
                    phases=grouped, health_under_load_ms=health,
                    resources=[row for row in entries
                               if row["phase"] in ("resources", "soak-cache")])


def micro(path):
    data = json.loads(path.read_text())
    warm = [row for row in data["samples"] if row["phase"] == "warm"]
    assert data["dedicated_cgroup"] and data["cpu_max"] == "100000 100000", path
    assert len({row["png_sha256"] for row in warm}) == len(warm) == 50, path
    first = next(row for row in data["samples"] if row["phase"] == "first")
    return dict(engine=data["engine"], width=data["width"], family=first["family"],
                cold=first, warm={key: values(warm, key) for key in
                                  ("prepare_ms", "page_ms", "layout_ms", "raster_ms", "encode_ms",
                                   "capture_and_encode_ms", "render_ms", "cpu_ms", "png_bytes")
                                  if key in warm[0]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    option = parser.parse_args()
    raw = option.directory / "raw"
    print(json.dumps({
        "container": [container(path) for path in sorted(raw.glob("container-*.zip"))],
        "micro": [micro(path) for path in sorted(raw.glob("**/micro-*.json"))],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
