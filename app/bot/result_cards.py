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
    reviewed: int = 0, unfinished: int = 0, first_pass_only: bool = False, known_repeat: int = 0,
    recommendation_reason: str = "", recommendation_title: str = "Следующий шаг",
) -> VisualCard:
    breakdown = VisualBreakdown(
        independent, solved - independent, issued - solved - skipped, skipped,
        retry_only, hint_only, retry_and_hint, reviewed, unfinished, first_pass_only, known_repeat,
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
            counts = "\n".join(f"{metric.label}: {metric.value}" for metric in
                               practice_metrics(card.practice))
            blocks.append(("stats", f"{counts}\nПодробнее — «Все типы»."))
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


def practice_metrics(items: tuple[VisualPractice, ...]) -> tuple[VisualMetric, ...]:
    labels = {
        "new": "Закрепил", "restored": "Восстановил серию", "confirmed_again": "Закрепил снова",
        "review": "Подтвердил", "advanced": "Продвинулся", "interrupted": "Серия прервана",
        "difficulty": "Стоит повторить", "check": "Стоит проверить",
    }
    counts = Counter(item.change for item in items)
    metrics = tuple(VisualMetric(str(counts[key]), label) for key, label in labels.items()
                    if counts[key])
    unspecified = [item for item in items if item.change not in labels]
    if not unspecified:
        return metrics
    fallback = Counter("Закреплён" if item.confirmed else "Есть серия" for item in unspecified)
    return (*metrics, *(VisualMetric(str(count), label) for label, count in fallback.items()))
