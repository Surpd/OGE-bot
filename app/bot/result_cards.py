"""Shared result layout for known aggregate outcomes and optional practice feedback."""

from collections import Counter

from app.bot.math_layout import Role, TrainingMessage
from app.bot.visual_models import (
    VisualBreakdown,
    VisualCard,
    VisualEntry,
    VisualMetric,
    VisualPractice,
    VisualSection,
)


def result_card(
    heading: str, issued: int, solved: int, independent: int, skipped: int, *, subtitle: str = "",
    practice: tuple[VisualPractice, ...] = (), recommendation: str = "", note: str = "",
    hint: str = "", result_id: str = "", result_scope: str = "",
    recommendation_action: str = "", voice_event: str = "",
    voice_facts: tuple[str, ...] = (),
    retry_only: int = 0, hint_only: int = 0, retry_and_hint: int = 0,
    reviewed: int = 0, unfinished: int = 0, first_pass_only: bool = False,
    recommendation_reason: str = "", recommendation_title: str = "Следующий шаг",
) -> VisualCard:
    breakdown = VisualBreakdown(
        independent, solved - independent, issued - solved - skipped, skipped,
        retry_only, hint_only, retry_and_hint, reviewed, unfinished, first_pass_only,
    )
    breakdown.groups()
    return VisualCard(
        "training_result", heading, subtitle,
        metrics=(
            VisualMetric(f"{solved}/{issued}", "Решено верно", "good"),
            VisualMetric(f"{independent}/{issued}",
                         "С первой без подсказки" if first_pass_only else "Самостоятельно"),
        ),
        sections=(VisualSection(
            recommendation_title, (VisualEntry(recommendation, detail=recommendation_reason),),
        ),) if recommendation else (),
        note=note, hint=hint,
        breakdown=breakdown,
        practice=practice,
        result_id=result_id, result_scope=result_scope,
        recommendation_action=recommendation_action,
        voice_event=voice_event,
        voice_facts=voice_facts,
    )


def result_fallback(card: VisualCard, *, summarize_types: bool = False) -> TrainingMessage:
    breakdown = card.breakdown
    assert breakdown is not None
    blocks: list[tuple[Role, str]] = [("title", card.title)]
    if card.subtitle:
        blocks.append(("position", card.subtitle))
    blocks.append(("stats", "\n".join((
        f"Решено верно: {breakdown.independent + breakdown.assisted} из {breakdown.total}",
        *(f"{label}: {count} из {breakdown.total}" if tone == "accent" else f"{label}: {count}"
          for tone, count, label in breakdown.groups()),
    ))))
    if card.note:
        blocks.append(("stats", card.note))
    if card.practice:
        blocks.append(("section", "Что изменилось по типам"))
        if summarize_types:
            blocks.append(("stats", practice_summary(card.practice, "Все изменения")))
        else:
            blocks.extend(("stats", f"{item.label}\n{item.status}.") for item in card.practice)
    for section in card.sections:
        blocks.append(("section", section.title))
        blocks.extend(("recommendation", "\n".join(filter(None, (entry.label, entry.detail))))
                      for entry in section.entries)
    if card.hint:
        blocks.append(("instruction", card.hint))
    return TrainingMessage(*blocks)


def result_caption(card: VisualCard, intro: str = "") -> tuple[str | None, bool]:
    """Keep the media caption short and expose every remaining type via its action."""
    return intro or None, len(card.practice) > 3


def practice_summary(items: tuple[VisualPractice, ...], prefix: str = "Ещё") -> str:
    labels = {
        "new": "закрепление", "restored": "восстановление", "confirmed_again": "закрепление снова",
        "review": "подтверждение", "advanced": "продвижение", "interrupted": "прерванная серия",
        "difficulty": "стоит повторить", "check": "стоит проверить",
    }
    counts = Counter(labels.get(item.change, "закрепление") for item in items)
    details = ", ".join(f"{label} — {count}" for label, count in counts.items())
    return f"{prefix}: {details}. Подробнее — «Все типы»."
