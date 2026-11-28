# Визуальная приёмка bop Admin

[Галерея HTML](index.html) · [360 px](screenshots/mobile-360.png) · [390 px](screenshots/mobile-390.png) · [430 px](screenshots/mobile-430.png)

Все аккаунты, числа и имена синтетические. В галерею входят 54 состояния:
обзор, активность, ежедневные значения с
разными страницами, возвращаемость, режимы, список и карточки учеников, номера,
типы и помощь, повторы ошибок, письменные проверки и оценки, расходы, состояние
системы и технические сведения, инструменты. Также есть пустые и недоступные
состояния, малая когорта, неизвестная стоимость, тайм-ауты, крупные и малые
суммы, совпадающие имена, длинное имя без пробелов, эмодзи и недоступный профиль.

| Раздел | Примеры карточек |
| --- | --- |
| Обзор и активность | [Обзор](images/home.png) · [Активность](images/usage.png) · [По дням · 1](images/activity-days-page-1.png) · [По дням · 2](images/activity-days-page-2.png) |
| Возвращаемость и режимы | [Возвращаемость](images/retention.png) · [Малая когорта](images/retention-small-sample.png) · [Режимы · 1](images/modes.png) · [Режимы · 2](images/modes-page-2.png) |
| Ученики | [Список](images/learners.png) · [Карточка](images/learner.png) · [Недоступный профиль](images/learner-unavailable-profile.png) |
| Задания | [Номера](images/tasks.png) · [Типы](images/types.png) · [Помощь](images/task-help.png) · [Повторные ошибки](images/task-errors.png) |
| Письменные работы | [Статусы](images/written.png) · [Оценки по номерам](images/written-scores.png) · [Подтипы №23 · 2](images/written-scores-page-2.png) · [Пустой период](images/written-empty.png) |
| Расходы | [Сводка](images/cost.png) · [Суммы и неизвестные расходы](images/cost-large-small.png) · [Диагностика](images/cost-diagnostics.png) · [Проверки](images/cost-checks.png) |
| Система и инструменты | [Состояние](images/system.png) · [Технические сведения](images/system-details.png) · [Инструменты](images/tools.png) |

Под PNG Telegram caption отсутствует, а настоящие кнопки показаны отдельно под
сообщением. Callback-данные сохранены в JSON рядом с каждой карточкой.
Изображения и сообщения создаются `render_admin_view`, а кнопки берутся из его
aiogram `InlineKeyboardMarkup`.

Скриншоты сделаны в headless Chromium для текущей версии. На 360, 390 и 430 px
проверены ширина раскладки, загрузка изображений, отсутствие горизонтального
обрезания содержимого и размер кнопок не менее 44×44 px.
Некоторые эмодзи PNG-шрифт показывает заменителем. Кнопки Telegram сохраняют
исходные символы.

Команда для пересборки галереи и скриншотов:

```powershell
python scripts/bop_admin_preview.py --chromium C:\path\to\chrome.exe
```
