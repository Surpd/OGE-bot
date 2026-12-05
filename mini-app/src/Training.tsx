import { useState } from "react";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronRight,
  Clock3,
  Crosshair,
  Filter,
  Flame,
  Layers3,
  RotateCcw,
  Target,
  Trophy,
} from "lucide-react";
import { questions, topics } from "./questions";
import { bank, type AppState } from "./store";
import "./training.css";

type Page = "practice" | "exam" | "progress";
type Props = {
  page: Page;
  state: AppState;
  go: (page: string) => void;
  start: (mode: "practice" | "exam", ids: string[], title: string) => void;
  initialMode?: "weekly";
  initialErrors?: boolean;
};
type Run = AppState["history"][number];
type RunItem = Run["items"][number];
type Evidence = { run: Run; item: RunItem };
const numbers = Array.from({ length: 25 }, (_, index) => index + 1);
const modes = [
  {
    key: "full",
    title: "Полный вариант",
    description: "Все задания №1–25",
    icon: Trophy,
  },
  {
    key: "first",
    title: "Первая часть",
    description: "Краткие ответы · №1–19",
    icon: Layers3,
  },
  {
    key: "second",
    title: "Вторая часть",
    description: "Развёрнутые решения · №20–25",
    icon: BookOpen,
  },
  {
    key: "adaptive",
    title: "Адаптивный вариант",
    description: "Темы с низким освоением",
    icon: Crosshair,
  },
  {
    key: "weekly",
    title: "Вариант недели",
    description: "Одна подборка на текущую неделю",
    icon: Flame,
  },
] as const;

function pickByNumber(
  selected: number[],
  seed = Math.floor(Math.random() * 1000),
) {
  return selected.flatMap((no) => {
    const pool = questions.filter((question) => question.no === no);
    return pool.length
      ? [pool[(seed + (no <= 5 ? 0 : no)) % pool.length].id]
      : [];
  });
}

function weekSeed() {
  const date = new Date();
  const day =
    Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
  return Math.floor((day + 3) / 7);
}

function dayLabel(day: string) {
  const value = new Date(`${day.slice(0, 10)}T12:00:00`);
  return Number.isNaN(value.getTime())
    ? day
    : value.toLocaleDateString("ru-RU", { day: "numeric", month: "long" });
}

function latestAttempts(history: Run[]) {
  const latest = new Map<string, Evidence>();
  for (const run of history) {
    for (const item of run.items) {
      if (item.attempts > 0 && !latest.has(item.id))
        latest.set(item.id, { run, item });
    }
  }
  return latest;
}

function questionPoints(item: RunItem) {
  return bank.get(item.id)?.maxScore ?? (item.no > 19 ? 2 : 1);
}

function needsReview(item: RunItem) {
  if (!item.attempts) return false;
  if (item.selfScore !== undefined)
    return item.selfScore < questionPoints(item);
  return !item.correct || item.hinted || item.attempts > 1;
}

function outcome(item: RunItem) {
  if (!item.attempts) return { text: "Пропущено", appearance: "is-skipped" };
  if (item.no > 19)
    return {
      text:
        item.selfScore === undefined
          ? item.correct
            ? "Зачтено по самооценке"
            : "К повторению по самооценке"
          : `${item.selfScore}/${questionPoints(item)} · самооценка`,
      appearance: needsReview(item) ? "" : "is-correct",
    };
  if (!item.correct) return { text: "Неверно", appearance: "" };
  if (item.hinted) return { text: "Верно с подсказкой", appearance: "" };
  if (item.attempts > 1)
    return { text: `Верно с ${item.attempts}-й попытки`, appearance: "" };
  return { text: "Верно с первой попытки", appearance: "is-correct" };
}

function focusHeading(node: HTMLHeadingElement | null) {
  node?.focus();
}

export default function Training(props: Props) {
  return props.page === "practice" ? (
    <Practice {...props} />
  ) : props.page === "exam" ? (
    <Exam {...props} />
  ) : (
    <Progress {...props} />
  );
}

function Practice({ state, start, go, initialErrors }: Props) {
  const [selectedNo, setSelectedNo] = useState<number | null>(null);
  const [selectedType, setSelectedType] = useState("");
  const [basket, setBasket] = useState<string[]>([]);
  const types = [
    ...new Set(
      questions
        .filter((question) => question.no === selectedNo)
        .map((question) => question.type),
    ),
  ];
  const selectedQuestions = questions.filter(
    (question) =>
      question.no === selectedNo &&
      (!selectedType || question.type === selectedType),
  );
  const errors = [...latestAttempts(state.history).values()].filter(
    ({ item }) => needsReview(item) && bank.has(item.id),
  );
  const available = numbers.filter((no) =>
    questions.some((question) => question.no === no),
  );
  const mixed = () =>
    available
      .map((no) => ({ no, order: Math.random() }))
      .sort((a, b) => a.order - b.order)
      .slice(0, 6)
      .map(({ no }) => no);
  const weak = [
    ...new Set(errors.filter((e) => e.item.no <= 19).map((e) => e.item.no)),
  ]
    .sort((a, b) => (state.mastery[a - 1] ?? 0) - (state.mastery[b - 1] ?? 0))
    .slice(0, 6);
  const quick = [
    {
      icon: Layers3,
      title: "Смешанная тренировка",
      text: "6 заданий из разных тем",
      run: () =>
        start("practice", pickByNumber(mixed()), "Смешанная тренировка"),
      disabled: available.length === 0,
    },
    {
      icon: RotateCcw,
      title: "Работа над ошибками",
      text: errors.length
        ? `${errors.length} к повторению`
        : "Здесь появятся задания с ошибками",
      run: () => go("mistakes"),
      disabled: false,
    },
    {
      icon: Crosshair,
      title: "Слабые темы",
      text: weak.length ? "Тем с ошибками: " + weak.length : "Пока нет ошибок",
      run: () => start("practice", pickByNumber(weak), "Слабые темы"),
      disabled: weak.length === 0,
    },
  ];
  if (initialErrors) return <Errors errors={errors} start={start} go={go} />;
  return (
    <section className="bop-training">
      <header className="bop-screen-head">
        <h1>Тренировка</h1>
        <p>Выбери задания и отработай нужные темы.</p>
      </header>
      <div className="bop-quick-grid">
        {quick.map(({ icon: Icon, title, text, run, disabled }) => (
          <button
            key={title}
            className="bop-panel bop-quick"
            onClick={run}
            disabled={disabled}
          >
            <span className="bop-icon-box">
              <Icon size={20} />
            </span>
            <span className="bop-quick-copy">
              <strong>{title}</strong>
              <small>{text}</small>
            </span>
            <ChevronRight size={17} className="bop-quick-arrow" />
          </button>
        ))}
      </div>
      <div className="bop-panel bop-catalog">
        <div className="bop-section-title">
          <h2>По номеру задания</h2>
          <span>{available.length} номеров</span>
        </div>
        <div className="number-sections">
          {[
            ["Практические задачи", 1, 5],
            ["Алгебра и вероятность", 6, 14],
            ["Геометрия", 15, 19],
            ["Развёрнутое решение", 20, 25],
          ].map(([label, from, to]) => (
            <section key={label}>
              <h3>{label}</h3>
              <div className="bop-number-grid">
                {numbers.slice(Number(from) - 1, Number(to)).map((no) => (
                  <button
                    key={no}
                    type="button"
                    title={topics[no - 1]}
                    aria-label={`№${no} ${topics[no - 1]}`}
                    aria-pressed={selectedNo === no}
                    disabled={!available.includes(no)}
                    className={selectedNo === no ? "is-selected" : ""}
                    onClick={() => {
                      setSelectedNo(no);
                      setSelectedType("");
                    }}
                  >
                    {no}
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>
        {selectedNo === null ? (
          <div className="bop-catalog-empty">
            <Target size={18} /> Выбери номер, чтобы открыть типы заданий
          </div>
        ) : (
          <div className="bop-catalog-selection">
            <div>
              <h3>
                №{selectedNo} · {topics[selectedNo - 1]}
              </h3>
              <div className="bop-options">
                <button
                  className={!selectedType ? "is-selected" : ""}
                  aria-pressed={!selectedType}
                  onClick={() => setSelectedType("")}
                >
                  <Filter size={13} /> Все типы
                </button>
                {types.map((type) => (
                  <button
                    key={type}
                    className={selectedType === type ? "is-selected" : ""}
                    aria-pressed={selectedType === type}
                    onClick={() => setSelectedType(type)}
                  >
                    {type}
                  </button>
                ))}
              </div>
            </div>
            <div className="basket-actions">
              <button
                className="basket-add"
                disabled={selectedQuestions.every((q) => basket.includes(q.id))}
                onClick={() =>
                  setBasket([
                    ...new Set([
                      ...basket,
                      ...selectedQuestions.map((q) => q.id),
                    ]),
                  ])
                }
              >
                В подборку
              </button>
              <button
                className="bop-train-cta"
                disabled={!selectedQuestions.length}
                onClick={() =>
                  start(
                    "practice",
                    selectedQuestions.map((question) => question.id),
                    `№${selectedNo} · ${selectedType || topics[selectedNo - 1]}`,
                  )
                }
              >
                Начать <ArrowRight size={17} />
              </button>
            </div>
          </div>
        )}
        {basket.length > 0 && (
          <div className="basket">
            <h3>Моя подборка</h3>
            <div className="basket-items">
              {basket.map((id) => {
                const q = bank.get(id)!;
                return (
                  <button
                    key={id}
                    aria-label={"Убрать №" + q.no + " " + q.type}
                    onClick={() => setBasket(basket.filter((x) => x !== id))}
                  >
                    №{q.no} · {q.type} ×
                  </button>
                );
              })}
            </div>
            <button
              className="bop-train-cta"
              onClick={() => start("practice", basket, "Моя подборка")}
            >
              Начать подборку ({basket.length}) <ArrowRight size={17} />
            </button>
          </div>
        )}
      </div>
    </section>
  );
}

function Errors({
  errors,
  start,
  go,
}: Pick<Props, "start" | "go"> & { errors: Evidence[] }) {
  return (
    <section className="bop-training">
      <button className="bop-train-back" onClick={() => go("practice")}>
        <ArrowLeft size={17} aria-hidden="true" /> Тренировка
      </button>
      <header className="bop-screen-head">
        <h1>Работа над ошибками</h1>
        <p>
          Задания, которые пока не удалось решить самостоятельно с первой
          попытки.
        </p>
      </header>
      <div className="bop-panel bop-progress-panel">
        {errors.length ? (
          <>
            <div className="bop-section-title">
              <h2>К повторению</h2>
              <span>Заданий: {errors.length}</span>
            </div>
            <button
              className="bop-train-cta bop-review-cta"
              onClick={() =>
                start(
                  "practice",
                  errors.map(({ item }) => item.id),
                  "Работа над ошибками",
                )
              }
            >
              Начать повторение <ArrowRight size={17} aria-hidden="true" />
            </button>
            <ul className="bop-progress-list bop-detail-list">
              {errors.map(({ run, item }) => {
                const question = bank.get(item.id);
                const result = outcome(item);
                return (
                  <li
                    className="bop-progress-row bop-evidence-row"
                    key={item.id}
                  >
                    <span className="bop-row-no">{item.no}</span>
                    <div className="bop-quick-copy">
                      <strong>{question?.type ?? topics[item.no - 1]}</strong>
                      <small>
                        {dayLabel(run.day)} · {result.text}
                      </small>
                    </div>
                    <button
                      type="button"
                      className="bop-text-button"
                      aria-label={`Повторить №${item.no}: ${question?.type ?? topics[item.no - 1]}`}
                      onClick={() =>
                        start("practice", [item.id], `Повторение №${item.no}`)
                      }
                    >
                      Повторить <ChevronRight size={14} aria-hidden="true" />
                    </button>
                  </li>
                );
              })}
            </ul>
          </>
        ) : (
          <div className="bop-history-empty">
            <Check size={30} aria-hidden="true" />
            <h2>Нет заданий к повторению</h2>
            <p>
              После тренировки здесь появятся задания с ошибками или
              подсказками.
            </p>
            <button className="bop-train-cta" onClick={() => go("practice")}>
              К тренировке <ArrowRight size={17} aria-hidden="true" />
            </button>
          </div>
        )}
      </div>
    </section>
  );
}

function Exam({ state, start, initialMode }: Props) {
  const [modeKey, setModeKey] = useState<(typeof modes)[number]["key"]>(
    initialMode ?? "full",
  );
  const mode = modes.find(({ key }) => key === modeKey) ?? modes[0];
  const weak = numbers
    .slice(0, 19)
    .sort((a, b) => (state.mastery[a - 1] ?? 0) - (state.mastery[b - 1] ?? 0))
    .slice(0, 12)
    .sort((a, b) => a - b);
  const selected =
    modeKey === "first"
      ? numbers.slice(0, 19)
      : modeKey === "second"
        ? numbers.slice(19)
        : modeKey === "adaptive"
          ? weak
          : numbers;
  const available = selected.filter((no) =>
    questions.some((question) => question.no === no),
  ).length;
  return (
    <section className="bop-training">
      <header className="bop-screen-head">
        <h1>Экзамен</h1>
        <p>Решай на время и смотри результаты после сдачи.</p>
      </header>
      <div className="bop-exam-layout">
        <div className="bop-panel bop-exam-summary">
          <div className="bop-icon-box">
            <Clock3 size={22} />
          </div>
          <h2>{mode.title}</h2>
          <p>{mode.description}</p>
          <dl>
            <div>
              <dt>Заданий</dt>
              <dd>{available}</dd>
            </div>
            <div>
              <dt>Режим</dt>
              <dd>На время</dd>
            </div>
            <div>
              <dt>Проверка</dt>
              <dd>После сдачи</dd>
            </div>
          </dl>
          <button
            className="bop-train-cta"
            disabled={!available}
            onClick={() =>
              start(
                "exam",
                pickByNumber(
                  selected,
                  modeKey === "weekly" ? weekSeed() : undefined,
                ),
                mode.title,
              )
            }
          >
            Начать экзамен <ArrowRight size={17} />
          </button>
        </div>
        <div className="bop-panel bop-exam-modes">
          <h2>Выбери режим</h2>
          <div className="bop-mode-list">
            {modes.map(({ key, title, description, icon: Icon }) => (
              <button
                key={key}
                type="button"
                className={`bop-mode-row ${modeKey === key ? "is-selected" : ""}`}
                aria-pressed={modeKey === key}
                onClick={() => setModeKey(key)}
              >
                <span className="bop-icon-box">
                  <Icon size={20} />
                </span>
                <span className="bop-quick-copy">
                  <strong>{title}</strong>
                  <small>{description}</small>
                </span>
                <span className="bop-mode-dot">
                  {modeKey === key && <Check size={13} />}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Progress({ state, go, start }: Props) {
  const [tab, setTab] = useState<"mastery" | "history">("mastery");
  const [openRun, setOpenRun] = useState<Run | null>(null);
  const [selectedNo, setSelectedNo] = useState<number | null>(null);
  const [selectedType, setSelectedType] = useState("");
  const attempted = state.history
    .flatMap((run) => run.items)
    .filter((item) => item.attempts > 0 && item.no <= 19);
  const totalCorrect = attempted.filter((item) => item.correct).length;
  const accuracy = attempted.length
    ? `${Math.round((totalCorrect / attempted.length) * 100)}%`
    : "—";
  const latest = latestAttempts(state.history);
  if (openRun)
    return (
      <RunDetail
        run={openRun}
        back={() => setOpenRun(null)}
        start={start}
        fromTopic={selectedNo !== null}
      />
    );
  if (selectedNo !== null)
    return (
      <TopicDetail
        no={selectedNo}
        type={selectedType}
        setType={setSelectedType}
        history={state.history}
        latest={latest}
        start={start}
        back={() => setSelectedNo(null)}
        openRun={setOpenRun}
      />
    );
  return (
    <section className="bop-training">
      <header className="bop-screen-head">
        <h1>Прогресс</h1>
        <p>Освоение тем и результаты твоих занятий.</p>
      </header>
      <div className="bop-stat-grid">
        <Stat
          icon={Target}
          label="Верных ответов · №1–19"
          value={totalCorrect}
        />
        <Stat icon={Crosshair} label="Точность ответов" value={accuracy} />
        <Stat
          icon={Check}
          label="С первой попытки без подсказки"
          value={
            attempted.filter(
              (item) => item.correct && !item.hinted && item.attempts === 1,
            ).length
          }
        />
        <Stat icon={Trophy} label="XP за занятия" value={state.xp} />
      </div>
      <div className="bop-panel bop-progress-panel">
        <div className="bop-tab-row">
          <button
            className={tab === "mastery" ? "is-selected" : ""}
            aria-pressed={tab === "mastery"}
            onClick={() => setTab("mastery")}
          >
            Освоение тем
          </button>
          <button
            className={tab === "history" ? "is-selected" : ""}
            aria-pressed={tab === "history"}
            onClick={() => setTab("history")}
          >
            История
          </button>
        </div>
        {tab === "history" && <ExamTrend history={state.history} />}
        {tab === "mastery" ? (
          <div className="bop-progress-list">
            {numbers.map((no) => {
              const mastery = Math.min(
                100,
                Math.max(0, state.mastery[no - 1] ?? 0),
              );
              const variants = questions.filter(
                (question) => question.no === no,
              );
              const touched = variants.some((question) =>
                latest.has(question.id),
              );
              return (
                <button
                  key={no}
                  className="bop-progress-row"
                  disabled={!variants.length}
                  onClick={() => {
                    setSelectedNo(no);
                    setSelectedType("");
                  }}
                >
                  <span className="bop-row-no">{no}</span>
                  <strong>{topics[no - 1]}</strong>
                  {no > 19 ? (
                    <span className="bop-mastery-status">Самооценка</span>
                  ) : touched ? (
                    <>
                      <span className="bop-mastery-bar" aria-hidden="true">
                        <i style={{ width: `${mastery}%` }} />
                      </span>
                      <span
                        className="bop-mastery-val"
                        aria-label={`${mastery}% освоено`}
                      >
                        {mastery}%
                      </span>
                    </>
                  ) : (
                    <span className="bop-mastery-status">Нет попыток</span>
                  )}
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              );
            })}
          </div>
        ) : state.history.length ? (
          <div className="bop-progress-list">
            {state.history.map((run) => (
              <button
                key={run.id}
                className="bop-progress-row bop-history-row"
                onClick={() => setOpenRun(run)}
              >
                <span className="bop-icon-box">
                  {run.mode === "exam" ? (
                    <Trophy size={18} />
                  ) : (
                    <Target size={18} />
                  )}
                </span>
                <span className="bop-quick-copy">
                  <strong>{run.title}</strong>
                  <small>
                    {dayLabel(run.day)} ·{" "}
                    {run.mode === "exam" ? "Экзамен" : "Тренировка"}
                  </small>
                </span>
                <strong className="bop-history-result">
                  {run.mode === "exam"
                    ? `${run.score}/${maxExamScore(run)}`
                    : `${run.correct}/${run.total}`}
                </strong>
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        ) : (
          <div className="bop-history-empty">
            <BarChart3 size={30} />
            <h3>Здесь появятся результаты</h3>
            <p>Заверши первую тренировку, чтобы увидеть её в истории.</p>
            <button className="bop-train-cta" onClick={() => go("practice")}>
              К тренировке <ArrowRight size={17} />
            </button>
          </div>
        )}
      </div>
    </section>
  );
}

function maxExamScore(run: Run) {
  return run.items.reduce((max, item) => max + questionPoints(item), 0);
}

function RunDetail({
  run,
  back,
  start,
  fromTopic,
}: {
  run: Run;
  back: () => void;
  start: Props["start"];
  fromTopic: boolean;
}) {
  const reviewIds = [
    ...new Set(
      run.items
        .filter(
          (item) => (!item.attempts || needsReview(item)) && bank.has(item.id),
        )
        .map((item) => item.id),
    ),
  ];
  return (
    <section className="bop-training">
      <button className="bop-train-back" onClick={back}>
        <ArrowLeft size={17} aria-hidden="true" />{" "}
        {fromTopic ? "К номеру задания" : "История"}
      </button>
      <header className="bop-screen-head">
        <h1 tabIndex={-1} ref={focusHeading}>
          {run.title}
        </h1>
        <p>
          {dayLabel(run.day)} · {run.mode === "exam" ? "Экзамен" : "Тренировка"}
        </p>
      </header>
      <div className="bop-stat-grid">
        <Stat
          icon={Target}
          label="Верно"
          value={`${run.correct}/${run.total}`}
        />
        <Stat icon={Check} label="Самостоятельно" value={run.independent} />
        <Stat icon={Activity} label="Попытки" value={run.attempts} />
        <Stat icon={Trophy} label="XP за сессию" value={`+${run.xp}`} />
      </div>
      <div className="bop-panel bop-progress-panel">
        <div className="bop-section-title">
          <h2>Задания</h2>
          {run.mode === "exam" && (
            <span>
              Баллы · {run.score}/{maxExamScore(run)}
            </span>
          )}
        </div>
        <ul className="bop-progress-list bop-detail-list">
          {run.items.map((item, index) => {
            const result = outcome(item);
            return (
              <li key={`${item.id}-${index}`} className="bop-progress-row">
                <span className="bop-row-no">{item.no}</span>
                <strong>{topics[item.no - 1]}</strong>
                <span className={`bop-result ${result.appearance}`}>
                  {result.text}
                </span>
              </li>
            );
          })}
        </ul>
        {reviewIds.length > 0 && (
          <button
            className="bop-train-cta bop-review-cta"
            onClick={() => start("practice", reviewIds, "Повторение заданий")}
          >
            Повторить задания <ArrowRight size={17} aria-hidden="true" />
          </button>
        )}
      </div>
    </section>
  );
}

function TopicDetail({
  no,
  type,
  setType,
  history,
  latest,
  start,
  back,
  openRun,
}: {
  no: number;
  type: string;
  setType: (type: string) => void;
  history: Run[];
  latest: Map<string, Evidence>;
  start: Props["start"];
  back: () => void;
  openRun: (run: Run) => void;
}) {
  const title = topics[no - 1];
  const variants = questions.filter((question) => question.no === no);
  const types = [...new Set(variants.map((question) => question.type))];
  const ids = variants
    .filter((question) => !type || question.type === type)
    .map((question) => question.id);
  const attempts = history.flatMap((run) =>
    run.items
      .filter((item) => ids.includes(item.id))
      .map((item) => ({ run, item })),
  );
  const answered = attempts.filter(({ item }) => item.attempts > 0);
  const observed = ids.flatMap((id) => latest.get(id) ?? []);
  const correct = answered.filter(({ item }) =>
    no > 19 ? !needsReview(item) : item.correct,
  );
  const errors = observed
    .filter(({ item }) => needsReview(item))
    .map(({ item }) => item.id);
  const mastery = ids.length
    ? Math.round(
        (observed.reduce(
          (sum, { item }) =>
            sum +
            (item.correct
              ? !item.hinted && item.attempts === 1
                ? 1
                : 0.45
              : 0),
          0,
        ) /
          ids.length) *
          100,
      )
    : 0;
  return (
    <section className="bop-training">
      <button className="bop-train-back" onClick={back}>
        <ArrowLeft size={17} aria-hidden="true" /> Освоение тем
      </button>
      <header className="bop-screen-head">
        <h1 tabIndex={-1} ref={focusHeading}>
          №{no} · {title}
        </h1>
        <p>
          {no > 19
            ? "Развёрнутые ответы сверяются с решением и критериями. Здесь сохраняется твоя самооценка."
            : "Освоение учитывает последний ответ на каждую задачу, количество попыток и подсказки."}
        </p>
      </header>
      <div className="bop-stat-grid">
        <Stat
          icon={Target}
          label={no > 19 ? "Зачтено по самооценке" : "Верных ответов"}
          value={`${correct.length}/${answered.length}`}
        />
        {no <= 19 && (
          <Stat
            icon={Crosshair}
            label="Точность"
            value={
              answered.length
                ? `${Math.round((correct.length / answered.length) * 100)}%`
                : "—"
            }
          />
        )}
        {no <= 19 && (
          <Stat
            icon={Check}
            label="Освоение"
            value={observed.length ? `${mastery}%` : "—"}
          />
        )}
        <Stat icon={RotateCcw} label="К повторению" value={errors.length} />
      </div>
      <div className="bop-panel bop-progress-panel">
        <div className="bop-section-title">
          <h2>Типы заданий</h2>
          <span>Вариантов: {ids.length}</span>
        </div>
        <div className="bop-options" role="group" aria-label="Фильтр по типу">
          <button
            aria-pressed={!type}
            className={!type ? "is-selected" : ""}
            onClick={() => setType("")}
          >
            Все типы
          </button>
          {types.map((item) => (
            <button
              key={item}
              aria-pressed={type === item}
              className={type === item ? "is-selected" : ""}
              onClick={() => setType(item)}
            >
              {item}
            </button>
          ))}
        </div>
        <div className="bop-actions">
          <button
            className="bop-train-cta"
            disabled={!ids.length}
            onClick={() => start("practice", ids, `№${no} · ${type || title}`)}
          >
            Тренировать №{no} <ArrowRight size={17} aria-hidden="true" />
          </button>
          {errors.length > 0 && (
            <button
              className="bop-text-button"
              onClick={() => start("practice", errors, `Повторение №${no}`)}
            >
              Повторить ошибки <RotateCcw size={15} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>
      <div className="bop-panel bop-progress-panel bop-following-panel">
        <div className="bop-section-title">
          <h2>Последние ответы</h2>
        </div>
        {attempts.length ? (
          <div className="bop-progress-list">
            {attempts.slice(0, 10).map(({ run, item }) => {
              const result = outcome(item);
              return (
                <button
                  key={`${run.id}-${item.id}`}
                  type="button"
                  className="bop-progress-row"
                  onClick={() => openRun(run)}
                >
                  <span className="bop-quick-copy">
                    <strong>{bank.get(item.id)?.type ?? title}</strong>
                    <small>
                      {dayLabel(run.day)} · {run.title}
                    </small>
                  </span>
                  <span className={`bop-result ${result.appearance}`}>
                    {result.text}
                  </span>
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              );
            })}
          </div>
        ) : (
          <p className="bop-detail-empty">
            Ответов по выбранному типу пока нет.
          </p>
        )}
      </div>
    </section>
  );
}

function ExamTrend({ history }: { history: Run[] }) {
  const groups = new Map<string, { runs: Run[]; max: number }>();
  const [group, setGroup] = useState("");
  for (const run of history) {
    if (run.mode !== "exam" || !run.total) continue;
    const max = maxExamScore(run);
    if (max === 0) continue;
    const key = `${run.title} · до ${max} баллов`;
    const trend = groups.get(key) ?? { runs: [], max };
    trend.runs.push(run);
    groups.set(key, trend);
  }
  const active = groups.has(group) ? group : groups.keys().next().value;
  const trend = active === undefined ? undefined : groups.get(active);
  return (
    <section className="bop-exam-trend">
      <div className="bop-section-title">
        <h2>Динамика экзаменов</h2>
      </div>
      {trend ? (
        <>
          <label className="bop-trend-select">
            Режим
            <select
              value={active}
              onChange={(event) => setGroup(event.target.value)}
            >
              {[...groups.keys()].map((key) => (
                <option key={key}>{key}</option>
              ))}
            </select>
          </label>
          <ol className="bop-trend-list">
            {trend.runs
              .slice(0, 7)
              .reverse()
              .map((run) => (
                <li key={run.id}>
                  <span>{dayLabel(run.day)}</span>
                  <meter
                    min={0}
                    max={trend.max}
                    value={run.score}
                    aria-label={`Баллы за ${dayLabel(run.day)}`}
                  />
                  <strong>
                    {run.score}/{trend.max}
                  </strong>
                </li>
              ))}
          </ol>
        </>
      ) : (
        <p className="bop-detail-empty">
          После первого экзамена здесь появятся набранные баллы.
        </p>
      )}
    </section>
  );
}

function Stat({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Target;
  label: string;
  value: string | number;
}) {
  return (
    <div className="bop-panel bop-stat">
      <span className="bop-icon-box">
        <Icon size={19} />
      </span>
      <strong>{value}</strong>
      <small>{label}</small>
    </div>
  );
}
