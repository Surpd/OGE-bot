import { useState } from "react";
import { Accordion } from "@base-ui/react/accordion";
import { Dialog } from "@base-ui/react/dialog";
import { Tabs } from "@base-ui/react/tabs";
import {
  ArrowDownRight,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CarFront,
  Check,
  ChevronDown,
  ChevronRight,
  Clock3,
  Crosshair,
  House,
  RadioTower,
  Shuffle,
  X,
  Zap,
} from "lucide-react";
import { questions, topics } from "../questions";
import { Formula, MathText } from "../MathText";
import { Materials, WorkedSolution } from "../Session";
import { bank, recommended } from "../store";
import type { AppState, Run, RunItem } from "../store";
import type { Launch, NextScreen } from "./model";
import { TopicSearch } from "./learning-search";
import "./learning.css";

export { Solve } from "./learning-solve";

const groups = [
  {
    id: "stories",
    title: "Сюжеты",
    label: "Практические задачи",
    from: 1,
    to: 5,
  },
  {
    id: "algebra",
    title: "Алгебра",
    label: "Алгебра и вероятность",
    from: 6,
    to: 14,
  },
  { id: "geometry", title: "Геометрия", label: "Геометрия", from: 15, to: 19 },
  {
    id: "written",
    title: "Часть 2",
    label: "Развёрнутые решения",
    from: 20,
    to: 25,
  },
];

const stories = [
  { id: "TYRES", title: "Автомобильные шины", icon: CarFront },
  { id: "FLAT", title: "План квартиры", icon: House },
  { id: "TARIFF", title: "Мобильный тариф", icon: RadioTower },
];

const numbers = topics.map((_, index) => index + 1);
const cardsFor = (number: number) =>
  questions.filter(({ no }) => no === number);

function countLabel(count: number, labels: readonly [string, string, string]) {
  const end = count % 10;
  const many = count % 100 >= 11 && count % 100 <= 14;
  return (
    count + " " + labels[many || end > 4 || end === 0 ? 2 : end === 1 ? 0 : 1]
  );
}

const taskCount = (count: number) =>
  countLabel(count, ["задание", "задания", "заданий"]);

function pickByNumber(
  selected: number[],
  seed = Math.floor(Math.random() * 9999),
) {
  return selected.flatMap((no) => {
    const pool = cardsFor(no);
    if (!pool.length) return [];
    return [pool[(seed + (no <= 5 ? 0 : no)) % pool.length].id];
  });
}

function mixedPractice() {
  const pool = numbers.slice(0, 19);
  for (let index = 0; index < 5; index++) {
    const next = index + Math.floor(Math.random() * (pool.length - index));
    [pool[index], pool[next]] = [pool[next], pool[index]];
  }
  return pickByNumber(pool.slice(0, 5));
}

export function Catalog({ launch }: { launch: Launch }) {
  const [group, setGroup] = useState("algebra");
  const [selectedNo, setSelectedNo] = useState<number | null>(null);
  const variants = selectedNo === null ? [] : cardsFor(selectedNo);

  function openNumber(no: number) {
    setGroup(
      groups.find(({ from, to }) => no >= from && no <= to)?.id ?? "stories",
    );
    setSelectedNo(no);
  }

  function startNumber(ids: string[], label: string) {
    setSelectedNo(null);
    launch("practice", ids, "№" + selectedNo + " · " + label);
  }

  return (
    <section className="ln-screen ln-catalog">
      <header className="ln-head">
        <div className="nx-catalog-title">
          <h1>Каталог</h1>
          <a href="#exam">
            Пробники <ArrowRight size={16} />
          </a>
        </div>
        <p>Выбери тему или начни с пяти разных заданий.</p>
      </header>

      <button
        className="ln-feature ln-mix"
        type="button"
        onClick={() =>
          launch("practice", mixedPractice(), "Смешанная тренировка")
        }
      >
        <span className="ln-mix-icon">
          <Shuffle size={24} aria-hidden="true" />
        </span>
        <span>
          <strong>Смешанная тренировка</strong>
          <small>5 заданий из первой части</small>
        </span>
        <span className="ln-feature-arrow">
          <ArrowRight size={20} aria-hidden="true" />
        </span>
      </button>

      <TopicSearch onSelect={openNumber} />

      <Tabs.Root
        value={group}
        onValueChange={(value) => setGroup(String(value))}
      >
        <Tabs.List className="ln-tabs" aria-label="Разделы каталога">
          {groups.map(({ id, title }) => (
            <Tabs.Tab key={id} value={id}>
              {title}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        {groups.map(({ id, label, from, to }) => (
          <Tabs.Panel key={id} value={id} className="ln-tab-panel">
            {id === "stories" && (
              <div className="ln-story">
                <div className="ln-section-head">
                  <h2>Один сюжет</h2>
                  <span>№1–5</span>
                </div>
                <div className="ln-story-list">
                  {stories.map(({ id, title, icon: Icon }) => (
                    <button
                      className="ln-story-button"
                      key={id}
                      type="button"
                      onClick={() =>
                        launch(
                          "practice",
                          questions
                            .filter((question) => question.scene === id)
                            .map((question) => question.id),
                          title,
                        )
                      }
                    >
                      <Icon size={20} aria-hidden="true" />
                      <span>{title}</span>
                      <ChevronRight size={16} aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div className="ln-section-head">
              <h2>{label}</h2>
              <span>
                №{from}–{to}
              </span>
            </div>
            <div className="ln-topic-list">
              {numbers.slice(from - 1, to).map((no) => (
                <button
                  className="ln-topic-row"
                  type="button"
                  key={no}
                  onClick={() => openNumber(no)}
                >
                  <span className="ln-mini-number">{no}</span>
                  <span>
                    <strong>{topics[no - 1]}</strong>
                    <small>
                      {countLabel(cardsFor(no).length, [
                        "вариант",
                        "варианта",
                        "вариантов",
                      ])}
                    </small>
                  </span>
                  <ChevronRight size={18} aria-hidden="true" />
                </button>
              ))}
            </div>
          </Tabs.Panel>
        ))}
      </Tabs.Root>

      <Dialog.Root
        open={selectedNo !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedNo(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Backdrop className="ln-backdrop" />
          <Dialog.Popup className="ln-dialog">
            {selectedNo !== null && (
              <>
                <div className="ln-dialog-top">
                  <span className="ln-badge">№{selectedNo}</span>
                  <Dialog.Close className="ln-icon" aria-label="Закрыть">
                    <X size={20} />
                  </Dialog.Close>
                </div>
                <Dialog.Title>{topics[selectedNo - 1]}</Dialog.Title>
                <Dialog.Description>Выбери вариант задания.</Dialog.Description>
                <div className="ln-topic-list">
                  {variants.map((question) => (
                    <button
                      className="ln-variant-row"
                      key={question.id}
                      type="button"
                      onClick={() => startNumber([question.id], question.type)}
                    >
                      <span>
                        {question.type}
                        {variants.filter(
                          (variant) => variant.type === question.type,
                        ).length > 1 && (
                          <small>Вариант {question.id.split("-")[1]}</small>
                        )}
                      </span>
                      <ChevronRight size={17} aria-hidden="true" />
                    </button>
                  ))}
                </div>
                {variants.length > 1 && (
                  <button
                    className="ln-primary"
                    type="button"
                    onClick={() =>
                      startNumber(
                        variants.map((question) => question.id),
                        topics[selectedNo - 1],
                      )
                    }
                  >
                    Все варианты <ArrowRight size={18} aria-hidden="true" />
                  </button>
                )}
              </>
            )}
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
    </section>
  );
}

const examModes = [
  {
    id: "full",
    title: "Полный вариант",
    description: "№1–25 · краткие ответы и развёрнутые решения",
    icon: Clock3,
  },
  {
    id: "first",
    title: "Первая часть",
    description: "№1–19 · краткие ответы",
    icon: Crosshair,
  },
  {
    id: "second",
    title: "Вторая часть",
    description: "№20–25 · развёрнутые решения",
    icon: BookOpen,
  },
  {
    id: "adaptive",
    title: "Адаптивный пробник",
    description: "10 номеров с меньшим освоением",
    icon: Shuffle,
  },
  {
    id: "weekly",
    title: "Вариант недели",
    description: "№1–25 · одна подборка на текущую неделю",
    icon: Zap,
  },
];

function weekSeed(date = new Date()) {
  const day =
    Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
  return Math.floor((day + 3) / 7);
}

function examPoints(run: Run) {
  return run.items.reduce(
    (sum, item) => sum + (bank.get(item.id)?.maxScore ?? 1),
    0,
  );
}

function shortDay(day: string) {
  return new Date(day + "T12:00:00").toLocaleDateString("ru-RU", {
    day: "numeric",
    month: "long",
  });
}

export function Exams({ state, launch }: { state: AppState; launch: Launch }) {
  const [selection, setSelection] = useState("full");
  const mode = examModes.find(({ id }) => id === selection) ?? examModes[0];
  const adaptive = numbers
    .slice(0, 19)
    .sort(
      (a, b) =>
        (state.mastery[a - 1] ?? 0) - (state.mastery[b - 1] ?? 0) || a - b,
    )
    .slice(0, 10)
    .sort((a, b) => a - b);
  const numberSets: Record<string, number[]> = {
    first: numbers.slice(0, 19),
    second: numbers.slice(19),
    adaptive,
  };
  const selected = numberSets[selection] ?? numbers;
  const totalPoints = selected.reduce(
    (sum, no) => sum + (cardsFor(no)[0]?.maxScore ?? 0),
    0,
  );
  const history = state.history
    .filter((run) => run.mode === "exam")
    .slice(0, 3);

  return (
    <section className="ln-screen ln-exams">
      <header className="ln-head">
        <h1>Пробники</h1>
        <p>Решай на время и узнай результат после сдачи.</p>
      </header>
      <div className="ln-exam-hero">
        <div>
          <span className="ln-exam-time">
            <Clock3 size={15} aria-hidden="true" /> 3 ч 55 мин
          </span>
          <h2>{mode.title}</h2>
          <p>
            {taskCount(selected.length)} · до {totalPoints} баллов
          </p>
        </div>
        <span className="ln-exam-mark" aria-hidden="true">
          <Clock3 size={75} strokeWidth={1.35} />
        </span>
        <button
          className="ln-primary"
          type="button"
          onClick={() =>
            launch(
              "exam",
              pickByNumber(
                selected,
                selection === "weekly" ? weekSeed() : undefined,
              ),
              mode.title,
            )
          }
        >
          Начать пробник <ArrowRight size={19} aria-hidden="true" />
        </button>
      </div>
      <div className="ln-section-head">
        <h2>Формат пробника</h2>
      </div>
      <div className="ln-topic-list" role="group" aria-label="Формат пробника">
        {examModes.map(({ id, title, description, icon: Icon }) => (
          <button
            className="ln-topic-row ln-exam-mode"
            key={id}
            type="button"
            aria-pressed={id === selection}
            onClick={() => setSelection(id)}
          >
            <span className="ln-mini-number">
              <Icon size={18} aria-hidden="true" />
            </span>
            <span>
              <strong>{title}</strong>
              <small>{description}</small>
            </span>
            <span className="ln-radio-dot" aria-hidden="true">
              {id === selection && <Check size={14} />}
            </span>
          </button>
        ))}
      </div>
      {history.length > 0 && (
        <div className="ln-exam-history">
          <div className="ln-section-head">
            <h2>Последние пробники</h2>
          </div>
          {history.map((run) => (
            <div key={run.id}>
              <span>
                {run.title}
                <small>{shortDay(run.day)}</small>
              </span>
              <strong>
                {run.score} / {examPoints(run)}
              </strong>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

const independent = (item: RunItem) =>
  item.no <= 19 && item.correct && !item.hinted && item.attempts === 1;

function verdict(item: RunItem) {
  if (item.selfScore !== undefined)
    return (
      item.selfScore +
      " / " +
      (bank.get(item.id)?.maxScore ?? 2) +
      " · самооценка"
    );
  if (independent(item)) return "Верно с первой попытки";
  if (item.correct)
    return item.hinted ? "Верно с подсказкой" : "Верно со второй попытки";
  if (item.outcome === "solution_viewed") return "Просмотрен разбор";
  if (item.outcome === "skipped") return "Пропущено";
  if (!item.attempts) return "Без ответа";
  return "Неверно";
}

export function Result({
  state,
  go,
  launch,
}: {
  state: AppState;
  go: (screen: NextScreen) => void;
  launch: Launch;
}) {
  const [run, ...history] = state.history;
  if (!run) {
    return (
      <section className="ln-screen">
        <header className="ln-head">
          <h1>Результат</h1>
          <p>Здесь появится итог завершённой тренировки.</p>
        </header>
        <button
          className="ln-primary"
          type="button"
          onClick={() => go("catalog")}
        >
          К заданиям <ArrowRight size={18} />
        </button>
      </section>
    );
  }
  const short = run.items.filter((item) => item.no <= 19);
  const written = run.items.filter((item) => item.no > 19);
  const checked = written.filter((item) => item.selfScore !== undefined);
  const checkedPoints = checked.reduce(
    (sum, item) => sum + (item.selfScore ?? 0),
    0,
  );
  const writtenMax = written.reduce(
    (sum, item) => sum + (bank.get(item.id)?.maxScore ?? 2),
    0,
  );
  const exam = run.mode === "exam";
  const points = examPoints(run);
  const prior = new Set(
    history.flatMap((past) =>
      past.items.filter(independent).map((item) => item.id),
    ),
  );
  const newIndependent = new Set(
    short
      .filter((item) => independent(item) && !prior.has(item.id))
      .map((item) => item.id),
  );
  const review = short.filter((item) => !independent(item));
  const reviewIds = review.map((item) => item.id);
  const retryIds = reviewIds.length
    ? reviewIds
    : written.length && !short.length
      ? written.map((item) => item.id)
      : recommended(state, 5);
  const ratio = exam
    ? run.score / points
    : short.length
      ? run.correct / short.length
      : checked.length / written.length;
  const relevantExam = exam
    ? history.find(
        (past) =>
          past.mode === "exam" &&
          past.items.map(({ no }) => no).join(",") ===
            run.items.map(({ no }) => no).join(","),
      )
    : undefined;
  const change = relevantExam ? run.score - relevantExam.score : null;

  return (
    <section className="ln-screen ln-result">
      <button
        className="ln-text-button"
        type="button"
        onClick={() => go("home")}
      >
        <ArrowLeft size={17} /> На главную
      </button>
      <header className="ln-head">
        <h1>{exam ? "Пробник завершён" : "Тренировка завершена"}</h1>
        <p>
          {run.id.startsWith("demo-") ? "Демотренировка · " : ""}
          {run.title}
        </p>
      </header>
      <div className="ln-result-hero">
        <div>
          {exam ? (
            <>
              <div className="ln-result-score">
                {run.score}
                <span> / {points}</span>
              </div>
              <p>
                {checked.length ? "Баллы с самооценкой" : "Баллы за пробник"}
              </p>
            </>
          ) : short.length ? (
            <>
              <div className="ln-result-score">
                {run.correct}
                <span> / {short.length}</span>
              </div>
              <p>Кратких ответов верно</p>
            </>
          ) : (
            <>
              <div className="ln-result-score">
                {checked.length}
                <span> / {written.length}</span>
              </div>
              <p>Работ сверено</p>
            </>
          )}
        </div>
        <div
          className="ln-result-gauge"
          role="img"
          aria-label={Math.round((ratio || 0) * 100) + "%"}
        >
          <svg viewBox="0 0 96 96" aria-hidden="true">
            <circle cx="48" cy="48" r="39" />
            <circle
              cx="48"
              cy="48"
              r="39"
              pathLength="100"
              strokeDasharray={100 * (ratio || 0) + " 100"}
            />
          </svg>
          <Check size={29} aria-hidden="true" />
        </div>
      </div>
      <div className="ln-result-stats">
        <div>
          <Check size={19} aria-hidden="true" />
          <strong>{short.length ? run.independent : checked.length}</strong>
          <small>{short.length ? "Самостоятельно" : "Сверено"}</small>
        </div>
        <div>
          <Crosshair size={19} aria-hidden="true" />
          <strong>{run.attempts}</strong>
          <small>{short.length ? "Попыток" : "Решений отправлено"}</small>
        </div>
        <div>
          <Zap size={19} aria-hidden="true" />
          <strong>+{run.xp}</strong>
          <small>Опыт, XP</small>
        </div>
      </div>
      {short.length > 0 && (
        <div className="ln-comparison">
          <h2>Уникальные самостоятельные решения</h2>
          <div>
            <span>
              Было <b>{prior.size}</b>
            </span>
            <ArrowRight size={17} aria-hidden="true" />
            <span>
              Стало <b>{prior.size + newIndependent.size}</b>
            </span>
            <strong>+{newIndependent.size}</strong>
          </div>
        </div>
      )}
      {relevantExam && (
        <div className="ln-comparison">
          <h2>Сравнение с прошлым пробником</h2>
          <p>
            {relevantExam.score} / {examPoints(relevantExam)} баллов · изменение{" "}
            {Number(change) > 0 ? "+" : ""}
            {change}
          </p>
        </div>
      )}
      {written.length > 0 && (
        <div className="ln-comparison">
          <h2>Самооценка письменных решений</h2>
          <p>
            {checkedPoints} из {writtenMax} баллов · сверено {checked.length} из{" "}
            {written.length}
          </p>
        </div>
      )}
      {retryIds.length > 0 && (
        <button
          className="ln-primary"
          type="button"
          onClick={() =>
            launch(
              "practice",
              retryIds,
              reviewIds.length ? "Работа над ошибками" : "Закрепление",
            )
          }
        >
          {reviewIds.length ? "Разобрать ошибки" : "Продолжить практику"}{" "}
          <ArrowRight size={19} />
        </button>
      )}
      <div className="ln-section-head">
        <h2>Разбор по заданиям</h2>
      </div>
      <Accordion.Root className="ln-accordion">
        {run.items.map((item) => {
          const question = bank.get(item.id);
          if (!question) return null;
          return (
            <Accordion.Item key={item.id} value={item.id}>
              <Accordion.Header>
                <Accordion.Trigger className="ln-topic-row">
                  <span className="ln-mini-number">{item.no}</span>
                  <span>
                    <strong>{question.type}</strong>
                    <small>{verdict(item)}</small>
                  </span>
                  <ChevronDown size={18} aria-hidden="true" />
                </Accordion.Trigger>
              </Accordion.Header>
              <Accordion.Panel className="ln-result-detail">
                <p>
                  <MathText text={question.prompt} />
                </p>
                {question.formula && <Formula value={question.formula} block />}
                <Materials question={question} />
                {question.options && (
                  <ol>
                    {question.options.map((option) => (
                      <li key={option}>
                        <MathText text={option} />
                      </li>
                    ))}
                  </ol>
                )}
                {item.answer && (
                  <p className="ln-note">
                    <b>Твой ответ</b>
                    <br />
                    <MathText text={item.answer} />
                  </p>
                )}
                <WorkedSolution question={question} />
              </Accordion.Panel>
            </Accordion.Item>
          );
        })}
      </Accordion.Root>
      <button
        type="button"
        className="ln-text-button"
        onClick={() => go(exam ? "exam" : "catalog")}
      >
        {exam ? "К пробникам" : "К каталогу"} <ArrowDownRight size={17} />
      </button>
    </section>
  );
}
