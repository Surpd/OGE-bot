"""Synthetic states with the approved V3 cases and identical data for all engines."""

import sys
from dataclasses import replace
from pathlib import Path

from scene import Scene, editorial, summary_card

from app.bot.bop_voice import restore_voice
from app.bot.progress import _journal_card
from app.bot.visual_models import VisualCard, VisualEntry, VisualSection

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from bop_v3_html import NAMES, inputs  # noqa: E402
from bop_v3_pilot import scenes, variants  # noqa: E402

TOPICS = (
    "Сравнение углов многоугольников с дополнительными построениями",
    "Площадь многоугольника, заданного координатами вершин",
    "Медиана к гипотенузе по клеткам",
    "Линейные и квадратичные функции",
    "Прикидка и оценка результата вычислений",
    "Решение системы неравенств",
)


async def sample_scenes() -> list[Scene]:
    initial = await scenes()
    menu, _ = initial["M"]
    first, second = variants("M", menu)
    content, _ = await inputs()
    cases = [Scene(name, name.split("-")[0], NAMES[name], markup)
             for name, markup in content.items() if not name.startswith("type-")]
    empty_journal = replace(_journal_card({"history": []}, "history:0"), v3=True, pose="thinking")
    journal = VisualCard(
        "progress_journal", "Журнал тренировок", "История · все номера",
        sections=(VisualSection("Последние задания", tuple(
            VisualEntry(
                f"№{18-index} · {label}", detail=f"{27-index}.11.2026 · Тренировка по номеру",
                value=("Верно", "Нужен повтор", "С подсказкой")[index % 3],
                tone=("good", "warn", "neutral")[index % 3], index=str(index + 1),
            ) for index, label in enumerate(TOPICS)
        )),),
        note="Записи 1–6 из 24", v3=True, pose="thinking",
    )
    numbers = tuple(
        VisualEntry(
            name, detail=("Закреплён", "В работе", "Нужно повторить")[index % 3],
            value=f"{9+index}/{15+index}", index=str(number), tone="good",
        ) for index, (number, name) in enumerate(zip((18, 19, 17, 11, 6, 13), TOPICS, strict=True))
    )
    overview = summary_card((("42", "Верно"), ("63", "С ответом"), ("9", "В работе")), numbers)
    custom = (
        ("menu-peek", "menu", "Меню с приглашением", first),
        ("menu-coffee", "menu", "Меню с Бопом у заголовка", second),
        ("menu-quiet", "menu", "Меню без реплики", replace(second, voice=None, pose="coffee-left")),
        ("overview", "overview", "Общий прогресс", overview),
        ("overview-dense", "overview", "Общий прогресс по 19 номерам",
         summary_card((("42", "Верно"), ("63", "С ответом"), ("9", "В работе")), [
             next((row for row in numbers if row.index == str(number)), VisualEntry(
                 f"Задание №{number}", index=str(number), detail="Нет данных", value="0/0",
             )) for number in range(1, 20)
         ])),
        ("overview-empty", "overview", "Общий прогресс без данных",
         summary_card((("—", "Верно"), ("0", "С ответом"), ("0", "В работе")), ())),
        ("journal", "journal", "История с шестью строками", journal),
        ("journal-empty", "journal", "Пустая история", empty_journal),
        ("journal-voice", "journal", "Работа над ошибками",
         replace(journal, title="Работа над ошибками", pose=None,
                 voice=restore_voice("BOP-021", "tablet-focused"))),
    )
    return [
        Scene(name, family, title, editorial(card)) for name, family, title, card in custom
    ] + cases
