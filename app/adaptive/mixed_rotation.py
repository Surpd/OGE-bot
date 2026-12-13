"""Shuffled number cycles for mixed first-part practice."""

from random import Random
from typing import Any
from uuid import UUID

import asyncpg


async def order_mixed_families(
    conn: asyncpg.Connection | asyncpg.Pool, owner: UUID, number: int,
    candidates: list[str], seed: str,
) -> list[str]:
    """Prefer unseen, then least recently issued families across the learning archive."""
    families = sorted(candidates)
    Random(seed).shuffle(families)
    records = await conn.fetch(
        """WITH issues AS (
             SELECT family_id,issued_at FROM issued_problems
               WHERE user_id=$1 AND family_id=ANY($2::text[])
             UNION ALL
             SELECT p.family_id,p.issued_at FROM mixed_training_problems p
               JOIN mixed_training_sessions s ON s.id=p.session_id
               WHERE s.user_id=$1 AND p.number=$3 AND p.family_id=ANY($2::text[])
             UNION ALL
             SELECT sc.snapshot->'questions'->(q.position::int-1)->>'family_id',
                    coalesce(q.adaptive_issued_at,s.started_at)
               FROM oge15_sessions s JOIN oge15_scenarios sc ON sc.id=s.scenario_id
               JOIN oge15_question_progress q ON q.session_id=s.id
               WHERE s.user_id=$1 AND q.position=$3 AND q.status<>'pending'
                 AND sc.snapshot->'questions'->(q.position::int-1)->>'family_id'
                     =ANY($2::text[])
           )
           SELECT family_id,max(issued_at) AS latest FROM issues GROUP BY family_id""",
        owner, families, number,
    )
    issued = {record["family_id"]: record["latest"] for record in records}
    families.sort(key=lambda family: (family in issued, issued.get(family)))
    return families


def reserve_number(
    rotation: dict[str, Any], available: set[int], batch: list[int],
) -> tuple[int, dict[str, Any]]:
    """Choose the next number and return the state to commit on delivery."""
    previous = set(rotation.get("available", ()))
    remaining = [number for number in rotation.get("remaining", ()) if number in available]
    index = rotation.get("index", -1)
    additions = sorted(available - previous)
    if remaining and additions:
        Random(f"{rotation['seed']}:{index}:added").shuffle(additions)
        remaining.extend(additions)
    if not remaining:
        index += 1
        remaining = sorted(available)
        Random(f"{rotation['seed']}:{index}").shuffle(remaining)
    number = next((value for value in remaining if value not in batch), remaining[0])
    return number, {
        "seed": rotation["seed"],
        "available": sorted(available),
        "index": index,
        "remaining": [value for value in remaining if value != number],
    }


def preview_plan(catalog: dict[str, int], rotation: dict[str, Any], size: int) -> list[str]:
    first_families = {number: family for family, number in sorted(catalog.items(), reverse=True)}
    batch: list[int] = []
    for _ in range(size):
        number, rotation = reserve_number(rotation, set(first_families), batch)
        batch.append(number)
    return [first_families[number] for number in batch]
