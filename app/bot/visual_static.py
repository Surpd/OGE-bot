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
    return card.screen in STATIC_SCREENS and not card.personalized and card.pose is None


def static_path(card: VisualCard) -> Path:
    if card.screen == "welcome":
        return WELCOME_COVER
    payload = asdict(card)
    payload["artwork_version"] = STATIC_ARTWORK_VERSION
    payload["pose"] = pose_for_card(card)
    for field in ("result_id", "result_scope", "recommendation_action", "voice",
                  "voice_event", "voice_facts"):
        if not payload.get(field):
            payload.pop(field, None)
    content = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fingerprint = sha256(content.encode("utf-8")).hexdigest()[:20]
    return STATIC_DIRECTORY / f"{card.screen.replace('_', '-')}-{fingerprint}.png"
