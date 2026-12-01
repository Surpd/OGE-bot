"""Shared fixture inputs and semantic components for the rendering comparison."""

from dataclasses import dataclass
from html import escape

from components import brand, figure, heading

from app.bot.visual_models import VisualCard, VisualMetric, VisualSection


@dataclass(frozen=True)
class Scene:
    name: str
    family: str
    title: str
    markup: str


def editorial(card: VisualCard) -> str:
    """V3 proposals for the three families absent from the HTML pilot."""
    mode = {"menu": "menu", "progress_summary": "overview", "progress_journal": "journal"}
    arrangement = " compact-art" if card.screen == "progress_journal" else ""
    if card.screen == "menu" and card.voice is not None and card.voice.asset.startswith("peek"):
        arrangement = " invitation"
    sections = []
    for section in card.sections:
        entries = []
        for entry in section.entries:
            label, detail, value, key = map(escape, (entry.label, entry.detail, entry.value,
                                                      entry.index or entry.key))
            tone = escape(entry.tone)
            status = f'<b class="status {tone}">{value}</b>' if value else ""
            meter = ""
            if card.screen == "progress_summary" and "/" in value:
                numerator, denominator = map(int, value.split("/"))
                if denominator:
                    meter = (f'<span class="meter" aria-hidden="true">'
                             f'<i style="width:{100 * numerator / denominator:.6f}%"></i></span>')
            entries.append(
                f'<li class="entry"><b class="index">{key}</b><div><h3>{label}</h3>'
                f'<p>{detail}</p></div><aside>{status}{meter}</aside></li>'
            )
        sections.append(f'<section><h2>{escape(section.title)}</h2>'
                        f'<ul class="entries">{"".join(entries)}</ul></section>')
    metrics = "".join(f'<li><b>{escape(metric.value)}</b><span>{escape(metric.label)}</span></li>'
                      for metric in card.metrics)
    metrics = f'<ul class="summary-metrics">{metrics}</ul>' if metrics else ""
    return (f'<article class="card editorial {mode[card.screen]}{arrangement}">{brand()}'
            f'<div class="hero">{heading(card)}{figure(card)}</div>{metrics}{"".join(sections)}'
            f'<p class="footnote">{escape(card.note)}</p><p class="footnote">'
            f'{escape(card.hint)}</p></article>')


def summary_card(total, rows) -> VisualCard:
    return VisualCard(
        "progress_summary", "Мой прогресс", "Первая часть · №1–19",
        metrics=tuple(VisualMetric(value, label) for value, label in total),
        sections=(VisualSection("По номерам", tuple(rows)),) if rows else (),
        note="" if rows else "Здесь появится статистика после первой тренировки.",
        v3=True, pose="tablet-focused",
    )
