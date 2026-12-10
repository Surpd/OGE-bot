"""Shared numeric-training state machine; adapters retain versioned policies and schedulers."""

import asyncio
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from typing import Any, Protocol, cast

from aiogram.types import BufferedInputFile, CallbackQuery, Message

from app.bot.bop_copy import reply
from app.bot.callbacks import answer_callback
from app.bot.math_layout import question_message, solution_message
from app.bot.menu import main_menu, main_menu_visual, training_menu
from app.bot.presentation import hint_message, send_photo, send_text
from app.bot.training_ux import TERMINAL_RESULTS, matches_current_condition, resumed_result
from app.math.family_cycle import ordinary_candidates
from app.math.formulas import POLICY as FORMULA_POLICY
from app.math.oge8 import POLICY as POWERS_POLICY
from app.math.oge8 import policy_for_snapshot as powers_policy_for_snapshot
from app.math.oge8_scheduler import build_task8_candidate_batch
from app.math.oge10_scheduler import build_task10_candidate_batch
from app.math.oge12_scheduler import build_task12_candidate_batch
from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.oge15_scheduler import build_task15_candidate_batch
from app.math.oge15_triangles import POLICY as TRIANGLE_POLICY
from app.math.oge15_triangles import from_snapshot as triangle_from_snapshot
from app.math.oge16_circles import POLICY as CIRCLE_POLICY
from app.math.oge16_circles import from_snapshot as circle_from_snapshot
from app.math.oge16_scheduler import build_task16_candidate_batch
from app.math.oge17_models import POLICY as QUADRILATERAL_POLICY
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.oge18 import POLICY as GRID_POLICY
from app.math.oge18 import from_snapshot as grid_from_snapshot
from app.math.oge18_scheduler import build_task18_candidate_batch
from app.math.oge19 import POLICY as STATEMENT_POLICY
from app.math.oge19 import policy_for_snapshot as statement_policy_for_snapshot
from app.math.oge19 import validate_snapshot as validate_statement_snapshot
from app.math.oge19_scheduler import build_task19_candidate_batch
from app.math.probability import ANSWER_POLICY as PROBABILITY_POLICY
from app.math.probability import GRAPH_FAMILIES
from app.math.probability_diagram import render_snapshot as render_probability_diagram
from app.math.progressions import POLICY as PROGRESSION_POLICY
from app.persistence.repository import Repository
from app.persistence.rotation_history import ordinary_state as rotation_state


class NumericPolicy(Protocol):
    @property
    def policy_id(self) -> str: ...

    @property
    def version(self) -> str: ...

    def parse(self, raw: str) -> object: ...
    def accepts(self, raw: str, expected: str) -> bool: ...


@dataclass(frozen=True)
class NumericTraining:
    number: int
    title: str
    policy: NumericPolicy
    candidates: Callable[[dict[str, object], int], list[dict[str, object]]]
    invalid_answer: str = "Введите числовой ответ, например 12 или 3,5."

    @property
    def mode(self) -> str:
        return f"task{self.number}"

    @property
    def families(self) -> tuple[str, ...]:
        module = import_module(f"app.math.oge{self.number}_scheduler")
        return tuple(module.ENABLED_FAMILIES)

    def operation(self, repository: Repository, suffix: str) -> Any:
        # Persistence keeps existing per-number transactions and snapshot storage.
        return getattr(repository, f"task{self.number}_{suffix}")

    def menu(self, problem_id: str, *, completed: bool = False) -> Any:
        return training_menu(self.number, problem_id, completed=completed)


NUMERIC_TRAININGS = {
    16: NumericTraining(16, "окружности", CIRCLE_POLICY, build_task16_candidate_batch),
    17: NumericTraining(17, "четырёхугольники", QUADRILATERAL_POLICY, build_task17_candidate_batch),
    15: NumericTraining(15, "треугольники", TRIANGLE_POLICY, build_task15_candidate_batch),
    18: NumericTraining(18, "фигуры на клетчатой сетке", GRID_POLICY, build_task18_candidate_batch),
    19: NumericTraining(
        19,
        "геометрические утверждения",
        STATEMENT_POLICY,
        build_task19_candidate_batch,
        "Введите номера выбранных утверждений подряд, например 13.",
    ),
    8: NumericTraining(8, "степени и корни", POWERS_POLICY, build_task8_candidate_batch),
    10: NumericTraining(
        10,
        "вероятность",
        PROBABILITY_POLICY,
        build_task10_candidate_batch,
        "Введите вероятность числом, например 0,25.",
    ),
    12: NumericTraining(12, "расчёты по формулам", FORMULA_POLICY, build_task12_candidate_batch),
    14: NumericTraining(14, "прогрессии", PROGRESSION_POLICY, build_task14_candidate_batch),
}


async def recover_saved_training(
    repository: Repository, user_id: int, mode: str
) -> dict[str, object] | None:
    load_state = getattr(repository, f"{mode}_state")
    saved = await load_state(user_id)
    state = saved.get("state") if saved else None
    problem = saved.get("problem") if saved else None
    if isinstance(state, dict) and state.get("status") == "restart_ready":
        if isinstance(problem, dict) and isinstance(problem.get("problem_id"), str):
            await repository.restore_training_restart(user_id, mode, problem["problem_id"])
            saved = await load_state(user_id)
    return cast(dict[str, object] | None, saved)


async def persist_open_training(
    repository: Repository,
    user_id: int,
    mode: str,
    problem_id: str,
    prompt_message_id: int | None,
    expected_screen: str | None,
) -> bool:
    """Persist the opened context without overwriting a newer callback screen."""
    if expected_screen is None:
        await repository.save_user_state(user_id, mode)
        return True
    if expected_screen != mode:
        return await repository.open_training_screen(user_id, expected_screen, mode, problem_id)
    return await repository.transition_task_screen(
        user_id,
        mode,
        problem_id,
        mode,
        expected_prompt_message_id=prompt_message_id,
    )


async def send_problem(
    adapter: NumericTraining,
    message: Message,
    repository: Repository,
    *,
    action: str,
    expected_problem_id: str | None = None,
    expected_screen: str | None = None,
    expected_prompt_message_id: int | None = None,
    user_id_override: int | None = None,
    skip_active: bool = False,
) -> bool:
    from app.bot.router import _user_id

    if adapter.number in {16, 17, 18, 19} and not adapter.families:
        await send_text(message, repository, f"Задания №{adapter.number} пока выключены.")
        return False
    user_id = user_id_override if user_id_override is not None else _user_id(message)
    if user_id is None:
        return False
    await getattr(repository, f"ensure_{adapter.mode}_session")(user_id)
    state = await adapter.operation(repository, "state")(user_id)
    state_value = cast(dict[str, object], state.get("state", {})) if state else {}
    current = state.get("problem") if state else None
    status = state_value.get("status")
    terminal = action == "resume" and isinstance(status, str) and status in TERMINAL_RESULTS
    if action == "resume":
        if not isinstance(current, dict) or (status != "active" and not terminal):
            return False
        if expected_problem_id is not None and current.get("problem_id") != expected_problem_id:
            return False
        problem = current
    else:
        if (
            action == "start"
            and isinstance(current, dict)
            and state_value.get("status") == "active"
        ):
            problem = current
        else:
            if action == "start" and isinstance(current, dict):
                expected_problem_id = str(current.get("problem_id", ""))
                action = "advance"
            if action == "advance" and expected_problem_id is None and isinstance(current, dict):
                expected_problem_id = str(current.get("problem_id", ""))
            selected = await repository.training_family(user_id, adapter.number)
            candidate_state = await rotation_state(repository, user_id, adapter.number, state_value)
            if selected is not None:
                if selected not in adapter.families:
                    from app.bot.family_selection import family_exhausted

                    await family_exhausted(message, repository, user_id, adapter.number)
                    return False
                candidate_state["family_queue"] = [selected]
                candidate_state["selected_family_id"] = selected
            try:
                candidates = await asyncio.to_thread(
                    ordinary_candidates,
                    adapter.candidates,
                    candidate_state,
                    secrets.randbelow(2**63),
                )
            except ValueError:
                if adapter.number != 19:
                    raise
                if selected is not None:
                    from app.bot.family_selection import family_exhausted

                    await family_exhausted(message, repository, user_id, adapter.number)
                else:
                    await send_text(
                        message,
                        repository,
                        f"Пока недостаточно утверждений для нового задания №{adapter.number}.",
                    )
                return False
            if selected is not None:
                candidates = [item for item in candidates if item.get("family_id") == selected]
                if not candidates:
                    from app.bot.family_selection import family_exhausted

                    await family_exhausted(message, repository, user_id, adapter.number)
                    return False
            try:
                problem = await getattr(repository, f"advance_{adapter.mode}_problem")(
                    user_id,
                    expected_problem_id,
                    candidates,
                    expected_screen,
                    expected_prompt_message_id,
                    skip_active,
                )
            except RuntimeError:
                if selected is not None:
                    from app.bot.family_selection import family_exhausted

                    await family_exhausted(message, repository, user_id, adapter.number)
                    return False
                await send_text(
                    message,
                    repository,
                    f"Не удалось подготовить задание №{adapter.number}. Попробуйте ещё раз.",
                )
                return False
            if action == "advance" and problem.get("_transitioned") is False:
                return False
            # Repository transition metadata is not part of the signed/replayable
            # issued snapshot consumed by the geometry validator.
            problem.pop("_transitioned", None)
    result = resumed_result(status, problem) if terminal else None
    body = question_message(f"Задание №{adapter.number}", str(problem["condition"]), result or "")
    markup = adapter.menu(str(problem["problem_id"]), completed=terminal)
    if adapter.number == 15:
        try:
            triangle_restored = triangle_from_snapshot(problem)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание повреждено.")
            return False
    if adapter.number == 15 and triangle_restored.png_bytes:
        sent = await send_photo(
            message,
            repository,
            BufferedInputFile(triangle_restored.png_bytes, filename="oge15.png"),
            caption=body,
            reply_markup=markup,
            user_id_override=user_id,
            math_family=problem,
        )
    elif adapter.number == 10 and problem.get("family_id") in GRAPH_FAMILIES:
        try:
            picture = await asyncio.to_thread(render_probability_diagram, problem)
        except (ValueError, RuntimeError):
            await send_text(message, repository, "Сохранённая диаграмма №10 повреждена.")
            return False
        sent = await send_photo(
            message, repository, BufferedInputFile(picture, filename="oge10.png"),
            caption=body,
            reply_markup=markup, user_id_override=user_id,
            math_family=problem,
        )
    elif adapter.number == 16:
        try:
            restored_circle = circle_from_snapshot(problem)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №16 повреждено.")
            return False
        sent = await send_photo(
            message,
            repository,
            BufferedInputFile(restored_circle.png, filename="oge16.png"),
            caption=body,
            reply_markup=markup,
            user_id_override=user_id,
            math_family=problem,
        )
    elif adapter.number == 17:
        from app.math.oge17_generator import from_snapshot

        try:
            issuance = await adapter.operation(repository, "state")(user_id)
            issued_problem_id = issuance.get("issued_problem_id") if issuance else None
            if not isinstance(issued_problem_id, str):
                raise ValueError("Missing trusted issuance identity")
            restored17 = from_snapshot(problem, expected_problem_id=issued_problem_id)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №17 повреждено.")
            return False

        sent = await send_photo(
            message,
            repository,
            BufferedInputFile(
                __import__("base64").b64decode(restored17.to_snapshot()["png_base64"]),
                filename="oge17.png",
            ),
            caption=body,
            reply_markup=markup,
            user_id_override=user_id,
            math_family=problem,
        )
    elif adapter.number == 18:
        try:
            restored = grid_from_snapshot(problem)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №18 повреждено.")
            return False
        sent = await send_photo(
            message,
            repository,
            BufferedInputFile(restored.png_bytes, filename="oge18.png"),
            caption=body,
            reply_markup=markup,
            user_id_override=user_id,
            math_family=problem,
        )
    elif adapter.number == 19:
        try:
            validate_statement_snapshot(problem)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №19 повреждено.")
            return False
        sent = await send_text(
            message,
            repository,
            body,
            reply_markup=markup,
            math_family=problem,
        )
    else:
        sent = await send_text(
            message,
            repository,
            body,
            reply_markup=markup,
            math_family=problem,
        )
    prompt_id = getattr(sent, "message_id", None)
    if type(prompt_id) is int:
        if terminal:
            saved = await getattr(repository, f"set_{adapter.mode}_prompt_message")(
                user_id, str(problem["problem_id"]), prompt_id, expected_status=str(status)
            )
            if not saved:
                from app.bot.router import _disable_stale_keyboard

                await _disable_stale_keyboard(sent, saved)
                return False
        else:
            await getattr(repository, f"set_{adapter.mode}_condition_message")(
                user_id, str(problem["problem_id"]), prompt_id
            )
    return await persist_open_training(
        repository,
        user_id,
        adapter.mode,
        str(problem["problem_id"]),
        prompt_id if type(prompt_id) is int else None,
        expected_screen,
    )


async def training_callback(
    adapter: NumericTraining, callback: CallbackQuery, repository: Repository
) -> None:
    from app.bot.router import (
        _disable_stale_keyboard,
        _has_resumable_session,
        _solution_display_status,
    )

    if adapter.number in {16, 17, 18, 19} and not adapter.families:
        await answer_callback(callback, f"Задания №{adapter.number} пока выключены.")
        return
    parts = (callback.data or "").split(":", 2)
    if len(parts) != 3 or parts[0] != f"t{adapter.number}" or callback.message is None:
        await answer_callback(callback)
        return
    _, action, expected_id = parts
    user_id = callback.from_user.id
    message = cast(Message, callback.message)
    prompt_id = getattr(message, "message_id", None)
    if type(prompt_id) is not int:
        await answer_callback(callback, "Кнопка больше не связана с заданием.")
        return
    if action == "menu":
        changed = await repository.transition_task_screen(
            user_id, adapter.mode, expected_id, "main_menu", prompt_id
        )
        if not changed:
            await answer_callback(callback, "Тренировка приостановлена или задание уже сменилось.")
            return
        has_session = await _has_resumable_session(repository, user_id)
        await send_text(
            message,
            repository,
            "Главное меню.",
            reply_markup=main_menu(has_session=has_session),
            user_id_override=user_id,
            visual=main_menu_visual(message, has_session=has_session, user_id=user_id),
        )
        await answer_callback(callback)
        return
    if await repository.user_state(user_id) != adapter.mode:
        await answer_callback(callback, "Тренировка приостановлена. Нажмите «Продолжить».")
        return
    state = await adapter.operation(repository, "state")(user_id)
    problem = state.get("problem") if state else None
    if not isinstance(problem, dict) or str(problem.get("problem_id")) != expected_id:
        await answer_callback(callback, "Это задание уже сменилось.")
        return
    if adapter.number == 16:
        try:
            circle_from_snapshot(problem)
        except ValueError:
            await answer_callback(callback, "Сохранённое задание №16 повреждено.")
            return
    if adapter.number == 15:
        try:
            triangle_from_snapshot(problem, audit_pixels=False)
        except ValueError:
            await answer_callback(callback, "Сохранённое задание повреждено.")
            return
    if adapter.number == 17:
        from app.math.oge17_generator import from_snapshot

        try:
            trusted_id = state.get("issued_problem_id") if state else None
            if not isinstance(trusted_id, str):
                raise ValueError("Missing trusted issuance ID")
            from_snapshot(problem, expected_problem_id=trusted_id)
        except ValueError:
            await answer_callback(callback, "Сохранённое задание №17 повреждено.")
            return
    if adapter.number == 18:
        try:
            grid_from_snapshot(problem, audit_pixels=False)
        except ValueError:
            await answer_callback(callback, "Сохранённое задание повреждено.")
            return
    if adapter.number == 19:
        try:
            validate_statement_snapshot(problem)
        except ValueError:
            await answer_callback(callback, "Сохранённое задание №19 повреждено.")
            return
    if action in {"next", "skip"}:
        advanced = await send_problem(
            adapter,
            message,
            repository,
            action="advance",
            expected_problem_id=expected_id,
            expected_screen=adapter.mode,
            expected_prompt_message_id=prompt_id,
            user_id_override=user_id,
            skip_active=action == "skip",
        )
        await answer_callback(callback, None if advanced else "Это задание уже сменилось.")
        return
    if action == "hint":
        hint = await adapter.operation(repository, "hint")(user_id, expected_id, prompt_id)
        await send_text(
            message,
            repository,
            hint_message(hint, problem, numbered=adapter.number != 19)
            if hint
            else "Подсказок больше нет.",
            math_family=problem,
        )
    elif action == "solution":
        revealed = await adapter.operation(repository, "reveal_solution")(
            user_id, expected_id, prompt_id
        )
        snapshot = revealed.get("problem") if revealed else None
        if not isinstance(snapshot, dict):
            await answer_callback(callback, "Это задание уже сменилось.")
            return
        steps = snapshot.get("solution", [])
        sent = await send_text(
            message,
            repository,
            solution_message(map(str, steps), str(snapshot["correct_answer"])),
            reply_markup=adapter.menu(expected_id, completed=True),
            math_family=problem,
        )
        result_id = getattr(sent, "message_id", None)
        if type(result_id) is int:
            saved = await getattr(repository, f"set_{adapter.mode}_prompt_message")(
                user_id,
                expected_id,
                result_id,
                expected_status=_solution_display_status(revealed),
            )
            await _disable_stale_keyboard(sent, saved)
    else:
        await answer_callback(callback)
        return
    await answer_callback(callback)


async def training_answer(
    adapter: NumericTraining, message: Message, repository: Repository
) -> None:
    from app.bot.router import _disable_stale_keyboard, _user_id

    if adapter.number in {16, 17, 18, 19} and not adapter.families:
        await send_text(message, repository, f"Задания №{adapter.number} пока выключены.")
        return
    user_id = _user_id(message)
    if user_id is None or message.text is None:
        return
    state = await adapter.operation(repository, "state")(user_id)
    problem = state.get("problem") if state else None
    session_state = state.get("state", {}) if state else {}
    if (
        not isinstance(problem, dict)
        or not isinstance(session_state, dict)
        or session_state.get("status") != "active"
    ):
        await send_text(
            message, repository, f"Сначала откройте активную тренировку №{adapter.number}."
        )
        return
    prompt_id = session_state.get(
        "problem_prompt_message_id", session_state.get("input_prompt_message_id")
    )
    if not matches_current_condition(message, cast(dict[str, object], session_state)):
        await send_text(
            message,
            repository,
            (
                "Ответ к предыдущему заданию не принят. Напишите номер ответа в чат."
                if adapter.number == 19
                else "Ответ к предыдущему заданию не принят. Напишите ответ числом в чат."
            ),
        )
        return
    answer_policy: NumericPolicy | None
    if adapter.number == 8:
        answer_policy = powers_policy_for_snapshot(problem)
    elif adapter.number == 19:
        answer_policy = statement_policy_for_snapshot(problem)
    else:
        answer_policy = adapter.policy
    if (
        answer_policy is None
        or problem.get("answer_policy_id") != answer_policy.policy_id
        or problem.get("answer_policy_version") != answer_policy.version
    ):
        await send_text(message, repository, "Политика ответа этой задачи недоступна.")
        return
    if adapter.number == 16:
        try:
            circle_from_snapshot(problem)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №16 повреждено.")
            return
    if adapter.number == 15:
        try:
            triangle_from_snapshot(problem, audit_pixels=False)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №15 повреждено.")
            return
    if adapter.number == 17:
        from app.math.oge17_generator import from_snapshot

        try:
            trusted_id = state.get("issued_problem_id") if state else None
            if not isinstance(trusted_id, str):
                raise ValueError("Missing trusted issuance ID")
            from_snapshot(problem, expected_problem_id=trusted_id)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №17 повреждено.")
            return
    if adapter.number == 18:
        try:
            grid_from_snapshot(problem, audit_pixels=False)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №18 повреждено.")
            return
    if adapter.number == 19:
        try:
            validate_statement_snapshot(problem)
        except ValueError:
            await send_text(message, repository, "Сохранённое задание №19 повреждено.")
            return
    if answer_policy.parse(message.text) is None:
        await send_text(message, repository, adapter.invalid_answer)
        return
    problem_id = str(problem.get("problem_id", ""))
    correct = answer_policy.accepts(message.text, str(problem.get("correct_answer", "")))
    outcome = await adapter.operation(repository, "attempt")(
        user_id,
        problem_id,
        message.text,
        correct,
        message.message_id if type(message.message_id) is int else None,
        prompt_id,
    )
    if outcome is None or outcome.get("status") in {"stale", "duplicate"}:
        await send_text(message, repository, "Ответ к уже сменившемуся заданию проигнорирован.")
        return
    status = outcome.get("status")
    if status == "solved":
        text = reply(
            "corrected" if int(outcome.get("attempt_no", 1) or 1) > 1 else "correct",
            message.message_id,
        )
    elif status == "active":
        text = reply("wrong", message.message_id)
    elif status == "failed":
        snapshot = cast(dict[str, object], outcome["problem"])
        text = solution_message(
            map(str, cast(list[object], snapshot.get("solution", []))),
            str(snapshot["correct_answer"]), reply("review", message.message_id),
        )
    else:
        await send_text(message, repository, "Ответ уже обработан. Нажмите «Следующее».")
        return
    completed = status != "active"
    sent = await send_text(
        message, repository, text, reply_markup=adapter.menu(problem_id, completed=completed),
        math_family=problem,
    )
    result_id = getattr(sent, "message_id", None)
    if type(result_id) is int:
        saved = await getattr(repository, f"set_{adapter.mode}_prompt_message")(
            user_id, problem_id, result_id, expected_status=str(status)
        )
        await _disable_stale_keyboard(sent, saved)
