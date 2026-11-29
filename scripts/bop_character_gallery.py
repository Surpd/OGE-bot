"""Build offline bop card evidence with keyboards captured from current handlers."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import asdict, replace
from html import escape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.adaptive.planner import SelectionReason  # noqa: E402
from app.bot import adaptive, progress  # noqa: E402
from app.bot.bop_voice import select_voice  # noqa: E402
from app.bot.menu import main_menu, welcome_card  # noqa: E402
from app.bot.progress_image import progress_image_keyboard, render_progress_image  # noqa: E402
from app.bot.result_cards import result_fallback  # noqa: E402
from app.bot.visual_cards import render_card  # noqa: E402
from app.bot.visual_models import VisualCard  # noqa: E402
from app.config import Settings, test_settings  # noqa: E402

OUT = ROOT / "reports/bop-character-gallery"
WIDTHS = (360, 390, 430)
SESSION = UUID("00000000-0000-4000-8000-000000000114")
PROBLEM = UUID("00000000-0000-4000-8000-000000000115")
TITLES = {
    "checkpoint-first-five": "Первая пятёрка · промежуточный итог",
    "checkpoint-second-five": "Вторая пятёрка · после продолжения",
    "final-strong": "Сильный самостоятельный результат",
    "final-mixed": "Смешанный результат",
    "final-weak": "Слабый результат",
    "final-all-skipped": "Все задания пропущены",
    "final-helped": "Четыре верных, ни одного самостоятельно",
    "final-cumulative-ten": "Накопительный итог десяти заданий",
    "final-early": "Досрочное завершение",
    "final-long-types": "Пять изменённых типов и длинные названия",
    "final-recovery": "Пробел открылся и серия восстановлена",
    "recommend-same-number": "Рекомендация в том же номере",
    "recommend-other-number": "Рекомендация по другому номеру",
    "final-no-character": "Тот же итог без персонажа",
    "missing-asset": "Отсутствует подготовленная поза",
    "text-fallback": "Текстовый резерв при отказе рендера",
    "progress-empty": "Пустой прогресс по номеру",
    "progress-rich": "Насыщенный прогресс по номеру",
    "progress-types-page-1": "Несколько типов · первая страница",
    "progress-types-page-2": "Длинный список типов · вторая страница",
    "progress-confirmed": "Подтверждённый тип без заявления о восстановлении",
    "progress-overview-empty": "Общая сводка №1–25 · без ответов",
    "progress-overview-dense": "Общая сводка №1–25 · много ответов",
    "picker-plain": "Выбор типа без рекомендации",
    "picker-recommended": "Выбор типа с подтверждённой целью",
    "welcome": "Приветствие с выбранной обложкой",
}


def labels(markup: object) -> list[list[str]]:
    return [[button.text for button in row] for row in markup.inline_keyboard]


def actions(markup: object) -> list[list[str]]:
    return [[button.callback_data or "" for button in row] for row in markup.inline_keyboard]


async def handler_result(
    *, issued: int, solved: int, independent: int, skipped: int = 0,
    hinted: int = 0, reviewed: int = 0, completed: int | None = None,
    checkpoint: bool = False, early: bool = False,
    recommendation: SelectionReason | None = None,
    row_position: int | None = None, deltas: list[dict] | None = None,
    strategy: str = "mixed", number: int = 18,
    wrong_positions: tuple[int, ...] = (),
) -> tuple[VisualCard, object, str]:
    """Capture card, caption and real markup from checkpoint/completion."""
    if len(set(wrong_positions)) != len(wrong_positions) or any(
        position < 0 or position >= issued for position in wrong_positions
    ):
        raise ValueError("Invalid positions of tasks with incorrect attempts")
    totals = {
        "issued": issued, "solved": solved, "independent": independent,
        "skipped": skipped, "hinted": hinted, "reviewed": reviewed,
        "completed": issued if completed is None else completed,
        "wrong_tasks": len(wrong_positions),
    }
    store = SimpleNamespace(
        learner=42, summary_deltas=AsyncMock(return_value=deltas or []),
        totals=AsyncMock(return_value=totals), set_prompt=AsyncMock(),
    )
    repository = SimpleNamespace(personal_enabled=AsyncMock(return_value=bool(recommendation)),
                                 save_user_state=AsyncMock())
    row = {
        "id": SESSION, "problem": PROBLEM,
        "position": issued - 1 if row_position is None else row_position,
        "strategy": strategy,
        "scope": json.dumps({"number": number}) if strategy == "number" else "",
    }
    sent = AsyncMock(return_value=SimpleNamespace(message_id=114))
    with (patch.object(adaptive, "visual_enabled", return_value=True),
          patch.object(adaptive, "send_text", sent),
          patch.object(adaptive, "_result_recommendation", AsyncMock(return_value=recommendation))):
        if checkpoint:
            await adaptive.checkpoint(SimpleNamespace(), repository, store, row)
        else:
            await adaptive.completion(SimpleNamespace(), repository, store, row,
                                      "Тренировка завершена", early=early)
    kwargs = sent.await_args.kwargs
    card = kwargs["visual"]
    assert isinstance(card, VisualCard)
    return card, kwargs["reply_markup"], kwargs.get("visual_caption") or ""


def progress_insights(rich: bool) -> dict:
    families = []
    if rich:
        for i, name in enumerate((
            "Медиана к гипотенузе по клеткам", "Площадь сложной фигуры на клетчатой сетке",
            "Четырёхугольник с очень длинным названием типа", "Вычисление координат точек",
            "Сравнение углов и прямых", "Ещё один тип для проверки длинной страницы",
            "Последний тип с результатом",
        )):
            families.append({"number": 18, "family_id": f"gallery-{i}", "name": name,
                             "correct": max(0, 5 - i), "answered_tasks": 6,
                             "diagnosis_key": "gap" if i == 0 else "practice",
                             "diagnosis": "Стоит повторить" if i == 0 else "В работе"})
    return {"numbers": {18: ({"answered_tasks": 15, "correct": 9, "issued": 17,
                             "skipped": 2, "first_correct": 7, "second_correct": 2,
                             "assisted_correct": 3, "unassisted_correct": 6} if rich else {})},
            "families": families, "open_gaps": 1 if rich else 0,
            "in_practice": 4 if rich else 0, "closed_gaps": 0}


def render_case(
    name: str, card: VisualCard | None, markup: object, caption: str = "", *,
    note: str = "", fallback: str = "", missing_asset: bool = False,
    wrong_positions: tuple[int, ...] | None = None,
) -> dict:
    item = {"name": name, "title": TITLES[name], "caption": caption,
            "keyboard": labels(markup),
            "callback_data": actions(markup), "note": note, "fallback": fallback}
    if wrong_positions is not None:
        item["fixture_wrong_positions"] = list(wrong_positions)
        item["fixture_wrong_tasks"] = len(wrong_positions)
    if card is not None:
        voice = select_voice(card)
        if voice:
            card = replace(card, voice=voice)
        if missing_asset and card.voice:
            # Follow visual_delivery.try_send_visual's missing-pose recovery.
            with patch("app.bot.visual_cards.character_image", side_effect=OSError("missing")):
                try:
                    render_card(card)
                except OSError:
                    card = replace(card, voice=None)
        png = render_card(card)
        asset = OUT / "png" / f"{name}.png"
        asset.parent.mkdir(parents=True, exist_ok=True)
        asset.write_bytes(png)
        with Image.open(asset) as image:
            item["image"] = f"png/{name}.png"
            item["size"] = list(image.size)
            item["displayed_heights"] = {
                str(width): round(image.height * width / image.width) for width in WIDTHS
            }
        item["projection"] = asdict(card)
        item["voice"] = asdict(card.voice) if card.voice else None
        item["voice_facts"] = list(card.voice_facts)
    return item


def render_bytes_case(name: str, png: bytes, markup: object, note: str = "") -> dict:
    asset = OUT / "png" / f"{name}.png"
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_bytes(png)
    with Image.open(asset) as image:
        size = list(image.size)
    return {"name": name, "title": TITLES[name], "image": f"png/{name}.png", "size": size,
            "displayed_heights": {str(w): round(size[1] * w / size[0]) for w in WIDTHS},
            "caption": "", "keyboard": labels(markup), "callback_data": actions(markup),
            "note": note, "fallback": ""}


def mastery_deltas() -> list[dict]:
    families = list(adaptive.catalog())[:5]
    assert len(families) == 5
    before_counts = (0, 1, 2, 0, 1)
    counts = (1, 2, 3, 1, 2)
    return [{"skill": family, "before_state": json.dumps({"practice": before}),
             "after_state": json.dumps({"practice": count,
                                         "stage": "confirmed" if count == 3 else "practice"}),
             "reason": ""} for family, before, count in
            zip(families, before_counts, counts, strict=True)]


def recovery_deltas() -> list[dict]:
    family = next(iter(adaptive.catalog()))
    return [
        {"skill": family, "position": 0, "reason": "gap_opened",
         "before_state": json.dumps({"practice": 0, "stage": "check"}),
         "after_state": json.dumps({"practice": 0, "stage": "gap"})},
        {"skill": family, "position": 4, "reason": "gap_closed",
         "before_state": json.dumps({"practice": 2, "stage": "practice"}),
         "after_state": json.dumps({"practice": 3, "stage": "confirmed"})},
    ]


def contact_sheets(cases: list[dict]) -> None:
    names = ("welcome", "final-strong", "final-mixed", "final-long-types",
             "progress-overview-empty", "progress-overview-dense", "picker-recommended")
    selected = [next(case for case in cases if case["name"] == name) for name in names]
    font_path = Path(__import__("matplotlib").get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
    font = ImageFont.truetype(str(font_path), 15)
    button_font = ImageFont.truetype(str(font_path), 11)

    def wrap_pixels(label: str, maximum: int, chosen_font: ImageFont.FreeTypeFont) -> list[str]:
        measure = ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox
        lines: list[str] = []
        current = ""
        for word in label.split():
            candidate = f"{current} {word}".strip()
            if measure((0, 0), candidate, font=chosen_font)[2] <= maximum:
                current = candidate
                continue
            if current:
                lines.append(current)
            current = word
            while measure((0, 0), current, font=chosen_font)[2] > maximum:
                split = len(current) - 1
                while split > 1 and measure((0, 0), current[:split], font=chosen_font)[2] > maximum:
                    split -= 1
                lines.append(current[:split])
                current = current[split:]
        if current:
            lines.append(current)
        return lines or [""]

    for width in WIDTHS:
        pieces = []
        for case in selected:
            with Image.open(OUT / case["image"]) as original:
                height = round(original.height * width / original.width)
                card = original.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
            rows = case["keyboard"]
            title_lines = wrap_pixels(case["title"], width - 16, font)
            header_height = 15 * len(title_lines) + 16
            caption_lines = [line for paragraph in case["caption"].splitlines()
                             for line in (wrap_pixels(paragraph, width - 16, font)
                                          if paragraph else [""])]
            caption_height = 15 * len(caption_lines) + 8 if caption_lines else 0
            button_rows = [
                [wrap_pixels(label, round(width / len(row)) - 14, button_font)
                 for label in row]
                for row in rows
            ]
            row_heights = [max(44, max(len(lines) for lines in row) * 14 + 12)
                           for row in button_rows]
            extra = header_height + caption_height + sum(row_heights) + 3
            panel = Image.new("RGB", (width, height + extra), "#f5f5f1")
            draw = ImageDraw.Draw(panel)
            draw.multiline_text((8, 7), "\n".join(title_lines), font=font,
                                fill="#1f3531", spacing=1)
            panel.paste(card, (0, header_height))
            y = header_height + height
            if caption_lines:
                draw.multiline_text((8, y + 4), "\n".join(caption_lines), font=font,
                                    fill="#1f3531", spacing=1)
                y += caption_height
            for row, wrapped_row, row_height in zip(
                rows, button_rows, row_heights, strict=True,
            ):
                cell = width / len(row)
                for index, lines in enumerate(wrapped_row):
                    left = round(index * cell) + 2
                    right = round((index + 1) * cell) - 2
                    draw.rounded_rectangle((left, y + 2, right, y + row_height - 2),
                                           5, fill="#355846")
                    draw.multiline_text((left + 5, y + 7), "\n".join(lines), font=button_font,
                                        fill="white", spacing=1)
                y += row_height
            pieces.append(panel)
        sheet = Image.new("RGB", (width, sum(p.height + 15 for p in pieces)), "#dfe8df")
        y = 0
        for panel in pieces:
            sheet.paste(panel, (0, y))
            y += panel.height + 15
        path = OUT / f"contact-{width}.png"
        sheet.save(path, optimize=True)


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cases = []
    result_specs = (
        ("checkpoint-first-five", dict(issued=5, solved=5, independent=5, checkpoint=True)),
        ("checkpoint-second-five", dict(issued=5, solved=3, independent=2,
                                        checkpoint=True, row_position=9,
                                        wrong_positions=(3, 4))),
        ("final-strong", dict(issued=5, solved=5, independent=5)),
        ("final-mixed", dict(issued=5, solved=3, independent=2, hinted=1,
                             wrong_positions=(3,))),
        ("final-weak", dict(issued=5, solved=1, independent=0, hinted=2,
                            wrong_positions=(1, 2, 3, 4))),
        ("final-all-skipped", dict(issued=5, solved=0, independent=0, skipped=5)),
        ("final-helped", dict(issued=5, solved=4, independent=0, hinted=4,
                              wrong_positions=(4,))),
        ("final-cumulative-ten", dict(issued=10, solved=8, independent=6, skipped=1,
                                      wrong_positions=(8,))),
        ("final-early", dict(issued=3, solved=1, independent=1, completed=2, early=True,
                             wrong_positions=(1,))),
    )
    for name, spec in result_specs:
        card, markup, caption = await handler_result(**spec)
        item = render_case(name, card, markup, caption,
                           note="Клавиатура и подпись получены из текущего обработчика.",
                           wrong_positions=spec.get("wrong_positions", ()))
        if name == "final-helped":
            attempts = ([{"outcome": "solved", "used_hint": True, "independent": False}]
                        * 4 + [{"outcome": "failed", "used_hint": False,
                                "independent": False}])
            assert sum(a["outcome"] == "solved" for a in attempts) == spec["solved"]
            assert sum(a["used_hint"] for a in attempts) == spec["hinted"]
            assert sum(a["independent"] for a in attempts) == spec["independent"]
            item["synthetic_attempts"] = attempts
        cases.append(item)
    long_card, long_markup, long_caption = await handler_result(
        issued=10, solved=8, independent=6, deltas=mastery_deltas(),
        wrong_positions=(8, 9),
    )
    assert len(long_card.practice) == 5 <= long_card.breakdown.independent
    cases.append(render_case("final-long-types", long_card, long_markup, long_caption,
                             note="Пять отдельных приростов при шести самостоятельных ответах.",
                             wrong_positions=(8, 9)))
    recovered, recovered_markup, recovered_caption = await handler_result(
        issued=5, solved=4, independent=3, deltas=recovery_deltas(), wrong_positions=(0,),
    )
    assert "recovery_verified" in recovered.voice_facts
    cases.append(render_case("final-recovery", recovered, recovered_markup, recovered_caption,
                             note="Открытие gap раньше gap_closed для одного типа.",
                             wrong_positions=(0,)))
    for name, target in (("recommend-same-number", 18), ("recommend-other-number", 19)):
        reason = SelectionReason(0, "", target, "Нужно повторить", 0.8, by_number=True)
        card, markup, caption = await handler_result(
            issued=5, solved=3, independent=2, recommendation=reason,
            strategy="number", number=18, wrong_positions=(3,),
        )
        cases.append(render_case(name, card, markup, caption, wrong_positions=(3,)))
    card, markup, caption = await handler_result(
        issued=5, solved=3, independent=2, wrong_positions=(3,),
    )
    cases.append(render_case("final-no-character", replace(card, voice_event="", voice_facts=()),
                             markup, caption))
    # Missing pose is exercised with the same OSError recovery as visual delivery.
    strong, strong_markup, strong_caption = await handler_result(
        issued=5, solved=5, independent=5,
    )
    cases.append(render_case("missing-asset", strong, strong_markup, strong_caption,
                             missing_asset=True,
                             note="Подготовленная поза недоступна; PNG сохраняется."))
    cases.append(render_case("text-fallback", None, strong_markup, "",
                             fallback=str(result_fallback(strong)),
                             note="Отказ рендера: штатное текстовое содержание и кнопки."))

    empty = progress_insights(False)
    rich = progress_insights(True)
    for name, insight, only, offset in (
        ("progress-empty", empty, False, 0), ("progress-rich", rich, False, 0),
        ("progress-types-page-1", rich, True, 0),
        ("progress-types-page-2", rich, True, progress.VISUAL_PAGE_SIZE),
    ):
        limit = progress.VISUAL_PAGE_SIZE if only else progress.VISUAL_FAMILY_SUMMARY
        card = progress._number_card(insight, 18, families_only=only, offset=offset, limit=limit)
        page = f"family:18:{offset}" if only else "number:18:0"
        markup = progress.progress_keyboard(page, number=18,
                                            family_total=len(insight["families"]), insights=insight,
                                            page_size=progress.VISUAL_PAGE_SIZE,
                                            summary_family_limit=progress.VISUAL_FAMILY_SUMMARY)
        cases.append(render_case(name, card, markup,
                                 note="Действующий рендерер прогресса и клавиатура."))
    confirmed = progress_insights(True)
    confirmed["families"][0].update(diagnosis_key="confirmed", diagnosis="Тип закреплён")
    card = progress._number_card(confirmed, 18, limit=progress.VISUAL_FAMILY_SUMMARY)
    markup = progress.progress_keyboard("number:18:0", number=18,
                                        family_total=len(confirmed["families"]), insights=confirmed,
                                        summary_family_limit=progress.VISUAL_FAMILY_SUMMARY)
    cases.append(render_case("progress-confirmed", card, markup,
                             note="Закрепление не означает, что был пробел."))
    for dense in (False, True):
        overview = {
            "total": {"answered_tasks": 95 if dense else 0, "correct": 46 if dense else 0,
                      "skipped": 7 if dense else 0},
            "numbers": {n: {"answered_tasks": 5, "correct": n % 6}
                        for n in range(1, 20)} if dense else {},
            "written": {n: {"first_graded": 2, "first_full": n % 3}
                        for n in range(20, 26)} if dense else {},
            "show_character": True,
        }
        assert overview["total"]["correct"] == sum(
            values["correct"] for values in overview["numbers"].values()
        )
        assert overview["total"]["answered_tasks"] == sum(
            values["answered_tasks"] for values in overview["numbers"].values()
        )
        name = "progress-overview-dense" if dense else "progress-overview-empty"
        cases.append(render_bytes_case(name, render_progress_image(overview, task_count=25),
                                       progress_image_keyboard(overview),
                                       note="Реальная сводка №1–25; персонаж только при выборке."))

    picker = adaptive.picker_card(18)
    picker_markup = adaptive.family_area_keyboard(18)
    cases.append(render_case("picker-plain", picker, picker_markup))
    # A target is marked only if the exact current keyboard action and card label agree.
    family = next((button.callback_data.removeprefix("train:family:")
                   for row in picker_markup.inline_keyboard for button in row
                   if (button.callback_data or "").startswith("train:family:")), None)
    if family:
        reason = SelectionReason(0, family, 18, "Стоит повторить", 0.8)
        marked = adaptive._mark_picker_target(picker, picker_markup, reason)
        assert marked.recommendation_action
        cases.append(render_case("picker-recommended", marked, picker_markup))

    cases.append(render_case("welcome", welcome_card(), main_menu(),
                             note="Утверждённая обложка и действующие кнопки главного меню."))

    contact_sheets(cases)
    (OUT / "manifest.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    sections = []
    for case in cases:
        image = (f'<a href="{case["image"]}"><img src="{case["image"]}" alt="{case["name"]}"></a>'
                 if case.get("image") else "")
        caption = f'<p class="caption">{escape(case["caption"])}</p>' if case["caption"] else ""
        buttons = "".join(
            '<div class="row">' + "".join(f'<span>{escape(label)}</span>' for label in row)
            + '</div>' for row in case["keyboard"]
        )
        fallback = f'<pre>{escape(case["fallback"])}</pre>' if case["fallback"] else ""
        voice = case.get("voice")
        details = (f'<small>{escape(voice["text"])} · {voice["asset"]}</small>' if voice else "")
        sections.append(f'<section id="{case["name"]}"><h2>{escape(case["title"])}</h2>'
                        f'{details}{image}'
                        f'{caption}{buttons}{fallback}</section>')
    (OUT / "index.html").write_text(
        '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>bop Math · gallery</title><style>'
        '*{box-sizing:border-box}body{margin:0;background:#e8ede5;color:#263b35;font:15px/1.4 '
        'system-ui,sans-serif}header{padding:16px;background:#222;color:#fff}main{width:var(--width,390px);'
        'max-width:100%;margin:auto}section{background:#fff;margin:14px 0;padding:9px 0 14px}'
        'h2,small{display:block;margin:5px 10px}img{width:100%;height:auto;display:block}'
        '.caption{margin:8px 10px;white-space:pre-wrap}.row{display:flex;gap:3px;margin:3px 4px}'
        '.row span{flex:1;background:#355846;color:white;text-align:center;border-radius:5px;'
        'padding:7px 3px;font-size:13px;overflow-wrap:anywhere}'
        'pre{white-space:pre-wrap;padding:8px}'
        '</style><header><h1>bop Math · галерея</h1><label>Ширина <select id="width">'
        '<option>360</option><option selected>390</option><option>430</option></select> px</label>'
        '</header><main>' + "".join(sections) + '</main><script>'
        'document.querySelector("#width").onchange=e=>document.documentElement.style.setProperty('
        '"--width",e.target.value+"px")</script></html>', encoding="utf-8",
    )
    print(f"{len(cases)} gallery cases: {OUT / 'index.html'}")


if __name__ == "__main__":
    token = test_settings.set(Settings(_env_file=None, oge_adaptive_enabled=True,
                                       oge_part2_enabled=True))
    try:
        asyncio.run(main())
    finally:
        test_settings.reset(token)
