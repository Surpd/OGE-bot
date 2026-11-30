# Статус изображений

## Импорт 29.11.2026

В ветку `design/bop-character-library` (Draft PR #114) перенесён 21 исходный файл: 16 поз персонажа, 3 изображения оформления Telegram и 2 референса карточек. Это реальные PNG/JPEG в репозитории. Оригиналы сохранены без ресайза, перерисовки и изменения байтов. SHA-256, размеры, формат и Git blob SHA записаны в [манифесте](approved-assets-2026-11-26.json).

Из 16 поз 13 имеют статус `approved`. Статусы `headphones-adjust` (`preferred`), `edge-sit` (`preferred_reference`) и `fist-bump-confident` (`preferred_candidate`) сохранены. Положение файла в каталоге не заменяет статус из манифеста.

| Файл | Статус | Размер, px | Режим |
| --- | --- | --- | --- |
| [poses/approved/phone-happy.png](poses/approved/phone-happy.png) | approved | 1254×1254 | RGBA |
| [poses/approved/headphones-adjust.png](poses/approved/headphones-adjust.png) | preferred | 1254×1254 | RGBA |
| [poses/candidates/edge-sit.png](poses/candidates/edge-sit.png) | preferred_reference | 1254×1254 | RGBA |
| [references/telegram/avatar.png](references/telegram/avatar.png) | approved | 1254×1254 | RGB |
| [references/telegram/welcome-original.png](references/telegram/welcome-original.png) | approved | 1672×941 | RGB |
| [references/telegram/welcome-640x360.png](references/telegram/welcome-640x360.png) | approved | 640×360 | RGB |
| [poses/approved/point-left.png](poses/approved/point-left.png) | approved | 1254×1254 | RGBA |
| [poses/approved/tablet-focused.png](poses/approved/tablet-focused.png) | approved | 1312×1199 | RGBA |
| [poses/approved/peek-right-down.png](poses/approved/peek-right-down.png) | approved | 1147×1371 | RGBA |
| [poses/approved/peek-right-horizontal.png](poses/approved/peek-right-horizontal.png) | approved | 1148×1371 | RGBA |
| [poses/approved/peek-bottom-up.png](poses/approved/peek-bottom-up.png) | approved | 1536×1024 | RGBA |
| [poses/approved/thinking.png](poses/approved/thinking.png) | approved | 1312×1199 | RGBA |
| [poses/approved/arms-crossed-confident.jpeg](poses/approved/arms-crossed-confident.jpeg) | approved | 1087×1447 | RGB |
| [poses/approved/victory-fist.png](poses/approved/victory-fist.png) | approved | 1024×1536 | RGBA |
| [poses/approved/hands-on-head-confused.png](poses/approved/hands-on-head-confused.png) | approved | 1385×1136 | RGBA |
| [poses/approved/shrug-skeptical.jpeg](poses/approved/shrug-skeptical.jpeg) | approved | 1024×1536 | RGB |
| [poses/candidates/fist-bump-confident.png](poses/candidates/fist-bump-confident.png) | preferred_candidate | 1024×1536 | RGBA |
| [poses/approved/coffee-right.png](poses/approved/coffee-right.png) | approved | 1122×1402 | RGBA |
| [poses/approved/coffee-left.png](poses/approved/coffee-left.png) | approved | 1024×1536 | RGBA |
| [references/cards/01-editorial.png](references/cards/01-editorial.png) | design_reference | 1170×1800 | RGB |
| [references/cards/03-sport.png](references/cards/03-sport.png) | design_reference | 1170×1800 | RGB |

## Подготовка к использованию

При интеграции проверены все 21 импортированных оригинала по полным SHA-256, числу байтов, размерам и режиму из манифеста. Все 13 утверждённых поз подготовлены для приложения без изменения исходников. Размеры и SHA-256 производных, исключения и проверка краёв на двух фонах собраны в [отчёте](../../../reports/bop-assets/README.md).

Импорт оригинала не означает техническую готовность для карточки. Наличие альфа-канала также не гарантирует чистый прозрачный фон. Сохранены существующие `runtime_ready: false` у `peek-bottom-up`, `arms-crossed-confident`, `victory-fist`, `shrug-skeptical`, `fist-bump-confident` и `coffee-left`. Флаги описывают оригиналы. В приложение входят очищенные производные `arms-crossed-confident`, `victory-fist`, `coffee-left`, `peek-bottom-up` и `shrug-skeptical`. Причины и требования к очистке исходников перечислены в манифесте. Отсутствие поля `runtime_ready` не является подтверждением готовности.

Очищенные и оптимизированные производные создавать отдельно, сохраняя исходники. Для Telegram фон у действующих аватарки и обложек является частью оформления. Кандидаты не получают художественную приёмку автоматически.

## Исторические материалы вне этого импорта

Старый `avatar-selected.png` / `references/telegram/avatar-414.png` остаётся `superseded` и не включён. Ранее описанные модельный и бренд-листы, четыре исходных листа поз и старые небольшие вырезки также не импортированы в этом комплекте; не считать их присутствующими на основании старого плана. Для запуска [задания на интеграцию](IMPLEMENTATION_PROMPT.md) отдельные вложения из чатов не нужны.

Анимационный PR #112 остаётся отдельным экспериментом. Этот импорт содержит только документы и изображения; код приложения и настройки production не меняются.
