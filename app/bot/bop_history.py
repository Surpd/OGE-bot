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
    uncertain_rare: bool = False

    @classmethod
    async def load(
        cls, store: Session, conn: asyncpg.Connection, key: tuple[UUID, str], card: VisualCard,
    ) -> "ResultVoice":
        row = await store.result_voice_data(conn, *key)
        if row is None:
            return cls(None, True, [])
        history = json.loads(row["history"] or "[]")
        pin = json.loads(row["pin"]) if row["pin"] is not None else None
        if isinstance(pin, str):
            return cls(voice_for_card(card, restore_voice(pin)), True, history)
        previous = tuple(_decode(entry) for entry in history)
        hold = row["rare_hold"]
        if pin is not None and pin["confirmed"]:
            return cls(voice_for_card(card, _decode(pin)), True, history)
        # A rare send may have been accepted just before a worker/connection loss.
        # Hold its slot for other results until nine later finals are confirmed.
        guarded = hold is not None and hold != str(key[0])
        selection = select_result_voice(card, previous, rare_reserved=guarded)
        if pin is not None:
            reserved = voice_for_card(card, _decode(pin))
            if (reserved is None or not reserved.rare or hold == str(key[0])
                    or selection is not None and selection.rare):
                selection = reserved
        await store.reserve_result_voice(
            conn, *key, json.dumps({**_encode(selection), "confirmed": False}),
            bool(selection and selection.rare), _RARE_GAP,
        )
        return cls(selection, False, history, uncertain_rare=hold == str(key[0]))

    async def confirm(
        self, store: Session, conn: asyncpg.Connection, key: tuple[UUID, str],
        displayed: VoiceSelection | None,
    ) -> None:
        if not self.confirmed:
            history = None
            if key[1] == "final":
                history = json.dumps([*self.history[-(_HISTORY_LIMIT - 1):], _encode(displayed)])
            await store.confirm_result_voice(
                conn, *key, json.dumps({**_encode(displayed), "confirmed": True}), history,
            )
