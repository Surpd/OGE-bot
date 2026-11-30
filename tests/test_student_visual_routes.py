from datetime import UTC, datetime
from uuid import UUID

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Chat, Message, MessageEntity, Update, User
from test_inline_dispatcher_postgres import TelegramSession
from test_navigation_postgres import navigation_pool as navigation_pool

from app.adaptive.session import Session
from app.bot.router import build_router
from app.config import Settings
from app.config import test_settings as current_settings
from app.math.inequalities import generate
from app.persistence.error_replay import ErrorReplayRepository, load_replay_source
from app.persistence.repository import MemoryRepository, PostgresRepository

__all__ = ["navigation_pool"]


class StudentRoute:
    def __init__(self):
        self.user = User(id=42, is_bot=False, first_name="Student")
        self.chat = Chat(id=42, type="private")
        self.transport = TelegramSession()
        self.bot = Bot("123456:TEST", session=self.transport)
        self.repository = MemoryRepository()
        self.dispatcher = Dispatcher()
        self.dispatcher.include_router(build_router())
        self.update_id = 500

    async def feed(self, **payload):
        self.update_id += 1
        await self.dispatcher.feed_update(
            self.bot, Update(update_id=self.update_id, **payload), repository=self.repository,
        )

    async def say(self, text):
        await self.feed(message=Message(
            message_id=self.update_id, date=datetime.now(UTC), chat=self.chat,
            from_user=self.user, text=text,
            entities=[MessageEntity(type="bot_command", offset=0, length=len(text))]
            if text.startswith("/") else None,
        ))

    async def click(self, action):
        message = next(reversed(self.transport.messages.values()))
        button = next(
            button for row in message.reply_markup.inline_keyboard for button in row
            if button.callback_data.partition("~")[0] == action
        )
        await self.feed(callback_query=CallbackQuery(
            id=str(self.update_id), from_user=self.user, chat_instance="test", message=message,
            data=button.callback_data,
        ))

    def last_png(self):
        method = next((
            method for method in reversed(self.transport.calls)
            if method.__api_method__ in {"sendPhoto", "editMessageMedia"}
        ), None)
        assert method is not None, [item.__api_method__ for item in self.transport.calls]
        media = method.photo if method.__api_method__ == "sendPhoto" else method.media.media
        return media.filename


@pytest.fixture
async def learner_route():
    token = current_settings.set(Settings(
        _env_file=None, oge_visual_learner_enabled=True, oge_adaptive_enabled=True,
        oge_part2_enabled=True,
    ))
    route = StudentRoute()
    try:
        yield route
    finally:
        current_settings.reset(token)
        await route.bot.session.close()


@pytest.mark.asyncio
async def test_welcome_hub_and_back_use_learner_cards_without_pilot_allowlist(learner_route):
    route = learner_route
    await route.say("/start")
    assert route.last_png() == "bop-welcome.png"
    await route.click("nav:trainings")
    assert route.last_png() == "bop-trainings.png"
    await route.click("nav:main")
    assert route.last_png() == "bop-menu.png"
    assert await route.repository.user_state(42) == "main_menu"


@pytest.mark.asyncio
async def test_error_replay_sends_a_card_only_on_terminal_outcome(learner_route):
    route = learner_route
    repository = route.repository
    user_id = route.user.id
    snapshot = generate("OGE13-L01", 13_066).to_snapshot()
    problem_id = snapshot["problem_id"]
    repository.issued13[user_id] = {problem_id: snapshot}
    repository.outcomes13[user_id] = {problem_id: "failed"}
    repository.attempts13[user_id] = [
        {"problem_id": problem_id, "attempt_no": 1, "is_correct": False}
    ]
    source = await load_replay_source(repository, user_id, f"o:{problem_id}")
    store = ErrorReplayRepository(repository)
    replay = await store.start(user_id, source)
    await store.set_prompt(user_id, UUID(str(replay["id"])), 499)
    wrong = next(str(option) for option in range(1, 5) if str(option) != source.correct_answer)
    await route.say(wrong)
    assert not any(method.__api_method__ == "sendPhoto" for method in route.transport.calls)
    await route.say(source.correct_answer)
    assert route.last_png() == "bop-error-review.png"
    terminal = next(reversed(route.transport.messages.values()))
    callbacks = [
        item.callback_data.partition("~")[0] for row in terminal.reply_markup.inline_keyboard
        for item in row
    ]
    assert callbacks == ["progress:errors:0", "nav:main"]
    assert await repository.user_state(user_id) == "progress"


@pytest.mark.asyncio
async def test_personal_plan_card_precedes_the_first_saved_condition(
    learner_route, navigation_pool,
):
    route = learner_route
    repository = PostgresRepository(navigation_pool)
    route.repository = repository
    await route.say("/start")
    await route.click("nav:trainings")
    previous_ids = set(route.transport.messages)
    prior_calls = len(route.transport.calls)
    await route.click("train:personal")
    uploads = [
        method.photo.filename for method in route.transport.calls[prior_calls:]
        if method.__api_method__ == "sendPhoto" and hasattr(method.photo, "filename")
    ]
    assert uploads.count("bop-personal-choice.png") == 1
    new_messages = [
        message for message_id, message in route.transport.messages.items()
        if message_id not in previous_ids
    ]
    assert new_messages[0].photo and new_messages[0].reply_markup is None
    saved = await Session(repository, route.user.id).current()
    assert saved["position"] == 0 and saved["strategy"] == "personal"
    assert saved["prompt"] in {message.message_id for message in new_messages[1:]}


@pytest.mark.asyncio
async def test_written_progress_and_history_use_learner_cards(learner_route, navigation_pool):
    route = learner_route
    route.repository = PostgresRepository(navigation_pool)
    await route.say("/start")
    await route.click("nav:progress")
    await route.click("progress:details")
    await route.click("progress:written:20")
    assert route.last_png() == "bop-number-progress.png"
    await route.click("progress:works:0")
    assert route.last_png() == "bop-progress-journal.png"
