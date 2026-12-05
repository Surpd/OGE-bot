# Арена и прогресс

## Что взяли за основу

- Apple Fitness связывает выбор даты с результатами этого дня и выделяет историю показателя. В bop Math отметки активности открывают список тренировок, а график переключается между опытом и верными ответами. [Руководство Apple Fitness](https://support.apple.com/en-gb/guide/iphone/iph4c34a8a95/ios)
- Players League показывает недельный зачёт, место игрока и границы перехода между дивизионами. Арена выводит очки ближайшего по месту соперника и зоны перехода из модели bop Math. [Правила Chess.com Players League](https://support.chess.com/en/articles/8557800-what-is-the-players-league)
- Strava различает события по длительности и показывает ход выполнения цели, а Nike Run Club предлагает ежемесячные цели и общий старт. В bop Math вызов и сезон имеют разные сроки, условия зачёта и стартовые действия. [Справка Strava Challenges](https://support.strava.com/en-us/articles/15401916-strava-challenges), [Nike Run Club](https://www.nike.com/nrc-app)

## Подключённые компоненты

| Компонент | Использование | Лицензия |
| --- | --- | --- |
| React DayPicker 9.14.0 | Выбор даты, навигация по месяцам и стрелками, отметки активности. Русские подписи дня и объявления результата в живой области. | [MIT](https://github.com/gpbl/react-day-picker/blob/main/LICENSE), [доступность DayPicker](https://daypicker.dev/v9/guides/accessibility) |
| Recharts 3.11.3 | Адаптивный столбчатый график с подсказками и навигацией стрелками через `accessibilityLayer`. Доступен текстовый список значений по дням. | [MIT](https://github.com/recharts/recharts/blob/main/LICENSE), [документация Tooltip](https://recharts.github.io/en-US/api/Tooltip/) |
| Gravity UI UIKit 7.51.1 | `SegmentedRadioGroup` для выбора показателя графика, на базе radio с клавиатурным переключением. Компонент загружается из закреплённого ESM-модуля пакета через `@next/gravity-segmented`. Цвета и размеры подставляет `arena.css`. | [MIT](https://github.com/gravity-ui/uikit/blob/main/LICENSE), [документация Gravity UI](https://gravity-ui.com/components/uikit/segmented-radio-group) |

Документация shadcn/ui использована как ссылка на способ подключения первичных компонентов. В рантайме экран напрямую использует DayPicker и Recharts и оформлен CSS bop Math. [Calendar](https://ui.shadcn.com/docs/components/radix/calendar), [Chart](https://ui.shadcn.com/docs/components/chart)

## Источник результатов

- Лига использует `getLeague`, вызов учитывает первый завершённый подход с ответом по `getDailyRankedRuns`. Соперники в обоих зачётах демонстрационные.
- Сезонный XP суммирует только подходы режима `season` за текущий месяц. Цель в 150 XP соответствует сезонной награде.
- Прогресс считает последние семь локальных календарных дней. В счётчик верных ответов входят результаты каждого завершённого подхода с ответами, включая повторения. Календарь показывает такие подходы из текущей истории.
