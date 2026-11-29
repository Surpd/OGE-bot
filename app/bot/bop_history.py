"""Durable selections and bounded confirmed final-card history."""

import json
from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app.adaptive.session import Session
from app.bot.bop_voice import VoiceSelection, restore_voice, select_voice, voice_for_card
from app.bot.visual_models import VisualCard

_HISTORY_LIMIT = 64
_RARE_GAP = 9


def result_key(result_id: str) -> tuple[UUID, str] | None:
    session, separator, part = result_id.partition(":")
    block = part.removeprefix("block:")
    if not separator or not (
        part == "final" or part.startswith("block:") and
        block.isascii() and block.isdecimal() and len(block) <= 9
    ):
        return None
    try:
        return UUID(session), part
    except ValueError:
        return None


def _encode(selection: VoiceSelection | None) -> dict[str, str]:
    return {"phrase_id": selection.id if selection else "",
            "pose_id": selection.asset if selection else ""}


def _decode(pin: dict[str, str]) -> VoiceSelection | None:
    return restore_voice(pin["phrase_id"], pin["pose_id"])


def select_result_voice(
    card: VisualCard, history: tuple[VoiceSelection | None, ...], *, rare_reserved: bool = False,
) -> VoiceSelection | None:
    """Use only previous confirmed finals, retaining silent slots in the rarity window."""
    eligible = (card.result_id.endswith(":final") and not rare_reserved
                and not any(line and line.rare for line in history[-_RARE_GAP:]))
    return select_voice(card, tuple(line for line in history if line), allow_rare=eligible)


@dataclass(frozen=True)
class ResultVoice:
    selection: VoiceSelection | None
    confirmed: bool
    history: list[dict[str, str]]
    pending_pin: dict[str, str] | None = None

    @classmethod
    async def load(
        cls, store: Session, conn: asyncpg.Connection, key: tuple[UUID, str], card: VisualCard,
    ) -> "ResultVoice | None":
        row = await store.result_voice_data(conn, *key)
        if row is None:
            return None
        history = json.loads(row["history"] or "[]")
        pin = json.loads(row["pin"]) if row["pin"] is not None else None
        if isinstance(pin, str):
            return cls(voice_for_card(card, restore_voice(pin)), True, history)
        previous = tuple(_decode(entry) for entry in history)
        hold = row["rare_hold"]
        if pin is not None and pin["confirmed"]:
            return cls(voice_for_card(card, _decode(pin)), True, history)
        # Old unconfirmed pins have no definitive rejection marker. Treat them
        # like in-flight sends and keep their pair even after the hold expires.
        if pin is not None and pin.get("delivery") != "rejected":
            pending = {"phrase_id": pin["phrase_id"], "pose_id": pin["pose_id"]}
            return cls(voice_for_card(card, _decode(pin)), False, history, pending)
        selection = select_result_voice(card, previous, rare_reserved=hold is not None)
        if pin is not None:
            reserved = voice_for_card(card, _decode(pin))
            if reserved is None or not reserved.rare or (selection is not None and selection.rare):
                selection = reserved
        return cls(selection, False, history)

    @property
    def is_new(self) -> bool:
        return not self.confirmed and self.pending_pin is None

    async def prepare(
        self, store: Session, conn: asyncpg.Connection, key: tuple[UUID, str],
        displayed: VoiceSelection | None,
    ) -> None:
        if not self.is_new:
            return
        await store.reserve_result_voice(
            conn, *key, json.dumps({**_encode(displayed), "confirmed": False}),
            bool(displayed and displayed.rare), _RARE_GAP,
        )

    async def confirm(
        self, store: Session, conn: asyncpg.Connection, key: tuple[UUID, str],
        displayed: VoiceSelection | None,
    ) -> None:
        if not self.confirmed:
            history = None
            if self.is_new and key[1] == "final":
                history = json.dumps([*self.history[-(_HISTORY_LIMIT - 1):], _encode(displayed)])
            pin = self.pending_pin if self.pending_pin is not None else _encode(displayed)
            await store.confirm_result_voice(
                conn, *key, json.dumps({**pin, "confirmed": True}), history,
            )
