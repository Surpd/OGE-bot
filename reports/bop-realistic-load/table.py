"""Export the principal capacity table from archived per-scenario summaries."""

import argparse
import csv
import json
from pathlib import Path

MODES = {"legacy": "A", "control": "B", "pilot": "C"}
ORDER = ("individual", "group", "class15", "class30", "public", "limit50", "written",
         "collision", "collision_png")
HEADER = {
    "scenario": "Сценарий", "repeat": "Повтор", "profile": "Профиль",
    "students": "Учеников", "minutes": "Минут", "solved": "Решено",
    "operations": "Действий", "rps": "Действий/с", "peak_10s_rps": "Пик за 10 с, действий/с",
    "new_png": "Новых PNG", "reused": "Повторных PNG", "ready": "Пакетных PNG",
    "answer_s": "Ответ p95, с", "next_s": "Следующая p95, с", "progress_s": "Прогресс p95, с",
    "over_5": ">5 с", "over_10": ">10 с", "peak_mib": "Пик МиБ", "errors": "Ошибки",
    "fallback": "Текстовых fallback", "missing_replies": "Без ответа",
}


def p95(summary, name):
    info = summary["per_operation"].get(name, {}).get("delivery_ms")
    return round(info["p95"] / 1000, 3) if info else None


def records(folder):
    for path in sorted(folder.glob("*/summary.json"), key=lambda path: (
        ORDER.index(path.parent.name.rpartition("-")[0]), path.parent.name,
    )):
        data = json.loads(path.read_text())
        for profile in data["profiles"].values():
            if not profile["qualified"] or profile["scenario"]["time_scale"] != 1:
                continue
            delays = profile["any_delay_ms"]["delivery_ms"]
            delays = delays["over_seconds"] if delays else {"5": 0, "10": 0}
            actions = profile["any_delay_ms"]
            yield {
                "scenario": profile["scenario"]["scenario"],
                "repeat": path.parent.name.rpartition("-")[2],
                "profile": MODES[profile["profile"]],
                "students": profile["scenario"]["config"]["students"],
                "minutes": round(profile["lesson_seconds"] / 60, 2),
                "solved": profile["solved"], "operations": profile["user_actions"],
                "rps": round(profile["load_rps"], 2), "peak_10s_rps": profile["rps_10s"]["max"],
                "new_png": profile["new_png"], "ready": profile["static_png"],
                "reused": profile["file_id"] + sum(profile["png_cache"].values()),
                "answer_s": p95(profile, "ordinary_answer"),
                "next_s": p95(profile, "next_task_combined"),
                "progress_s": p95(profile, "progress_overview"),
                "over_5": delays["5"], "over_10": delays["10"],
                "peak_mib": profile["memory_peak_mib"], "errors": profile["errors"],
                "fallback": actions["fallback"], "missing_replies": actions["missing_reply"],
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory containing per-scenario result folders")
    parser.add_argument("--csv", type=Path)
    options = parser.parse_args()
    rows = list(records(options.root))
    if options.csv:
        with options.csv.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=HEADER)
            writer.writeheader()
            writer.writerows(rows)
    keys = list(HEADER)
    print("| " + " | ".join(HEADER.values()) + " |")
    print("| " + " | ".join("---" if i < 3 else "---:" for i in range(len(keys))) + " |")
    for row in rows:
        print("| " + " | ".join(str(row[key]) if row[key] is not None else "—" for key in keys)
              + " |")


if __name__ == "__main__":
    main()
