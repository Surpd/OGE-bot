"""Measure the existing Pillow PNG cache on the N1/P1/H1 BOP V3 pilot fixtures."""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import os
import statistics
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import bop_v3_pilot as pilot

from app.bot.card_media import PngCache
from app.bot.visual_cards import render_card
from app.bot.visual_delivery import card_image_key

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/bop-v3-html/benchmark-pillow.json"


def summary(samples: list[float]) -> dict[str, object]:
    return {
        "samples": len(samples),
        "p50_ms": round(statistics.median(samples), 2),
        "max_ms": round(max(samples), 2),
    }


def cold_import_ms() -> float:
    code = (
        "import sys; sys.path.insert(0, 'scripts'); "
        "import bop_v3_pilot; import app.bot.card_media; "
        "import app.bot.visual_cards; import app.bot.visual_delivery"
    )
    started = time.perf_counter()
    subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=ROOT,
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return round((time.perf_counter() - started) * 1000, 2)


def current_process_rss() -> int | None:
    if os.name != "nt":
        return None

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    process = kernel32.GetCurrentProcess()
    ok = psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb)
    return int(counters.WorkingSetSize) if ok else None


async def monitor_rss(stop: asyncio.Event, samples: list[int]) -> None:
    while not stop.is_set():
        if (rss := current_process_rss()) is not None:
            samples.append(rss)
        await asyncio.sleep(0.025)


async def run(repeats: int) -> dict[str, object]:
    generated = await pilot.scenes()
    chosen = {
        "N1": pilot.variants("N", generated["N"][0])[0],
        "P1": pilot.variants("P", generated["P"][0])[0],
        "H1": pilot.variants("H", generated["H"][0])[0],
    }
    cache = PngCache()
    report: dict[str, object] = {
        "benchmark": "Direct Pillow renderer and existing app.bot.card_media.PngCache",
        "fixtures": list(chosen),
        "settings": {"repeats": repeats},
        "python_cold_start_and_import_prep_ms": cold_import_ms(),
        "scenarios": {},
    }
    stop_rss = asyncio.Event()
    rss_samples: list[int] = []
    rss_task = asyncio.create_task(monitor_rss(stop_rss, rss_samples))
    direct_first_ms: dict[str, float] = {}
    for name, card in chosen.items():
        started = time.perf_counter()
        png = await asyncio.to_thread(render_card, card)
        direct_first_ms[name] = round((time.perf_counter() - started) * 1000, 2)
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"{name}: Pillow did not return a PNG")
    cold: list[float] = []
    png_sizes: dict[str, int] = {}
    keys: dict[str, str] = {}
    for name, card in chosen.items():
        key = card_image_key(card)
        keys[name] = key
        started = time.perf_counter()
        png = await cache.get(key, lambda card=card: render_card(card))
        cold.append((time.perf_counter() - started) * 1000)
        png_sizes[name] = len(png)
    warm: list[float] = []
    for index in range(repeats):
        card = chosen[tuple(chosen)[index % len(chosen)]]
        started = time.perf_counter()
        await asyncio.to_thread(render_card, card)
        warm.append((time.perf_counter() - started) * 1000)
    concurrent: list[float] = []
    names = tuple(chosen)
    for batch in range(repeats):
        pair = [chosen[names[batch % len(names)]],
                chosen[names[(batch + 1) % len(names)]]]
        started = time.perf_counter()
        await asyncio.gather(*(asyncio.to_thread(render_card, card) for card in pair))
        concurrent.append((time.perf_counter() - started) * 1000)
    hits: list[float] = []
    for index in range(repeats):
        name = tuple(chosen)[index % len(chosen)]
        started = time.perf_counter()
        await cache.get(keys[name], lambda: (_ for _ in ()).throw(
            AssertionError("cache hit unexpectedly invoked renderer")))
        hits.append((time.perf_counter() - started) * 1000)
    report["scenarios"] = {
        "pillow_direct_first_render_per_fixture": direct_first_ms,
        "pillow_direct_warm_sequential": summary(warm),
        "pillow_direct_concurrent_batch_of_two": summary(concurrent),
        "pillow_first_render_and_cache_fill": summary(cold),
        "existing_png_cache_hit": summary(hits),
    }
    report["png_bytes"] = png_sizes
    report["cache_state"] = {"entries": len(cache._ready), "bytes": cache._bytes}
    stop_rss.set()
    await rss_task
    report["process_rss"] = {
        "sampling_interval_ms": 25,
        "peak_working_set_bytes": max(rss_samples, default=None),
        "samples": len(rss_samples),
        "method": "Windows GetProcessMemoryInfo for the Python process. Concurrency uses threads.",
    }
    report["limitations"] = [
        "Synthetic pilot card objects; no Telegram upload or network timing.",
        "Direct Pillow rendering includes local font/artwork state.",
        "This script measures in-process PngCache hits, not Telegram file_id reuse.",
        "RSS is the benchmark Python process, not a sum including the cold-import subprocess.",
    ]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=15)
    options = parser.parse_args()
    if options.repeats < 1:
        parser.error("--repeats must be positive")
    result = asyncio.run(run(options.repeats))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
