"""Render the score audit and mobile previews with the production V3 components."""

import json
from dataclasses import replace
from html import escape
from statistics import median, quantiles
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont

from app.bot.bop_v3.layout import render
from app.bot.bop_v3.scene import project
from app.bot.part2_progress import _written_number_card
from app.bot.progress import _number_card, render_progress
from app.bot.result_cards import practice_fallback, practice_page
from app.bot.visual_models import VisualPractice
from app.persistence.training_insights import summarize
from scripts.bop_semantic_gallery import DEST, write_mobile_panels

OUTPUT = DEST / "arc"
SCORES = (
    ("no-answers", 0, 0), ("zero-of-five", 0, 5), ("one-of-one", 1, 1),
    ("three-of-five", 3, 5), ("nine-of-ten", 9, 10), ("ten-of-twelve", 10, 12),
    ("nearly-full", 99, 100), ("full", 100, 100), ("three-digits", 999, 1200),
    ("long-counts", 28127, 37501), ("tiny-share", 1, 1200), ("half", 600, 1200),
    ("long-topic", 98, 103), ("bigint", 1000012223334445, 7200000000000000),
)


def insights(correct: int, answered: int) -> dict:
    if (correct, answered) == (10, 12):
        rows = []
        for i in range(10):
            attempts = ([{"attempt_no": 1, "is_correct": False}] if i >= 8 else []) + [{
                "attempt_no": 2 if i >= 8 else 1, "is_correct": True, "used_hint": i in {0, 1, 8},
            }]
            rows.append({"outcome": "solved", "attempt_records": attempts})
        rows.extend({"outcome": outcome} for outcome in (
            "failed", "failed", "skipped", "solution_viewed",
        ))
        data = summarize([dict(row, family_id="OGE10-F005-TREE", number=10) for row in rows])
        data["families"] = []  # Match the supplied report, which shows only the numerical summary.
        data["independent_count"] = 6
        return data
    data = summarize([])
    data["numbers"][10].update(
        issued=answered, answered_tasks=answered, correct=correct, first_correct=correct,
        unassisted_correct=correct,
    )
    if answered:
        data["independent_count"] = correct
    return data


def save(name, scene, text):
    (OUTPUT / f"{name}.png").write_bytes(render(scene))
    if text is not None:
        (OUTPUT / f"{name}.txt").write_text(text + "\n", encoding="utf-8")


def compare(width):
    names = ("composition-a", "composition-b", "composition-c")
    images = []
    for name in names:
        with Image.open(OUTPUT / f"{name}.png") as png:
            images.append(png.resize((width, round(png.height * width / png.width)),
                                     Image.Resampling.LANCZOS).convert("RGB"))
    height = max(image.height for image in images)
    sheet = Image.new("RGB", (3 * width + 40, height + 36), "#e8e9ed")
    draw = ImageDraw.Draw(sheet)
    face = ImageFont.truetype("DejaVuSans.ttf", 14)
    for index, (caption, png) in enumerate(zip((
        "A · Портрет справа", "B · Две колонки", "C · Крупная дуга",
    ), images, strict=True)):
        x = 10 + index * (width + 10)
        draw.text((x, 6), caption, font=face, fill="#24232a")
        sheet.paste(png, (x, 26))
    sheet.save(OUTPUT / f"compositions-{width}.png")


def benchmark(scenes):
    report = {}
    for name in ("ten-of-twelve", "long-counts", "no-answers", "long-transition"):
        scene = scenes[name]
        render(scene)
        times = []
        for _ in range(16):
            start = perf_counter()
            png = render(scene)
            times.append((perf_counter() - start) * 1000)
        report[name] = {"samples": 16, "bytes": len(png), "p50_ms": round(median(times), 1),
                        "p95_ms": round(quantiles(times, n=20, method="inclusive")[-1], 1)}
    (OUTPUT / "timing.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def gallery(names):
    articles = []
    for name in names:
        body = OUTPUT / f"{name}.txt"
        fallback = (f'<p><a href="{name}.txt">Текст</a></p>' if body.is_file() else "")
        articles.append(f'<article><h2>{escape(name)}</h2><a href="{name}.png">'
                        f'<img src="{name}.png" alt="{escape(name)}"></a>{fallback}</article>')
    (OUTPUT / "index.html").write_text(
        """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport"
content="width=device-width, initial-scale=1"><title>Проверка прогресса bop Math</title>
<style>body{background:#e8e9ed;color:#1b1b20;font:16px/1.45 system-ui;margin:16px}
main{max-width:1180px;margin:auto}.grid{display:grid;gap:12px;
grid-template-columns:repeat(auto-fit,minmax(min(100%,346px),1fr))}
article{background:white;padding:12px;border-radius:8px}img{display:block;width:min(346px,100%)}
h2{font-size:18px}</style><main><h1>Проверка прогресса bop Math</h1>
<p>Штатные PNG на контрольных данных. <a href="compositions-346.png">Колонки при 346 px</a></p>
<div class="grid">""" + "\n".join(articles) + "</div></main></html>\n",
        encoding="utf-8",
    )


def main():
    OUTPUT.mkdir(exist_ok=True)
    scenes = {}
    for name, correct, total in SCORES:
        data = insights(correct, total)
        card = _number_card(data, 10)
        fallback = render_progress(data, "number:10")
        if name == "long-topic":
            topic = "События на диаграмме Эйлера и вероятность объединения"
            fallback = fallback.replace(card.subtitle, topic, 1)
            card = replace(card, subtitle=topic, pose="tablet-focused")
        if name == "half":
            card = replace(card, pose="peek-right-down")
        if name == "ten-of-twelve":
            for variant in ("a", "b", "c"):
                save(f"composition-{variant}", project(card, progress_style=variant), fallback)
        scenes[name] = project(card)
        save(name, scenes[name], fallback)
    practice = VisualPractice("Равновозможные точки на диаграмме", 0, 3,
                              change="interrupted", status_override="Серия прервалась",
                              series=((2, 0, 2, 0),), interruptions=2)
    page = practice_page((practice,), 0, 0, 15, whole=True, topic="Смешанная тренировка")
    assert page is not None
    card, _ = page
    scenes["long-transition"] = project(card)
    save("long-transition", scenes["long-transition"], str(practice_fallback(card)))
    scenes["written-progress"] = project(_written_number_card(20, {
        "issued": 40000, "checked": 39000, "first_full": 28127, "first_graded": 37501,
        "first_points": 62154, "points": 64000, "zeros": 4000, "ones": 6000, "twos": 29000,
    }, ()))
    save("written-progress", scenes["written-progress"], None)
    names = list(scenes)
    for width in (316, 346, 386):
        compare(width)
        write_mobile_panels(names, f"scores-{width}", width=width, directory=OUTPUT)
        write_mobile_panels(
            ["progress-written", "reported", "checkpoint", "detail-many-eight-2",
             "previous-recommendation", "detail-reset-restored-1"],
            f"audit-{width}", width=width,
        )
    gallery(["before", "composition-a", "composition-b", "composition-c", *names])
    benchmark(scenes)


if __name__ == "__main__":
    main()
