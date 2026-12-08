# OGE Trainer

[Закрытый тест bop Math через Companion](mini-app/next-docs/pilot/README.md) · [Порядок будущего запуска и отката](mini-app/next-docs/pilot/ROLLOUT.md).

Telegram-тренажёр ОГЭ по математике. Первая часть включает практические сюжеты №1–5 и генераторы №6–19. В письменной части №20–25 ученик решает задачи банка.

**[Открыть атлас всех заданий №1–25](atlas/README.md)** · [Что ещё предстоит покрыть](atlas/GAPS.md)

## Состояние

- Backend: FastAPI + aiogram, HTTPS webhook `/telegram/webhook`, health endpoint `/health`.
- Хранилище: PostgreSQL/Supabase; схема находится в `migrations/`.
- Пользователь регистрируется по Telegram ID. `update_id` защищён уникальным ключом; повторы
  завершённого события игнорируются.
- Секреты задаются переменными окружения. Никогда не копируйте токен старого бота.

## Локальный запуск

Требуются Python 3.12+ и PostgreSQL 17+.

```powershell
uv sync --frozen --all-extras
Copy-Item .env.example .env
uv run uvicorn app.main:app --reload
```

Заполните `DATABASE_URL`, `TELEGRAM_BOT_TOKEN` и `TELEGRAM_WEBHOOK_SECRET` только в локальном
`.env` или защищённых secrets хостинга. Приложение применяет идемпотентную миграцию при старте.
Telegram webhook устанавливается только после настройки публичного HTTPS URL и секретов.

## Качество

```powershell
uv run ruff check .
uv run mypy app
uv run pytest -q
```

CI запускает эти проверки и интеграционные тесты с PostgreSQL 17.

## Границы релиза

Интерфейс 1.0 использует компактные inline-меню, продолжение сохранённых тренировок
и страницы прогресса по номерам/типам, истории и ошибкам. Для №8/10/12/14 можно
выбрать тип следующей задачи. Маршруты, марафон и пробники не доступны как публичные
тренировки; наличие исследовательских материалов не означает готовность к выдаче.

Архитектура и совместимость: `specs/TRAINING_ARCHITECTURE.md`. Контракт интерфейса:
`specs/TRAINING_UX_CONTRACT.md`. Математическое оформление, контрольные примеры
и ограничения Telegram: `specs/MATH_PRESENTATION.md`. Порядок выпуска —
`specs/ROADMAP.md`. Для отдельного кандидата Mini App в Draft PR #128 доступны [описание, проверки и материалы приёмки](mini-app/next-docs/integration/README.md).
