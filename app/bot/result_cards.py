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

TRAINING_PROGRESS = "Прогресс за тренировку"
PRACTICE_PAGE_SIZE = 5
_PRACTICE_GROUPS = (
    ("Новые закрепления", {"new"}),
    ("Продвижение", {"advanced"}),
    ("Восстановление", {"restored", "restarted", "confirmed_again"}),
    ("Подтверждение после перерыва", {"review"}),
    ("Прерванные серии", {"interrupted"}),
    ("Затруднения и проверка", {"difficulty", "check"}),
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
            blocks.append(("stats", f"{counts}\nПодробнее — «{TRAINING_PROGRESS}»."))
        else:
            blocks.extend(("stats", practice_row_text(item)) for item in card.practice)
    for section in card.sections:
        blocks.append(("section", section.title))
        blocks.extend(("recommendation", "\n".join(filter(None, (entry.label, entry.detail))))
                      for entry in section.entries)
    if card.hint:
        blocks.append(("instruction", card.hint))
    return TrainingMessage(*blocks)


def practice_transition(item: VisualPractice, *, text: bool = False) -> str:
    def value(count: int) -> str:
        return f"{count} из {item.target}" if text else f"{count}/{item.target}"

    if not item.series:
        return value(item.count) if item.show_meter else ""
    if len(item.series) <= 2 and max(map(len, item.series)) <= 4:
        return "\n".join(" → ".join(map(value, path)) for path in item.series)
    return f"До {value(item.series[0][0])}\nПосле {value(item.count)}"


def practice_note(item: VisualPractice, *, grouped: bool = False) -> str:
    has_detail = (
        item.earlier_milestone or item.interruptions and item.change != "interrupted"
        or item.change in {"restored", "confirmed_again", "difficulty", "check"}
    )
    if grouped and not has_detail:
        return ""
    return item.short_status if item.series else item.status


def practice_row_text(item: VisualPractice, *, grouped: bool = False) -> str:
    transition = practice_transition(item, text=True)
    status = practice_note(item, grouped=grouped)
    return "\n".join(filter(None, (item.label, transition, f"{status}." if status else "")))


def featured_practice(items: tuple[VisualPractice, ...]) -> tuple[VisualPractice, ...]:
    if len(items) <= 3:
        return items
    priority = ("advanced", "restarted", "restored", "new", "confirmed_again", "review",
                "interrupted", "difficulty", "check")
    return tuple(sorted(items, key=lambda item: (
        priority.index(item.change) if item.change in priority else len(priority)
    ))[:2])


def practice_groups(
    items: tuple[VisualPractice, ...],
) -> tuple[tuple[str, tuple[VisualPractice, ...]], ...]:
    groups = [(title, tuple(item for item in items if item.change in keys))
              for title, keys in _PRACTICE_GROUPS]
    return tuple((title, group) for title, group in groups if group)


def practice_page(
    items: tuple[VisualPractice, ...], page: int, first: int, end: int, *, whole: bool,
    topic: str = "",
) -> tuple[VisualCard, int] | None:
    ordered = tuple(item for _, group in practice_groups(items) for item in group)
    pages = max(1, (len(ordered) + PRACTICE_PAGE_SIZE - 1) // PRACTICE_PAGE_SIZE)
    if not 0 <= page < pages:
        return None
    start = page * PRACTICE_PAGE_SIZE
    position = f"Задание {end}" if first + 1 == end else f"Задания {first + 1}–{end}"
    subtitle = f"{'Вся тренировка' if whole else 'Блок тренировки'} · {position.lower()}"
    if topic:
        subtitle = f"{topic}\n{subtitle}"
    return VisualCard(
        "training_progress", TRAINING_PROGRESS, subtitle,
        practice=ordered[start:start + PRACTICE_PAGE_SIZE], personalized=True,
        note="Серии и закрепление остались прежними." if not ordered else "",
        hint=f"Страница {page + 1} из {pages}" if pages > 1 else "",
    ), pages


def practice_fallback(card: VisualCard) -> TrainingMessage:
    blocks: list[tuple[Role, str]] = [("title", card.title), ("position", card.subtitle)]
    for heading, items in practice_groups(card.practice):
        blocks.append(("section", heading))
        blocks.extend(("stats", practice_row_text(item, grouped=True)) for item in items)
    if card.note:
        blocks.append(("stats", card.note))
    if card.hint:
        blocks.append(("stats", card.hint))
    return TrainingMessage(*blocks)


def practice_metrics(items: tuple[VisualPractice, ...]) -> tuple[VisualMetric, ...]:
    labels = {
        "new": "Закрепил", "restored": "Восстановил серию", "confirmed_again": "Закрепил снова",
        "review": "Подтвердил", "advanced": "Продвинулся", "restarted": "Начал серию заново",
        "interrupted": "Серия прервана",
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
