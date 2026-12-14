import { Coach } from "./bop-live/Coach";
import { summary } from "./bop-live/voice";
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
  ChevronDown,
  ChevronRight,
  House,
  RadioTower,
  Shuffle,
  X,
} from "./icons";
import { questions, topics } from "../questions";
import { Formula, MathText } from "../MathText";
import { LocalDrawing, LocalSolution, LocalStory } from "./local-materials";
import { bank, derive, recommended } from "../store";
import type { AppState, RunItem } from "../store";
import type { Launch, NextScreen } from "./model";
import { examMaximum } from "./exam-score";
import { projectPreview } from "./practice-model";
import ExamEntry from "./ExamEntry";
import { TopicSearch } from "./learning-search";
import "./learning.css";
import "./session-visual.css";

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

function shortDay(day: string) {
  return new Date(day + "T12:00:00").toLocaleDateString("ru-RU", {
    day: "numeric",
    month: "long",
  });
}

export function Exams({ state, launch, resume }: { state: AppState; launch: Launch; resume: () => void }) {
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

  return <ExamEntry
    title={mode.title}
    taskTotal={selected.length}
    scoreMaximum={totalPoints}
    time="3 ч 55 мин"
    modes={examModes}
    selected={selection}
    select={setSelection}
    history={history.map((run) => ({
      id: run.id, title: run.title, date: shortDay(run.day), score: run.score, maximum: examMaximum(run),
    }))}
    resume={state.active?.mode === "exam" ? resume : undefined}
    start={() => launch("exam", pickByNumber(selected, selection === "weekly" ? weekSeed() : undefined), mode.title)}
  />;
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
  const writtenMax = examMaximum({ items: written, total: written.length });
  const exam = run.mode === "exam";
  const points = examMaximum(run);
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
  const skillsBefore = projectPreview({ ...state, history }).families;
  const skillsAfter = projectPreview(state).families;
  const skillChanges = new Map<string, {
    title: string;
    before: number;
    after: number;
    target: number;
  }>();
  for (const { id } of short) {
    const question = bank.get(id);
    const family = question?.family;
    if (!question || !family || demo || exam) continue;
    const before = skillsBefore[family];
    const after = skillsAfter[family];
    if (after && (after.stage !== (before?.stage ?? "unchecked") || after.practice !== (before?.practice ?? 0))) {
      skillChanges.set(family, {
        title: question.type,
        before: before?.practice ?? 0,
        after: after.practice,
        target: after.target,
      });
    }
  }
  const coach = !exam && !demo && !written.length && short.length > 0;
  const topic = review[0] && bank.get(review[0].id);
  const nextStep = retryIds.length > 0 && (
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
        {coach && reviewIds.length > 0 && shortCorrect === short.length ? "Решить ещё раз"
          : reviewIds.length ? "Разобрать ошибки" : "Продолжить практику"}{" "}
        <ArrowRight size={19} aria-hidden="true" />
      </button>
    </div>
  );
  const relevantExam = exam
    ? history.find(
        (past) =>
          past.mode === "exam" &&
          past.items.map(({ no }) => no).join(",") ===
            run.items.map(({ no }) => no).join(","),
      )
    : undefined;
  const change = relevantExam ? run.score - relevantExam.score : null;
  const completedOn = new Date(`${run.day}T12:00:00`);
  const streakBefore = derive({ ...state, history }, completedOn).streak;
  const streakAfter = derive(state, completedOn).streak;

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
      {coach ? (
        <div className="ln-result-pose bop-summary">
          <Coach identity={run.id} cue={summary(short.length, independentItems.length, shortCorrect, short.some(i => !i.correct && i.attempts > 0))} location="result">
            <div className="ln-result-score">{shortCorrect}<span> из {short.length}</span></div>
            <p>Верных ответов</p>
            {supported > 0 && <p>Сразу без подсказки — {independentItems.length}</p>}
            {topic && <p className="bop-review">Повторить · №{topic.no} {topic.type}</p>}
          </Coach>
          {nextStep}
        </div>
      ) : <div className="ln-result-hero">
        <div>
          {exam ? (
            <>
              <div className="ln-result-score">
                {run.score}
                {points !== undefined && <span> из {points}</span>}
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
      </div>}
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
      {awardAction}
      {short.length > 0 && (
        <div className="ln-comparison ln-result-evidence">
          <h2>Самостоятельные решения</h2>
          <div className="ln-evidence-total">
            <span>
              Было <b>{prior.size}</b>
            </span>
            <ArrowRight size={16} aria-hidden="true" />
            <span>
              Стало <b>{prior.size + newIndependent.length}</b>
            </span>
          </div>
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
      {!demo && streakBefore !== streakAfter && (
        <div className="ln-comparison ln-result-evidence">
          <h2>Серия дней</h2>
          <div className="ln-evidence-total">
            <span>Было <b>{streakBefore}</b></span>
            <ArrowRight size={16} aria-hidden="true" />
            <span>Стало <b>{streakAfter}</b></span>
          </div>
        </div>
      )}
      {skillChanges.size > 0 && (
        <section className="ln-comparison ln-result-evidence">
          <h2>Типы на маршруте</h2>
          <ul className="ln-skill-changes">
            {[...skillChanges].map(([id, { title, before, after, target }]) => (
              <li key={id}>
                <strong>{title}</strong>
                <span>{before === after
                  ? "Первая попытка"
                  : `Серия ${before}/${target} → ${after}/${target}`}</span>
                {after === target && <small className="ln-mastered">Навык закреплён</small>}
              </li>
            ))}
          </ul>
        </section>
      )}
      {relevantExam && (
        <div className="ln-comparison">
          <h2>Сравнение с прошлым пробником</h2>
          <p>
            {relevantExam.score}{examMaximum(relevantExam) !== undefined && ` из ${examMaximum(relevantExam)}`} баллов ·
            изменение {Number(change) > 0 ? "+" : ""}
            {change}
          </p>
        </div>
      )}
      {written.length > 0 && (
        <div className="ln-comparison">
          <h2>Самооценка письменных решений</h2>
          <p>
            {checkedPoints}{writtenMax !== undefined && ` из ${writtenMax}`} баллов · сверено{" "}
            {checked.length} из {written.length}
          </p>
        </div>
      )}
      {!coach && nextStep}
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
