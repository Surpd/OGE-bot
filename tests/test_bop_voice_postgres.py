"""Confirmed bop selections persist in the existing owner-scoped JSONB."""

import asyncio
import json
import os
from dataclasses import replace
from uuid import uuid4

import asyncpg
import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import User
from test_navigation_postgres import navigation_pool, register  # noqa: F401
from test_visual_delivery import CardSession, keyboard, source, synthetic_png  # noqa: F401

from app.adaptive.session import Session
from app.bot import visual_delivery
from app.bot.bop_voice import restore_voice, select_voice
from app.bot.presentation import MathDeliveryUncertain
from app.bot.visual_models import VisualBreakdown, VisualCard
from app.config import Settings
from app.config import test_settings as current_settings


@pytest.fixture
def visual_results():
    token = current_settings.set(Settings(_env_file=None, oge_visual_training_result_enabled=True))
    try:
        yield
    finally:
        current_settings.reset(token)


async def result(pool, learner, scope=None, *, strong=True):
    session_id = uuid4()
    await pool.execute(
        """INSERT INTO adaptive_sessions(id,owner,plan,strategy,scope,finished,completed)
           SELECT $1,id,'[]'::jsonb,'personal',$3::jsonb,now(),true
           FROM users WHERE telegram_user_id=$2""",
        session_id, learner, json.dumps(scope or {}),
    )
    card = VisualCard(
        "training_result", "Итог", result_id=f"{session_id}:final",
        breakdown=VisualBreakdown(5, 0, 0, 0), voice_facts=("strong_verified",) if strong else (),
    )
    return session_id, card


async def send(repository, learner, card, transport=None, *, markup=None):
    viewer = User(id=learner, is_bot=False, first_name="QA")
    message = source(Bot("123456:TEST", session=transport or CardSession()), viewer)
    return await visual_delivery.try_send_visual(message, repository, card, markup)


async def ledger(pool, learner):
    return json.loads(await pool.fetchval(
        "SELECT preferences->'bop_result_history' FROM users WHERE telegram_user_id=$1", learner,
    ) or "[]")


async def test_postgres_v3_keeps_dynamic_reaction_on_reopen(
    navigation_pool, visual_results, sent_views,  # noqa: F811
):
    repository, learner = await register(navigation_pool)

    async def hard_result():
        _, card = await result(navigation_pool, learner, strong=False)
        return replace(card, v3=True, breakdown=VisualBreakdown(1, 1, 2, 1),
                       voice_facts=("hard_verified",))

    first, second = await hard_result(), await hard_result()
    accepted = CardSession()
    assert await send(repository, learner, first, accepted)
    assert await send(repository, learner, second)
    assert sent_views[0].voice != sent_views[1].voice
    assert await send(repository, learner, first)
    assert sent_views[0].voice == sent_views[2].voice
    assert visual_delivery.card_image_key(sent_views[0]) == (
        visual_delivery.card_image_key(sent_views[2])
    )
    assert len(await ledger(navigation_pool, learner)) == 2


@pytest.fixture
def sent_views(monkeypatch):
    captured = []
    send_card = visual_delivery._send_card

    async def capture(message, card, *args, **kwargs):
        captured.append(card)
        return await send_card(message, card, *args, **kwargs)

    monkeypatch.setattr(visual_delivery, "_send_card", capture)
    return captured


async def test_postgres_legacy_pin_preserves_scope_and_owner(
    navigation_pool, synthetic_png, visual_results, sent_views,  # noqa: F811
):
    repository, learner = await register(navigation_pool)
    _, other = await register(navigation_pool)
    scope = {"mixed_rotation": [7], "resume_fallback": "adaptive",
             "bop_voice": {"final": "BOP-011", "block:5": ""}}
    session_id, card = await result(navigation_pool, learner, scope)
    assert await send(repository, learner, card)
    assert sent_views[-1].voice == restore_voice("BOP-011")
    denied = CardSession()
    assert await send(repository, other, card, denied) is None
    assert not denied.calls
    assert len(sent_views) == 1
    assert not await ledger(navigation_pool, learner)
    block = VisualCard("training_result", "Итог", result_id=f"{session_id}:block:5")
    assert await send(repository, learner, block)
    assert sent_views[-1].voice is None
    assert json.loads(await navigation_pool.fetchval(
        "SELECT scope FROM adaptive_sessions WHERE id=$1", session_id,
    )) == scope


async def test_postgres_lock_serializes_rare_quota_and_keeps_pin_on_replay(
    navigation_pool, synthetic_png, visual_results, sent_views,  # noqa: F811
):
    repository, learner = await register(navigation_pool)
    _, first = await result(navigation_pool, learner)
    _, next_card = await result(navigation_pool, learner)
    select_voice(first, allow_rare=True)  # A preview leaves the ledger untouched.
    failed = CardSession()
    failed.photo_error = TelegramBadRequest
    assert await send(repository, learner, first, failed) is None
    assert not await ledger(navigation_pool, learner)

    assert all(await asyncio.gather(
        send(repository, learner, first),
        send(repository, learner, next_card),
        send(repository, learner, first),
    ))
    assert len(await ledger(navigation_pool, learner)) == 2
    first_voices = [card.voice for card in sent_views[1:] if card.result_id == first.result_id]
    assert len(first_voices) == 2 and first_voices[0] == first_voices[1]
    for index in range(9):
        _, card = await result(navigation_pool, learner, strong=index != 2)
        assert await send(repository, learner, card)
    history = await ledger(navigation_pool, learner)
    assert len(history) == 11
    rare_positions = [
        i for i, pin in enumerate(history)
        if (line := restore_voice(pin["phrase_id"], pin["pose_id"])) is not None and line.rare
    ]
    assert rare_positions == [0, 10]
    assert any(not pin["phrase_id"] for pin in history)

    restarted = type(repository)(navigation_pool)
    assert await send(restarted, learner, first)
    assert sent_views[-1].voice == first_voices[0]
    assert await ledger(navigation_pool, learner) == history


@pytest.mark.parametrize("uncertain", [False, True])
async def test_postgres_late_replay_keeps_pair_and_does_not_advance_history(
    navigation_pool, synthetic_png, visual_results, sent_views, monkeypatch, uncertain,  # noqa: F811
):
    repository, learner = await register(navigation_pool)
    session_id, card = await result(navigation_pool, learner)
    confirm = Session.confirm_result_voice
    failures = 0

    async def unavailable(*args):
        nonlocal failures
        failures += 1
        raise RuntimeError("synthetic confirmation failure")

    monkeypatch.setattr(Session, "confirm_result_voice", unavailable)
    first = CardSession()
    if uncertain:
        first.photo_error = TelegramNetworkError
        with pytest.raises(MathDeliveryUncertain):
            await send(repository, learner, card, first)
    else:
        assert await send(repository, learner, card, first)
    assert failures == (0 if uncertain else 2)
    assert [method.__api_method__ for method in first.calls] == ["sendPhoto"]
    assert not await ledger(navigation_pool, learner)
    pin = json.loads(await navigation_pool.fetchval(
        "SELECT scope->'bop_voice'->'final' FROM adaptive_sessions WHERE id=$1", session_id,
    ))
    assert pin["confirmed"] is False

    monkeypatch.setattr(Session, "confirm_result_voice", confirm)
    first_pair = sent_views[-1].voice
    assert first_pair is not None and first_pair.rare
    assert pin["phrase_id"] == first_pair.id and pin["pose_id"] == first_pair.asset
    for _ in range(9):
        _, another = await result(navigation_pool, learner)
        assert await send(repository, learner, another)
        assert sent_views[-1].voice and not sent_views[-1].voice.rare
    _, latest = await result(navigation_pool, learner)
    assert await send(repository, learner, latest)
    assert sent_views[-1].voice and sent_views[-1].voice.rare
    history = await ledger(navigation_pool, learner)
    assert len(history) == 10

    assert await send(type(repository)(navigation_pool), learner, card)
    assert sent_views[-1].voice == first_pair
    assert await ledger(navigation_pool, learner) == history
    restored = json.loads(await navigation_pool.fetchval(
        "SELECT scope->'bop_voice'->'final' FROM adaptive_sessions WHERE id=$1", session_id,
    ))
    assert restored == {**pin, "confirmed": True}


async def test_postgres_rejected_rare_selection_can_change_before_first_delivery(
    navigation_pool, synthetic_png, visual_results, sent_views,  # noqa: F811
):
    repository, learner = await register(navigation_pool)
    session_id, card = await result(navigation_pool, learner)
    rejected = CardSession()
    rejected.photo_error = TelegramBadRequest
    assert await send(repository, learner, card, rejected) is None
    assert sent_views[-1].voice and sent_views[-1].voice.rare
    assert await navigation_pool.fetchval(
        "SELECT scope->'bop_voice'->'final'->>'delivery' FROM adaptive_sessions WHERE id=$1",
        session_id,
    ) == "rejected"
    assert not await ledger(navigation_pool, learner)

    _, another = await result(navigation_pool, learner)
    assert await send(repository, learner, another)
    assert sent_views[-1].voice and sent_views[-1].voice.rare
    assert await send(type(repository)(navigation_pool), learner, card)
    assert sent_views[-1].voice and not sent_views[-1].voice.rare
    assert len(await ledger(navigation_pool, learner)) == 2


async def test_result_delivery_and_navigation_with_single_pool_connection(
    navigation_pool, synthetic_png, visual_results,  # noqa: F811
):
    repository, learner = await register(navigation_pool)
    _, card = await result(navigation_pool, learner)
    schema = await navigation_pool.fetchval("SELECT current_schema()")
    async with asyncpg.create_pool(
        os.environ["DATABASE_URL"], min_size=1, max_size=1,
        server_settings={"search_path": f'"{schema}", public'},
    ) as single:
        assert await asyncio.wait_for(
            send(type(repository)(single), learner, card, markup=keyboard("Каталог")),
            timeout=5,
        )
        assert len(await ledger(single, learner)) == 1

async def test_first_missing_asset_pins_delivered_silence_and_frees_rare_slot(
    navigation_pool, synthetic_png, visual_results, monkeypatch,  # noqa: F811
):
    repository, learner = await register(navigation_pool)
    _, card = await result(navigation_pool, learner)
    original = visual_delivery._card_png

    def missing_asset(view):
        if view.voice:
            assert view.voice.rare
            raise OSError("missing PNG")
        return original(view)

    with monkeypatch.context() as attempt:
        attempt.setattr(visual_delivery, "_card_png", missing_asset)
        assert await send(repository, learner, card)
    assert await send(type(repository)(navigation_pool), learner, card)
    assert synthetic_png[-1].voice is None
    assert await ledger(navigation_pool, learner) == [{"phrase_id": "", "pose_id": ""}]
    _, next_card = await result(navigation_pool, learner)
    assert await send(repository, learner, next_card)
    assert synthetic_png[-1].voice.rare
