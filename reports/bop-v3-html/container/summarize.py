"""Produce the report inputs from the unmodified GitHub Actions ZIP artifacts."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median
from zipfile import ZipFile

MIB = 1024**2
MAIN = ("cold", "sequential", "burst-3", "burst-5", "burst-10", "checkpoint", "result", "soak")


def quantiles(data):
    ordered = sorted(data)
    if not ordered:
        return None
    return {
        "n": len(ordered),
        "p50": round(median(ordered), 2),
        "p95": round(ordered[math.ceil(.95 * len(ordered)) - 1], 2),
        "max": round(ordered[-1], 2),
    }


def group_rows(rows, phase):
    group = [r for r in rows if r["phase"] == phase]
    renders = [sample for r in group for sample in r.get("renders", [])]
    png = [sample for sample in renders if sample["outcome"] == "png"]
    uploads = sum(any(event["media"] == "upload" for event in r.get("events", []))
                  for r in group)
    file_ids = sum(any(event["media"] == "file_id" for event in r.get("events", []))
                   for r in group)
    return {
        "requests": len(group),
        "uploads": uploads,
        "file_ids": file_ids,
        "outcomes": dict(Counter(r["outcome"] for r in renders)),
        "elapsed_ms": quantiles([r["elapsed_ms"] for r in group if "elapsed_ms" in r]),
        "render_ms": quantiles([r["render_ms"] for r in png]),
        "queue_ms": quantiles([r["queue_ms"] for r in png if "queue_ms" in r]),
        "png_bytes": quantiles([r["png_bytes"] for r in png]),
        "html_bytes": quantiles([r["html_bytes"] for r in png if "html_bytes" in r]),
    }


def memory_profile(samples):
    if not samples:
        return None
    first, last = samples[0], samples[-1]
    result = {
        "wall_s": round(last["t"] - first["t"], 2),
        "peak_mib": round(max(r["memory_peak"] for r in samples) / MIB, 2),
        "events": {key: last["memory_events"][key] - first["memory_events"][key]
                   for key in last["memory_events"]},
        "cpu": {key: last["cpu_stat"][key] - first["cpu_stat"].get(key, 0)
                for key in last["cpu_stat"]},
        "phases": {},
    }
    for phase in dict.fromkeys(r["phase"] for r in samples):
        runs = [r for r in samples if r["phase"] == phase]
        values = [r["memory_current"] / MIB for r in runs]
        result["phases"][phase] = {
            "first_mib": round(values[0], 2), "max_mib": round(max(values), 2),
            "last_mib": round(values[-1], 2), "median_mib": round(median(values), 2),
            "anon_at_max_mib": round(
                max(runs, key=lambda r: r["memory_current"])["memory_stat"]["anon"] / MIB, 2,
            ),
            "observed_s": round(runs[-1]["t"] - runs[0]["t"], 2),
        }
    return result


def summarize(archive):
    with ZipFile(archive) as zipfile:
        names = set(zipfile.namelist())

        def read(name):
            return zipfile.read(name).decode().strip() if name in names else ""

        requests = [json.loads(line) for line in read("requests.jsonl").splitlines()]
        samples = [json.loads(line) for line in read("cgroup.jsonl").splitlines()]
        config = json.loads(read("cgroup-config.json") or "{}")
        return {
            "profile": read("profile.txt") or archive.stem,
            "commit": read("commit.txt"),
            "cgroup": config,
            "image": json.loads(read("image.json") or "{}"),
            "container": json.loads(read("container-state.json") or "{}"),
            "complete": any(r["phase"] == "resources" for r in requests),
            "memory": memory_profile(samples),
            "requests": {
                phase: group_rows(requests, phase)
                for phase in dict.fromkeys(r["phase"] for r in requests if "elapsed_ms" in r)
            },
            "health_mixed_ms": quantiles([
                r["elapsed_ms"] for r in requests
                if r["phase"] == "health" and r["under"] == "burst-10"
            ]),
            "render_ms": quantiles([
                sample["render_ms"] for r in requests if r["phase"] in MAIN
                for sample in r.get("renders", []) if sample["outcome"] == "png"
            ]),
            "resources": [r for r in requests if r["phase"] in {"resources", "soak-cache"}],
            "first_assets": [
                sample["assets"] for r in requests if r["phase"] in {"cold", "sequential"}
                for sample in r.get("renders", []) if "assets" in sample
            ],
            "run_tail": read("run.log").splitlines()[-4:],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps([summarize(path) for path in args.artifacts], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
