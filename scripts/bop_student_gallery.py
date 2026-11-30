"""Build a portable offline comparison of student cards and actual Bot API payloads."""

from __future__ import annotations

import asyncio
import json
from base64 import b64encode
from dataclasses import asdict
from datetime import UTC, datetime
from functools import lru_cache
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid5

import bop_character_gallery as examples
from aiogram.types import InlineKeyboardMarkup
from PIL import Image

from app.adaptive.planner import SelectionReason  # noqa: E402
from app.bot import (  # noqa: E402
    adaptive,
    error_replay,
    menu,
    part2,
    part2_progress,
    progress,
    scenario_training,
    visual_delivery,  # noqa: E402
)
from app.bot.bop_voice import select_voice  # noqa: E402
from app.bot.visual_models import pose_for_card  # noqa: E402
from app.config import Settings, test_settings  # noqa: E402

OUT = examples.ROOT / "reports/bop-student-gallery"
BASE = "429d32946daf5e3cba852e4bf63f75c10b3df325"
SCREENS = {
    "main-menu": "Главное меню",
    "checkpoint-dispatch": "Промежуточный итог · пять пропусков через Telegram",
    "final-dispatch": "Полный итог · штатное завершение после пятёрки",
    "early-dispatch": "Досрочный итог · штатное действие из задания",
    "main-menu-resume": "Главное меню · сохранённая тренировка",
    "welcome-resume": "Приветствие · можно продолжить",
    "error-review-corrected": "Итог после исправления ошибки",
    "trainings": "Меню тренировок",
    "number-picker": "Выбор №1–19",
    "written-picker": "Выбор №20–25",
    "adaptive-number-picker": "Выбор №1–19 · короткие тренировки",
    "adaptive-written-picker": "Выбор №20–25 · короткие тренировки",
    "story-picker": "Выбор сюжета №1–5",
    "story-linked": "Выбор связанного сюжета",
    "progress-number-picker": "Выбор номера в прогрессе",
    "history": "История · пустое состояние",
    "errors": "Ошибки · пустое состояние",
    "history-dense": "История · длинные названия и разные исходы",
    "errors-dense": "Ошибки · несколько записей",
    "personal-choice": "Персональная тренировка · рекомендация",
    "error-review": "Итог работы над ошибками",
    "written-progress": "Статистика письменного задания",
    "written-works": "Список письменных работ",
    "written-progress-dense": "Письменный номер · данные по длинному типу",
    "written-works-dense": "Список письменных работ · несколько записей",
}
BEFORE = {
    "checkpoint-dispatch": "checkpoint-first-five",
    "final-dispatch": "final-all-skipped",
    "early-dispatch": "final-early",
    "main-menu-resume": "main-menu",
    "welcome-resume": "welcome",
    "adaptive-number-picker": "number-picker",
    "adaptive-written-picker": "written-picker",
    "story-linked": "story-picker",
}


def actual_card(name, card, markup, note=""):
    """Use the packaged bytes for static routes and the exact shared renderer otherwise."""
    png = visual_delivery._card_png(card)
    item = examples.render_bytes_case(name, png, markup, note)
    item["pose"] = pose_for_card(card)
    item["route_source"] = card.screen
    item["voice"] = asdict(card.voice) if card.voice else None
    return item


def journal_examples() -> list[dict]:
    records = [
        {"record_id": f"o:{i:032x}", "number": 18, "family_name": title,
         "family_id": f"gallery-{i}", "outcome": outcome}
        for i, (title, outcome) in enumerate((
            ("Медиана к гипотенузе по клеткам", "solved"),
            ("Площадь составного четырёхугольника с дополнительными построениями", "failed"),
            ("Сравнение углов и прямых на клетчатой бумаге", "skipped"),
            ("Связь площадей подобных треугольников", "failed"),
        ), 1)
    ]
    items = []
    for name, page in (("history", "history"), ("errors", "errors"),
                       ("history-dense", "history"), ("errors-dense", "errors")):
        shown = records if name.endswith("-dense") else []
        if page == "errors":
            shown = [record for record in shown if record["outcome"] == "failed"]
        path = f"{page}:0"
        insights = {page: shown, "page_total": len(shown)}
        markup = progress.progress_keyboard(
            path, total=len(shown), records=shown, insights=insights,
        )
        items.append(examples.render_case(name, progress._journal_card(insights, path), markup))
    return items


def menu_examples() -> list[dict]:
    listings = [
        ("main-menu", menu.main_menu_card(), menu.main_menu()),
        ("trainings", menu.trainings_hub_card(), menu.trainings_hub()),
        ("number-picker", *menu.number_card(
            include_task7=True, include_task11=True, include_task13=True,
        )),
        ("written-picker", *menu.number_card(page=99)),
        ("adaptive-number-picker", *adaptive.area_card()),
        ("adaptive-written-picker", *adaptive.area_card(1)),
        ("story-picker", scenario_training.story_card(), scenario_training._story_keyboard()),
        ("story-linked", scenario_training.story_card(linked_only=True),
         scenario_training._story_keyboard(linked_only=True)),
        ("progress-number-picker", progress._numbers_card(), progress.progress_keyboard("details")),
    ]
    return [actual_card(*row) for row in listings]


@lru_cache
def asset_uri(path: Path) -> str:
    # Preserve pixels while avoiding another full PNG bundle inside the portable page.
    with Image.open(path) as source:
        output = BytesIO()
        source.save(output, "WEBP", lossless=True, method=4)
    return "data:image/webp;base64," + b64encode(output.getvalue()).decode("ascii")


def pose_thumbnail(path: Path) -> str:
    with Image.open(path) as source:
        source.thumbnail((184, 184), Image.Resampling.LANCZOS)
        output = BytesIO()
        source.save(output, "PNG", optimize=True)
    return "data:image/png;base64," + b64encode(output.getvalue()).decode("ascii")


def _frame(
    image: str, title: str, markup: list[list[str]], fallback: str,
    pixels: list[int] | tuple[int, int] = (), caption: str = "", stage: str = "После",
) -> str:
    dimensions = f' width="{pixels[0]}" height="{pixels[1]}"' if pixels else ""
    photo = (
        f'<div class="photo"><img loading="lazy" src="{image}" '
        f'alt="{escape(title)}"{dimensions}></div>'
        if image else f"<pre>{escape(fallback)}</pre>"
    )
    buttons = "".join(
        '<div class="row">' + "".join(f"<span>{escape(label)}</span>" for label in row) + "</div>"
        for row in markup
    )
    text = f'<p class="caption">{escape(caption)}</p>' if caption else ""
    label = escape(f"{stage} · {title}")
    return (f'<div class="chat" tabindex="0" role="region" aria-label="{label}">'
            f'<div class="bubble">{photo}{text}{buttons}</div></div>'
            '<small class="measurement"></small>')


def _before_frame(item: dict, baseline: dict, interim: dict) -> str:
    baseline_name = BEFORE.get(item["name"], item["name"])
    source = OUT / "before" / f"{baseline_name}.png"
    old = interim.get(baseline_name) or baseline.get(baseline_name, {})
    if baseline_name in interim:
        source = OUT / "interim" / f"{baseline_name}.png"
    pixels = ()
    if source.is_file():
        with Image.open(source) as image:
            pixels = image.size
            size = f"{image.width} × {image.height} px"
        if baseline_name in interim:
            size = "Промежуточный дизайн · " + size
        image, text = asset_uri(source), ""
    elif old.get("fallback"):
        size, image, text = "Текстовый экран", "", old["fallback"]
    else:
        return ('<small class="before-note">'
                'Сопоставимого исходного PNG для этого примера нет.</small>')
    return f"<small>{size}</small>" + _frame(
        image, item["title"], old.get("keyboard", []), text, pixels, old.get("caption", ""), "До",
    )


def write_html(items: list[dict], baseline: dict, captures: dict) -> None:
    interim_path = OUT / "interim" / "manifest.json"
    interim = json.loads(interim_path.read_text(encoding="utf-8")) if interim_path.is_file() else {}
    headers = "".join(
        f'<a href="#{item["name"]}">{escape(item["title"])}</a>' for item in items
    )
    sections = []
    pose_uris = {}
    for item in items:
        voice = item.get("voice")
        pose = item.get("pose")
        if voice:
            pose = voice["asset"]
        if pose and pose not in pose_uris:
            source = examples.ROOT / "app/bot/visual_assets/bop" / f"{pose}.png"
            if source.is_file():
                pose_uris[pose] = pose_thumbnail(source)
        cue = f'{voice["id"]} · {voice["text"]}' if voice else "Без реплики"
        image = asset_uri(OUT / item["image"]) if item.get("image") else ""
        size = " × ".join(map(str, item.get("size", [])))
        proof = captures.get(item["name"], {})
        evidence = (
            f'{proof["method"]} · SHA-256 {proof["sha256"][:12]}' if proof.get("sha256")
            else "Прямой вызов рабочей проекции и рендерера"
        )
        comparable = _frame(
            image, item["title"], item["keyboard"],
            item.get("fallback") or "", item.get("size", ()), item.get("caption", ""),
        )
        sections.append(
            f'<section id="{item["name"]}"><h2>{escape(item["title"])}</h2>'
            f'<p>{escape(str(pose or ""))} · {escape(cue)} · {escape(evidence)}</p>'
            '<div class="comparison"><article><h3>До</h3>'
            f'{_before_frame(item, baseline, interim)}</article>'
            f'<article><h3>После</h3><small>{size} px</small>'
            f'{comparable}'
            '</article></div></section>'
        )
    contact = "".join(
        f'<figure><img src="{uri}" alt="{pose}"><figcaption>{pose} · '
        + ", ".join(f'<a href="#{item["name"]}">{escape(item["title"])}</a>' for item in items
                    if (item.get("voice") or {}).get("asset", item.get("pose")) == pose)
        + "</figcaption></figure>"
        for pose, uri in pose_uris.items()
    )
    (OUT / "index.html").write_text(
        '''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport"
content="width=device-width,initial-scale=1"><title>bop Math · визуальная приёмка</title>
<link rel="icon" href="data:,">
<style>
*{box-sizing:border-box}body{margin:0;background:#f0ede4;color:#252623;font:15px/1.4 system-ui}
header,main{padding:20px;max-width:1280px;margin:auto}h1,h2,h3{line-height:1.15}
nav{display:flex;flex-wrap:wrap;gap:8px 15px}a{color:#334e44}section{border-top:1px solid #c5bdae;
padding:22px 0;scroll-margin-top:8px}section p{margin-top:-6px}.comparison{display:grid;
grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.chat{background:#dfe9e1;
width:min(100%,var(--viewport,390px));max-height:min(var(--height,844px),100vh);
overflow:auto;padding:12px 22px;box-shadow:inset 0 0 0 1px #b4caba;border-radius:7px}
.chat:focus-visible,select:focus-visible{outline:3px solid #183e76;outline-offset:3px}
select{min-block-size:24px}
@media(pointer:coarse){select{min-block-size:44px}}
.bubble{margin:auto;width:min(100%,var(--media,100%))}
.photo img{width:100%;height:auto;display:block;border-radius:8px}
.caption{white-space:pre-wrap;background:#fff;padding:6px;font-size:13px;margin:3px 0}
.row{display:flex;gap:3px;margin-top:3px}.row span{flex:1;background:#3a6351;color:white;
text-align:center;border-radius:5px;padding:9px 3px;line-height:1.16;font-size:13px;
overflow-wrap:anywhere}.before-note{padding:20px;display:block;background:#faf7ef}
pre{white-space:pre-wrap;background:#fff;padding:6px;overflow-wrap:anywhere}
figure{margin:0;padding:12px;background:#fbf7eb}
figure img{width:100%;height:140px;object-fit:contain;
background:#eadfc7}.poses{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px}
@media(max-width:900px){.comparison{display:block}header{padding:10px}main{padding:0}
section>h2,section>p,article>h3,article>small,main>h2{margin-left:10px}}
</style><header><h1>bop Math · визуальная приёмка</h1>
<p>Синтетические данные и офлайн-модель чата. Размеры кнопок, поля и области прокрутки
приближены к клиентам. Это HTML, а не снимки Telegram.</p>
<label>Окно модели <select id="viewport">
<option value="360,780,316">Мобильное · 360</option>
<option selected value="390,844,346">Мобильное · 390</option>
<option value="430,932,386">Мобильное · 430</option>
<option value="606,658,520">Telegram Web · 1366 × 768</option>
<option value="686,970,560">Telegram Web · 1920 × 1080</option>
<option value="586,658,490">Telegram Desktop · 1366 × 768</option>
<option value="686,970,540">Telegram Desktop · 1920 × 1080</option>
</select></label><p></p><nav>''' + headers
        + '</nav></header><main><h2 id="poses">Подключённые позы</h2><div class="poses">' + contact
        + '</div>' + "".join(sections) + '''</main><script>
const select=document.querySelector('#viewport');
function resize(){const [w,h,m]=select.value.split(','), s=document.documentElement.style;
s.setProperty('--viewport',w+'px');s.setProperty('--height',h+'px');s.setProperty('--media',m+'px')}
function updateMeasurement(chat){
const img=chat.querySelector('.photo img'), box=img?.getBoundingClientRect();
const media=box ? 'Медиа '+Math.round(box.width)+' × '+Math.round(box.height)+' px · ' : '';
const content=chat.scrollHeight, visible=chat.clientHeight;
chat.nextElementSibling.textContent=media+'сообщение '+content+' px, область '+visible+' px'+
  (content>visible+2 ? ' · нужна прокрутка':'');
}
const observer=new ResizeObserver(entries=>entries.forEach(entry=>updateMeasurement(entry.target)));
document.querySelectorAll('.chat').forEach(chat=>observer.observe(chat));
select.addEventListener('change',resize);resize();
</script></html>''', encoding="utf-8",
    )


def additional_examples() -> list[dict]:
    family = next(skill for skill, number in adaptive.catalog().items() if number == 18)
    reason = SelectionReason(0, family, 18, "Стоит повторить", 0.8)
    replay_id = error_replay.replay_token(UUID(int=42))
    history = [
        {"title": "Квадратные уравнения с ограничением на допустимые значения переменной",
         "number": 20, "outcome": "Проверено", "repeat_kind": i == 2, "id": i,
         "issued_at": datetime(2026, 11, i, tzinfo=UTC)}
        for i in range(1, 4)
    ]
    results_link = [("Мой прогресс", "progress:summary")]
    written_link = [("История письменных работ", "progress:works:0")]
    return [
        examples.render_case(
            "written-progress", part2_progress._written_number_card(20, {}, ()),
            part2.keyboard([written_link, results_link]),
        ),
        examples.render_case(
            "written-progress-dense", part2_progress._written_number_card(20, {
                "issued": 12, "skipped": 1, "first_full": 3, "first_graded": 7,
                "first_points": 9, "checked": 9, "points": 12, "revisions": 2,
                "zeros": 1, "ones": 4, "twos": 4,
                "subtypes": [{"title": history[0]["title"], "first_graded": 7, "first_full": 3}],
            }, ()),
            part2.keyboard([written_link, results_link]),
        ),
        examples.render_case("written-works", part2_progress._works_card([], 0),
                             part2.keyboard([results_link])),
        examples.render_case(
            "written-works-dense", part2_progress._works_card(history, 0),
            part2.keyboard([[(str(row["id"]), f"progress:work:{row['id']}:1:0")
                             for row in history], results_link]),
        ),
        examples.render_case(
            "personal-choice", adaptive.personal_choice_card(reason),
            InlineKeyboardMarkup(inline_keyboard=[]),
            note="Клавиатура находится у следующего сообщения с условием задачи.",
        ),
        examples.render_case(
            "error-review", error_replay.error_review_card(18, "solved"),
            error_replay._keyboard(replay_id, completed=True),
        ),
        examples.render_case(
            "error-review-corrected", error_replay.error_review_card(18, "solved", corrected=True),
            error_replay._keyboard(replay_id, completed=True),
        ),
        examples.render_case("main-menu-resume", menu.main_menu_card(has_session=True),
                             menu.main_menu(has_session=True)),
        examples.render_case("welcome-resume", menu.welcome_card(has_session=True),
                             menu.main_menu(has_session=True)),
    ]


def apply_dispatcher_captures(cases: list[dict]) -> dict:
    path = OUT / "dispatcher.json"
    if not path.exists():
        return {}
    evidence = json.loads(path.read_text(encoding="utf-8"))
    existing = {item["name"] for item in cases}
    for name in evidence:
        if name in existing:
            continue
        cases.append({
            "name": name, "title": examples.TITLES[name], "image": f"png/{name}.png",
            "pose": "thinking",
        })
    for item in cases:
        name = item["name"]
        if name not in evidence:
            continue
        proof = evidence[name]
        destination = OUT / item["image"]
        captured = OUT / "dispatcher" / f"{name}.png"
        data = captured.read_bytes()
        if sha256(data).hexdigest() != proof["sha256"]:
            raise ValueError(f"Bot API image and recorded hash differ: {name}")
        if item.get("route_source") and destination.read_bytes() != data:
            raise ValueError(f"Packaged image differs from Bot API payload: {name}")
        destination.write_bytes(data)
        with Image.open(destination) as image:
            item["size"] = list(image.size)
            item["displayed_heights"] = {
                str(width): round(image.height * (width - 2 * examples.MESSAGE_INSET) / image.width)
                for width in examples.WIDTHS
            }
        item.update({key: proof[key] for key in ("keyboard", "callback_data", "caption")})
    return evidence


async def outcome_pose_examples(cases: list[dict]) -> list[dict]:
    seen = {item.get("pose") for item in cases}
    specs = (
        ("Уверенное одобрение", "arms-crossed-confident", 5, 5, 5, ()),
        ("Спокойное одобрение", "coffee-left", 5, 5, 5, ()),
        ("Спокойная реакция после трудной тренировки", "coffee-right", 5, 1, 0, (1, 2, 3, 4)),
        ("Смешанный результат", "shrug-skeptical", 5, 3, 2, (3,)),
        ("Трудный итог", "hands-on-head-confused", 5, 1, 0, (1, 2, 3, 4)),
    )
    results = []
    for title, asset, issued, solved, independent, wrong in specs:
        if asset in seen:
            continue
        for index in range(80):
            name = f"pose-{asset}"
            card, markup, caption = await examples.handler_result(
                issued=issued, solved=solved, independent=independent, wrong_positions=wrong,
                session=uuid5(examples.SESSION, f"{name}-{index}"),
            )
            if pose_for_card(card) == asset or (
                (selected := select_voice(card)) is not None and selected.asset == asset
            ):
                examples.TITLES[name] = title
                sample = examples.render_case(name, card, markup, caption, wrong_positions=wrong)
                if sample["pose"] == asset:
                    results.append(sample)
                    break
    return results


async def main() -> None:
    examples.OUT = OUT
    examples.TITLES.update(SCREENS)
    cases = await examples.collect_cases()
    cases = menu_examples() + cases + journal_examples() + additional_examples()
    for item in cases:
        if item["name"] == "progress-overview-empty":
            item["pose"] = "peek-bottom-up"
        elif item["name"] == "progress-overview-dense":
            item["pose"] = "tablet-focused"
    cases.extend(await outcome_pose_examples(cases))
    baseline_path = OUT / "before" / "manifest.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    captures = apply_dispatcher_captures(cases)
    write_html(cases, baseline, captures)
    (OUT / "manifest.json").write_text(
        json.dumps({"baseline_sha": BASE, "cases": cases, "dispatcher": captures},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(f"{len(cases)} gallery cases: {OUT / 'index.html'}")


if __name__ == "__main__":
    token = test_settings.set(Settings(
        _env_file=None, oge_adaptive_enabled=True, oge_part2_enabled=True,
        oge_visual_learner_enabled=True,
    ))
    try:
        asyncio.run(main())
    finally:
        test_settings.reset(token)
