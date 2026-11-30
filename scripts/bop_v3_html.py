"""Prepare local HTML from existing learner-card contracts and publish the pilot gallery."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from base64 import b64encode
from dataclasses import replace
from html import escape
from io import BytesIO
from pathlib import Path
from uuid import uuid5

import bop_v3_pilot as pilot
from PIL import Image, ImageDraw, ImageFont

ROOT = pilot.ROOT
SOURCE = ROOT / "experiments/bop-v3-html"
INPUT = ROOT / ".tmp/bop-v3-html"
OUT = ROOT / "reports/bop-v3-html"
REFERENCE = ROOT / "docs/design/bop-character/references/cards/04-v3-arc-selected.png"
sys.path.insert(0, str(SOURCE))

import components as ui  # noqa: E402

from app.adaptive.planner import SelectionReason  # noqa: E402
from app.bot import progress  # noqa: E402
from app.bot.bop_voice import voice_candidates  # noqa: E402
from app.bot.result_cards import result_card  # noqa: E402

NAMES = {
    "catalogue": "Каталог №1–19", "catalogue-left": "Каталог с Бопом слева",
    "progress": "Прогресс №18", "progress-comment": "Прогресс с комментарием у типа",
    "progress-empty": "Прогресс без статистики", "progress-dense": "Плотный отчёт †",
    "result-perfect": "Идеальный итог", "result-mixed": "Смешанный итог",
    "result-hard": "Трудный итог", "result-lower": "Трудный итог, Боп у рекомендации",
    "result-zero": "Ни одного верного решения", "result-empty": "Итог без ответов",
    "result-long": "Длинная реплика и тема †",
    "type-oswald": "Oswald + Onest", "type-onest": "Onest", "type-golos": "Golos Text",
}


def render_progress(card, snapshot, number=18):
    rows = progress._visible_families(snapshot, number)
    values = snapshot["numbers"].get(number, {})
    gaps = tuple(snapshot.get(key, 0) for key in ("open_gaps", "in_practice", "closed_gaps"))
    return ui.progress_card(card, values, rows, gaps)


async def inputs() -> tuple[dict, dict]:
    scenes = await pilot.scenes()
    catalogue, number_keys = scenes["N"]
    progress_view, progress_keys = scenes["P"]
    perfect, perfect_keys = scenes["R"]
    hard, hard_keys = scenes["H"]
    n1, n2 = pilot.variants("N", catalogue)
    p1, p2 = pilot.variants("P", progress_view)
    r1, _ = pilot.variants("R", perfect)
    h1, h2 = pilot.variants("H", hard)
    snapshot = pilot.progress_snapshot()
    empty = {"numbers": {}, "families": []}
    empty_view = replace(progress._number_card(empty, 18), v3=True, pose="tablet-focused")
    dense = {
        "numbers": {18: {"answered_tasks": 218, "correct": 130, "issued": 240, "skipped": 22,
                         "first_correct": 97, "second_correct": 27, "unknown_correct_attempt": 6,
                         "unassisted_correct": 92, "assisted_correct": 34, "unknown_assistance": 4,
                         "hints_used": 43, "solutions_viewed": 8}},
        "families": [*snapshot["families"], {
            "number": 18, "name": "Площадь многоугольника, заданного координатами вершин",
            "family_id": "preview-4", "diagnosis_key": "confirmed",
            "diagnosis": "Закреплён", "correct": 121, "answered_tasks": 203,
        }],
        "open_gaps": 1, "in_practice": 2, "closed_gaps": 1,
    }
    dense_view = replace(progress._number_card(dense, 18), v3=True, pose="tablet-focused")
    mixed, mixed_keys, _ = await pilot.gallery.handler_result(
        issued=5, solved=3, independent=2, hinted=1, skipped=1,
        wrong_positions=(2,), session=uuid5(pilot.gallery.SESSION, "v3-html-mixed"),
        strategy="number", number=18,
        deltas=[pilot.practice_change("OGE18-F001", 1, position=3)],
        recommendation=SelectionReason(0, "OGE18-F001", 18, "повторить тип", 1),
    )
    mixed = replace(mixed, v3=True)
    mixed = replace(mixed, voice=next(
        item for item in voice_candidates(mixed)
        if item.id == "BOP-026" and item.asset == "thinking"
    ))
    zero, zero_keys, _ = await pilot.gallery.handler_result(
        issued=5, solved=0, independent=0, skipped=5,
        session=uuid5(pilot.gallery.SESSION, "v3-html-zero"), strategy="number", number=18,
    )
    zero = replace(zero, v3=True, pose="tablet-focused")
    no_result = replace(result_card(zero.title, 0, 0, 0, 0, subtitle=zero.subtitle),
                        v3=True, pose="tablet-focused")
    long = replace(
        h1, subtitle="№18 · Сравнение углов многоугольников с дополнительными построениями",
        voice=replace(h1.voice, text="Сегодня было тяжеловато. Начнём со знакомого типа и "
                                     "разберёмся, на каком шаге возникло затруднение."),
    )
    hard_markup = ui.result_card(h1)
    content = {
        "catalogue": ui.catalogue(n1), "catalogue-left": ui.catalogue(n2),
        "progress": render_progress(p1, snapshot),
        "progress-comment": render_progress(p2, snapshot),
        "progress-empty": render_progress(empty_view, empty),
        "progress-dense": render_progress(dense_view, dense),
        "result-perfect": ui.result_card(r1), "result-mixed": ui.result_card(mixed),
        "result-hard": hard_markup, "result-lower": ui.result_card(h2),
        "result-zero": ui.result_card(zero), "result-empty": ui.result_card(no_result),
        "result-long": ui.result_card(long), "type-oswald": hard_markup,
        "type-onest": hard_markup, "type-golos": hard_markup,
    }
    key_map = {
        **dict.fromkeys(("catalogue", "catalogue-left"), number_keys),
        **dict.fromkeys(("progress", "progress-comment", "progress-empty", "progress-dense"),
                        progress_keys),
        **dict.fromkeys(("result-perfect",), perfect_keys),
        **dict.fromkeys(("result-hard", "result-lower", "result-long"), hard_keys),
        **dict.fromkeys(("result-zero", "result-empty"), zero_keys),
        "result-mixed": mixed_keys,
    }
    keyboards = {name: pilot.gallery.labels(keyboard) for name, keyboard in key_map.items()}
    return content, keyboards


def preview(source: Path | Image.Image, width: int = 480) -> str:
    if isinstance(source, Path):
        with Image.open(source) as image:
            return preview(image, width)
    scaled = source.resize((width, round(source.height * width / source.width)),
                           Image.Resampling.LANCZOS)
    buffer = BytesIO()
    scaled.convert("RGB").save(buffer, "WEBP", quality=89)
    return f"data:image/webp;base64,{b64encode(buffer.getvalue()).decode('ascii')}"


def gallery_sources() -> list:
    old = ROOT / "reports/bop-v3-pilot"
    catalogue = ROOT / "app/bot/visual_assets/static/v3/numbers-6a1e1c385f24698a560b.png"
    return [
        ("catalogue", catalogue, (514, 78, 992, 1010)),
        ("progress", old / "P1.png", (8, 78, 508, 1010)),
        ("result-hard", old / "H1.png", (999, 78, 1527, 1010)),
    ]


def contact(filename: str, rows: list[list[tuple[str, Image.Image]]]) -> None:
    scaled = [
        [(title, image.resize((346, round(image.height * 346 / image.width)),
                              Image.Resampling.LANCZOS).convert("RGB"))
         for title, image in row]
        for row in rows
    ]
    height = sum(52 + max(img.height for _, img in row) for row in scaled)
    result = Image.new("RGB", (1094, height), "#e8e9ed")
    draw = ImageDraw.Draw(result)
    font = ImageFont.truetype(SOURCE / "fonts/Onest.ttf", 17)
    y = 0
    for row in scaled:
        for index, (title, image) in enumerate(row):
            x = 14 + index * 360
            draw.text((x, y + 9), title, fill="#1b1b20", font=font)
            result.paste(image, (x, y + 34))
        y += 52 + max(img.height for _, img in row)
    result.save(OUT / filename, optimize=True)


def load_png(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGB")


def gallery(keyboards: dict) -> None:
    models = []
    for name, keyboard in keyboards.items():
        keys = "".join("<div>" + "".join(f"<span>{escape(label)}</span>" for label in row)
                       + "</div>" for row in keyboard)
        models.append(f'<figure data-scene="{name}"><figcaption>{NAMES[name]}</figcaption>'
                      f'<img alt="{NAMES[name]}" src="{preview(OUT / (name + ".png"))}">'
                      f'<div class="keyboard">{keys}</div></figure>')
    compare = []
    comparison_images = []
    with Image.open(REFERENCE) as reference:
        for name, old, crop in gallery_sources():
            cards = (reference.crop(crop), load_png(old), load_png(OUT / f"{name}.png"))
            images = [preview(image) for image in cards]
            comparison_images.append(list(zip(
                (f"{NAMES[name]} · V3", "Pillow", "HTML / Chromium"), cards, strict=True,
            )))
            items = "".join(
                f'<figure><figcaption>{label}</figcaption><img alt="{label}" src="{uri}"></figure>'
                for label, uri in zip(("Референс V3", "Pillow", "HTML / Chromium"),
                                      images, strict=True)
            )
            compare.append(f'<h3>{NAMES[name]}</h3><div class="grid compare">{items}</div>')
    type_cards = "".join(
        f'<figure><figcaption>{NAMES[name]}</figcaption>'
        f'<img alt="{NAMES[name]}" src="{preview(OUT / (name + ".png"))}"></figure>'
        for name in ("type-oswald", "type-onest", "type-golos")
    )
    html = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Боп V3 · HTML → PNG</title><style>
*{box-sizing:border-box}body{margin:0;background:#e8e9ed;color:#1b1b20;font:16px/1.45 system-ui}
main{max-width:1120px;padding:24px 12px;margin:auto}h1,h2,h3,p{margin:0 0 12px}
section{padding:21px 0;border-top:1px solid #c8c8cf}h3{margin-top:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,346px),1fr));
gap:20px 14px;align-items:start}figure{margin:0 auto;width:min(100%,346px)}
figcaption{font-weight:650;margin-bottom:6px;min-height:1.6em}
img{display:block;width:100%;height:auto}.keyboard{padding:3px}
.keyboard div{display:flex;gap:4px;padding-top:4px}
.keyboard span{flex:1;min-width:0;background:#dadfe8;text-align:center;border-radius:6px;
padding:5px 2px;font-size:12px;overflow-wrap:anywhere}
</style><main><h1>Боп V3 · HTML → PNG</h1>
<p>Клавиатура показана отдельно. Это HTML-модель Telegram. † Синтетическая проверка вёрстки.</p>
<section><h2>Сравнение при одной ширине</h2>
<p>Референс задаёт визуальное направление. В двух реализациях ниже совпадают данные.</p>
""" + "".join(compare) + """</section>
<section><h2>Карточки и клавиатуры</h2><div class="grid models">
""" + "".join(models) + """</div></section><section><h2>Типографика</h2>
<div class="grid">""" + type_cards + "</div></section></main></html>\n"
    (OUT / "index.html").write_text(html, encoding="utf-8")
    contact("comparison.png", comparison_images)
    for filename, names in (
        ("three-cards.png", ("catalogue", "progress", "result-hard")),
        ("typography.png", ("type-oswald", "type-onest", "type-golos")),
    ):
        contact(filename, [[(NAMES[name], load_png(OUT / f"{name}.png")) for name in names]])


async def main(publish: bool) -> None:
    content, keyboards = await inputs()
    if publish:
        gallery(keyboards)
        return
    INPUT.mkdir(parents=True, exist_ok=True)
    for name, markup in content.items():
        profile = name.removeprefix("type-") if name.startswith("type-") else "oswald"
        (INPUT / f"{name}.html").write_text(ui.document(NAMES[name], markup, profile),
                                          encoding="utf-8")
    (INPUT / "keyboards.json").write_text(json.dumps(keyboards, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    print(f"{len(content)} HTML scenes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gallery", action="store_true")
    asyncio.run(main(parser.parse_args().gallery))
