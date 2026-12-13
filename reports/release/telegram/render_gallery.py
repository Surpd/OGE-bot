"""Regenerate renderer evidence; dispatcher captures come from the release UI test."""

# ruff: noqa: E402 -- this portable report locates the checkout and test transport.

import asyncio
import json
import sys
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from aiogram import Bot
from aiogram.types import BufferedInputFile, Chat, Message, User
from PIL import Image, ImageDraw, ImageFont
from test_inline_dispatcher_postgres import TelegramSession

from app.adaptive.exam_progress import ExamProgress, Observation
from app.adaptive.practice import practice_catalog
from app.bot import adaptive, progress
from app.bot.bop_v3.layout import render
from app.bot.bop_v3.scene import project
from app.bot.exam_progress import EXAM_RULE
from app.bot.mixed_training import _send_problem
from app.bot.progress_image import overview_card
from app.bot.result_cards import result_card
from app.config import Settings, test_settings
from app.persistence.training_insights import METRICS, summarize

OUT = Path(__file__).resolve().parent


async def main():
    settings = test_settings.set(
        Settings(
            _env_file=None,
            oge_adaptive_enabled=True,
            oge_exam_progress_enabled=True,
            oge_part2_enabled=True,
            oge_visual_v3_all_users=True,
        )
    )
    media = OUT / "rendered"
    media.mkdir(exist_ok=True)
    records = []

    def card(name, label, value, markup=None):
        path = media / f"{name}.png"
        path.write_bytes(render(project(value)))
        records.append(
            {
                "name": name,
                "title": label,
                "path": str(path.relative_to(OUT)),
                "kind": "Штатный рендерер; синтетическое состояние",
                "keyboard": [[b.text for b in row] for row in markup.inline_keyboard]
                if markup
                else [],
            }
        )

    try:
        available = practice_catalog(adaptive.catalog())
        now = datetime.now(UTC).timestamp()
        observations = [
            Observation(f, f"release-{f}-{i}", now - 100 + i, outcome)
            for f, outcome, count in (
                ("OGE06-F001-ADD", "correct", 3),
                ("OGE06-F001-SUB", "correct", 1),
                ("OGE09-K3", "wrong", 2),
            )
            for i in range(count)
            if f in available
        ]
        exam = ExamProgress(available, observations, now)
        insights = summarize([])
        insights["exam_progress"] = exam.public()
        insights["total"].update(
            issued=6, answered_tasks=6, correct=4, first_correct=4, unassisted_correct=4
        )
        for number, correct, answered in ((6, 4, 4), (9, 0, 2)):
            insights["numbers"][number] = {
                **dict.fromkeys(METRICS, 0),
                "issued": answered,
                "answered_tasks": answered,
                "correct": correct,
                "first_correct": correct,
                "unassisted_correct": correct,
            }
        card("progress-current", "Закрепление номеров и следующий шаг", overview_card(insights))
        for number in (6, 9, 16):
            data = {**insights, "families": []}
            progress._include_exam_types(data, number, available)
            types = number == 16
            screen = progress._number_card(data, number, families_only=types, limit=4)
            page = f"family:{number}:0" if types else f"number:{number}"
            card(
                f"number-{number}",
                f"№{number} · типы и состояние",
                screen,
                progress.progress_keyboard(page, number=number, insights=data, page_size=4),
            )
        for key, label, solved, credited, skipped in (
            ("perfect", "Всё верно и засчитано", 5, 5, 0),
            ("helped", "Верно после помощи и пропуск", 3, 1, 1),
            ("familiar", "Знакомые условия без нового зачёта", 5, 0, 0),
        ):
            card(
                f"result-{key}",
                label,
                result_card(
                    "Результат тренировки",
                    5,
                    solved,
                    credited,
                    skipped,
                    independent_label="Для закрепления",
                    note="Знакомые условия не меняют зачёт и не дают повторный XP."
                    if key == "familiar"
                    else "",
                ),
            )
        transport = TelegramSession()
        bot = Bot("123456:TEST", session=transport)
        message = Message(
            message_id=1,
            date=datetime.now(UTC),
            chat=Chat(id=42, type="private"),
            from_user=User(id=42, is_bot=False, first_name="Тест"),
        ).as_(bot)
        repository = SimpleNamespace(math_display=AsyncMock(return_value="png"))
        store = SimpleNamespace(set_prompt=AsyncMock(return_value=True))
        for number in (6, 7, 11, 15, 18):
            family = next(f for f, n in available.items() if n == number)
            problem = adaptive.generate(family, [])
            assert problem is not None
            problem["number"] = number
            transport.calls.clear()
            await _send_problem(
                message,
                repository,
                store,
                problem,
                user_id=42,
                heading="Тренировка по номеру",
                position_text=f"№{number} — задание 1",
            )
            for index, method in enumerate(transport.calls):
                photo = getattr(method, "photo", None)
                if not isinstance(photo, BufferedInputFile):
                    continue
                name = f"task-{number}-{index}"
                path = media / f"{name}.png"
                path.write_bytes(photo.data)
                records.append(
                    {
                        "name": name,
                        "title": f"№{number} · условие / рисунок",
                        "path": str(path.relative_to(OUT)),
                        "kind": "Реальный sendPhoto; локальный транспорт",
                        "caption": getattr(method, "caption", "") or "",
                    }
                )
        await bot.session.close()
    finally:
        test_settings.reset(settings)
    captures = json.loads((OUT / "captures/dispatcher.json").read_text(encoding="utf-8"))
    for name in (
        "welcome",
        "settings",
        "adaptive-number-picker",
        "picker-plain",
        "story-linked",
        "story-resume-choice",
        "progress-overview-empty",
        "history",
        "written-catalogue",
        "written-progress",
        "checkpoint-dispatch",
        "final-dispatch",
    ):
        proof = captures[name]
        records.insert(
            0,
            {
                "name": name,
                "title": name,
                "path": f"captures/{name}.png",
                "kind": f"aiogram → {proof['method']} → локальный транспорт",
                **proof,
            },
        )
    (OUT / "gallery.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    titles = {
        "welcome": "Вход и переход в Mini App",
        "settings": "Настройки формул",
        "adaptive-number-picker": "Выбор номера",
        "picker-plain": "Выбор темы",
        "story-linked": "Связанные задания №1–5",
        "story-resume-choice": "Возобновление",
        "progress-overview-empty": "Первый вход в прогресс",
        "history": "История и ошибки",
        "written-catalogue": "Письменная часть",
        "written-progress": "Письменный прогресс",
        "checkpoint-dispatch": "Итог блока и продолжение",
        "final-dispatch": "Завершение",
    }
    articles = []
    for record in records:
        buttons = "".join(
            '<div class="buttons">'
            + "".join(f"<span>{escape(label)}</span>" for label in row)
            + "</div>"
            for row in record.get("keyboard", [])
        )
        title = titles.get(record["name"], record["title"])
        articles.append(
            f"<article><h2>{escape(title)}</h2><small>{escape(record['kind'])}</small>"
            f'<div class="message"><a href="{record["path"]}">'
            f'<img src="{record["path"]}" alt="{escape(title)}" loading="lazy"></a>'
            f"<p>{escape(record.get('caption', '') or '')}</p>{buttons}</div></article>"
        )
    (OUT / "index.html").write_text(
        """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>bop Math · Telegram</title><style>
:root{color-scheme:light dark;font:16px/1.45 system-ui;background:#eee8df;color:#1b1b20}
body{margin:0 auto;padding:18px;max-width:1180px}h1{font-size:30px}h2{font-size:19px}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:22px}
article{min-width:0}small{display:block;margin-bottom:8px}.message{background:#fff;padding:6px;
border-radius:16px;color:#1b1b20}img{display:block;width:100%;height:auto;border-radius:12px}
.buttons{display:flex;gap:4px;margin-top:4px}.buttons span{flex:1;background:#e6eeed;
padding:9px 5px;text-align:center;border-radius:8px;font-size:14px}.message p:empty{display:none}
@media(prefers-color-scheme:dark){:root{background:#182123;color:#f5eee7}.message{background:#263438}
.buttons span{background:#354a50;color:#fff}.message p{color:#fff}}
</style><h1>bop Math · Telegram</h1><p>Свежие карточки штатного приложения.
Снимки открываются в исходном размере. Под карточками — подписи и реальные кнопки из payload;
это локальная галерея, не снимок клиента Telegram.</p><main>"""
        + "".join(articles)
        + "</main><h2>Правило закрепления по запросу</h2><p>"
        + escape(EXAM_RULE).replace("\n\n", "</p><p>")
        + "</p></html>",
        encoding="utf-8",
    )
    # A contact sheet supports reviewing every fresh raster, not merely its dimensions.
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)
    sheet = Image.new("RGB", (1200, ((len(records) + 3) // 4) * 510), "#eee8df")
    draw = ImageDraw.Draw(sheet)
    for i, record in enumerate(records):
        image = Image.open(OUT / record["path"]).convert("RGB")
        image.thumbnail((282, 470))
        x, y = (i % 4) * 300 + 9, (i // 4) * 510 + 30
        draw.text((x, y - 25), record["name"], font=font, fill="#17212b")
        sheet.paste(image, (x, y))
    sheet.save(OUT / "contact-sheet.jpg", quality=90)
    print(f"Rendered {len(records)} actual card/media examples")


if __name__ == "__main__":
    asyncio.run(main())
