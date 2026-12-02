"""Build the V3 comparison from the bot's builders, selector and PNG delivery path."""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict, replace
from html import escape
from io import BytesIO
from pathlib import Path
from uuid import uuid5

import bop_character_gallery as gallery
from aiogram.types import InlineKeyboardMarkup
from PIL import Image, ImageChops, ImageDraw, ImageFont

from app.adaptive.planner import SelectionReason
from app.bot import menu, progress, visual_delivery
from app.bot.bop_voice import voice_candidates
from app.bot.visual_cards import render_card, v3_composition
from app.bot.visual_models import VisualCard
from app.bot.visual_static import static_path
from app.config import Settings, test_settings

ROOT = gallery.ROOT
OUT = ROOT / "reports/bop-v3-pilot"
PAIR_NOTES = {
    "M": ("Меню с продолжением", "Справа в отдельной сцене или рядом с заголовком. "
          "Длинная реплика объясняет продолжение, короткая оставляет один вопрос."),
    "N": ("Каталог №1–19", "Справа Боп указывает на шапку, слева спокойно сопровождает её. "
          "Обе позы молчат. Порядок и полные названия тем совпадают."),
    "P": ("Прогресс №18", "Планшет у шкалы делает акцент на 9 из 15. "
          "Нижняя сцена связывает комментарий с конкретным типом, который стоит повторить."),
    "R": ("Идеальный полный итог", "Кулак у шкалы подчёркивает пять самостоятельных решений. "
          "Скрещённые руки ниже дают более спокойное одобрение после закрепления."),
    "H": ("Трудный полный итог", "Планшет у шкалы признаёт сложность, задумчивая поза ниже "
          "переводит внимание на следующий шаг. Пропуск показан отдельно от нерешённых."),
}
DATA_LABELS = {
    "M": "Доступно продолжение · `nav:resume`",
    "N": "№1–5 и полные темы №6–19",
    "P": "9/15 верно · 17 выдано · 2 пропуска · 3 типа",
    "R": "5/5 самостоятельно · 2 типа в закреплении",
    "H": "2/5 верно · 1 самостоятельное · 2 не решено · 1 пропуск",
}
COMPOSITIONS = {
    "invitation-below": "Сцена под заголовком справа",
    "invitation-split": "Персонаж справа в шапке",
    "index-right": "Указатель справа от заголовка",
    "index-left": "Компаньон слева от заголовка",
    "progress-score": "Анализатор рядом со шкалой",
    "progress-target": "Комментарий к типу внизу",
    "result-score": "Реакция рядом со шкалой",
    "result-follow-up": "Реакция ниже, рядом со следующим шагом",
}
PAIR_CHOICES = {
    "M": (("BOP-114", "peek-right-horizontal"), ("BOP-116", "coffee-left")),
    "N": (("", "point-left"), ("", "coffee-right")),
    "P": (("", "tablet-focused"), ("BOP-057", "thinking")),
    "R": (("BOP-001", "victory-fist"), ("BOP-007", "arms-crossed-confident")),
    "H": (("BOP-021", "tablet-focused"), ("BOP-022", "thinking")),
}


def progress_snapshot() -> dict:
    families = (
        ("Медиана к гипотенузе по клеткам", 2, 5, "gap", "Стоит повторить"),
        ("Площадь сложной фигуры на клетчатой сетке", 4, 6, "practice", "В работе"),
        ("Сравнение углов многоугольников с дополнительными построениями", 3, 4,
         "practice", "В работе"),
    )
    return {
        "numbers": {18: {"answered_tasks": 15, "correct": 9, "issued": 17, "skipped": 2,
                         "first_correct": 7, "second_correct": 2, "assisted_correct": 3,
                         "unassisted_correct": 6, "hints_used": 3, "solutions_viewed": 1}},
        "families": [
            dict(number=18, family_id=f"preview-{index}", name=label, correct=correct,
                 answered_tasks=answered, diagnosis_key=stage, diagnosis=diagnosis)
            for index, (label, correct, answered, stage, diagnosis) in enumerate(families, 1)
        ],
        "open_gaps": 1, "in_practice": 2, "closed_gaps": 0,
    }


def practice_change(family: str, count: int, *, position: int) -> dict:
    return {"skill": family, "position": position, "before_state": None,
            "after_state": json.dumps({"practice": count, "stage": "practice"})}


async def scenes() -> dict[str, tuple[VisualCard, InlineKeyboardMarkup]]:
    token = test_settings.set(Settings(_env_file=None, oge_adaptive_enabled=True))
    try:
        result = {
            "M": (menu.main_menu_card(has_session=True), menu.main_menu(has_session=True)),
            "N": menu.number_card(include_task7=True, include_task11=True, include_task13=True,
                                  v3=True),
            "P": (progress._number_card(progress_snapshot(), 18),
                  progress.progress_keyboard("number:18", number=18, family_total=3)),
        }
        perfect, markup, _ = await gallery.handler_result(
            issued=5, solved=5, independent=5, session=uuid5(gallery.SESSION, "v3-perfect"),
            strategy="number", number=8,
            deltas=[practice_change("OGE08-F001", 2, position=2),
                    practice_change("OGE08-F002", 1, position=4)],
        )
        result["R"] = (perfect, markup)
        hard, markup, _ = await gallery.handler_result(
            issued=5, solved=2, independent=1, skipped=1, hinted=1,
            wrong_positions=(1, 2), session=uuid5(gallery.SESSION, "v3-hard"),
            strategy="number", number=18,
            recommendation=SelectionReason(0, "OGE18-F001", 18, "повторить тип", 1),
        )
        result["H"] = (hard, markup)
        return {name: (replace(card, v3=True), markup) for name, (card, markup) in result.items()}
    finally:
        test_settings.reset(token)


def variants(pair: str, card: VisualCard) -> tuple[VisualCard, ...]:
    available = {(line.id, line.asset): line for line in voice_candidates(card)}
    return tuple(replace(card, voice=available[choice]) for choice in PAIR_CHOICES[pair])


def _path_for(name: str, card: VisualCard) -> Path:
    return static_path(card) if name[0] in {"M", "N"} else OUT / f"{name}.png"


def _relative(path: Path) -> str:
    return (path.name if path.parent == OUT else "../../" + path.relative_to(ROOT).as_posix())


def _gallery_html(items: list[dict]) -> str:
    pairs = []
    for pair, (title, comparison) in PAIR_NOTES.items():
        examples = []
        for item in items:
            if item["scene"][0] != pair:
                continue
            keyboard = "".join('<div class="row">' + "".join(
                f"<span>{escape(label)}</span>" for label in row
            ) + "</div>" for row in item["keyboard"])
            scene, path = item["scene"], escape(item["png"], quote=True)
            width, height = item["size"]
            priority = (' fetchpriority="high"' if scene == "M1" else
                        ' loading="lazy"' if scene[0] != "M" else "")
            examples.append(f'<figure><figcaption>{scene} · {item["layout"]}</figcaption>'
                            f'<a href="{path}"><img src="{path}" alt="{scene} · {title}" '
                            f'width="{width}" height="{height}"{priority}></a>'
                            f'<div class="keyboard" aria-label="Клавиатура Telegram">'
                            f'{keyboard}</div></figure>')
        pairs.append(f'<section id="{pair}"><h2>{title}</h2><p>{comparison}</p>'
                     f'<div class="pair">{"".join(examples)}</div></section>')
    return """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Боп V3 · сравнение карточек</title><style>
*{box-sizing:border-box}body{margin:0;background:#eceef2;color:#202126;font:16px/1.5 system-ui}
main{max-width:790px;margin:auto;padding:24px 12px}h1,h2,p{margin:0 0 10px}
section{margin-top:32px;border-top:1px solid #c5c7ce;padding-top:16px}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,346px),1fr));gap:18px}
figure{margin:0 auto;width:min(100%,346px)}figcaption{font-weight:700;margin:4px 4px 8px}
img{display:block;width:100%;height:auto}.keyboard{margin:4px}
.row{display:flex;gap:4px;margin:4px 0}
.row span{flex:1;min-width:0;background:#e1e7ee;border-radius:6px;padding:6px 2px;text-align:center;
font-size:12px;overflow-wrap:anywhere}</style><main><h1>Боп V3 · пять пар</h1>
<p>HTML-модель чата. Ширина медиа 346 px при окнах 390 px и 1366 px.
Клавиатура показана под PNG. Нажмите на карточку, чтобы открыть оригинал.</p>
""" + "\n".join(pairs) + "</main></html>\n"


def _contact_sheet(items: list[dict]) -> Image.Image:
    width, gap, heading = 400, 18, 36
    previews = []
    for item in items:
        with Image.open(OUT / item["png"]) as source:
            previews.append(source.resize((width, round(source.height * width / source.width)),
                                          Image.Resampling.LANCZOS))
    rows = list(zip(previews[::2], previews[1::2], strict=True))
    height = gap + sum(heading + gap + max(a.height, b.height) for a, b in rows)
    sheet = Image.new("RGB", (2 * width + 3 * gap, height), "#ECEEF2")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=24)
    y = gap
    for index, (left, right) in enumerate(rows):
        for column, preview in enumerate((left, right)):
            x = gap + column * (width + gap)
            draw.text((x + 8, y), items[index * 2 + column]["scene"], fill="#202126", font=font)
            sheet.paste(preview, (x, y + heading))
        y += heading + gap + max(left.height, right.height)
    return sheet


async def build(*, check: bool) -> None:
    if not check:
        OUT.mkdir(parents=True, exist_ok=True)
    items = []
    inputs = {}
    for pair, (card, markup) in (await scenes()).items():
        keyboard = gallery.labels(markup)
        inputs[pair] = {"data": asdict(card), "keyboard": keyboard,
                        "callbacks": gallery.actions(markup)}
        for index, display in enumerate(variants(pair, card), 1):
            name = f"{pair}{index}"
            path = _path_for(name, display)
            expected = render_card(display)
            if check:
                with Image.open(path) as saved, Image.open(BytesIO(expected)) as rendered:
                    if (saved.size != rendered.size
                            or ImageChops.difference(saved, rendered).getbbox()):
                        raise ValueError(f"{name}: raster differs from current renderer")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(expected)
            delivered = visual_delivery._card_png(display)
            if delivered != path.read_bytes():
                raise ValueError(f"{name}: delivery path did not use the expected PNG")
            assert display.voice is not None
            with Image.open(BytesIO(delivered)) as image:
                dimensions = image.size
            items.append({"scene": name, "png": _relative(path), "size": dimensions,
                          "mode": "prebuilt" if pair in {"M", "N"} else "dynamic",
                          "layout": COMPOSITIONS[v3_composition(display)],
                          "pose_status": "approved", "reaction": asdict(display.voice),
                          "pair": pair, "keyboard": keyboard})
    lines = ["# Боп V3 · первый пилот", "", "[HTML-галерея](index.html) · "
             "[Все пары одним PNG](pairs.png) · [Данные и клавиатуры](manifest.json)", "",
             "Меню и каталог собраны заранее. Прогресс и итоги отрисованы из синтетических "
             "данных через штатные построители. Все позы взяты из одобренной библиотеки. "
             "Сочетания и композиции ждут визуальной приёмки.", "",
             "| Сцена | Данные | Композиция | Поза | Реплика |", "| --- | --- | --- | --- | --- |"]
    for item in items:
        scene, png, reaction = item["scene"], item["png"], item["reaction"]
        phrase = f'{reaction["id"]} «{reaction["text"]}»' if reaction["id"] else "Молчание"
        lines.append(f'| [{scene}]({png}) | {DATA_LABELS[scene[0]]} | {item["layout"]} | '
                     f'`{reaction["asset"]}` | {phrase} |')
    lines += ["", "## Сравнение пар", ""]
    lines += [f"- **{pair}1 / {pair}2.** {note}" for pair, (_, note) in PAIR_NOTES.items()]
    lines += ["", "Галерея моделирует Telegram при одной ширине PNG 346 px на мобильном и Web. "
              "Все десять изображений загрузились в обоих размерах окна, клавиатуры расположены "
              "ниже изображений. [Замеры HTML-модели](browser-measurements.json). "
              "Проверка реальных клиентов остаётся отдельной.", "",
              "Из корня ветки запустите `python -X utf8 scripts/bop_v3_pilot.py`. "
              "Параметр `--check` проверяет сохранённые материалы.", ""]
    manifest = {"pairs": inputs, "scenes": [{key: value for key, value in item.items()
                                             if key != "keyboard"} for item in items]}
    files = {"README.md": "\n".join(lines), "index.html": _gallery_html(items),
             "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"}
    for name, content in files.items():
        path = OUT / name
        if check:
            if path.read_text(encoding="utf-8") != content:
                raise ValueError(f"{name}: stale gallery data")
        else:
            path.write_text(content, encoding="utf-8")
    sheet = _contact_sheet(items)
    if check:
        with Image.open(OUT / "pairs.png") as saved:
            if saved.size != sheet.size or ImageChops.difference(saved, sheet).getbbox():
                raise ValueError("Stale contact sheet")
    else:
        sheet.save(OUT / "pairs.png")
    print(f"{len(items)} V3 cards")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    asyncio.run(build(check=parser.parse_args().check))
