"""Explicit, bounded checking of the saved revision. No paid retries on redelivery."""

import asyncio
import io
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message
from openai import APIError
from PIL import UnidentifiedImageError

from app.bot.explicit_math import display_feedback
from app.bot.part2 import controls, image_bytes
from app.bot.presentation import has_mathematics, send_text
from app.config import Settings, get_settings
from app.part2_grading import (
    Assessment,
    Grade,
    assess,
    available,
    check_size,
    clean_photo,
    failure_reason,
    inputs,
    open_client,
)
from app.persistence.part2_grades import finish, mark_dispatched, reserve
from app.persistence.part2_training import Part2Training
from app.persistence.repository import Repository


async def grade_saved_work(
    bank: Part2Training, settings: Settings, row: dict[str, Any],
    photos: Callable[[], Awaitable[list[bytes]]],
) -> tuple[Grade | None, str | None]:
    issue, revision = row["id"], row["revision"]
    reason = None
    dispatched = False
    result = None
    try:
        async with asyncio.timeout(settings.oge_grading_timeout_seconds):
            uploaded = await photos()
            references = [
                await asyncio.to_thread(image_bytes, visual)
                for visual in row["card"]["visuals"]
                if visual["role"] == "condition"
            ]
            content = await asyncio.to_thread(inputs, row["card"], references, [], uploaded)
            async with open_client(settings) as client:
                await check_size(client, settings, content)
                await mark_dispatched(bank.pool, issue, revision)
                dispatched = True
                result = await assess(client, settings, row["card"], content)
    except (APIError, TelegramAPIError, ValueError, TimeoutError, OSError,
            UnidentifiedImageError) as exc:
        reason = failure_reason(exc)
    finally:
        if result and result.assessment.status == "error":
            reason = result.assessment.feedback
        await finish(
            bank.pool, settings, issue, revision, result, dispatched=dispatched, reason=reason,
        )
    return result, reason


async def check(
    message: Message,
    repo: Repository,
    owner: int,
    row: dict[str, Any],
    bank: Part2Training,
    *,
    photo_message: int | None = None,
) -> None:
    from app.config import test_settings

    if test_settings.get() is not None:
        from app.companion.photo import simulate

        await simulate(message, repo, owner, controls(row))
        return
    s = get_settings()
    issue, revision = row["id"], row["revision"]
    if not available(s) or s.openai_api_key is None:
        await send_text(
            message,
            repo,
            "Автопроверка временно недоступна. Работа сохранена.",
            reply_markup=controls(row),
        )
        return
    notice, work = await reserve(bank.pool, s, owner, issue, revision, photo_message=photo_message)
    if notice:
        await send_text(message, repo, notice, reply_markup=controls(row))
        return
    async def download_photos() -> list[bytes]:
        photos = []
        await message.answer("Проверяю решение…")
        for item in work:
            if item["photo"]:
                if not message.bot:
                    raise ValueError("Missing bot")
                file = await message.bot.get_file(item["photo"])
                if not file.file_path or not file.file_size or file.file_size > 4_000_000:
                    raise ValueError("Photo unavailable")
                buf = io.BytesIO()
                await message.bot.download_file(file.file_path, destination=buf)
                photos.append(await asyncio.to_thread(clean_photo, buf.getvalue()))
        return photos

    result, reason = await grade_saved_work(bank, s, row, download_photos)
    reply = (
        f"{reason} Работа сохранена, балл не выставлен."
        if result is None
        else grading_reply(result.assessment, row["card"]["rubric"]["kind"])
    )
    active = await bank.current(owner)
    markup = (
        controls(active)
        if (await repo.user_state(owner) == "part2" and active and active["id"] == issue)
        else None
    )
    own = await bank.current(owner, issue)
    if result is not None and result.assessment.score is not None:
        reply += "\n\nПроверка сохранена в «Письменных работах»."
    reply += "\n\nЗадача открыта. «Завершить» закрывает задание." if own else "\n\nЗадача закрыта."
    if own and (result is None or result.assessment.score is None):
        reply += (
            "\nОтправьте одно чёткое фото решения ответом на сообщение с заданием. "
            "Затем нажмите «Проверить решение»."
        )
    math_feedback = has_mathematics(reply)
    visual = None
    if not math_feedback and len(reply) <= 1024:
        from app.bot.part2_progress import written_result_card
        from app.bot.visual_delivery import v3_enabled

        if v3_enabled("written_result", message, owner):
            visual = written_result_card(result.assessment.score if result else None)
    await send_text(
        message,
        repo,
        reply,
        reply_markup=markup,
        user_id_override=owner,
        rich_with_navigation=True,
        text_on_photo_rejection=result is not None,
        math_family="written-feedback" if math_feedback else None,
        visual=visual, visual_caption=reply if visual else None,
    )


def grading_reply(assessment: Assessment, rubric_kind: str) -> str:
    if assessment.score is None:
        status = {
            "unreadable": "Не удалось прочитать решение.",
            "uncertain": "Не удалось уверенно оценить решение.",
            "error": "Проверка не завершилась.",
        }.get(assessment.status, "Не удалось оценить решение.")
        return f"{status} Балл не выставлен.\n\n{display_feedback(assessment.feedback, 800)}"
    score = assessment.score
    evidence = [
        f"{item.criterion} — {item.student_evidence}" for item in assessment.criterion_evidence
    ]
    points = ("0 баллов", "1 балл", "2 балла")[score]
    blocks = [
        ("Что правильно", "\n".join(assessment.correct_steps)),
        ("Где ошибка", "\n".join(assessment.errors) if score < 2 else ""),
        (f"Почему именно {points}", "\n".join([assessment.feedback, *evidence])),
        ("Как исправить", assessment.next_step if score < 2 else ""),
    ]
    rubric = (
        "Критерии демоверсии ФИПИ"
        if rubric_kind == "fipi_demo_summary"
        else "Учебные критерии карточки"
    )
    return "\n\n".join(
        [
            f"Оценка: {score} из 2 баллов (предварительная)\n{rubric}",
            *(f"{title}: {display_feedback(body, 650)}" for title, body in blocks if body),
        ]
    )
