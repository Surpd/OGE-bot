# Инженерные уроки проекта

### Действие в рекомендации и итоговая карточка

Одно семейство может проверять разные действия. Сохраняем выбранную проекцию до выдачи и проверяем её по условию и снимку задачи (T03, `tests/test_gap_practice.py`). Проверяем и готовую карточку Telegram. Отбор строк по позиции терял смысловую метрику зачёта при смене шаблона (`tests/test_exam_progress_telegram.py`).

### Сохранённый итог и актуальная рекомендация

Результат завершённого занятия остаётся снимком того времени. В той же карточке
следующая задача опирается на текущее состояние: обновляйте одновременно её
состав, причину и счётчик. Проверяйте повторное открытие первого итога после
второго самостоятельного решения и после закрепления типа. Отсутствие надёжных
наблюдений в новой методике не означает, что ученик никогда не решал этот тип.
Сразу после завершения bootstrap ещё может содержать состояние до занятия.
До принятого обновления используйте снимок завершённого результата; ошибка
обновления не должна подменять его прежним прогрессом или скрывать сам итог.
[Связанная история](../mini-app/tests/next-exam-journey.spec.ts) ·
[Историческая самостоятельность и причины проверки](../tests/test_exam_progress_telegram.py).

Короткие повторно используемые правила, не журнал изменений. Перед новой разработкой
прочитать уроки, применимые к затрагиваемым слоям.

| ID | Компонент | Подтверждённая ошибка и причина | Принцип предотвращения | Применимость | Регрессионная проверка | Статус |
|---|---|---|---|---|---|---|
| EXAM-replay | Повтор №6 | Генератор сохраняет seed удачной конструкции. При воспроизведении число попыток могло отличаться и блокировало верное условие. | Проверять границы служебного счётчика отдельно, строго сверять условие, ответ и идентификатор. В журнале сверять первую и последнюю попытки при переходе между каналами. | Повтор и история | `tests/test_error_replay.py`, `tests/test_exam_cross_channel.py`, `tests/test_exam_journey.py` | covered |
| EXAM-types | Прогресс | Общий навык давал зачёт соседней постановке без собственной попытки. | Восстанавливать тип из исходного задания, требовать проверки разных действий и отделять рекомендацию от зачёта. | Персональная выдача №1–19 | `tests/test_exam_progress.py`, `tests/test_exam_personal_api.py` | covered |
| NAV-save | Telegram | Вход в сохранённый №17 искал отсутствующий обработчик после принятия revision. | Проверять первый вход и возврат к реальному сохранению через тот же диспетчер с новым Repository. | Числовые тренировки | `tests/test_inline_dispatcher_postgres.py` | covered |
| LL-01 | Math rendering | AST мог отображаться как другая структура, если проверять только значение. | Независимо разбирать видимое условие и сохранять значимые нули, знаки и скобки. | Генераторы №6/№9 | `tests/test_oge9_math.py::test_equation_generator_is_deterministic_and_rendered_equation_has_exact_roots`; `tests/test_oge6_quality.py::test_generator_is_deterministic_and_rendered_condition_has_independent_oracle`; `tests/test_oge6_quality.py::test_oracle_rejects_rendered_decimal_family_shape_changes` | covered |
| LL-02 | Math quality | Корректные случайные значения сами по себе не подтверждают экзаменационное соответствие. | Сопоставлять отдельный шаблон с task-ID/URL, конструкцией и форматом ответа. | Генераторы №6/№9 | `tests/test_oge9_math.py::test_catalog_grouping_prototypes_have_separate_visible_generators`; полного теста полноты ссылок реестра нет | partial |
| LL-03 | PostgreSQL | Memory/unit-тесты не выявляют ошибки SQL-проекции и персистентности. | Проверять PostgreSQL операции, счётчики и восстановление новым repository. | Все тренировки | `tests/test_oge9_postgres.py::test_task9_postgres_hints_answers_and_snapshots_survive_repository_restart`; `tests/test_webhook.py::test_postgres_task6_flow_survives_restart_and_locks_duplicate_answers` | covered |
| FINITE-ID | Короткие серии | При использовании индекса условия как seed у разных учеников совпал первичный ключ выдачи. | Разделять идентификатор выдачи и математический отпечаток. На границе цикла возвращать старейшее условие только как повтор. | Конечные генераторы | `tests/test_oge17_candidates.py`, две учётные записи и 19-я задача R05 в `reports/gap-practice/acceptance.py` | covered |
| LL-04 | SQL/repository | Репозиторий читал поле, которого не было в SELECT подсказок. | Сверять row-поля с SELECT и держать адресный PG тест. | PostgreSQL | `tests/test_oge9_postgres.py::test_task9_postgres_hints_answers_and_snapshots_survive_repository_restart` | covered |
| LL-05 | Session/UI | Экран ввода и сохранённая задача могли расходиться при паузе, меню или рестарте. | Хранить экран отдельно; отвечать только на активное задание и актуальный prompt. | №6/№9 | `tests/test_task6_flow.py::test_menu_and_restart_restore_the_same_active_problem_and_counts`; `tests/test_task9_flow.py::test_task9_pause_resume_and_old_prompt_reply_are_safe`; смешанные сессии проверяются в `tests/test_task9_flow.py::test_mixed_sessions_progress_pauses_and_continue_restores_latest_training` | covered |
| LL-06 | Telegram events | Устаревшее событие или повторный переход мог затронуть новую задачу. | Связывать callback с problem ID и ID исходного сообщения; проверять состояние под блокировкой. | №6/№9 | `tests/test_task6_flow.py::test_repeated_old_transition_callback_does_not_advance_twice`; `tests/test_task9_flow.py::test_old_callback_and_double_next_do_not_skip_multiple_problems`; `tests/test_oge9_postgres.py::test_postgres_mixed_sessions_are_independent_and_stale_actions_are_serialized` | covered |
| LL-07 | Scoring | Разбор мог раскрыть ответ, после чего задачу засчитывали самостоятельно. | Фиксировать просмотр решения как отдельный исход. | №6; отдельная регрессия №9 отсутствует | `tests/test_task6_flow.py::test_opening_solution_closes_self_scoring_for_the_problem`; №9 автоматическая регрессия не создана | partial |
| LL-08 | Coverage | Числовые клоны ошибочно принимались за структурное разнообразие. | Вести структурные сигнатуры отдельно от fingerprints и регистрировать выключенные типы. | №9 | Отчёт содержит `structural_signature_count`; отдельного pytest для валидации разнообразия отчёта нет. `tests/test_oge9_math.py::test_each_enabled_template_reaches_200_distinct_equations_within_budget` проверяет только уникальность задач | partial |
| LL-09 | Source/answer policy | Исторические рубрики и форматы нельзя переносить без актуального подтверждения. | Версионировать политику ответа и раздельно хранить исторические типы. | №9 | Нет отдельного теста реестра answer policy; формат проверяется через `tests/test_oge9_math.py::test_equation_generator_is_deterministic_and_rendered_equation_has_exact_roots` и acceptance-прогон в `scripts/oge9_quality_report.py` | partial |
| LL-10 | Deployment | Флаг автодеплоя не доказывает, что Render запустил нужный SHA. | Перед релизом сверять фактический deploy commit и Live статус. | Release | Ручной release-checklist; автоматического pytest для Render статуса/SHA нет | documented |
| LL-11 | Supabase migrations | Структура и migration ledger могут расходиться. | Сверять схему с ledger; production миграции выполнять только в разрешённом релизном этапе. | Release/DB | Повтор SQL после потери записи в журнале сохраняет данные и дату запуска испытаний. Проверка 0046–0049 в `tests/test_migrations_startup.py::test_mini_app_game_upgrade_preserves_legacy_data_with_feature_disabled` | covered for 0046–0049 |
| LL-12 | Training transitions | «Следующее» и «Пропустить» использовали общий переход; активное задание могло тихо попасть в `skipped` при обычном переходе. | Проверять исходный статус под транзакцией: `next` разрешён только для завершённой задачи, `skip` завершает только активную. | №6/№9 | `tests/test_task6_flow.py::test_task6_skip_records_skipped_outcome`; `tests/test_task9_flow.py::test_task9_skip_records_skipped_outcome`; `tests/test_task6_flow.py::test_correct_answer_is_counted_once_and_next_issues_a_new_problem` | covered |
| LL-13 | Telegram answer ordering | Ответы фиксировались в БД по порядку транзакций, но запоздавшее сообщение обратной связи могло восстановить клавиатуру активной задачи после более позднего правильного ответа. Перезапись единого prompt ID также отвергала reply на исходное условие. | Разделять ID условия задачи и ID текущей управляющей клавиатуры; перед сохранением клавиатуры повторно сверять статус, а при устаревшем статусе убирать её. | №6/№9 | `tests/test_answer_send_order.py::test_late_wrong_feedback_cannot_replace_solved_keyboard`; `tests/test_training_postgres.py::test_postgres_skip_next_answer_solution_and_next_transitions` | covered |
| LL-14 | Probability/source fidelity | Совпадение математической темы не подтверждает конкретную конструкцию: №311525 было ошибочно принято за объединение событий, хотя это выбор одной чайной упаковки. | Реестр связывает prototype с task-ID и описанием генератора; oracle должен независимо восстановить ответ по тексту, который видит ученик. | №10 | `tests/test_oge10_math.py::test_known_task_311525_is_a_single_category_not_a_union`; `tests/test_oge10_math.py::test_enabled_probability_families_are_exact_rendered_and_diverse` | covered |
| LL-15 | Russian task wording | Числительное без согласования создавало неестественные формулировки вроде «21 билетов» и «1 красных». | Генерировать существительное и цветовую форму от одного правила 1 / 2–4 / 5+ с исключениями 11–14; проверять отображаемые фразы каждой структурой. | №10 | `tests/test_oge10_math.py::test_russian_counted_noun_forms_follow_numeral_endings`; `tests/test_oge10_math.py::test_russian_counted_adjective_agrees_with_count`; `tests/test_oge10_math.py::test_enabled_probability_families_are_exact_rendered_and_diverse` | covered |
| LL-16 | Training UX | Каждый новый номер повторно реализовывал ввод/переходы, из-за чего №10 снова требовал Reply, а завершённые задачи и пропуски расходились между экранами. | Обязательный UX-контракт и общий параметризованный harness; разделять ID условия/клавиатуры, проверять номер задачи и действие атомарно. | №6/№9/№10 и будущие номера | `tests/test_training_ux_contract.py` параметризован для №6/№9/№10; PostgreSQL: `tests/test_training_postgres.py::test_postgres_skip_next_answer_solution_and_next_transitions`, `tests/test_oge10_postgres.py::test_task10_postgres_concurrent_answer_and_skip_has_one_atomic_outcome`, `tests/test_oge10_postgres.py::test_task10_postgres_duplicate_skip_callback_only_issues_one_current_problem` | covered |
| LL-17 | Formula oracle/provenance | Поиск только правой части уравнения пропускал изменение левой части (особенно в формулах кинетической энергии и силы Архимеда); синтетический аналог можно спутать с оригинальным заданием. | Сверять обе части формулы, все шаги и metadata со структурой; помечать provenance отдельно для ссылок, авторских образцов и сгенерированных аналогов. | №12 | `tests/test_oge12_math.py::test_each_family_oracle_rejects_left_side_formula_mutation`; `tests/test_oge12_math.py::test_every_solution_step_and_answer_metadata_are_validated`; `tests/test_task12_flow.py::test_task12_generated_content_is_labeled_as_an_analogue` | covered |
| LL-18 | Worked solutions | Объяснение неравенства могло показывать лишь ответ, не связывая перенос, знак делителя, знаки корней и граничные точки с условием на экране. | Строить каждый шаг из отображённого условия; независимо пересчитывать числовые преобразования и интервалы знаков и отклонять изменённые шаги. | Разборы №13 | `tests/test_oge13_math.py::test_linear_and_quadratic_explanations_are_derived_and_independently_checked`; `tests/test_oge13_math.py::test_linear_explanation_reverses_comparison_when_divisor_is_negative`; `tests/test_oge13_math.py::test_quadratic_explanations_show_sign_chart_and_boundary_inclusion` | covered |

| LL-19 | Inline navigation | Меню, отправленное из callback, принадлежит боту; привязка по sender могла сохранять меню не тому пользователю. Старое меню могло повторно менять экран. | Передавать callback user явно, атомарно принимать только текущий ID навигации, инвалидировать его при смене экрана. | Все номера | `tests/test_math_presentation.py::test_callback_bot_sender_binds_navigation_to_explicit_user`; `tests/test_navigation_postgres.py::test_postgres_concurrent_duplicate_claims_have_one_winner` | covered |

| LL-20 | Container runtime assets | Новый UI читал atlas из репозитория, но Dockerfile/.dockerignore не включали каталог в production. Проверки из checkout скрывали FileNotFoundError. | Проверять настоящий Dispatcher с PostgreSQL и runtime-набором файлов образа; копировать только необходимые runtime JSON. Логировать безопасные кадры traceback, а не исключение с payload. | Inline UI / release | `tests/test_inline_dispatcher_postgres.py::test_dispatcher_postgres_with_production_container_assets`; `tests/test_webhook.py::test_webhook_error_has_safe_traceback_and_remains_a_failure` | covered |

| LL-21 | Callback acknowledgement | Отклонённый по revision callback мог иметь уже истёкший Telegram query. Ошибка необязательного AnswerCallbackQuery давала HTTP 500 и повторную доставку; ранний ACK мог прервать корректный переход после claim. | Разделять действие и уведомление. Узко обрабатывать только известный expired/invalid query для AnswerCallbackQuery, сохранять транзакционные guard и HTTP-ошибки остальных операций. | Все inline callbacks | `tests/test_inline_dispatcher_postgres.py::test_expired_stale_callback_webhook_postgres`; `tests/test_inline_dispatcher_postgres.py::test_unrelated_callback_api_error_is_not_hidden` | covered |

| LL-22 | Выдача графики | Планировщик готовил десятки PNG до выдачи одного задания. Проверка сохранённого задания №7 повторно строила тот же рисунок. | Останавливать подбор после первого пригодного кандидата, проверять изображение из снимка и сохранять атомарную дедупликацию. | №7, №11, №13 | `tests/test_task11_flow.py::test_task11_issuance_audits_only_the_selected_graph`; `tests/test_oge07_math.py::test_graph_snapshot_restores_identical_png_and_answer` | covered |

| LL-23 | Соответствие прототипу | Корректная операция могла получать уже найденные размеры или часовые затраты, обходя общий план/таблицу; геометрия могла отличаться от условия источника. | Проверять весь маршрут получения исходных данных, топологию и промежуточные величины, отдельно от конечного ответа. Сохранять старые рендеры по версии. | Сюжеты №1–5 | `test_source_plan_has_distinct_loggias_and_lookup_only_questions`, `test_pre_v2_flat_snapshot_restores_identical_assets`, `test_407953_minimum_is_read_from_requested_table_column`; адресные PAPER/GARDEN/STOVE регрессии | covered |

| LL-24 | Переключение сессий | Неявное возобновление самой свежей незавершённой сессии и ограничение одной записи на пользователя блокировали смену сюжета и делали выбор неоднозначным. | Хранить незавершённые записи по владельцу, сюжету и режиму; foreground handoff выполнять атомарно, а возобновление для callback адресовать точным ID сессии. | Тренировки №1–5 | `tests/test_scenario_postgres.py::test_switchable_sessions_are_owned_by_story_mode_and_foreground_is_atomic`; `tests/test_scenario_telegram.py::test_dispatcher_switches_full_sessions_without_losing_progress` | covered |

| LL-25 | Telegram math and scenario assets | Rich Math could visually merge implicit factors or duplicate `\infty`; scenario startup could send unrelated tables and resume without the material for the active question. | Test final Rich/PNG output. Keep school juxtaposition for implicit products, preserve explicit operators, route only known unreliable Rich denominator products through PNG, keep infinity literal in Rich text, and choose scenario PNG/context by the current snapshot question on start and resume. | Math presentation, №1–5 | `tests/test_rich_math_runtime.py::test_school_juxtaposition_matches_final_png_pixels`; `tests/test_rich_math_runtime.py::test_oge11_inverse_graph_caption_uses_targeted_png_fallback`; `tests/test_scenario_telegram.py::test_snapshot_materials_render_on_start_and_postgres_resume`; `tests/test_scenario_telegram.py::test_public_story_photos_are_selected_only_for_current_question` | covered |

| LL-26 | Geometry snapshot rendering | Порядок словарей точек и числовых подписей менялся после JSON sort_keys, поэтому восстановление выбирало другие позиции текста. | Сортировать ключи при размещении меток; проверять одинаковые PNG и pixel audit до и после JSON roundtrip. | Геометрические PNG | `tests/test_oge17_core.py::test_json_key_order_does_not_move_dimension_labels`; `test_50_smoke_math_determinism_and_policy` | covered |

| LL-27 | Геометрический oracle и точность ответа | Допуск для вещественных координат пропускал ответ, ошибочный на 1e-10. | Координаты проверять с числовой погрешностью, а числовой ответ дополнительно связывать с данными точными тождествами Fraction. | №15 | `tests/test_oge15_complete.py::test_coordinate_tolerance_cannot_accept_a_nearly_correct_answer` | covered |

| LL-28 | Изоляция номера в persistence | Копирование методов нового номера могло сохранить ссылки на training/issued другого номера, незаметно смешав состояния. | Проверять отдельные хранилища нового номера, пустоту соседнего и восстановление PostgreSQL; не считать переименование методов достаточной проверкой. | №16 | `test_finite_cycle_restarts_without_polluting_task18_state`; `test_task16_postgres_restore_duplicate_race_skip_and_restart` | covered |

| LL-29 | Повтор исходной задачи | Раздельные материалы сценария и варианты ответа терялись при показе одного поля условия. Подсказка перемещала ID условия и отклоняла Reply на оригинал. | Сверять полный комплект материалов каждого формата. Сохранять ID условия при обновлении управляющей клавиатуры. | История, повторы, Telegram | `test_replay_restores_text_options_and_all_scenario_materials`, `test_dispatcher_inline_navigation_memory` | covered |

| LL-30 | Прерванная смена задания | Процесс мог завершиться между отметкой подготовки рестарта и новой выдачей. Прежняя задача оставалась с промежуточным статусом сессии. | Проверять возврат после остановки между транзакциями. Восстанавливать состояние по неизменённой выдаче и её результату. | Продолжение обычных №6–19 | `tests/test_navigation_postgres.py::test_postgres_interrupted_restart_restores_the_original_question` | covered |

| LL-31 | Очередь обычного номера в Mix | №6 и №9 сохраняли остаток колоды, но теряли последнее семейство между колодами. | Сохранять семейство фактически выданной задачи при захвате ревизии и проверять границы последовательных колод. | №6–19 | Серии в `scripts/first_rotation_audit.py`, `test_history_follows_owner_and_number_across_training_modes` | covered |

| LL-32 | Математический транспорт | Разовый откат давал разные форматы у одного семейства. Сохранять подтверждённую несовместимость до отправки PNG; таймаут не разрешает повтор. Проверки — последовательные отправки и новый экземпляр PostgreSQL-репозитория. |

| LL-33 | Доставка оценки | Явный отказ Telegram принять PNG оставлял ученика с «Проверяю…», хотя балл уже был сохранён. | Повторять только доставку готового результата в текстовом виде, не повторять проверку и не дублировать сообщение при неоднозначной ошибке отправки. | Письменные работы | `tests/test_part2_check_delivery.py::test_photo_grade_delivery` | covered |
| LL-34 | Оценка по фото | Краткое, но обоснованное решение дробно-рационального неравенства получило 0 за отсутствие полного перечня знаков. | Отличать математически необходимое обоснование от формы записи, проверять пограничные и ошибочные случаи по подтипу. | Написанные решения №20 | `tests/test_part2_grading.py`: контракт входа и эталонные примеры; качество модели проверяется отдельно. | partial |

| LL-35 | Привязка письменного фото | Reply на старое условие попадал в последний черновик, а первый лист альбома можно было оценить отдельно. | Сохранять ID условия; привязывать действия к issue/revision/вложению; отклонять альбом целиком до записи, включая старые альбомные черновики при reserve. | №20–25 | `tests/test_part2_photo_contract.py`, dispatcher в `tests/test_part2_progress.py` | covered |
| LL-40 | Точные дробные границы | Представление, рассчитанное на десятые и сотые, округляло границу 4/9 в ответах, пояснениях и на оси. | Форматировать рациональную границу без потери точности. Сверять подписи и включение концов в графическом и текстовом вариантах и сохранять версию представления для истории. | №13 | `tests/test_oge13_practice.py::test_fractional_exam_boundaries_match_the_rendered_options_and_saved_answer` | covered |
| LL-41 | Таксономия математических типов | Техническая семья оставалась в типе с похожим словом в названии, хотя ученик решал иную задачу (отрезок вместо чтения точки). Счётчики типов поэтому описывали не фактическую практику. | Проверять для каждого семейства видимый вопрос и способ решения в выбранном типе; type ID оставлять стабильным, если меняется только состав. | №6–19 | `tests/test_oge6_15_exam_scope.py::test_oge07_types_follow_the_visible_mathematical_action` | covered |

## Добавление урока

Добавляй запись только после подтверждённого дефекта. Укажи минимальный тест, который
воспроизводит именно причину; избегай записи одноразовой истории коммита.

| LL-36 | Обязательные данные сюжета | Текстовый каталог убирался из контекста, но PNG выбирался лишь для части зависимых семейств; соседний вопрос Mix не давал вернуть данные. | Сверять входные операнды каждой активной семьи с фактическим payload до вопроса во всех путях; сохранять повторный доступ и останавливать выдачу при недоставленных данных. | №1–5 | `tests/test_scenario_required_materials.py`, [матрица](../reports/scenario-material-coverage.csv) | covered offline |

| LL-companion | Two bot identities / PostgreSQL | Optional test bot must not reuse primary webhook, data namespace or global model settings. | Start independently; fail closed before user lookup; dedicated pool without public fallback; task-local settings and client-level model kill switch. Scope migration constraint checks to current_schema. | Companion in one web process | `tests/test_companion_runtime.py`, `tests/test_companion_qa.py` | covered offline / PG17; phone acceptance pending |
| LL-adaptive-upgrade | Derived projections / PostgreSQL pools | A transaction pool does not guarantee that a custom session GUC reaches the backend executing a later write; forward-only triggers also do not recover earlier rows. | Never gate authoritative capture on session-local state; enqueue cheaply and idempotently, backfill the archive on upgrade, and keep expensive projection on demand. | Adaptive statistics rollout | `tests/test_adaptive.py::test_upgrade_queues_existing_archive_and_pool_reset_keeps_triggers` | covered on production aggregates / local PG17 |

| LL-admin-runtime | Административные отчёты | Техническая отметка активации совпадала с несколькими режимами. Экран без выборки воспринимался как недоступный, а SHA терялся между runtime и экраном. | Читать режим из записанного бизнес-признака. Проверять переходы независимо от подключения и согласованность метаданных целого запущенного процесса. | PostgreSQL и companion | `tests/test_admin_analytics_postgres.py`, `tests/test_companion_runtime.py` | covered |
| LL-jsonb-order | Exact snapshot archive | JSONB reorders object keys, so dictionary insertion order cannot preserve recent-card eviction. | Store recency as an explicit array; verify serialization through PostgreSQL. | QA archives / ordered history | `tests/test_companion_qa.py::test_last_twelve_snapshots_keep_recency_through_jsonb` | covered |

| LL-персональный-итог | Пауза короткой тренировки | Глобальная серия может измениться в свободной практике между двумя позициями пятёрки. | Для итога сохранять состояние непосредственно до и после собственного события позиции. При пересчёте восстанавливать его из общей хронологии. | Итоги всех коротких режимов | `tests/test_short_training_sessions.py` | PostgreSQL 17 |

| LL-37 | Идентичность сюжетной задачи | Одинаковый текст вопроса о площади пола схлопывал парные с разными размерами в один вариант. | Хранить математическую сигнатуру по явным операндам конкретного семейства, независимо от текста и режима. Проверять изменения релевантных и нерелевантных данных. Для доказуемо малых областей проверять свидетелей всех комбинаций, отличая их исчерпание от промаха при ограниченном поиске. | №1–5, адаптивная история | `tests/test_scenario_variant_identity.py` | covered offline |

| LL-38 | Числовые варианты и формат ответа | Генератор мог менять только окружение вопроса. После расширения точности общий фильтр отвергал правильные сотые до проверки ответа. | Проверять существенные входы и разные ответы отдельно, затем отправлять канонический ответ через диспетчер по сохранённой версии политики. | №1–5 | `tests/test_scenario_variant_identity.py`, `tests/test_oge15_paper.py`, [серии выдач](../reports/story-diversity/sequential.csv) | covered offline |

| LL-39 | PNG и клавиатура Telegram | Telegram Desktop вписывал высокую PNG по высоте. У фото появлялись широкие поля относительно клавиатуры. | Измерять фактическую ширину фото рядом с кнопками. Ограничивать длину страницы, сохраняя размер текста. | Каталоги и журнал | `tests/test_progress_visual_route.py`, [локальные замеры](../reports/progress-route/README.md) | covered offline |

| LL-admin-density | Сводка и подпись Telegram | PNG дополнялась старым полным отчётом в caption; кнопки уходили ниже экрана, а список учеников дважды повторял UUID. | Оценивать сообщение целиком: PNG, видимую подпись и клавиатуру. Подробности открывать явно с сохранением периода и страницы, значимые ошибки оставлять видимыми. | bop Admin | `tests/test_admin_presentation.py`, `tests/test_admin_visual_delivery.py`, [галерея](../reports/bop-admin-visual/README.md) | covered offline |

| LL-load-driver | Границы задержки при всплеске | Запросы стояли в очереди драйвера до сетевой отправки. Общий таймер относил эту задержку к backend, а очередь сглаживала сам всплеск. | Фиксировать запланированное действие, фактическую отправку, вход в ASGI и передачу ответа. Проверять, что пул драйвера вмещает синхронное окно. | Нагрузочные тесты bop Math | [Парный прогон 8 и 24 потоков](../reports/bop-realistic-load/README.md#диагностика-конкуренции) | GitHub Actions |

### Повторяющиеся результаты и короткие словари

Абсолютный запрет последних пяти реплик исчерпывал малые смысловые группы.
Селектор сравнивает только совместимые с фактами пары и повторяет наименее недавний
подходящий вариант. Редкий показ учитывается после подтверждения доставки.
Регрессии проверяют серию однотипных результатов, повтор и перезапуск.
[Выбор реплики](../tests/test_bop_voice.py) · [Доставка и PostgreSQL](../tests/test_bop_voice_postgres.py).

### Позднее восстановление результата после принятой отправки

Успех Telegram и запись в PostgreSQL подтверждаются отдельно. После
неопределённого исхода сохранять подготовленную пару и резерв лимита.
После однозначного отказа записывать признак отказа. Поздний повтор
восстанавливает пару без добавления старого показа в текущее окно.
[Регрессии PostgreSQL](../tests/test_bop_voice_postgres.py).

### Записи кэша тестового бота

Для записи медиа-кэша bop Admin использовать изолированную схему тестового
бота. Выборка аналитики из основного контура остаётся в транзакции только
для чтения. [Регрессия маршрутов и изоляции](../tests/test_companion_runtime.py).

### Статические PNG и визуальный выпуск

Наличие файла в пакете не проверяет его содержимое или доступность экрана
через обработчик. Сверять растр с текущим рендерером, проверять
фактическое медиа Bot API и проходить маршрут обычного ученика без
пилотного ID. [Матрица](../docs/design/bop-character/STUDENT_CARD_COVERAGE.md).

### Выбранная поза без реплики

Сохранённая реакция может содержать позу и пустой текст. При отрисовке проверять
текст отдельно от наличия реакции, иначе одна молчащая поза может появиться и у
шкалы, и в блоке комментария. [Регрессия пилота V3](../tests/test_bop_v3_pilot.py).

### Счётчики рядом с формулами и границы составных событий

Пишите интерфейсное отношение как «2 из 3» в месте формирования текста. Условие
генерируйте из модели события, со скобками или надчёркиванием в одном фрагменте.
Проверяйте символы и слова для каждой области отдельно. Совпадающие числовые
ответы могут скрыть замену события. Сохраняйте версию генератора и проверяйте
фактический payload и PNG для действующих и сохранённых задач.
[Тест транспорта](../tests/test_rich_math_runtime.py) · [Математика №10](../tests/test_oge10_math.py).

### Шрифт в математических чертежах

Системный поиск шрифтов Pillow зависит от платформы. Для чертежей и растрового
оракула используйте один и тот же DejaVu Sans из зависимостей, если системная
копия отсутствует. Проверяйте получение PNG без системной копии для всех
используемых начертаний. Диаграмма из областей использует обычный шрифт, а
подписи событий в дереве вероятностей используют полужирный.
[Регрессии Mini App](../tests/test_mini_app_api.py) · [Диаграммы №10](../tests/test_variant_rotation.py).

### Версии семейств в общей выдаче

У зарегистрированного семейства проверяйте генерацию через общий диспетчер с
закреплённой версией. Подстановка другого семейства при сбое скрывает пропуск
в тренировке по типу. Регрессия для системы с пустым пересечением проверяет
семейство и версию именно выданного снимка.
[Регрессия №13](../tests/test_variant_rotation.py).

### История обучения и игровой зачёт

При восстановлении результатов сохраняйте дату учебного действия и подтверждённые признаки помощи. Дату вступления в лигу учитывайте отдельно. Проверяйте начисление за ответ в боте при закрытом Mini App до запроса профиля, иначе тест может скрыть неработающий фоновый расчёт. [Интеграционный тест](../tests/test_mini_app_bot_bridge.py).

### Отложенное начисление в итоге занятия

После временного сбоя игровой подсистемы повторное открытие итога должно читать проводки этой сессии. Проверяйте учебное завершение во время сбоя и обновление уже закрытого итога после фонового повтора. Для поздравления нужна связь награды с занятием. [Регрессии на PostgreSQL](../tests/test_mini_app_api.py).

### Результат занятия и текущая серия освоения

Показывайте отдельно решённые задачи, самостоятельные решения с первой попытки и текущую серию по навыку. Ошибка после двух самостоятельных решений может оставить серию 1/3 даже при итоговых 5/5. В регрессии проверяйте всю последовательность попыток, восстановление серии и объединение математически эквивалентных семейств при чтении исторических событий. [Регрессии адаптивной практики](../tests/test_adaptive_scoped.py).

### Карточки после группировки учебных навыков

Экран с вычисленным прогрессом ученика нужно рендерить как персонализированную карточку. Проверяйте размер итогового PNG на занятых карточках, сохранение прежних callback для всего номера и привязку итогов к каноническому навыку и позиции занятия. [Регрессии выбора и доставки](../tests/test_bop_student_gallery_routes.py) · [Прогресс](../tests/test_progress_visual_route.py) · [Итоги](../tests/test_short_training_sessions.py).

### Математические серии и границы отрезков

Отдавайте знаковые и беззнаковые числа из одного списка в математическую вёрстку по одному правилу. Проверяйте отдельно запятую-разделитель и десятичную запятую. Условие, подсказку и разбор проверяйте на точных концах промежутка. Версионируйте новые рисунки и объяснения, чтобы архив продолжал восстанавливать исходные PNG и правильные ответы. [Типографика](../tests/test_mini_app_solve_presentation.py) · [Версии №7](../tests/test_oge07_presentation_revision.py).

### Ошибки входа и выход из галереи Mini App

При отказе в авторизации выводите инструкцию по входу в Telegram в самом оповещении. Повтор загрузки подходит для временного сбоя. Проверяйте быстрый выход из галереи с однотипными iframe и возврат в неё в Chromium и WebKit. При полной навигации WebKit может отменить общие ресурсы новой страницы вместе с запросами закрываемых iframe. [Авторизация](../mini-app/tests/next-club.spec.ts) · [Навигация](../mini-app/tests/next-home-final.spec.ts).

### Тренировка длиннее конечного набора фигур

Если один математический тип даёт три разные фигуры, десять последовательных запросов проверяют и генерацию, и продолжение занятия после исчерпания. Освобождайте самый давний отпечаток только после полного цикла для сохранённой версии генератора. У новой версии того же семейства может быть другая ёмкость. [Регрессии на конечные наборы №18](../tests/test_oge18_grid_variants.py)


### Серии, которые выбирает ученик

Проверяйте выбор двух математических типов с разным числом семейств, серию коротких смешанных занятий одного ученика и повторный вход после первой задачи. Равномерный одиночный план не доказывает, что история учитывается при следующем старте. При визуальной проверке графиков измеряйте и читайте оси в открытой мобильной карточке. [Явный выбор](../tests/test_adaptive_scoped.py) · [Смешанные занятия](../tests/test_mini_app_api.py) · [Графики](../mini-app/tests/next-solver.spec.ts).
