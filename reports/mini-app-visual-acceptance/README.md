# Визуальная приёмка bop Math

Снимки собраны из `next.html` в мобильных профилях Playwright Chromium и WebKit. В сравнении использованы одни и те же реальные снимки задач. Исходная сборка сделана с `e1ba831ee392cb4c27652a2e3beaea734f97ee1a`. PNG открываются отдельно по каждой ссылке.

## Выпуск PR №133

| Реальная сессия через локальный PostgreSQL | Chromium | WebKit |
| --- | --- | --- |
| Пустой ответ, 346 px, тёмная тема | [PNG](release/chromium-empty-dark-346.png) | [PNG](release/webkit-empty-dark-346.png) |
| Ноль введён, «Проверить» доступна | [PNG](release/chromium-zero-dark-346.png) | [PNG](release/webkit-zero-dark-346.png) |
| Система неравенств, 346 px | [PNG](release/chromium-system-346.png) | [PNG](release/webkit-system-346.png) |
| Выбран текст утверждения №19, 390 px | [PNG](release/chromium-statements-390.png) | [PNG](release/webkit-statements-390.png) |

При запуске с данными от Telegram клиент загружает код интерфейса параллельно с SDK. Подписанный запрос профиля отправляется после инициализации SDK. В локальной проверке с искусственно удержанным ответом SDK оба браузера начали запрашивать код приложения до освобождения SDK, затем получили HTTP 200 от настоящего тестового API.

В трёх последовательных стартах с новым тестовым учеником в каждом браузере HTML с локального сервера получен за 5–261 мс, подписанный bootstrap занял 92–724 мс, выбор темы стал доступен через 0,87–1,78 с от начала навигации. В эти интервалы входят первый запрос к серверу и повторные запуски на том же компьютере.

## До и после

![Выбор №13 до и после](compare-picker.png)

![Варианты ответа №13 до и после](compare-answers.png)

| Экран | Chromium | WebKit |
| --- | --- | --- |
| №13, первый экран | [До](before/chromium/picker-13-closed.png) · [После](after/chromium/picker-13-closed.png) | [До](before/webkit/picker-13-closed.png) · [После](after/webkit/picker-13-closed.png) |
| №13, выбор темы | [До](before/chromium/picker-13-quadratic.png) · [После](after/chromium/picker-13-quadratic.png) | [До](before/webkit/picker-13-quadratic.png) · [После](after/webkit/picker-13-quadratic.png) |
| №6, обыкновенные дроби | [До](before/chromium/solve-06-fractions.png) · [После](after/chromium/solve-06-fractions.png) | [До](before/webkit/solve-06-fractions.png) · [После](after/webkit/solve-06-fractions.png) |
| №8, степени | [До](before/chromium/solve-08-powers.png) · [После](after/chromium/solve-08-powers.png) | [До](before/webkit/solve-08-powers.png) · [После](after/webkit/solve-08-powers.png) |
| №8, корни | [До](before/chromium/solve-08-roots.png) · [После](after/chromium/solve-08-roots.png) | [До](before/webkit/solve-08-roots.png) · [После](after/webkit/solve-08-roots.png) |
| №13, интервалы | [До](before/chromium/solve-13-text-options.png) · [После](after/chromium/solve-13-text-options.png) | [До](before/webkit/solve-13-text-options.png) · [После](after/webkit/solve-13-text-options.png) |
| №13, графические варианты | [До](before/chromium/solve-13-graph-options.png) · [После](after/chromium/solve-13-graph-options.png) | [До](before/webkit/solve-13-graph-options.png) · [После](after/webkit/solve-13-graph-options.png) |
| №20, письменное решение | [До](before/chromium/solve-20-written.png) · [После](after/chromium/solve-20-written.png) | [До](before/webkit/solve-20-written.png) · [После](after/webkit/solve-20-written.png) |
| №1–5, сюжет о шинах | [До](before/chromium/solve-01-05-story.png) · [После](after/chromium/solve-01-05-story.png) | [До](before/webkit/solve-01-05-story.png) · [После](after/webkit/solve-01-05-story.png) |

## Выбор тренировки

| Экран | Chromium | WebKit |
| --- | --- | --- |
| №13, разновидности | [PNG](after/chromium/picker-13-detail.png) | [PNG](after/webkit/picker-13-detail.png) |
| №6, несколько тем, 430 px | [PNG](after/chromium/picker-06-many-topics.png) | [PNG](after/webkit/picker-06-many-topics.png) |
| №8, одна тема, 346 px, тёмная | [PNG](after/chromium/picker-08-single-topic.png) | [PNG](after/webkit/picker-08-single-topic.png) |
| №13, обзор, 346 px, тёмная | [PNG](after/chromium/picker-13-overview-dark.png) | [PNG](after/webkit/picker-13-overview-dark.png) |
| №13, разновидности, 346 px, тёмная | [PNG](after/chromium/picker-13-narrow-dark.png) | [PNG](after/webkit/picker-13-narrow-dark.png) |

## Решение заданий

| Экран | Chromium | WebKit |
| --- | --- | --- |
| №7, числовая прямая | [PNG](after/chromium/solve-07-number-line.png) · [Просмотр](after/chromium/detail-07-number-line.png) | [PNG](after/webkit/solve-07-number-line.png) · [Просмотр](after/webkit/detail-07-number-line.png) |
| №9, уравнение | [PNG](after/chromium/solve-09-equation.png) | [PNG](after/webkit/solve-09-equation.png) |
| №10, диаграмма вероятности | [PNG](after/chromium/solve-10-probability.png) · [Просмотр](after/chromium/detail-10-probability.png) | [PNG](after/webkit/solve-10-probability.png) · [Просмотр](after/webkit/detail-10-probability.png) |
| №11, сопоставление графиков | [PNG](after/chromium/solve-11-matching.png) · [Просмотр](after/chromium/detail-11-matching.png) | [PNG](after/webkit/solve-11-matching.png) · [Просмотр](after/webkit/detail-11-matching.png) |
| №13, графики, 346 px, тёмная | [PNG](after/chromium/solve-13-graph-narrow-dark.png) | [PNG](after/webkit/solve-13-graph-narrow-dark.png) |
| №15–18, чертежи | [№15](after/chromium/solve-15-geometry.png) · [№16](after/chromium/solve-16-geometry.png) · [№17](after/chromium/solve-17-geometry.png) · [№18](after/chromium/solve-18-geometry.png) | [№15](after/webkit/solve-15-geometry.png) · [№16](after/webkit/solve-16-geometry.png) · [№17](after/webkit/solve-17-geometry.png) · [№18](after/webkit/solve-18-geometry.png) |
| №19, утверждения | [Светлая](after/chromium/solve-19-statements.png) · [Тёмная](after/chromium/solve-19-dark.png) | [Светлая](after/webkit/solve-19-statements.png) · [Тёмная](after/webkit/solve-19-dark.png) |
| №21–25, письменное решение | [№21](after/chromium/solve-21-written.png) · [№22](after/chromium/solve-22-written.png) · [№23](after/chromium/solve-23-written.png) · [№24](after/chromium/solve-24-written.png) · [№25](after/chromium/solve-25-written.png) | [№21](after/webkit/solve-21-written.png) · [№22](after/webkit/solve-22-written.png) · [№23](after/webkit/solve-23-written.png) · [№24](after/webkit/solve-24-written.png) · [№25](after/webkit/solve-25-written.png) |

### Приёмка графиков №13

| Экран | Chromium | WebKit |
| --- | --- | --- |
| 390 px, тёмная тема | [PNG](after/chromium/solve-13-graph-dark.png) | [PNG](after/webkit/solve-13-graph-dark.png) |
| 346 px, светлая тема | [PNG](after/chromium/solve-13-graph-narrow-light.png) | [PNG](after/webkit/solve-13-graph-narrow-light.png) |
| 346 px, тёмная тема, масштаб 150% | [PNG](after/chromium/detail-13-graph-narrow-dark.png) | [PNG](after/webkit/detail-13-graph-narrow-dark.png) |

Во всех восьми сочетаниях движка, ширины и темы проверены четыре карточки, открытие просмотра, масштаб 150%, закрытие просмотра и выбор последней карточки выше кнопки «Проверить». На первом экране до прокрутки все четыре карточки видны целиком. При ширине 346 px от четвёртой карточки до верхней границы области кнопки остаётся 66,4 px в Chromium и 58,3 px в WebKit в обеих темах. Нижний отступ кнопки составляет 26 и 36 px соответственно. При ширине 346 px график занимает 268 px, расчётный кегль подписей точек составляет 14 px, диаметр маркеров — 9,9 px. При 390 px размеры составляют 312 px, 16,3 px и 11,5 px соответственно. Горизонтальное переполнение и сбои загрузки отсутствуют. [Замеры](after/checks-13-graph.json).

## Состояния

| Экран | Chromium | WebKit |
| --- | --- | --- |
| Ожидание данных практики | [PNG](after/chromium/state-loading.png) | [PNG](after/webkit/state-loading.png) |
| Выбранный вариант, тёмная тема | [PNG](after/chromium/state-selected-dark.png) | [PNG](after/webkit/state-selected-dark.png) |
| Неправильный ответ | [PNG](after/chromium/state-wrong.png) | [PNG](after/webkit/state-wrong.png) |
| Повторная попытка | [PNG](after/chromium/state-retry.png) | [PNG](after/webkit/state-retry.png) |
| Верное решение | [PNG](after/chromium/state-correct.png) | [PNG](after/webkit/state-correct.png) |
| Подсказка | [PNG](after/chromium/state-hint.png) | [PNG](after/webkit/state-hint.png) |
| Полный разбор | [PNG](after/chromium/state-solution.png) | [PNG](after/webkit/state-solution.png) |
| Итог занятия | [PNG](after/chromium/state-result.png) | [PNG](after/webkit/state-result.png) |
| Клавиатура Mini App, 346 × 530, тёмная тема | [PNG](after/chromium/solve-15-keyboard-short-dark.png) | [PNG](after/webkit/solve-15-keyboard-short-dark.png) |

## Проверка с PostgreSQL

В WebKit тестовый ученик открыл квадратные неравенства через обычный интерфейс, пропустил задачу и увидел запись в учебном журнале. Оба кадра получены с подписанной сессией через локальный API. [Выданное №13](live/live-13.png) · [Запись в журнале](live/live-progress.png).

На локальной сборке открытие страницы до появления кнопки «Весь номер» заняло 1,06 с в Chromium и 1,17 с в WebKit при ширине 390 px. Три обращения к локальному `/bootstrap` с авторизацией заняли 172, 46 и 43 мс. Это отдельные замеры на одном компьютере.

На опубликованной версии HTML загрузился за 0,94 с. Полный ответ `/health` с того же компьютера занял 7,12 с при первом обращении и 0,46 с при повторном. Эти запросы включают сетевую задержку. Время авторизованного запуска в Telegram на iPhone и причину разброса по ним определить нельзя.

## Воспроизведение

Из корня репозитория подготовьте данные, соберите Mini App и запустите захват в Playwright. Для исходной сборки используйте указанную выше ревизию и режим `before`. Сохраните один набор сгенерированных данных для обеих сборок.

```sh
python -m scripts.bop_visual_acceptance_data /tmp/bop-visual-data
cd mini-app
npm ci
npx playwright install chromium webkit
npm run build
node scripts/visual-acceptance.mjs dist /tmp/bop-visual-data ../reports/mini-app-visual-acceptance after
```

Скрипт подготовки использует штатный каталог, генераторы, материалы, проверенные версии письменного атласа и API-сериализаторы приложения. Playwright перехватывает локальные HTTP-запросы и передаёт эти данные приложению. Загрузка показана при искусственной задержке bootstrap 2,6 секунды. Сценарии ответов проходят через кнопки реального интерфейса с подготовленными сериализатором переходами. Письменные снимки показывают интерфейс с включённым приёмом фото. Серверное выставление оценки и Telegram WebView на физическом устройстве в этом прогоне не измерялись.

Размеры профилей 346, 390 и 430 CSS px. Короткий профиль 346 × 530 проверяет встроенную цифровую клавиатуру. Имитируемая нижняя безопасная область составляет 24 px в Chromium и 34 px в WebKit. Для рендеринга диаграмм необходим доступный `DejaVuSans.ttf`. Отчёт со временем до снимков и автоматическими проверками находится рядом со снимками в `checks.json`.
