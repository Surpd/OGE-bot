"""Draw measurements grouped by scenario from a completed baseline artifact."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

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
        for axis, field in zip(axes, ("active", "requests", "memory"), strict=True):
            axis.plot(x, [r[field] for r in series], color=COLORS[key], label=LABELS[key], lw=1.5)
        axes[2].plot(x, [r["anon"] for r in series], color=COLORS[key], lw=.9, ls=":")
    decorate(axes[0], unit="Активные ученики")
    decorate(axes[1], unit="Действия за 10 секунд", lines=False)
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


if __name__ == "__main__":
    main()
