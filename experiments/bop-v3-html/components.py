"""Reusable offline templates for the three learner-card families."""

from __future__ import annotations

from base64 import b64encode
from contextvars import ContextVar
from dataclasses import replace
from functools import lru_cache
from html import escape as e
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from app.bot.visual_models import VisualCard, VisualEntry, pose_for_card

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
POSES = ROOT / "app/bot/visual_assets/bop"
FONTS = {"Oswald": (200, 700), "Onest": (100, 900), "GolosText": (400, 900)}
LINKED_ASSETS: ContextVar[bool] = ContextVar("linked_assets", default=False)

OUTCOMES = (
    ("self", "Самостоятельно"), ("other", "Другие верные"),
    ("unsolved", "Не решено"), ("skip", "Пропущено"),
)
ICONS = {
    "practical": '<path d="M11 5h24l10 10v35H11zM35 5v10h10M17 39h21M17 32h6v-8h14" />'
                 '<path class="ink" d="M24 24h13v13" />',
    "algebra": '<path d="M7 46h44M13 51V8m-4 5 4-5 4 5m29 29 5 4-5 4" />'
               '<path class="ink" d="M13 41c13 0 24-10 34-28" />',
    "geometry": '<circle cx="29" cy="29" r="22"/>'
                '<path class="ink" d="M10 40h38L30 7z" /><circle cx="30" cy="7" r="2" />',
    "next": '<path d="M8 28h36M29 12l16 16-16 16" />',
}


@lru_cache(maxsize=32)
def data_url(path: Path, mime: str) -> str:
    return f"data:{mime};base64,{b64encode(path.read_bytes()).decode('ascii')}"


@lru_cache(maxsize=16)
def portrait(pose: str) -> str:
    if not pose.isascii() or not all(c.isalpha() or c == "-" for c in pose):
        raise ValueError("Invalid pose identifier")
    with Image.open(POSES / f"{pose}.png") as image, BytesIO() as data:
        visible = image.getchannel("A").getbbox()
        if visible is None:
            raise ValueError("Empty Bop asset")
        # Crop only transparent margins. Preserve every visible pixel and orientation.
        image.crop(visible).save(data, "PNG")
        return "data:image/png;base64," + b64encode(data.getvalue()).decode("ascii")


@lru_cache(maxsize=2)
def stylesheet(linked: bool = False) -> str:
    fonts = []
    for family, (low, high) in FONTS.items():
        src = (f"/fonts/{family}.ttf" if linked else
               data_url(HERE / "fonts" / f"{family}.ttf", "font/ttf"))
        fonts.append(f'@font-face{{font-family:{family};src:url("{src}");'
                     f'font-weight:{low} {high};font-display:block}}')
    return "".join(fonts) + (HERE / "cards.css").read_text(encoding="utf-8")


def document(title: str, markup: str, profile: str = "oswald") -> str:
    if profile not in {"oswald", "onest", "golos"}:
        raise ValueError(f"Unknown face profile {profile}")
    return (
        '<!doctype html><html lang="ru"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" '
        'content="default-src \'none\'; img-src data:; font-src data:; '
        'style-src \'unsafe-inline\'">'
        f'<title>{e(title)}</title><style>{stylesheet()}</style>'
        f'<body class="{profile}">{markup}</body></html>'
    )


def icon(name: str) -> str:
    return f'<svg class="icon" viewBox="0 0 58 58" aria-hidden="true">{ICONS[name]}</svg>'


def brand() -> str:
    return '<div class="brand"><b>bop Math</b><span aria-hidden="true"></span></div>'


def heading(card: VisualCard) -> str:
    return f'<header><h1>{e(card.title)}</h1><p>{e(card.subtitle)}</p></header>'


def figure(card: VisualCard, *, speech: bool = True) -> str:
    pose = pose_for_card(card)
    if not pose:
        return ""
    art = f"/art/{e(pose)}.png" if LINKED_ASSETS.get() else portrait(pose)
    quote = card.voice.text if speech and card.voice else ""
    bubble = f'<blockquote>{e(quote)}</blockquote>' if quote else ""
    return (f'<figure class="bop" data-pose="{e(pose)}"><img alt="" src="{art}">'
            f'{bubble}</figure>')


def score(correct: int, total: int, label: str, percent: str = "") -> str:
    if not 0 <= correct <= total:
        raise ValueError("Invalid score")
    caption = f'<small>{e(label)}</small>'
    if not total:
        return '<div class="score empty"><b>—</b><small>Пока нет ответов</small></div>'
    scale = f'<span class="rate">{e(percent)}</span>' if percent else ""
    return (f'<div class="score"><div class="score-line"><b>{correct}</b>'
            f'<span>из {total}</span></div><div class="score-caption">{caption}{scale}</div></div>')


def arc(correct: int, total: int) -> str:
    if not 0 <= correct <= total:
        raise ValueError("Invalid score")
    if not total:
        return ""
    path = 'd="M12 96 A84 84 0 0 1 180 96" pathLength="100"'
    fill = (f'<path class="filled" {path} stroke-dasharray="{100 * correct / total:.7g} 100"/>'
            if correct else "")
    return (f'<svg class="arc" viewBox="0 0 192 103" aria-hidden="true">'
            f'<path {path}/>{fill}</svg>')


def progress_score(correct: int, total: int, percent: str) -> str:
    value = score(correct, total, "верно", percent)
    if total < 100:
        return f'<div class="gauge">{arc(correct, total)}{value}</div>'
    filled = f'<i class="self" style="flex:{correct}"></i>' if correct else ""
    remaining = f'<i style="flex:{total - correct}"></i>' if correct < total else ""
    return (f'<div class="gauge wide">{value}<div class="bands" aria-hidden="true">'
            f'{filled}{remaining}</div></div>')


def portion(values: tuple[tuple[str, int, str], ...], label: str = "") -> str:
    if any(value < 0 for _, value, _ in values):
        raise ValueError("Negative count")
    bands = "".join(f'<i class="{kind}" style="flex:{value}"></i>'
                    for kind, value, _ in values if value)
    if not bands:
        return ""
    numbers = "".join(f'<span><b>{value}</b> {e(title)}</span>'
                      for _, value, title in values)
    heading = f'<h3>{e(label)}</h3>' if label else ""
    return (f'<div class="proportion">{heading}<div class="bands" aria-hidden="true">'
            f'{bands}</div><div class="band-labels">{numbers}</div></div>')


def marks(count: int, total: int) -> str:
    if not 0 <= count <= total:
        raise ValueError("Invalid progress")
    if not total:
        return ""
    if total > 12:
        return (f'<div class="bands marks" aria-hidden="true"><i class="self" style="flex:{count}">'
                f'</i><i style="flex:{total - count}"></i></div>')
    pieces = "".join(f'<i class="{"self" if index < count else ""}"></i>'
                     for index in range(total))
    return f'<div class="marks" aria-hidden="true">{pieces}</div>'


def result_marks(counts: tuple[int, ...]) -> str:
    if any(count < 0 for count in counts):
        raise ValueError("Negative result")
    result = []
    total = sum(counts)
    for (kind, _), count in zip(OUTCOMES, counts, strict=True):
        if total <= 12:
            result.extend(f'<i class="{kind}"></i>' for _ in range(count))
        elif count:
            result.append(f'<i class="{kind}" style="flex:{count}"></i>')
    return f'<div class="result-marks" aria-hidden="true">{"".join(result)}</div>'


def distribution(counts: tuple[int, ...]) -> str:
    legend = []
    zero = []
    for (kind, title), count in zip(OUTCOMES, counts, strict=True):
        if count:
            legend.append(f'<li><i class="{kind}"></i><b>{count}</b> {title.lower()}</li>')
        else:
            zero.append(title.lower())
    zero_line = f'<p class="zero">0 · {" / ".join(zero)}</p>' if zero else ""
    return f'<ul class="distribution">{"".join(legend)}</ul>{zero_line}'


def recommendation(title: str, entries: tuple[VisualEntry, ...]) -> str:
    if not entries:
        return ""
    content = "".join(f'<p>{e(entry.label)}</p>' for entry in entries)
    return (f'<section class="next">{icon("next")}<div><h2>{e(title)}</h2>'
            f'{content}</div></section>')


def catalogue_v3(card: VisualCard) -> VisualCard:
    from app.bot.trainings import TRAININGS

    if card.screen != "numbers":
        return card
    names = {str(training.number): training.title for training in TRAININGS}
    return replace(card, v3=True, sections=tuple(
        replace(section, entries=tuple(replace(entry, label=names[entry.key])
                                      for entry in section.entries))
        if section.layout != "practical" else section
        for section in card.sections
    ))


def catalogue(card: VisualCard) -> str:
    groups = []
    for section, art in zip(card.sections, ("practical", "algebra", "geometry"), strict=True):
        if section.layout == "practical":
            keys = [entry.key for entry in section.entries]
            grouped = "1–5" if keys == list("12345") else ", ".join(keys)
            groups.append(f'<section class="catalogue-group practical">{icon(art)}<div>'
                          f'<h2>{e(section.title)}</h2><p>№{e(grouped)} · Общий сюжет</p>'
                          '</div></section>')
            continue
        topics = "".join(f'<li><b>{e(entry.key)}</b><span>{e(entry.label)}</span></li>'
                         for entry in section.entries)
        groups.append(f'<section class="catalogue-group">{icon(art)}<div>'
                          f'<h2>{e(section.title)}</h2><ul class="topics">{topics}</ul>'
                          '</div></section>')
    alignment = " left" if pose_for_card(card) == "coffee-right" else ""
    return (f'<article class="card catalogue{alignment}">{brand()}'
            f'<div class="hero">{heading(card)}{figure(card)}</div>'
            f'<div class="catalogue-body">{"".join(groups)}</div></article>')


def topic(row: dict[str, Any]) -> str:
    correct, answered = row.get("correct", 0), row.get("answered_tasks", 0)
    state = {"gap": "gap", "reopened": "gap", "practice": "working",
             "confirmed": "mastered"}.get(row.get("diagnosis_key"), "")
    diagnosis = e(row.get("diagnosis") or ("Нет данных" if not answered else ""))
    detail = (f'<div class="topic-meter"><b>{correct}/{answered}</b>{marks(correct, answered)}'
              f'</div>' if answered else "")
    return (f'<li class="topic {state}"><div><h3>{e(row["name"])}</h3>'
            f'<p>{diagnosis}</p></div>{detail}</li>')


def progress_card(
    card: VisualCard, values: dict[str, Any], rows: list[dict[str, Any]],
    gaps: tuple[int, int, int],
) -> str:
    answered, correct = values.get("answered_tasks", 0), values.get("correct", 0)
    lower = card.voice_event == "progress_repeat_error" and bool(card.voice and card.voice.text)
    attempts = portion((
        ("self", values.get("first_correct", 0), "с первой"),
        ("other", values.get("second_correct", 0), "со второй"),
        *((("skip", values["unknown_correct_attempt"], "неизвестно"),)
          if values.get("unknown_correct_attempt") else ()),
    ), "Верные ответы по попыткам")
    aid = portion((
        ("self", values.get("unassisted_correct", 0), "без подсказки"),
        ("other", values.get("assisted_correct", 0), "с подсказкой"),
        *((("skip", values["unknown_assistance"], "неизвестно"),)
          if values.get("unknown_assistance") else ()),
    ), "Подсказки в верных ответах")
    activity = (
        f'<p class="activity"><b>{values.get("issued", 0)}</b> выдано · '
        f'<b>{values.get("skipped", 0)}</b> пропущено'
    )
    if values.get("hints_used") or values.get("solutions_viewed"):
        activity += (f' · <b>{values.get("hints_used", 0)}</b> подсказки · '
                     f'<b>{values.get("solutions_viewed", 0)}</b> разборы')
    for metric in card.metrics[2:]:
        activity += f' · <b>{e(metric.value)}</b> {e(metric.label).lower()}'
    topics = ""
    if rows:
        items = []
        for row in rows:
            content = topic(row)
            if lower and row.get("diagnosis_key") in {"gap", "reopened"}:
                # The builder only selects this event when one visible gap exists.
                content = content.removesuffix("</li>") + figure(card) + "</li>"
            items.append(content)
        topics = f'<section><h2>Типы задач</h2><ul class="topics">{"".join(items)}</ul></section>'
    breakdown = (f'<section class="how"><h2>Как решал</h2>{attempts}{aid}</section>'
                 if attempts or aid else "")
    gap_line = ""
    if any(gaps):
        gap_line = ('<section><h2>Пробелы</h2><ul class="gaps">' + "".join(
            f'<li><i class="{kind}"></i><b>{count}</b> {title}</li>'
            for kind, title, count in zip(("gap", "working", "mastered"),
                                         ("открыто", "закрепляются", "закрыто"), gaps, strict=True)
        ) + "</ul></section>")
    return (f'<article class="card progress{" lower" if lower else ""}">{brand()}'
            f'<div class="hero"><div>{heading(card)}'
            f'{progress_score(correct, answered, card.metrics[1].value)}</div>'
            f'{"" if lower else figure(card)}</div>{activity}</p>'
            f'{topics}{breakdown}{gap_line}<p class="footnote">{e(card.hint)}</p></article>')


def result_card(card: VisualCard) -> str:
    result = card.breakdown
    if result is None:
        raise ValueError("Missing result")
    counts = (result.independent, result.assisted, result.unsolved, result.skipped)
    items = "".join(f'<li class="topic"><div><h3>{e(item.label)}</h3>'
                    f'<p>{e(item.status)}</p></div><div class="topic-meter"><b>{item.count}/'
                    f'{item.target}</b>{marks(item.count, item.target)}</div></li>'
                    for item in card.practice)
    practice = (
        f'<section><h2>Закрепление</h2><ul class="topics">{items}</ul></section>' if items else ""
    )
    next_step = "".join(recommendation(section.title, section.entries) for section in card.sections)
    lower = pose_for_card(card) in {"thinking", "arms-crossed-confident"} and bool(next_step)
    main_score = score(result.independent + result.assisted, result.total, "решено верно")
    note = card.note
    if not note and "strong_verified" in card.voice_facts:
        note = "Без подсказок и разборов"
    stats = f'<p class="activity">{e(note)}</p>' if note else ""
    return (f'<article class="card result{" lower" if lower else ""}">{brand()}'
            '<div class="hero"><div>'
            f'{heading(card)}{main_score}</div>{"" if lower else figure(card)}</div>'
            f'{result_marks(counts)}{distribution(counts)}{stats}{practice}'
            f'<div class="follow-up">{next_step}{figure(card) if lower else ""}</div>'
            f'<p class="footnote">{e(card.hint)}</p></article>')
