"""Visible reasoning features of reviewed statement triples."""

from collections.abc import Mapping


def axes(family: str, snapshot: Mapping[str, object]) -> dict[str, str]:
    items = snapshot.get("statements")
    if not isinstance(items, list) or len(items) != 3:
        return {}
    if not all(isinstance(item, dict) for item in items):
        return {}
    phrases = [str(item.get("statement", "")).lower() for item in items]
    universal = any(
        word in phrase for phrase in phrases
        for word in ("любо", "всегда", "кажд", "обязательно")
    )
    converse = any("если" in phrase or "достаточно" in phrase for phrase in phrases)
    existence = any("существует" in phrase or "может" in phrase for phrase in phrases)
    return {
        "Обоснование": "две истины и контрпример"
        if sum(item.get("is_true") is True for item in items) == 2
        else "два контрпримера и истина",
        "Форма высказываний": " и ".join(label for flag, label in (
            (universal, "общность"), (converse, "условие и следствие"),
            (existence, "существование"),
        ) if flag) or "свойства фигур",
        "Темы утверждений": "несколько подтем"
        if len({item.get("topic") for item in items}) > 1 else "одна подтема",
    }
