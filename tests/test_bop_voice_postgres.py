"""Accepted bop selections persist in the existing, owner-scoped session JSONB."""

import json
from uuid import uuid4

import pytest
from test_navigation_postgres import navigation_pool, register  # noqa: F401

from app.bot.bop_voice import NO_PIN, VoiceSelection, load_pinned_voice, save_pinned_voice


@pytest.mark.asyncio
async def test_postgres_voice_pin_preserves_scope_and_owner(navigation_pool):  # noqa: F811
    repository, learner = await register(navigation_pool)
    _, other_learner = await register(navigation_pool)
    owner = await navigation_pool.fetchval(
        "SELECT id FROM users WHERE telegram_user_id=$1", learner,
    )
    session_id = uuid4()
    await navigation_pool.execute(
        """INSERT INTO adaptive_sessions(id,owner,plan,strategy,scope)
           VALUES($1,$2,'[]'::jsonb,'personal',
                  '{"mixed_rotation":[7],"resume_fallback":"adaptive"}'::jsonb)""",
        session_id, owner,
    )
    result_id = f"{session_id}:final"
    line = VoiceSelection("BOP-011", "GG. Хорошая тренировка.", "phone-happy")
    assert await load_pinned_voice(repository, learner, result_id) is NO_PIN
    await save_pinned_voice(repository, learner, result_id, line)
    assert await load_pinned_voice(repository, learner, result_id) == line
    await save_pinned_voice(repository, learner, result_id, None)
    assert await load_pinned_voice(repository, learner, result_id) == line
    assert await load_pinned_voice(repository, other_learner, result_id) is NO_PIN
    await save_pinned_voice(repository, other_learner, f"{session_id}:block:5", None)
    assert await load_pinned_voice(repository, learner, f"{session_id}:block:5") is NO_PIN
    scope = json.loads(await navigation_pool.fetchval(
        "SELECT scope FROM adaptive_sessions WHERE id=$1", session_id,
    ))
    assert scope["mixed_rotation"] == [7] and scope["resume_fallback"] == "adaptive"
    assert scope["bop_voice"] == {"final": "BOP-011"}
    await save_pinned_voice(repository, learner, f"{session_id}:block:5", None)
    assert await load_pinned_voice(repository, learner, f"{session_id}:block:5") is None
