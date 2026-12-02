"""Draw measurements grouped by scenario from a completed baseline artifact."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402
from summarize import measure_request, read_rows  # noqa: E402

COLORS = {"legacy": "#6454a8", "control": "#267a7b", "pilot": "#d56827"}
LABELS = {"legacy": "A · прежние карточки", "control": "B · текстовый интерфейс",
          "pilot": "C · послойный V3"}
VALUES = {"main_menu": "Главное меню", "ordinary_answer": "Обычный ответ",
          "next_task_combined": "Следующая задача", "progress_overview": "Общий прогресс",
          "checkpoint": "Итог пятёрки", "full_result": "Итог тренировки",
          "graph": "Графики", "geometry": "Чертежи", "written_check": "Письменная проверка"}


def decorate(axis, *, unit, lines=True):
    axis.set_ylabel(unit)
    axis.spines[["right", "top"]].set_visible(False)
    axis.grid(axis="y", alpha=.22)
    if lines:
        axis.legend(loc="upper right", ncol=3, fontsize=8)


def timeline(folder, profiles, title):
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(11, 8), layout="constrained")
    for key, data in profiles.items():
        series = data["timeline"]
        x = [r["t"] / 60 for r in series]
        for axis, field in zip(axes[:2], ("active", "requests"), strict=True):
            axis.plot(x, [r[field] for r in series], color=COLORS[key], label=LABELS[key], lw=1.5)
        for field, style, width in (("memory", "-", 1.5), ("anon", ":", .9)):
            axes[2].plot(x, [r[field] if r["memory"] else float("nan") for r in series],
                         color=COLORS[key], lw=width, ls=style)
    scenario = next(iter(profiles.values()))["scenario"]
    if scenario["config"]["teacher"] and scenario["time_scale"] == 1:
        minutes = scenario["seconds"] / 60
        windows = (
            (0, 95 / 60, "Вход", "#46a1aa"),
            (.44 * minutes, .56 * minutes, "Середина", "#46a1aa"),
            (minutes - .75, minutes, "Общий прогресс", "#c35b25"),
        )
        for left, right, label, color in windows:
            for axis in axes:
                axis.axvspan(left, right, color=color, alpha=.1, zorder=-1)
            axes[1].text((left + right) / 2, .92, label, transform=axes[1].get_xaxis_transform(),
                         clip_on=False, fontsize=8, ha="center",
                         bbox={"facecolor": "white", "edgecolor": "none", "alpha": .85})
    decorate(axes[0], unit="Активные ученики")
    decorate(axes[1], unit="Запросы за 10 секунд", lines=False)
    decorate(axes[2], unit="Память cgroup, МиБ", lines=False)
    axes[2].axhline(512, color="#363536", ls="--", lw=.9)
    axes[2].set_xlabel("Минуты с начала сценария")
    axes[2].set_ylim(bottom=0, top=540)
    fig.suptitle(
        f"Ученическая нагрузка · {title}\nПунктиром показана анонимная память", fontsize=14,
    )
    fig.savefig(folder / "timeline.png", dpi=140)
    plt.close(fig)


def latencies(folder, profiles, title):
    fig, axis = plt.subplots(figsize=(11, 6), layout="constrained")
    categories = [key for key in VALUES if any(
        item["per_operation"].get(key, {}).get("delivery_ms") for item in profiles.values()
    )]
    for column, (key, profile) in enumerate(profiles.items()):
        for i, op in enumerate(categories):
            data = profile["per_operation"].get(op, {}).get("delivery_ms")
            if not data:
                continue
            y = i + (column - 1) * .22
            p50, p95 = (data[q] / 1000 for q in ("p50", "p95"))
            axis.plot([p50, p95], [y, y], "o-", color=COLORS[key], ms=3,
                      label=LABELS[key] if i == 0 else None)
    axis.axvline(2, color="#ababab", lw=.9)
    axis.axvline(5, color="#737373", lw=.9, ls="--")
    axis.set_yticks(range(len(categories)), [VALUES[name] for name in categories])
    axis.invert_yaxis()
    axis.set_xlabel("Секунды от действия до передачи ответа Telegram-транспорту")
    axis.legend(loc="lower right")
    axis.spines[["right", "top"]].set_visible(False)
    axis.set_title(f"Задержки p50–p95 · {title}")
    fig.savefig(folder / "latencies.png", dpi=140)
    plt.close(fig)


def latency_distribution(folder, profiles, title):
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), layout="constrained")
    cohorts = (
        ("Обычный ответ", {"answer_correct", "answer_wrong"}),
        ("Следующая задача", {"next_task", "continue_training"}),
        ("Общий прогресс", {"progress_overview"}),
    )
    for key in profiles:
        rows = [measure_request(row, key)
                for row in read_rows(folder / key / "requests.jsonl")
                if row.get("kind") == "action"]
        for axis, (_, names) in zip(axes, cohorts, strict=True):
            elapsed = sorted(max(.001, row["latency_ms"]/1000) for row in rows
                             if row["op"] in names and row["latency_ms"] is not None)
            if elapsed:
                cumulative = [100 * rank / len(elapsed) for rank in range(1, len(elapsed) + 1)]
                axis.step(elapsed, cumulative, where="post", label=LABELS[key], color=COLORS[key])
    for axis, (label, _) in zip(axes, cohorts, strict=True):
        axis.set_xscale("log")
        for timeout in (2, 5, 10):
            axis.axvline(timeout, color="#aaa", ls=":", lw=.9)
        axis.set_title(label)
        axis.set_xlabel("Секунды до ответа")
        axis.spines[["right", "top"]].set_visible(False)
    axes[0].set_ylabel("Доля ответов быстрее, %")
    axes[0].legend(fontsize=7, loc="lower right")
    fig.suptitle(f"Распределения задержек · {title}", fontsize=14)
    fig.savefig(folder / "distribution.png", dpi=140)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    profiles = json.loads((args.root / "summary.json").read_text())["profiles"]
    if not profiles:
        return
    name = next(iter(profiles.values()))["scenario"]["scenario"]
    timeline(args.root, profiles, name)
    latencies(args.root, profiles, name)
    latency_distribution(args.root, profiles, name)


if __name__ == "__main__":
    main()
