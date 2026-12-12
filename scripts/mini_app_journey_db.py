"""Read answers or simulate a break for a synthetic learner on a disposable DB."""

import argparse
import asyncio
import json
import os
from urllib.parse import urlsplit
from uuid import UUID

import asyncpg


async def run(database_url: str, learner: int, problem: UUID | None) -> None:
    conn = await asyncpg.connect(database_url)
    try:
        if problem:
            row = await conn.fetchrow(
                """SELECT p.snapshot->>'correct_answer' AS answer, p.fingerprint
                   FROM issued_problems p JOIN users u ON u.id=p.user_id
                   WHERE p.id=$1 AND u.telegram_user_id=$2""",
                problem, learner,
            )
            if not row or row["answer"] is None:
                raise ValueError("Issued question not found for the synthetic learner")
            print(json.dumps(dict(row)))
            return
        async with conn.transaction():
            owner = await conn.fetchval(
                "SELECT id FROM users WHERE telegram_user_id=$1", learner,
            )
            if owner is None:
                raise ValueError("Synthetic learner not found")
            for statement in (
                "UPDATE attempts SET created_at=created_at-interval '15 days' WHERE user_id=$1",
                "UPDATE issued_problems SET issued_at=issued_at-interval '15 days'"
                " WHERE user_id=$1",
                "UPDATE sessions SET started_at=started_at-interval '15 days',"
                " finished_at=finished_at-interval '15 days' WHERE user_id=$1",
                "UPDATE adaptive_evidence SET occurred=occurred-interval '15 days' WHERE owner=$1",
            ):
                await conn.execute(statement, owner)
    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("learner", type=int)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--problem", type=UUID)
    operation.add_argument("--age-history", action="store_true")
    args = parser.parse_args()
    database_url = os.environ.get("MINI_APP_REVIEW_DATABASE_URL", "")
    database = urlsplit(database_url)
    if (
        database.scheme not in {"postgresql", "postgres"}
        or database.hostname not in {"127.0.0.1", "localhost", "::1"}
        or not database.path.startswith("/review_")
        or database.query
    ):
        parser.error("Set MINI_APP_REVIEW_DATABASE_URL to a disposable loopback DB named review_…")
    if not 2**40 <= args.learner < 2**41:
        parser.error("Provide the signed synthetic learner created by the journey spec")
    asyncio.run(run(database_url, args.learner, args.problem))


if __name__ == "__main__":
    main()
