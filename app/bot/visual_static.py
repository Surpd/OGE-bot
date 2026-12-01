"""Resolve packaged artwork against the exact on-screen copy and catalogue."""

import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from app.bot.visual_models import VisualCard, pose_for_card

STATIC_DIRECTORY = Path(__file__).with_name("visual_assets") / "static"
WELCOME_COVER = STATIC_DIRECTORY / "welcome.png"
STATIC_ARTWORK_VERSION = 2
STATIC_SCREENS = frozenset({
    "welcome", "menu", "trainings", "numbers", "part2", "stories", "types", "progress_numbers",
})


def is_static(card: VisualCard) -> bool:
    return (not card.v3 and card.screen in STATIC_SCREENS and not card.personalized
            and card.pose is None)


def static_path(card: VisualCard) -> Path:
    if card.screen == "welcome":
        return WELCOME_COVER
    payload = asdict(card)
    payload.pop("progress")
    payload.pop("tiles")
    for section in payload["sections"]:
        for entry in section["entries"]:
            entry.pop("meter")
    payload["artwork_version"] = STATIC_ARTWORK_VERSION
    payload["pose"] = pose_for_card(card)
    if not card.v3:
        payload.pop("v3")
    else:
        payload["artwork_version"] = 1
        payload.pop("personalized")
        payload.pop("voice_event")
        payload.pop("recommendation_action")
        payload.pop("voice_facts")
    for field in ("result_id", "result_scope", "recommendation_action", "voice",
                  "voice_event", "voice_facts"):
        if not payload.get(field):
            payload.pop(field, None)
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fingerprint = sha256(content.encode("utf-8")).hexdigest()[:20]
    directory = STATIC_DIRECTORY / "v3" if card.v3 else STATIC_DIRECTORY
    return directory / f"{card.screen.replace('_', '-')}-{fingerprint}.png"


def prebuilt_path(card: VisualCard) -> Path | None:
    if is_static(card):
        return static_path(card)
    if card.v3 and card.screen in {"menu", "numbers"} and card.voice is not None:
        path = static_path(card)
        if path.is_file():
            return path
    return None
