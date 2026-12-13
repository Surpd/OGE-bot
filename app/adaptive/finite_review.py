"""Mark an exhausted geometry cycle once, at issuance, on either learner surface."""

from typing import Any
from uuid import UUID

import asyncpg

from app.math.oge17_candidates import ANGLES, VERSION


async def mark_review(conn: asyncpg.Connection, owner: UUID, snapshot: dict[str, Any]) -> None:
    # Called only for the oldest condition after finite_trial_reuse_history proved exhaustion.
    family = snapshot["family_id"]
    if family not in ANGLES or snapshot["generator_version"] != VERSION:
        return
    ready = await conn.fetchval(
        """SELECT max(issued_at) <= clock_timestamp() - interval '24 hours'
           FROM issued_problems WHERE user_id=$1 AND family_id=$2 AND fingerprint=$3""",
        owner, family, snapshot["fingerprint"],
    )
    snapshot["_finite_review"] = "recheck" if ready else "practice"


def review_label(snapshot: dict[str, Any], enabled: bool) -> str:
    if snapshot.get("_finite_review") == "recheck" and enabled:
        return "Повторная проверка · знакомая задача, без XP"
    if snapshot.get("_finite_review"):
        return "Знакомая задача · без зачёта и XP"
    return ""
