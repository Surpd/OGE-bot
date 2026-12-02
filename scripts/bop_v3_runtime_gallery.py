"""Publish real application PNGs, route evidence and a local Telegram viewport model."""

import argparse
import asyncio
import json
import sys
from base64 import b64encode
from dataclasses import replace
from datetime import UTC, datetime
from html import escape
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aiogram.types import InlineKeyboardMarkup  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from app.adaptive.planner import SelectionReason  # noqa: E402
from app.bot import (  # noqa: E402
    adaptive,
    error_replay,
    menu,
    part2,
    part2_progress,
    progress,
    progress_image,
)
from app.bot.bop_v3.layout import render  # noqa: E402
from app.bot.bop_v3.scene import project  # noqa: E402
from app.bot.bop_v3.tokens import ASSETS  # noqa: E402
from app.bot.bop_voice import restore_voice  # noqa: E402
from app.bot.visual_models import VisualCard, VisualEntry  # noqa: E402
from app.config import Settings, test_settings  # noqa: E402
from scripts.bop_v3_pilot import gallery as pilot_source  # noqa: E402
from scripts.bop_v3_pilot import progress_snapshot, scenes, variants  # noqa: E402

OUT = Path("reports/bop-v3-runtime")
CAPTURE_LABELS = {
    "welcome": "Приветствие", "main-menu": "Главное меню", "trainings": "Выбор тренировок",
    "adaptive-number-picker": "Каталог №1–19", "adaptive-written-picker": "Каталог №20–25",
    "story-linked": "Практические сюжеты", "progress-overview-empty": "Общий прогресс · пусто",
    "progress-number-picker": "Указатель прогресса", "progress-empty": "Прогресс №18 · пусто",
    "history": "История · пусто", "errors": "Ошибки · пусто", "picker-plain": "Каталог типов",
    "written-progress": "Письменный прогресс · пусто",
    "written-works": "Письменные работы · пусто", "checkpoint-dispatch": "Итог пятёрки",
    "final-dispatch": "Тренировка с пропусками", "early-dispatch": "Досрочный итог",
    "settings": "Настройки", "written-catalogue": "Письменный номер · типы",
    "welcome-resume": "Приветствие · есть сохранённая тренировка",
    "story-unfinished-empty": "Незавершённые сюжеты · пусто",
    "story-unfinished": "Незавершённые сюжеты · есть сохранённый",
    "story-resume-choice": "Сохранённый сюжет · продолжить или начать заново",
}


def keyboard(markup: InlineKeyboardMarkup) -> list[list[str]]:
    return [[button.text for button in row] for row in markup.inline_keyboard]


def grid_inputs():
    def case(numbers, written=None):
        data = {"total": {
            "correct": sum(row["correct"] for row in numbers.values()),
            "answered_tasks": sum(row["answered_tasks"] for row in numbers.values()),
            "skipped": int(bool(numbers)),
        }, "numbers": numbers}
        if written is not None:
            data["written"] = written
        return data

    sparse = {
        6: {"correct": 5, "answered_tasks": 6}, 18: {"correct": 1, "answered_tasks": 3},
    }
    varied = {**sparse, 8: {"correct": 10, "answered_tasks": 12},
              11: {"correct": 0, "answered_tasks": 7}, 17: {"correct": 2, "answered_tasks": 8}}
    dense = {i: {"correct": i, "answered_tasks": i + 6} for i in range(1, 20)}
    written = {
        20: {"first_full": 5, "first_graded": 6, "first_points": 11},
        21: {"first_full": 1, "first_graded": 4, "first_points": 4},
        24: {"first_full": 0, "first_graded": 3, "first_points": 1},
    }
    return (
        ("empty", "Пустая статистика", case({})),
        ("sparse", "Несколько начатых номеров", case(sparse)),
        ("varied", "Разная успешность", case(varied)),
        ("dense", "Все номера первой части", case(dense)),
        ("written", "Письменная часть", case(dense, written)),
    )


def image_uri(path: Path) -> str:
    with Image.open(path) as source:
        target = source.convert("RGB")
        target.thumbnail((430, 1800), Image.Resampling.LANCZOS)
    output = BytesIO()
    target.save(output, format="WEBP", lossless=True, method=4)
    return "data:image/webp;base64," + b64encode(output.getvalue()).decode()


def add(records, key, label, data, controls, *, method="scene_fixture", caption=""):
    path = OUT / "png" / f"{key}.png"
    path.write_bytes(data)
    with Image.open(path) as image:
        if image.width != 1000:
            raise ValueError(f"{key} does not use 1000 px")
        image.verify()
    records.append({
        "key": key, "title": label, "png": str(path.relative_to(OUT)), "source": method,
        "keyboard": controls, "caption": caption,
    })


def add_card(records, key, title, scene, markup):
    add(records, key, title, render(scene), keyboard(markup))


def gallery(records, *, progress_only=False):
    sections = []
    options = []
    selected = None
    styles = {"bars": "Пять столбцов со шкалами", "marks": "Компактные статусы",
              "map": "Карта с Бопом у рекомендации"}
    for record in records:
        key = record["key"]
        slug = key.rpartition("-")[0] if progress_only else key
        if slug != selected:
            if selected:
                sections.append("</section>")
            options.append(
                f'<option value="{slug}">{escape(record.get("group", record["title"]))}</option>'
            )
            sections.append(f'<section id="{slug}" hidden>')
            selected = slug
        media = image_uri(OUT / record["png"])
        buttons = "".join(
            '<div class="row">' + "".join(f"<span>{escape(cell)}</span>" for cell in row) + "</div>"
            for row in record["keyboard"]
        )
        title = styles[key.rpartition("-")[2]] if progress_only else record["title"]
        caption = f'<p class="caption">{escape(record["caption"])}</p>' if record["caption"] else ""
        sections.append(
            f'<figure><figcaption>{escape(title)}</figcaption>'
            f'<div class="window"><div class="top">bop Math</div><div class="chat">'
            f'<img src="{media}" alt="{escape(title)}">{caption}'
            f'<div class="controls">{buttons}</div>'
            '</div><div class="input">Сообщение</div></div></figure>'
        )
    sections.append("</section>")
    return (
        '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>bop Math V3</title><style>'
        '*{box-sizing:border-box}body{margin:0;background:#f0efec;color:#1b1b20;'
        'font:15px system-ui}main{padding:18px}h1{font-size:22px;margin:0 0 10px}'
        'select{font:inherit;margin:0 14px 12px 0;padding:5px;max-width:100%}'
        'section:not([hidden]){display:flex;gap:16px;overflow-x:auto;align-items:flex-start}'
        'figure{margin:0}figcaption{padding:4px 0 10px;font-weight:650}'
        '.window{width:var(--screen,390px);background:#dce7e2;border:1px solid #9aaca3;'
        'border-radius:11px;overflow:hidden}'
        '.chat{height:min(68vh,680px);overflow:auto;padding:12px 0 22px;scrollbar-width:none}'
        '.top,.input{padding:12px 18px;background:#fff}'
        '.input{color:#56555f}.chat img,.controls,.caption{width:calc(var(--screen,390px) - 44px);'
        'max-width:440px;margin:auto;display:block}'
        '.caption{background:#fffefa;padding:9px;white-space:pre-line}'
        '.row{display:flex;gap:4px;margin-top:4px}.row span{background:#fbfaf6;'
        'text-align:center;flex:1;padding:8px 3px;border-radius:4px;'
        'font-size:12px;overflow-wrap:anywhere}'
        '</style><main><h1>bop Math V3</h1>'
        f'<label>Сцена <select id="scene">{"".join(options)}</select></label>'
        '<label>Ширина окна <select id="viewport"><option>360</option><option selected>390</option>'
        '<option>430</option><option value="1366">Настольная · 1366</option>'
        f'</select></label>{"".join(sections)}</main>'
        '<script>const s=document.querySelector("#scene"),v=document.querySelector("#viewport");'
        'function show(){for(const section of document.querySelectorAll("section"))'
        'section.hidden=section.id!==s.value;'
        'document.body.style.setProperty("--screen",v.value+"px");'
        'history.replaceState(null,"","#"+s.value)}'
        'if(document.getElementById(location.hash.slice(1)))s.value=location.hash.slice(1);'
        'const w=new URLSearchParams(location.search).get("width");'
        'if([...v.options].some(o=>o.value===w))v.value=w;'
        's.addEventListener("change",show);v.addEventListener("change",show);show()</script></html>'
    )


def comparisons(records):
    for index in range(0, len(records), 3):
        case = records[index:index + 3]
        pics = []
        for record in case:
            with Image.open(OUT / record["png"]) as source:
                pics.append(source.convert("RGB").resize(
                    (346, round(source.height * 346 / source.width)), Image.Resampling.LANCZOS,
                ))
        sheet = Image.new("RGB", (1078, max(p.height for p in pics) + 52), "#e8e9ed")
        draw = ImageDraw.Draw(sheet)
        face = ImageFont.truetype(ASSETS / "fonts" / "Onest.ttf", 16)
        for i, (pic, record) in enumerate(zip(pics, case, strict=True)):
            x = 10 + i * 356
            draw.text((x, 12), record["title"], font=face, fill="#1b1b20")
            sheet.paste(pic, (x, 39))
        sheet.save(OUT / f'{case[0]["key"].removesuffix("-bars")}.webp', lossless=True, method=4)


async def main(capture: Path):
    records, grids = [], []
    (OUT / "png").mkdir(parents=True, exist_ok=True)
    evidence = json.loads((capture / "dispatcher.json").read_text())
    for key, proof in evidence.items():
        add(records, key, CAPTURE_LABELS.get(key, key), (capture / f"{key}.png").read_bytes(),
            proof["keyboard"], method="aiogram+Bot API", caption=proof["caption"])
    token = test_settings.set(Settings(_env_file=None, oge_part2_enabled=True,
                                       oge_adaptive_enabled=True))
    try:
        labels = {"M": "Меню с незавершённой тренировкой", "N": "Каталог",
                  "P": "Прогресс №18", "R": "Идеальный результат", "H": "Трудный результат"}
        for label, (card, markup) in (await scenes()).items():
            for n, variant in enumerate(variants(label, card), 1):
                add_card(records, f"scene-{label.lower()}-{n}", f"{labels[label]} · {n}",
                         project(variant), markup)
        for key, title, data in grid_inputs():
            card = progress_image.overview_card(data)
            markup = progress_image.progress_image_keyboard(data)
            for style in ("bars", "marks", "map"):
                label = {"bars": "Пять столбцов со шкалами", "marks": "Компактные статусы",
                         "map": "Карта с Бопом у рекомендации"}[style]
                add_card(grids, f"overview-{key}-{style}", label,
                         project(card, grid_style=style), markup)
                grids[-1]["group"] = title
            records.append({**grids[-3], "title": f"Общий прогресс · {title}"})
        names = (
            "Медиана к гипотенузе по клеткам", "Сравнение углов с дополнительными построениями",
            "Площадь многоугольника, заданного координатами вершин", "Фигуры на клетчатой сетке",
            "Уравнения и неравенства", "Операции с арифметическими корнями",
        )
        history = [
            {"record_id": f"o:{i:032x}", "number": 18, "family_name": name,
             "issued_at": datetime(2026, 11, i, tzinfo=UTC), "family_id": f"v3-{i}",
             "outcome": outcome, "correct_attempt": None}
            for i, (name, outcome) in enumerate(zip(
                names, ("solved", "failed", "skipped", "solution_viewed", "issued", "failed"),
                strict=True,
            ), 1)
        ]
        for category, title in (("history", "История · шесть записей"),
                                ("errors", "Ошибки · несколько записей")):
            shown = history if category == "history" else [h for h in history
                                                            if h["outcome"] == "failed"]
            key = f"{category}:0"
            insights = {category: shown, "page_total": len(shown)}
            add_card(records, f"{category}-dense", title,
                     project(progress._journal_card(insights, key)),
                     progress.progress_keyboard(key, total=len(shown), records=shown,
                                                insights=insights))
        long_type = "Квадратные уравнения с ограничением на допустимые значения переменной"
        written = part2_progress._written_number_card(20, {
            "issued": 14, "skipped": 2, "first_full": 3, "first_graded": 7,
            "first_points": 9, "checked": 9, "points": 12, "revisions": 2,
            "zeros": 1, "ones": 4, "twos": 4, "unavailable": 3,
            "subtypes": [{"title": long_type, "first_graded": 7, "first_full": 3}],
        }, (VisualEntry(long_type, detail="В работе"),))
        add_card(records, "written-progress-dense", "Письменный прогресс · несколько работ",
                 project(written), part2.keyboard([
                     [("История письменных работ", "progress:works:0")],
                     [("Мой прогресс", "progress:summary")],
                 ]))
        issues = [
            {"title": long_type, "number": 20, "outcome": status,
             "repeat_kind": i == 2, "issued_at": datetime(2026, 11, i, tzinfo=UTC)}
            for i, status in enumerate(("Проверено", "Черновик", "Пропущено"), 1)
        ]
        add_card(records, "written-works-dense", "Письменные работы · несколько записей",
                 project(part2_progress._works_card(issues, 0)), part2.keyboard([
                     [(str(i), f"progress:work:{i}:1:0") for i in range(1, 4)],
                     [("Мой прогресс", "progress:summary")],
                 ]))
        detail = progress_snapshot()
        for key, value in detail["numbers"][18].items():
            if isinstance(value, int):
                detail["numbers"][18][key] = value * 681
        add_card(records, "progress-large", "Прогресс №18 · большие значения",
                 project(progress._number_card(detail, 18)),
                 progress.progress_keyboard("number:18", number=18, family_total=3))
        for score in (None, 0, 1, 2):
            label = "без балла" if score is None else f"{score} из 2"
            controls = part2.controls({
                "id": 42, "number": 20, "revision": 1, "solution_viewed_at": None,
                "scored": score is not None, "draft": True,
            })
            caption = ("Балл не выставлен. Работа сохранена." if score is None else
                       "Проверка сохранена в «Письменных работах».")
            add(records, f"written-grade-{score}", f"Предварительная проверка · {label}",
                render(project(part2_progress.written_result_card(score))), keyboard(controls),
                caption=caption)
        drafts = [
            {"id": 41, "title": long_type, "draft": True, "solution_viewed_at": None,
             "statement": "Решите уравнение и запишите обоснование."},
            {"id": 42, "title": "Уравнение с квадратным корнем", "draft": False,
             "solution_viewed_at": datetime(2026, 11, 5, tzinfo=UTC),
             "statement": "Найдите все решения и выполните проверку."},
        ]
        sent = AsyncMock()
        with patch.object(part2, "send_text", sent):
            await part2.show_drafts(SimpleNamespace(), SimpleNamespace(save_user_state=AsyncMock()),
                                    SimpleNamespace(unfinished=AsyncMock(return_value=drafts)),
                                    42, 20, 0)
        draft_view = sent.await_args.kwargs
        add_card(records, "written-drafts", "Сохранённые письменные работы",
                 project(draft_view["visual"]), draft_view["reply_markup"])
        saved = VisualCard(
            "saved_training", "Сохранена практика", "№18 · Фигуры на клетчатой сетке",
            note="Можно продолжить её или начать заново.", personalized=True, pose="tablet-focused",
        )
        add_card(records, "saved-practice", "Сохранённая практика", project(saved),
                 menu.saved_training_menu(18, UUID(int=42).hex))
        family = next(skill for skill, number in adaptive.catalog().items() if number == 18)
        reason = SelectionReason(0, family, 18, "Стоит повторить", .8)
        chosen = adaptive.personal_choice_card(reason)
        add_card(records, "personal-choice", "Персональная рекомендация", project(chosen),
                 InlineKeyboardMarkup(inline_keyboard=[]))
        review = error_replay.error_review_card(18, "solved", corrected=True)
        pair = restore_voice("BOP-147", "phone-happy")
        add_card(records, "error-review", "Работа над ошибкой · верный повтор",
                 project(replace(review, voice=pair)),
                 error_replay._keyboard(error_replay.replay_token(UUID(int=42)), completed=True))
        expanded = progress._number_card(progress_snapshot(), 18, families_only=True)
        add_card(records, "progress-types", "Прогресс · все типы", project(expanded),
                 progress.progress_keyboard("family:18:0", number=18, family_total=3))
        mixed, keys, _ = await pilot_source.handler_result(
            issued=5, solved=3, independent=2, skipped=1, hinted=1,
            wrong_positions=(1,), strategy="number", number=18,
        )
        add_card(records, "result-mixed", "Смешанный результат",
                 project(replace(mixed, voice=restore_voice("BOP-026", "thinking"))), keys)
        for mode, title in (("mixed", "Итог смешанной тренировки"),
                            ("personal", "Итог персональной тренировки")):
            card, controls, caption = await pilot_source.handler_result(
                issued=5, solved=4, independent=3, hinted=1, skipped=1,
                wrong_positions=(1,), strategy=mode,
            )
            add(records, f"result-mode-{mode}", title, render(project(card)), keyboard(controls),
                caption=caption)
    finally:
        test_settings.reset(token)
    (OUT / "dispatcher.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")
    (OUT / "manifest.json").write_text(json.dumps(
        {"cards": records, "overview": grids}, ensure_ascii=False, indent=2,
    ) + "\n")
    (OUT / "index.html").write_text(gallery(records))
    (OUT / "overview.html").write_text(gallery(grids, progress_only=True))
    comparisons(grids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    options = parser.parse_args()
    asyncio.run(main(options.capture))
