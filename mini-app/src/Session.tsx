import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  Clock3,
  Delete,
  Lightbulb,
  SkipForward,
} from "lucide-react";
import { scenes, topics } from "./questions";
import type { Question } from "./questions";
import { Formula, MathText } from "./MathText";
import "./session.css";
export { Formula, MathText } from "./MathText";

import { byId, canonical, checkAnswer } from "./session-model";
import type { SessionData, SessionEntry } from "./session-model";
export { createSession, checkAnswer } from "./session-model";
export type { SessionData, SessionEntry } from "./session-model";

type Props = {
  session: SessionData;
  onChange: (session: SessionData) => void;
  onFinish: (session: SessionData) => void;
};

const emptyEntry: SessionEntry = { attempts: 0, correct: false, hinted: false };
const assets = import.meta.glob("./question-assets/*", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>;

function Sheet({
  title,
  children,
  onCancel,
}: {
  title: string;
  children: ReactNode;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      className="session-dialog"
      ref={ref}
      aria-label={title}
      onCancel={onCancel}
    >
      <h2>{title}</h2>
      {children}
    </dialog>
  );
}

function QuestionImage({ file, alt }: { file: string; alt: string }) {
  const [zoom, setZoom] = useState(false);
  const src = assets[`./question-assets/${file}`];
  if (!src) return null;
  return (
    <>
      <button
        className="session-picture"
        type="button"
        onClick={() => setZoom(true)}
        aria-label={`Увеличить: ${alt}`}
      >
        <img src={src} alt={alt} />
      </button>
      {zoom && (
        <Sheet title={alt} onCancel={() => setZoom(false)}>
          <div className="session-zoom">
            <img src={src} alt={alt} />
          </div>
          <button
            type="button"
            className="session-primary"
            onClick={() => setZoom(false)}
          >
            Закрыть
          </button>
        </Sheet>
      )}
    </>
  );
}

export function Materials({ question }: { question: Question }) {
  const scene = question.scene ? scenes[question.scene] : undefined;
  return (
    <>
      {scene && (
        <details className="session-materials" open>
          <summary>Общие материалы к заданиям №1–5</summary>
          <p>
            <MathText text={scene.context} />
          </p>
          {scene.table && (
            <div
              className="session-table"
              tabIndex={0}
              aria-label="Таблица размеров шин"
            >
              <table>
                <caption>
                  Допустимые размеры шин по ширине и диаметру диска
                </caption>
                <thead>
                  <tr>
                    {scene.table[0].map((cell) => (
                      <th key={cell} scope="col">
                        {cell.replace(" \\ ", " / ")}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {scene.table.slice(1).map(([row, ...cells]) => (
                    <tr key={row}>
                      <th scope="row">{row}</th>
                      {cells.map((cell, index) => (
                        <td key={index}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {scene.images.map((image, index) => (
            <QuestionImage
              key={image}
              file={image}
              alt={`Материал ${index + 1} к заданиям №1–5`}
            />
          ))}
        </details>
      )}
      {question.image && (
        <QuestionImage
          key={question.image}
          file={question.image}
          alt={
            question.imageAlt ??
            (question.no === 11
              ? "Графики функций"
              : question.no === 13
                ? "Варианты решения на числовой прямой"
                : `Рисунок к заданию №${question.no}`)
          }
        />
      )}
    </>
  );
}

export function WorkedSolution({ question }: { question: Question }) {
  return (
    <div className="session-note session-worked">
      <strong>Разбор</strong>
      <p>
        <MathText text={question.solution} />
      </p>
      <b>
        Ответ — <MathText text={question.answer} />
      </b>
      {question.solutionImage && (
        <QuestionImage
          file={question.solutionImage}
          alt={question.solutionImageAlt ?? "Рисунок к разбору"}
        />
      )}
    </div>
  );
}

function Rubric({
  question,
  onScore,
  skip,
}: {
  question: Question;
  onScore: (score: number) => void;
  skip?: () => void;
}) {
  return (
    <div className="session-rubric">
      <h3>Оцени своё решение</h3>
      <p>Выбери балл, который соответствует твоему решению.</p>
      <ul>
        {question.criteria?.map((criterion, score) => (
          <li key={criterion}>
            <b>
              {score === 0
                ? "0 баллов."
                : score === 1
                  ? "1 балл."
                  : `${score} балла.`}
            </b>{" "}
            {criterion}
          </li>
        ))}
      </ul>
      <div className="session-controls">
        {Array.from({ length: (question.maxScore ?? 0) + 1 }, (_, score) => (
          <button
            className="session-secondary"
            key={score}
            onClick={() => onScore(score)}
            type="button"
          >
            {score === 0
              ? "0 баллов"
              : score === 1
                ? "1 балл"
                : `${score} балла`}
          </button>
        ))}
        {skip && (
          <button className="session-secondary" onClick={skip} type="button">
            Оставить без оценки
          </button>
        )}
      </div>
      {skip && <p>Задание без оценки принесёт 0 баллов.</p>}
    </div>
  );
}

function SubmitReview({ session, onChange, onFinish }: Props) {
  const written = session.ids.filter(
    (id) => byId.get(id)?.format === "written" && session.entries[id]?.answer,
  );
  const pending = written.find(
    (id) => session.entries[id].selfScore === undefined,
  );
  const question = pending && byId.get(pending);
  function record(score: number) {
    if (!pending) return;
    const updated = {
      ...session,
      entries: {
        ...session.entries,
        [pending]: {
          ...session.entries[pending],
          selfScore: score,
          outcome: "self_checked" as const,
        },
      },
    };
    if (written.every((id) => updated.entries[id].selfScore !== undefined))
      onFinish(updated);
    else onChange(updated);
  }
  if (!question)
    return (
      <section className="solver">
        <h1>Экзамен сдан</h1>
        <button
          className="session-primary"
          type="button"
          onClick={() => onFinish(session)}
        >
          К результатам <ArrowRight size={18} />
        </button>
      </section>
    );
  return (
    <section className="solver">
      <header className="session-head">
        <div>
          <p>Экзамен сдан · Самопроверка</p>
          <h1>{session.title}</h1>
        </div>
        <span className="session-count">
          {written.indexOf(question.id) + 1} / {written.length}
        </span>
      </header>
      <article className="session-card" key={question.id}>
        <h2>
          №{question.no} · {question.type}
        </h2>
        <p>
          <MathText text={question.prompt} />
        </p>
        {question.formula && <Formula value={question.formula} block />}
        <Materials question={question} />
        <div className="session-note">
          <strong>Твоё решение</strong>
          <p>
            <MathText text={session.entries[question.id].answer ?? ""} />
          </p>
        </div>
        <WorkedSolution question={question} />
        <Rubric question={question} onScore={record} skip={() => record(0)} />
      </article>
    </section>
  );
}

function TimeLeft({
  deadline,
  onTimeout,
}: {
  deadline: number;
  onTimeout: () => void;
}) {
  const [now, setNow] = useState(Date.now);
  const handler = useRef(onTimeout);
  useEffect(() => {
    handler.current = onTimeout;
  }, [onTimeout]);
  useEffect(() => {
    function tick() {
      const current = Date.now();
      setNow(current);
      if (current >= deadline) handler.current();
    }
    const end = window.setTimeout(tick, Math.max(0, deadline - Date.now()));
    const interval = window.setInterval(tick, 1000);
    return () => {
      window.clearTimeout(end);
      window.clearInterval(interval);
    };
  }, [deadline]);
  const seconds = Math.max(0, Math.ceil((deadline - now) / 1000));
  const time = [
    Math.floor(seconds / 3600),
    Math.floor(seconds / 60) % 60,
    seconds % 60,
  ]
    .map((value) => String(value).padStart(2, "0"))
    .join(":");
  return (
    <span className="session-timer" role="timer" aria-label="Оставшееся время">
      <Clock3 size={17} />
      {time}
    </span>
  );
}

function formatHint(question: Question) {
  if (question.options) return "Выбери один вариант.";
  if (question.no === 11) return "Введи три разные цифры от 1 до 3 подряд.";
  if (question.no === 19)
    return "Введи номера верных утверждений без разделителей.";
  if (question.format === "code") return "Введи цифры подряд, без пробелов.";
  return "Введи число. Можно использовать запятую или точку.";
}

function Keypad({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="session-keypad" role="group" aria-label="Клавиатура">
      {["7", "8", "9", "⌫", "4", "5", "6", "−", "1", "2", "3", ",", "0"].map(
        (key) => (
          <button
            key={key}
            type="button"
            aria-label={key === "⌫" ? "Удалить последний символ" : key}
            onClick={() =>
              onChange(
                key === "⌫"
                  ? value.slice(0, -1)
                  : value.length < 48
                    ? value + key
                    : value,
              )
            }
          >
            {key === "⌫" ? <Delete size={19} /> : key}
          </button>
        ),
      )}
    </div>
  );
}

export default function Session(props: Props) {
  if (props.session.finishedAt !== undefined)
    return <SubmitReview {...props} />;
  const id = props.session.ids[props.session.index];
  const question = byId.get(id);
  return question ? (
    <ActiveQuestion
      key={`${props.session.startedAt}-${id}`}
      {...props}
      question={question}
    />
  ) : (
    <section className="solver">
      <h1>Нет заданий</h1>
    </section>
  );
}

function ActiveQuestion({
  session,
  onChange,
  onFinish,
  question,
}: Props & { question: Question }) {
  const [confirm, setConfirm] = useState<"solution" | "finish" | null>(null);
  const [message, setMessage] = useState("");
  const finishing = useRef(false);
  const { id } = question;
  const entry = session.entries[id] ?? emptyEntry;
  const exam = session.mode === "exam";
  const written = question.format === "written";
  const terminal = !!entry.outcome;
  const draft = entry.draft ?? entry.answer ?? "";
  const atEnd = session.index === session.ids.length - 1;
  const openWorked =
    entry.awaitingScore ||
    ["failed", "solution_viewed", "self_checked"].includes(entry.outcome ?? "");
  const saved = !!entry.answer && entry.answer === draft.trim();

  function update(
    patch: Partial<SessionEntry>,
    index = session.index,
  ): SessionData {
    return {
      ...session,
      index,
      entries: { ...session.entries, [id]: { ...entry, ...patch } },
    };
  }

  function setDraft(value: string) {
    setMessage("");
    onChange(update({ draft: value }));
  }

  function finishExam() {
    if (finishing.current) return;
    finishing.current = true;
    const entries = { ...session.entries };
    let hasWritten = false;
    for (const questionId of session.ids) {
      const current = entries[questionId];
      const card = byId.get(questionId);
      if (!current?.answer || !card) continue;
      if (card.format === "written") {
        hasWritten = true;
        continue;
      }
      const correct = checkAnswer(card, current.answer) === true;
      entries[questionId] = {
        ...current,
        correct,
        outcome: correct ? "solved" : "failed",
      };
    }
    const submitted = { ...session, entries, finishedAt: Date.now() };
    if (hasWritten) onChange(submitted);
    else onFinish(submitted);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (terminal || entry.awaitingScore || finishing.current) return;
    if (exam && session.deadline !== null && Date.now() >= session.deadline) {
      finishExam();
      return;
    }
    const normalized = canonical(question, draft);
    if (normalized === null) {
      setMessage(written ? "Запиши своё решение." : formatHint(question));
      return;
    }
    const answer = draft.trim();
    if (exam) {
      onChange(update({ attempts: 1, answer }));
      setMessage("Ответ сохранён.");
    } else if (written) {
      onChange(update({ attempts: 1, answer, awaitingScore: true }));
    } else {
      const correct = checkAnswer(question, answer) === true;
      const attempts = entry.attempts + 1;
      onChange(
        update({
          attempts,
          correct,
          answer,
          draft: correct || attempts === 2 ? answer : "",
          outcome: correct ? "solved" : attempts >= 2 ? "failed" : undefined,
        }),
      );
      setMessage("");
    }
  }

  function advance(skip = false) {
    const next = skip ? update({ outcome: "skipped" }) : session;
    if (atEnd) onFinish({ ...next, finishedAt: Date.now() });
    else onChange({ ...next, index: session.index + 1 });
  }

  return (
    <section className="solver">
      <header className="session-head">
        <div>
          <p>
            {exam
              ? "Экзамен"
              : session.mode === "daily"
                ? "Вызов дня"
                : session.mode === "season"
                  ? "Сезон"
                  : "Тренировка"}
          </p>
          <h1>{session.title}</h1>
        </div>
        {exam && session.deadline !== null ? (
          <TimeLeft deadline={session.deadline} onTimeout={finishExam} />
        ) : (
          <span className="session-count">
            {session.index + 1} / {session.ids.length}
          </span>
        )}
      </header>
      {!exam && (
        <progress
          className="session-progress"
          aria-label="Прогресс тренировки"
          value={session.index + Number(terminal)}
          max={session.ids.length}
        />
      )}
      {exam && (
        <nav className="session-jump" aria-label="Перейти к заданию">
          {session.ids.map((cardId, index) => (
            <button
              key={cardId}
              type="button"
              aria-label={`Задание №${byId.get(cardId)?.no}`}
              aria-current={index === session.index ? "step" : undefined}
              className={session.entries[cardId]?.answer ? "is-answered" : ""}
              onClick={() => onChange({ ...session, index })}
            >
              {byId.get(cardId)?.no}
            </button>
          ))}
        </nav>
      )}
      <article className="session-card">
        <p className="session-topic">
          №{question.no} · {topics[question.no - 1]}
          {written && (
            <span>
              {" "}
              ·{" "}
              {question.sourceKind === "fipi_demo"
                ? "Демоверсия ФИПИ 2027"
                : "Задание из атласа"}
            </span>
          )}
        </p>
        <h2>{question.type}</h2>
        <p className="session-prompt">
          <MathText text={question.prompt} />
        </p>
        {question.formula && <Formula value={question.formula} block />}
        <Materials question={question} />
        {entry.hinted && !exam && (
          <div className="session-note">
            <strong>Подсказка</strong>
            <p>
              <MathText text={question.hint} />
            </p>
          </div>
        )}
        {entry.outcome === "solved" && (
          <p className="session-feedback is-correct" role="status">
            <Check size={18} /> Верно! Ответ — {question.answer}.
          </p>
        )}
        {entry.outcome === "failed" && (
          <p className="session-feedback" role="status">
            Попытки закончились.
          </p>
        )}
        {openWorked && <WorkedSolution question={question} />}
        {entry.awaitingScore && (
          <>
            <div className="session-note">
              <strong>Твоё решение</strong>
              <p>
                <MathText text={entry.answer ?? ""} />
              </p>
            </div>
            <Rubric
              question={question}
              onScore={(score) =>
                onChange(
                  update({
                    awaitingScore: false,
                    selfScore: score,
                    outcome: "self_checked",
                  }),
                )
              }
            />
          </>
        )}
        {entry.outcome === "self_checked" && (
          <p className="session-feedback" role="status">
            Самооценка — {entry.selfScore} из {question.maxScore} баллов.
          </p>
        )}
      </article>
      {!terminal && !entry.awaitingScore && (
        <form className="session-card session-answer" onSubmit={submit}>
          {question.options && (
            <div
              className="session-options"
              role="group"
              aria-label="Варианты ответа"
            >
              {question.options.map((option, index) => (
                <button
                  key={option}
                  type="button"
                  aria-pressed={draft === String(index + 1)}
                  onClick={() => setDraft(String(index + 1))}
                >
                  <b>{index + 1}</b>
                  {option}
                </button>
              ))}
            </div>
          )}
          <label htmlFor="solution-answer">
            {written ? "Твоё решение" : "Ответ"}
          </label>
          {written ? (
            <textarea
              id="solution-answer"
              value={draft}
              maxLength={4000}
              rows={5}
              placeholder="Запиши ход решения"
              onChange={(event) => setDraft(event.target.value)}
            />
          ) : (
            <input
              id="solution-answer"
              value={draft}
              maxLength={48}
              inputMode={question.format === "code" ? "numeric" : "decimal"}
              autoComplete="off"
              placeholder={question.options ? "Номер варианта" : "Введи ответ"}
              onChange={(event) => setDraft(event.target.value)}
            />
          )}
          {!written && <small>{formatHint(question)}</small>}
          {!written && !question.options && (
            <details className="session-keypad-shell">
              <summary>Клавиатура</summary>
              <Keypad value={draft} onChange={setDraft} />
            </details>
          )}
          {message && (
            <p className="session-feedback" role="status">
              {message}
            </p>
          )}
          {!message && exam && saved && (
            <p className="session-feedback" role="status">
              Ответ сохранён.
            </p>
          )}
          {!message && !exam && !written && entry.attempts === 1 && (
            <p className="session-feedback" role="status">
              Пока неверно. Попробуй ещё раз.
            </p>
          )}
          <div className="session-controls">
            <button className="session-primary" type="submit">
              {exam
                ? "Сохранить ответ"
                : written
                  ? "Сверить решение"
                  : "Проверить"}{" "}
              <Check size={17} />
            </button>
            {exam && entry.answer && (
              <button
                className="session-secondary"
                type="button"
                onClick={() => {
                  if (finishing.current) return;
                  if (
                    session.deadline !== null &&
                    Date.now() >= session.deadline
                  ) {
                    finishExam();
                    return;
                  }
                  onChange(
                    update({ attempts: 0, answer: undefined, draft: "" }),
                  );
                  setMessage("Ответ удалён.");
                }}
              >
                Очистить сохранённый ответ
              </button>
            )}
          </div>
        </form>
      )}
      {!exam && !terminal && !entry.awaitingScore && (
        <div className="session-controls">
          <button
            className="session-secondary"
            type="button"
            disabled={entry.hinted}
            onClick={() => onChange(update({ hinted: true }))}
          >
            <Lightbulb size={17} /> Подсказка
          </button>
          <button
            className="session-secondary"
            type="button"
            onClick={() => setConfirm("solution")}
          >
            <BookOpen size={17} /> Разбор
          </button>
          <button
            className="session-secondary"
            type="button"
            onClick={() => advance(true)}
          >
            <SkipForward size={17} /> Пропустить
          </button>
        </div>
      )}
      {!exam && terminal && (
        <button
          className="session-primary"
          type="button"
          onClick={() => advance()}
        >
          {atEnd ? "К результатам" : "Следующее"} <ArrowRight size={17} />
        </button>
      )}
      {exam && (
        <div className="session-controls session-exam-actions">
          <button
            className="session-secondary"
            type="button"
            disabled={session.index === 0}
            onClick={() => onChange({ ...session, index: session.index - 1 })}
          >
            <ArrowLeft size={17} /> Предыдущее
          </button>
          <button
            className="session-secondary"
            type="button"
            disabled={atEnd}
            onClick={() => onChange({ ...session, index: session.index + 1 })}
          >
            Следующее <ArrowRight size={17} />
          </button>
          <button
            className="session-primary"
            type="button"
            onClick={() => setConfirm("finish")}
          >
            Сдать экзамен
          </button>
        </div>
      )}
      {confirm === "solution" && (
        <Sheet title="Открыть разбор?" onCancel={() => setConfirm(null)}>
          <p>После просмотра задание завершится.</p>
          <div className="session-controls">
            <button
              className="session-secondary"
              type="button"
              onClick={() => setConfirm(null)}
            >
              Вернуться
            </button>
            <button
              className="session-primary"
              type="button"
              onClick={() => {
                onChange(update({ outcome: "solution_viewed" }));
                setConfirm(null);
              }}
            >
              Открыть разбор
            </button>
          </div>
        </Sheet>
      )}
      {confirm === "finish" && (
        <Sheet title="Сдать экзамен?" onCancel={() => setConfirm(null)}>
          <p>
            Сохранено ответов:{" "}
            {
              session.ids.filter((cardId) => session.entries[cardId]?.answer)
                .length
            }{" "}
            из {session.ids.length}. После сдачи ответы изменить нельзя.
          </p>
          <div className="session-controls">
            <button
              className="session-secondary"
              type="button"
              onClick={() => setConfirm(null)}
            >
              Назад к заданиям
            </button>
            <button
              className="session-primary"
              type="button"
              onClick={finishExam}
            >
              Сдать
            </button>
          </div>
        </Sheet>
      )}
    </section>
  );
}
