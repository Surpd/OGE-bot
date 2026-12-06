import { useRef, useState } from "react";
import type { ReactNode } from "react";
import { Accordion } from "@base-ui/react/accordion";
import { Dialog } from "@base-ui/react/dialog";
import { Tabs } from "@base-ui/react/tabs";
import {
  ArrowDownRight,
  ArrowLeft,
  ArrowRight,
  CarFront,
  Check,
  ChevronDown,
  ChevronRight,
  Clock3,
  House,
  RadioTower,
  Shuffle,
  X,
} from "./icons";
import { questions, topics } from "../questions";
import { Formula, MathText } from "../MathText";
import { LocalDrawing, LocalSolution, LocalStory } from "./local-materials";
import { getNewAwards } from "../rewards";
import { bank, recommended } from "../store";
import type { AppState, Run, RunItem } from "../store";
import type { Launch, NextScreen } from "./model";
import { BopBeat } from "./BopBeat";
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
  const dialogOrigin = useRef<HTMLElement | null>(null);
  const variants = selectedNo === null ? [] : cardsFor(selectedNo);

  function openNumber(no: number, origin = document.activeElement) {
    dialogOrigin.current = origin instanceof HTMLElement ? origin : null;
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
            Пробники <ArrowRight size={16} aria-hidden="true" />
          </a>
        </div>
      </header>

      <TopicSearch onSelect={openNumber} />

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
                  aria-haspopup="dialog"
                  onClick={(event) => openNumber(no, event.currentTarget)}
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
          <Dialog.Popup className="ln-dialog" finalFocus={dialogOrigin}>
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
  },
  {
    id: "first",
    title: "Первая часть",
    description: "№1–19 · краткие ответы",
  },
  {
    id: "second",
    title: "Вторая часть",
    description: "№20–25 · развёрнутые решения",
  },
  {
    id: "adaptive",
    title: "Адаптивный пробник",
    description: "10 номеров с меньшим освоением",
  },
  {
    id: "weekly",
    title: "Вариант недели",
    description: "№1–25 · одна подборка на текущую неделю",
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
        {examModes.map(({ id, title, description }) => (
          <button
            className="ln-topic-row ln-exam-mode"
            key={id}
            type="button"
            aria-pressed={id === selection}
            onClick={() => setSelection(id)}
          >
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
  if (item.correct) {
    if (item.hinted) return "Верно с подсказкой";
    if (item.attempts === 2) return "Верно со второй попытки";
    return "Верно";
  }
  if (item.outcome === "solution_viewed") return "Просмотрен разбор";
  if (item.outcome === "skipped") return "Пропущено";
  if (!item.attempts) return "Без ответа";
  return "Неверно";
}

export function Result({
  state,
  go,
  launch,
  awardAction,
}: {
  state: AppState;
  go: (screen: NextScreen) => void;
  launch: Launch;
  awardAction?: ReactNode;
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
          onClick={() => go("practice")}
        >
          К практике <ArrowRight size={18} />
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
  const demo = run.id.startsWith("demo-");
  const prior = new Set(
    history.flatMap((past) =>
      past.items.filter(independent).map((item) => item.id),
    ),
  );
  const priorMisses = new Set(
    history.flatMap((past) =>
      past.items
        .filter((item) => item.no <= 19 && item.attempts > 0 && !item.correct)
        .map((item) => item.id),
    ),
  );
  const independentItems = short.filter(independent);
  const independentIds = new Set(independentItems.map(({ id }) => id));
  const newIndependent = [...independentIds].filter((id) => !prior.has(id));
  const repaired = newIndependent.filter((id) => priorMisses.has(id)).length;
  const repeated = independentIds.size - newIndependent.length;
  const review = short.filter((item) => !independent(item));
  const reviewIds = review.map((item) => item.id);
  const retryIds = reviewIds.length
    ? reviewIds
    : written.length && !short.length
      ? written.map((item) => item.id)
      : recommended(state, 5);
  const shortCorrect = short.filter(({ correct }) => correct).length;
  const supported = shortCorrect - independentItems.length;
  const strong =
    !demo &&
    written.length === 0 &&
    short.length > 0 &&
    independentItems.length === short.length;
  const mastered = demo
    ? []
    : getNewAwards({ ...state, history }, state).filter((award) =>
        /^topicSpaced\d+-3$/.test(award.id),
      );
  const mastery = mastered.length > 0;
  const resultEvent = strong ? "strong" : mastery ? "mastery" : "finish";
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
          {demo ? "Демотренировка · " : ""}
          {run.title}
        </p>
      </header>
      <div className="ln-result-hero">
        <div>
          {exam ? (
            <>
              <div className="ln-result-score">
                {run.score}
                <span> из {points}</span>
              </div>
              <p>
                {checked.length ? "Баллы с самооценкой" : "Баллы за пробник"}
              </p>
            </>
          ) : short.length ? (
            <>
              <div className="ln-result-score">
                {shortCorrect}
                <span> из {short.length}</span>
              </div>
              <p>Кратких ответов верно</p>
            </>
          ) : (
            <>
              <div className="ln-result-score">
                {checked.length}
                <span> из {written.length}</span>
              </div>
              <p>Работ сверено</p>
            </>
          )}
        </div>
        <div className="ln-result-pose">
          <BopBeat event={resultEvent} />
        </div>
      </div>
      <div className="ln-result-stats">
        <div>
          <strong>
            {short.length ? independentItems.length : checked.length}
          </strong>
          <small>{short.length ? "Самостоятельно" : "Сверено"}</small>
        </div>
        <div>
          <strong>{run.attempts}</strong>
          <small>{short.length ? "Попыток" : "Решений отправлено"}</small>
        </div>
        <div>
          <strong>+{run.xp}</strong>
          <small>Опыт, XP</small>
        </div>
      </div>
      {short.length > 0 && (
        <div className="ln-comparison ln-result-evidence">
          <h2>Закрепление</h2>
          <div className="ln-evidence-total">
            <span>
              Было <b>{prior.size}</b>
            </span>
            <ArrowRight size={16} aria-hidden="true" />
            <span>
              Стало <b>{prior.size + newIndependent.length}</b>
            </span>
          </div>
          {mastered.map((award) => (
            <p className="ln-mastered" key={award.id}>
              {award.title} · три разных варианта и три дня практики
            </p>
          ))}
          <dl>
            <div>
              <dt>Впервые самостоятельно</dt>
              <dd>{newIndependent.length}</dd>
            </div>
            {repaired > 0 && (
              <div>
                <dt>Из них после прошлой ошибки</dt>
                <dd>{repaired}</dd>
              </div>
            )}
            {repeated > 0 && (
              <div>
                <dt>Повторно самостоятельно</dt>
                <dd>{repeated}</dd>
              </div>
            )}
            {supported > 0 && (
              <div>
                <dt>Верно после подсказки или повторной попытки</dt>
                <dd>{supported}</dd>
              </div>
            )}
          </dl>
        </div>
      )}
      {relevantExam && (
        <div className="ln-comparison">
          <h2>Сравнение с прошлым пробником</h2>
          <p>
            {relevantExam.score} из {examPoints(relevantExam)} баллов ·
            изменение {Number(change) > 0 ? "+" : ""}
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
      {awardAction}
      {retryIds.length > 0 && (
        <div className="ln-result-next">
          <div className="ln-section-head">
            <h2>Следующий шаг</h2>
            <span>{taskCount(retryIds.length)}</span>
          </div>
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
            <ArrowRight size={19} aria-hidden="true" />
          </button>
        </div>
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
                {question.scene && <LocalStory story={question.scene} />}
                <LocalDrawing question={question} />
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
                <LocalSolution question={question} />
              </Accordion.Panel>
            </Accordion.Item>
          );
        })}
      </Accordion.Root>
      <button
        type="button"
        className="ln-text-button"
        onClick={() => go(exam ? "exam" : "practice")}
      >
        {exam ? "К пробникам" : "К практике"} <ArrowDownRight size={17} />
      </button>
    </section>
  );
}
