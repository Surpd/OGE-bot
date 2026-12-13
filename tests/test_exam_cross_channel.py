"""One synthetic learner switches channels with real PostgreSQL and Telegram updates."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from httpx import ASGITransport, AsyncClient
from test_inline_dispatcher_postgres import TelegramSession
from test_mini_app_api import TOKEN, action, auth
from test_navigation_postgres import navigation_pool as navigation_pool

from app.adaptive.exam_progress import type_key
from app.adaptive.session import Session
from app.bot import adaptive
from app.bot.progress import encode_record_ref, encode_return_page
from app.bot.router import build_router
from app.config import Settings, test_settings
from app.main import create_app
from app.mini_app import PREFIX
from app.persistence.repository import PostgresRepository

ADD = "OGE06-F001-ADD"


@pytest.mark.asyncio
async def test_bot_work_and_mini_app_resume_share_progress_and_history(navigation_pool):  # noqa: F811
    repo = PostgresRepository(navigation_pool)
    user = User(id=42, is_bot=False, first_name="Synthetic learner")
    chat = Chat(id=user.id, type="private")
    transport = TelegramSession()
    bot = Bot(TOKEN, session=transport)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router())
    settings = test_settings.set(Settings(
        _env_file=None, telegram_bot_token=TOKEN, mini_app_enabled=True,
        oge_adaptive_enabled=True, oge_exam_progress_enabled=True,
        oge_visual_progress_overview_enabled=False,
    ))
    store = Session(repo, user.id)
    headers = auth(user.id)
    update_id = 100

    def message(text):
        nonlocal update_id
        update_id += 1
        return Message(message_id=update_id + 10_000, from_user=user, chat=chat,
                       date=datetime.now(UTC), text=text).as_(bot)

    async def answer(text):
        incoming = message(text)
        await dispatcher.feed_update(bot, Update(update_id=update_id, message=incoming),
                                     repository=repo)

    def latest():
        return list(transport.messages.values())[-1]

    async def click(action_name):
        nonlocal update_id
        current = latest()
        callback = next(b.callback_data for row in current.reply_markup.inline_keyboard for b in row
                        if b.callback_data and b.callback_data.partition("~")[0] == action_name)
        update_id += 1
        query = CallbackQuery(id=str(update_id), from_user=user, chat_instance="test",
                              message=current, data=callback)
        await dispatcher.feed_update(bot, Update(update_id=update_id, callback_query=query),
                                     repository=repo)
        acknowledgements = [call for call in transport.calls
                            if call.__api_method__ == "answerCallbackQuery"]
        assert not acknowledgements[-1].text, acknowledgements[-1].text

    try:
        application = create_app(repository=repo, run_schema_migrations=False)
        application.state.repository = repo
        async with AsyncClient(transport=ASGITransport(app=application),
                               base_url=f"http://local.test{PREFIX}/") as http:
            async def get(path):
                response = await http.get(path, headers=headers)
                assert response.is_success, response.text
                return response.json()

            async def post(path, payload):
                response = await http.post(path, headers=headers, json=payload)
                assert response.is_success, response.text
                return response.json()

            key = type_key(ADD)
            first = await get("bootstrap")
            assert len(first["progress"]["exam"]["numbers"]) == 19
            assert first["progress"]["exam"]["types"][key]["stage"] == "unchecked"

            await adaptive.start(message("Тренировать тип"), repo, strategy="family", family=ADD)
            ids = []
            for position in range(5):
                row = await store.current()
                problem = adaptive.problem_data(row)
                pid = str(row["problem"])
                ids.append(pid)
                if position == 1:
                    await answer("87654321")
                elif position == 2:
                    await click(f"ad:hint:{pid}")
                if position in {3, 4}:
                    verb = "solution" if position == 3 else "skip"
                    await click(f"ad:{verb}:{pid}")
                else:
                    await answer(str(problem["correct_answer"]))
                if position < 4:
                    await click(f"ad:next:{pid}")

            assert "Для закрепления: 1 из 5" in latest().text
            result_session = row["id"]
            result = f"train:r:{result_session.hex}:0:5:0"
            await click(result)
            assert "Верно со второй попытки" in latest().text
            assert "Верно с подсказкой" in latest().text
            assert "Открыт разбор" in latest().text
            assert "Задача пропущена" in latest().text
            await click("train:progress")
            assert "Начата проверка номеров: 1 из 19" in latest().text
            await click("progress:details")
            await click("progress:number:6")
            assert "Нужно проверить · зачтено 1 из 4" in latest().text
            assert "проверить: Вычитание" in latest().text
            assert any(
                button.callback_data.partition("~")[0] == f"train:family:{ADD}"
                for row in latest().reply_markup.inline_keyboard for button in row
                if button.callback_data
            )
            await click("progress:numhist:6:0")
            assert "№6" in latest().text
            corrected = encode_record_ref(f"o:{ids[1]}")
            origin = encode_return_page("numhist:6:0")
            await click(f"progress:item:{corrected}:{origin}")
            assert "Верно со второй попытки" in latest().text

            boot = await get("bootstrap")
            state = boot["progress"]["exam"]["types"][key]
            assert (state["stage"], state["practice"]) == ("check", 1)
            for pid, reason in zip(ids, ("correct", "corrected", "helped", "solution", "skipped"),
                                   strict=True):
                entry = await get(f"journal/o:{pid}")
                assert entry["exam_outcome"]["reason"] == reason
                assert entry["exam_outcome"]["title"] == "Сумма и разность дробей"

            created = await post("sessions", {"mode": "custom", "number": 6,
                                 "family_ids": state["focus"], "count": 1,
                                 "request_id": str(uuid4())})
            path = f"sessions/{created['id']}"
            item = created["item"]["id"]
            assert (await get("bootstrap"))["active_session"]["item"]["id"] == item
            assert (await get(path))["item"]["id"] == item
            snapshot = json.loads(await navigation_pool.fetchval(
                "SELECT snapshot FROM issued_problems WHERE id=$1", item,
            ))
            await post(f"{path}/answer", action(item, answer=snapshot["correct_answer"], attempt=0))
            ended = await post(f"{path}/next", action(item))
            old_result = (await get(path))["result"]
            assert ended["result"] == old_result
            assert old_result["exam_outcomes"][0]["credited"]
            updated = await adaptive.load_exam_progress(repo, user.id, adaptive.catalog())
            final_boot = await get("bootstrap")
            assert updated.types[key] == final_boot["progress"]["exam"]["types"][key]
    finally:
        test_settings.reset(settings)
        await bot.session.close()
