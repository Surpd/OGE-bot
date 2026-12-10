from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from app.mini_app_awards import earn, season_progress
from app.mini_app_league import MOSCOW
from app.mini_app_levels import player_level


def test_progressive_level_boundaries():
    cumulative = 0
    for level in range(1, 202):
        price = 150 + 25 * (level - 1)
        assert player_level(cumulative) == {
            "number": level, "progress": 0, "target": price, "remaining": price,
        }
        assert player_level(cumulative + price - 1)["remaining"] == 1
        assert player_level(cumulative + price - 1)["number"] == level
        cumulative += price


@pytest.mark.asyncio
async def test_quarter_change_preserves_awards_and_lifetime_xp(bank_pool):
    boundary = datetime(2027, 1, 1, tzinfo=MOSCOW)
    async with bank_pool.acquire() as db, db.transaction():
        owner = await db.fetchval("SELECT id FROM users WHERE telegram_user_id=1")
        await db.execute("""INSERT INTO mini_app_season_epoch(started_at,tiers_from)
                            VALUES($1,$2) ON CONFLICT(singleton) DO UPDATE SET
                            started_at=excluded.started_at,tiers_from=excluded.tiers_from""",
                         boundary - timedelta(days=92), boundary.date())
        # Fixed test ledger; XP credit and daily caps have their own integration tests.
        for points, at in [(500, boundary - timedelta(seconds=1)), (1500, boundary)]:
            await db.execute("""INSERT INTO mini_app_xp
                (owner,source,variant,points,independent,corrected,occurred)
                VALUES($1,$2,$2,$3,true,false,$4)""", owner, str(uuid4()), points, at)
        previous = await season_progress(db, owner, boundary - timedelta(microseconds=1))
        assert previous["steps"] == [{"target": 500, "award_id": "season:2026-Q4"}]
        current = await season_progress(db, owner, boundary)
        assert [step["target"] for step in current["steps"]] == [500, 1500, 3000, 4500]
        assert current["progress"] == 1500 and current["target"] == 3000
        await earn(db, owner, boundary)
        await earn(db, owner, boundary)
        awards = {r["award_id"] for r in await db.fetch(
            "SELECT award_id FROM mini_app_awards WHERE owner=$1", owner)}
        assert {"season:2026-Q4", "season:2027-Q1:bronze", "season:2027-Q1:silver",
                "level-5"} <= awards
        assert "season:2027-Q1:gold" not in awards and "level-10" not in awards
        total = await db.fetchval("SELECT sum(points) FROM mini_app_xp WHERE owner=$1", owner)
        assert total == 2000
