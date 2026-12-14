import { CoachFeedback } from "./bop-live/Coach";
import { outcome } from "./bop-live/voice";
import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Dialog } from "@base-ui/react/dialog";
import { Progress } from "@base-ui/react/progress";
import { Radio } from "@base-ui/react/radio";
import { RadioGroup } from "@base-ui/react/radio-group";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  Clock3,
  Grid2X2,
  Lightbulb,
  SkipForward,
  TriangleAlert,
  X,
} from "./icons";
import { MatchingAnswer, NumberAnswer } from "./answer-input";
import { Formula, MathText } from "../MathText";
import { LocalDrawing, LocalSolution, LocalStory, storyNames } from "./local-materials";
import { byId, canonical, checkAnswer } from "../session-model";
import type { SessionData, SessionEntry } from "../session-model";
import type { Question } from "../questions";

type SolveProps = {
  session: SessionData;
  onChange: (session: SessionData) => void;
  onFinish: (session: SessionData) => void;
  exit: () => void;
};

const emptyEntry: SessionEntry = { attempts: 0, correct: false, hinted: false };

function formatHint(question: Question) {
  if (question.no === 11) return "Три разные цифры от 1 до 3 без пробелов.";
  if (question.no === 19) return "Номера верных утверждений без разделителей.";
  if (question.format === "code") return "Цифры подряд, без пробелов.";
  return "Число с запятой или точкой.";
}

function inputPolicy(question: Question) {
  const code = question.format === "code" || question.no === 11 || question.no === 19;
  return {
    instruction: formatHint(question),
    digits: question.no === 11 || question.no === 19
      ? "123"
      : question.id === "1-2" ? "12345678" : undefined,
    minus: !code,
    decimal: !code,
  };
}

function Card({
  question,
  compact = false,
}: {
  question: Question;
  compact?: boolean;
}) {
  return (
    <article
      className={compact ? "ln-problem ln-problem-compact" : "ln-problem"}
    >
      <div className="ln-problem-head">
        <span className="ln-badge">№{question.no}</span>
        {compact ? <h2>{question.type}</h2> : <h1>{question.type}</h1>}
      </div>
      <p className="ln-prompt">
        <MathText text={question.prompt} />
      </p>
      {question.formula && <Formula value={question.formula} block />}
      <LocalDrawing question={question} />
    </article>
  );
}

function Modal({
  title,
  description,
  children,
  onClose,
}: {
  title: string;
  description: string;
  children: ReactNode;
  onClose: () => void;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Backdrop className="ln-backdrop" />
        <Dialog.Popup className="ln-dialog">
          <div className="ln-dialog-top">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close className="ln-icon" aria-label="Закрыть">
              <X size={20} />
            </Dialog.Close>
          </div>
          <Dialog.Description>{description}</Dialog.Description>
          {children}
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Rubric({
  question,
  answer,
  onScore,
}: {
  question: Question;
  answer: string;
  onScore: (score: number) => void;
}) {
  return (
    <div className="ln-review">
      <div className="ln-note">
        <strong>Твоё решение</strong>
        <p>
          <MathText text={answer} />
        </p>
      </div>
      <LocalSolution question={question} />
      <div className="ln-note">
        <h3>Оцени своё решение</h3>
        <ul className="ln-criteria">
          {question.criteria?.map((criterion, score) => (
            <li key={criterion}>
              <b>{score}</b>
              <MathText text={criterion} />
            </li>
          ))}
        </ul>
        <div
          className="ln-score-actions"
          role="group"
          aria-label="Баллы за решение"
        >
          {Array.from({ length: (question.maxScore ?? 0) + 1 }, (_, score) => (
            <button
              type="button"
              className="ln-secondary"
              key={score}
              onClick={() => onScore(score)}
            >
              {score === 0
                ? "0 баллов"
                : score === 1
                  ? "1 балл"
                  : score + " балла"}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

function WrittenReview({ session, onChange, onFinish, exit }: SolveProps) {
  const submitted = session.ids.filter(
    (id) => byId.get(id)?.format === "written" && session.entries[id]?.answer,
  );
  const pending = submitted.find(
    (id) => session.entries[id].selfScore === undefined,
  );
  const question = pending ? byId.get(pending) : undefined;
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
    if (submitted.every((id) => updated.entries[id].selfScore !== undefined))
      onFinish(updated);
    else onChange(updated);
  }
  return (
    <section className="ln-screen ln-solve">
      <button className="ln-text-button" type="button" onClick={exit}>
        <ArrowLeft size={17} /> Выйти
      </button>
      <header className="ln-head">
        <h1>Пробник сдан</h1>
        <p>
          {question
            ? "Сверь письменные решения с критериями."
            : "Результат готов."}
        </p>
      </header>
      {question && pending ? (
        <div key={pending}>
          <div className="ln-section-head">
            <h2>Самопроверка</h2>
            <span>
              {submitted.indexOf(pending) + 1} / {submitted.length}
            </span>
          </div>
          <Card question={question} compact />
          <Rubric
            question={question}
            answer={session.entries[pending].answer ?? ""}
            onScore={record}
          />
        </div>
      ) : (
        <button
          className="ln-primary"
          type="button"
          onClick={() => onFinish(session)}
        >
          К результатам <ArrowRight size={18} />
        </button>
      )}
    </section>
  );
}

function ExamTimer({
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
    const timer = window.setTimeout(tick, Math.max(0, deadline - Date.now()));
    const interval = window.setInterval(tick, 1000);
    return () => {
      window.clearTimeout(timer);
      window.clearInterval(interval);
    };
  }, [deadline]);
  const seconds = Math.max(0, Math.ceil((deadline - now) / 1000));
  const formatted = [
    Math.floor(seconds / 3600),
    Math.floor(seconds / 60) % 60,
    seconds % 60,
  ]
    .map((value) => String(value).padStart(2, "0"))
    .join(":");
  return (
    <span className="ln-timer" role="timer" aria-label="Оставшееся время">
      <Clock3 size={16} aria-hidden="true" />
      {formatted}
    </span>
  );
}

export function Solve(props: SolveProps) {
  if (props.session.finishedAt !== undefined)
    return <WrittenReview {...props} />;
  const id = props.session.ids[props.session.index];
  const question = byId.get(id);
  if (!question)
    return (
      <section className="ln-screen">
        <header className="ln-head">
          <h1>Нет заданий</h1>
        </header>
        <button className="ln-primary" type="button" onClick={props.exit}>
          Вернуться
        </button>
      </section>
    );
  return (
    <ActiveQuestion
      key={props.session.startedAt + "-" + id}
      {...props}
      question={question}
    />
  );
}

function ActiveQuestion({
  session,
  question,
  onChange,
  onFinish,
  exit,
}: SolveProps & { question: Question }) {
  const [modal, setModal] = useState<"solution" | "finish" | "map" | null>(
    null,
  );
  const [message, setMessage] = useState("");
  const finishing = useRef(false);
  const mainAction = useRef<HTMLButtonElement>(null);
  const taskHeading = useRef<HTMLHeadingElement>(null);
  const story = question.scene;
  const storySlots = story
    ? session.ids.flatMap((id, index) => byId.get(id)?.scene === story ? [{ id, index, no: byId.get(id)!.no }] : [])
    : [];

  useEffect(() => {
    taskHeading.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, []);
  const entry = session.entries[question.id] ?? emptyEntry;
  const exam = session.mode === "exam";
  const written = question.format === "written";
  const terminal = !!entry.outcome;
  const draft = entry.draft ?? entry.answer ?? "";
  const nextUnfinished = story
    ? session.ids.findIndex((id, index) => index > session.index && !session.entries[id]?.outcome)
    : session.index + 1;
  const last = exam ? session.index === session.ids.length - 1 : nextUnfinished < 0 || nextUnfinished >= session.ids.length;
  const position = session.index + 1;
  const answered = session.ids.filter(
    (id) => session.entries[id]?.answer,
  ).length;
  const canAnswer = !terminal && !entry.awaitingScore;
  const openWorked =
    entry.outcome === "failed" || entry.outcome === "solution_viewed";

  function update(patch: Partial<SessionEntry>): SessionData {
    return {
      ...session,
      entries: { ...session.entries, [question.id]: { ...entry, ...patch } },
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
    let writtenAnswers = false;
    for (const id of session.ids) {
      const current = entries[id];
      const card = byId.get(id);
      if (!current?.answer || !card) continue;
      if (card.format === "written") {
        writtenAnswers = true;
        continue;
      }
      const correct = checkAnswer(card, current.answer) === true;
      entries[id] = {
        ...current,
        correct,
        outcome: correct ? "solved" : "failed",
      };
    }
    const submitted = { ...session, entries, finishedAt: Date.now() };
    if (writtenAnswers) onChange(submitted);
    else onFinish(submitted);
  }

  function examExpired() {
    if (exam && session.deadline !== null && Date.now() >= session.deadline) {
      finishExam();
      return true;
    }
    return finishing.current;
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canAnswer || examExpired()) return;
    const normalized = canonical(question, draft);
    if (normalized === null) {
      setMessage(
        written
          ? "Запиши своё решение."
          : question.options
            ? "Выбери один вариант."
            : formatHint(question),
      );
      return;
    }
    const answer = draft.trim();
    if (exam) {
      onChange(update({ attempts: 1, answer }));
      setMessage("Ответ сохранён.");
      return;
    }
    if (written) {
      onChange(update({ attempts: 1, answer, awaitingScore: true }));
      return;
    }
    if (entry.answer && canonical(question, entry.answer) === normalized) {
      setMessage("Этот ответ уже был. Попробуй другой.");
      return;
    }
    const correct = checkAnswer(question, answer) === true;
    const attempts = entry.attempts + 1;
    if (!correct && attempts === 1) {
      event.currentTarget
        .querySelector<HTMLElement>(
          '#next-answer, fieldset select, [role="radio"][aria-checked="true"]',
        )
        ?.focus({ preventScroll: true });
    } else {
      mainAction.current?.focus({ preventScroll: true });
    }
    onChange(
      update({
        attempts,
        correct,
        answer,
        draft: correct || attempts >= 2 ? answer : "",
        outcome: correct ? "solved" : attempts >= 2 ? "failed" : undefined,
      }),
    );
    setMessage("");
  }

  function jump(index: number) {
    if (!examExpired()) onChange({ ...session, index });
    setModal(null);
  }

  function advance(skip = false) {
    if (finishing.current || (skip ? !canAnswer : !terminal)) return;
    const updated = skip ? update({ outcome: "skipped" }) : session;
    if (last) {
      finishing.current = true;
      onFinish({ ...updated, finishedAt: Date.now() });
    } else {
      onChange({ ...updated, index: nextUnfinished });
    }
  }

  const coach = !exam && !written;
  const sceneId = session.startedAt + ":" + question.id;
  const retry = coach && canAnswer && entry.attempts === 1;
  const offerHelp = retry && !entry.hinted && !message;
  const hintButton = (
    <button
      className="ln-text-button"
      type="button"
      disabled={entry.hinted}
      onClick={() => {
        onChange(update({ hinted: true }));
      }}
    >
      <Lightbulb size={17} /> Подсказка
    </button>
  );
  const following = nextUnfinished >= 0 ? byId.get(session.ids[nextUnfinished]) : undefined;
  return (
    <section className="ln-screen ln-solve">
      <h2 className="ln-visually-hidden" tabIndex={-1} ref={taskHeading}>Задание №{question.no} · {question.type}</h2>
      <div className="ln-solve-nav">
        <button
          type="button"
          className="ln-icon ln-solve-back"
          aria-label="Выйти из занятия"
          onClick={exit}
        >
          <ArrowLeft size={23} />
        </button>
        <div className="ln-solve-progress">
          <div>
            <strong>
              {exam
                ? "Пробник"
                : session.mode === "daily"
                  ? "Испытание дня"
                  : session.mode === "season"
                    ? "Сезон"
                    : "Тренировка"}
            </strong>
            <span>
              {position} из {session.ids.length}
            </span>
          </div>
          <Progress.Root
            className="ln-progress"
            value={exam ? answered : session.ids.filter((id) => session.entries[id]?.outcome).length}
            max={session.ids.length}
            aria-label={exam ? "Сохранённые ответы" : "Прогресс тренировки"}
          >
            <Progress.Track>
              <Progress.Indicator />
            </Progress.Track>
          </Progress.Root>
        </div>
        {exam && session.deadline !== null && (
          <ExamTimer deadline={session.deadline} onTimeout={finishExam} />
        )}
      </div>
      {exam && (
        <button
          className="ln-text-button ln-exam-map"
          type="button"
          onClick={() => setModal("map")}
        >
          <Grid2X2 size={16} /> Все задания <span>{answered} сохранено</span>
        </button>
      )}
      <Card question={question} />
      {story && (
        <div className="ln-story-block">
          <div className="ln-story-heading">
            <h2>{storyNames[story] ?? "Сюжет №1–5"}</h2>
            <span>Задание {question.no} из 5</span>
          </div>
          {storySlots.length > 1 && (
            <nav className="ln-story-steps" aria-label="Задания сюжета">
              {storySlots.map(({ id, index, no }) => {
                const state = session.entries[id];
                const done = exam ? Boolean(state?.answer) : Boolean(state?.outcome);
                const unvisited = !exam && index > session.index && !state?.outcome && !state?.attempts;
                const current = index === session.index;
                const label = exam && done ? "ответ сохранён"
                  : state?.outcome === "solved" ? "верно"
                  : state?.outcome === "failed" ? "неверно"
                  : state?.outcome === "skipped" ? "пропущено"
                  : state?.outcome === "solution_viewed" ? "разбор просмотрен"
                  : state?.attempts ? "есть попытка" : "без ответа";
                return (
                  <button
                    key={id}
                    type="button"
                    aria-current={current ? "step" : undefined}
                    aria-label={`№${no}, ${label}`}
                    data-answered={done || undefined}
                    data-outcome={!exam ? state?.outcome : undefined}
                    disabled={unvisited}
                    onClick={() => { if (!current) jump(index); }}
                  >{no}{done && (exam || state?.outcome === "solved"
                      ? <Check size={12} aria-hidden="true" />
                      : <span aria-hidden="true">·</span>)}</button>
                );
              })}
            </nav>
          )}
          <LocalStory
            story={story}
            selected={session.selectedMaterials?.[story]}
            onSelect={(material) => onChange({ ...session, selectedMaterials: { ...session.selectedMaterials, [story]: material } })}
          />
        </div>
      )}
      {offerHelp && (
        <CoachFeedback number={question.no} identity={sceneId} cue="difficulty" action={hintButton}>
          Пока неверно. Осталась одна попытка.
        </CoachFeedback>
      )}
      {coach && entry.hinted && !terminal && (
        <CoachFeedback number={question.no} identity={sceneId} cue="hint"
          detail={<>{retry && <b>Подсказка. </b>}<MathText text={question.hint} /></>}>
          <Lightbulb size={17} /> {retry ? "Неверно · Ещё 1 попытка" : "Подсказка"}
        </CoachFeedback>
      )}
      {written && !exam && entry.hinted && (
        <div className="ln-solve-reaction">
          <div className="ln-note ln-hint">
            <strong>
              <Lightbulb size={17} aria-hidden="true" /> Подсказка
            </strong>
            <p>
              <MathText text={question.hint} />
            </p>
          </div>
        </div>
      )}
      {coach && (entry.outcome === "solved" || entry.outcome === "failed") && (
        <CoachFeedback number={question.no} identity={sceneId} cue={outcome(entry.correct, entry.attempts, entry.hinted)}
          detail={entry.correct && following ? "Дальше · №" + following.no + " " + following.type : undefined}>
          {entry.correct ? <><Check size={18} /><span>{entry.hinted ? "Верно с подсказкой." : "Верно!"} Ответ <MathText text={question.answer} />.</span></>
            : <><TriangleAlert size={18} /> Две попытки использованы.</>}
        </CoachFeedback>
      )}
      {!coach && (entry.outcome === "solved" || entry.outcome === "failed") && (
        <div className="ln-solve-reaction">
          {entry.outcome === "solved" ? (
            <div className="ln-verdict ln-correct" role="status">
              <Check size={21} aria-hidden="true" />
              <span>
                Верно! Ответ <MathText text={question.answer} />.
              </span>
            </div>
          ) : (
            <div className="ln-verdict ln-wrong" role="status">
              <TriangleAlert size={20} aria-hidden="true" />
              Две попытки использованы.
            </div>
          )}
        </div>
      )}
      {openWorked && <LocalSolution question={question} />}
      {entry.awaitingScore && (
        <Rubric
          question={question}
          answer={entry.answer ?? ""}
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
      )}
      {entry.outcome === "self_checked" && (
        <div className="ln-verdict ln-correct" role="status">
          <Check size={22} /> Самооценка {entry.selfScore} из{" "}
          {question.maxScore} баллов.
        </div>
      )}

      {canAnswer && (
        <form className="ln-answer" id="next-local-answer" onSubmit={submit}>
          {question.options ? (
            <RadioGroup
              className="ln-options"
              aria-label="Выбери вариант ответа"
              value={draft}
              onValueChange={(value) => setDraft(String(value))}
            >
              {question.options.map((option, index) => (
                <Radio.Root
                  className="ln-option"
                  key={option}
                  value={String(index + 1)}
                >
                  <span>{index + 1}</span>
                  <MathText text={option} />
                </Radio.Root>
              ))}
            </RadioGroup>
          ) : written ? (
            <>
              <label className="ln-field-label" htmlFor="next-answer">
                Твоё решение
              </label>
              <textarea
                className="ln-answer-input"
                id="next-answer"
                value={draft}
                maxLength={4000}
                rows={5}
                placeholder="Запиши ход решения"
                onChange={(event) => setDraft(event.target.value)}
              />
            </>
          ) : question.no === 11 ? (
            <MatchingAnswer policy={inputPolicy(question)} value={draft} onChange={setDraft} />
          ) : (
            <NumberAnswer
              policy={inputPolicy(question)}
              value={draft}
              onChange={setDraft}
            />
          )}
          {message && (
            <p className="ln-feedback" role="status">
              {message}
            </p>
          )}
          {!message &&
            exam &&
            entry.answer &&
            draft.trim() === entry.answer && (
              <p className="ln-feedback ln-saved" role="status">
                <Check size={15} /> Ответ сохранён
              </p>
            )}
          {exam && entry.answer && (
            <button
              className="ln-text-button ln-clear-answer"
              type="button"
              onClick={() => {
                if (examExpired()) return;
                onChange(update({ attempts: 0, answer: undefined, draft: "" }));
                setMessage("Сохранённый ответ удалён.");
              }}
            >
              Удалить сохранённый ответ
            </button>
          )}
        </form>
      )}

      {!exam && canAnswer && (
        <div className="ln-help-actions">
          {!offerHelp && !(coach && entry.hinted) && hintButton}
          <button
            className="ln-text-button"
            type="button"
            onClick={() => setModal("solution")}
          >
            <BookOpen size={17} /> Разбор
          </button>
          <button
            className="ln-text-button"
            type="button"
            onClick={() => advance(true)}
          >
            <SkipForward size={17} /> Пропустить
          </button>
        </div>
      )}
      {exam && (
        <div className="ln-exam-actions">
          <button
            className="ln-secondary"
            type="button"
            disabled={session.index === 0}
            onClick={() => jump(session.index - 1)}
          >
            <ArrowLeft size={17} /> Предыдущее
          </button>
          {last ? (
            <button
              className="ln-secondary"
              type="button"
              onClick={() => setModal("finish")}
            >
              Сдать пробник <Check size={17} />
            </button>
          ) : (
            <button
              className="ln-secondary"
              type="button"
              onClick={() => jump(session.index + 1)}
            >
              Следующее <ArrowRight size={17} />
            </button>
          )}
          {!last && (
            <button
              className="ln-text-button ln-exam-finish"
              type="button"
              onClick={() => setModal("finish")}
            >
              Сдать пробник
            </button>
          )}
        </div>
      )}

      {!entry.awaitingScore && (
        <div className="ln-solve-dock">
          <button
            ref={mainAction}
            className="ln-primary"
            type={!exam && terminal ? "button" : "submit"}
            form={!exam && terminal ? undefined : "next-local-answer"}
            onClick={!exam && terminal ? () => advance() : undefined}
          >
            {exam ? "Сохранить ответ" : terminal ? last ? "К результату" : "Следующее задание" : written ? "Сверить решение" : "Проверить"}
            {terminal ? <ArrowRight size={19} aria-hidden="true" /> : <Check size={19} aria-hidden="true" />}
          </button>
        </div>
      )}

      {modal === "solution" && (
        <Modal
          title="Открыть разбор?"
          description="После просмотра задание завершится."
          onClose={() => setModal(null)}
        >
          <button
            className="ln-primary"
            type="button"
            onClick={() => {
              onChange(update({ outcome: "solution_viewed" }));
              setModal(null);
            }}
          >
            Открыть разбор <BookOpen size={18} />
          </button>
        </Modal>
      )}
      {modal === "finish" && (
        <Modal
          title="Сдать пробник?"
          description={
            "Сохранено ответов: " +
            answered +
            " из " +
            session.ids.length +
            ". После сдачи ответы изменить нельзя."
          }
          onClose={() => setModal(null)}
        >
          <button className="ln-primary" type="button" onClick={finishExam}>
            Сдать пробник <Check size={18} />
          </button>
        </Modal>
      )}
      {modal === "map" && (
        <Modal
          title="Задания пробника"
          description={
            "Сохранено ответов: " + answered + " из " + session.ids.length + "."
          }
          onClose={() => setModal(null)}
        >
          <div className="ln-exam-jump">
            {session.ids.map((id, index) => (
              <button
                key={id}
                type="button"
                aria-current={index === session.index ? "step" : undefined}
                aria-label={
                  "№" +
                  byId.get(id)?.no +
                  (session.entries[id]?.answer
                    ? ", ответ сохранён"
                    : ", без ответа")
                }
                data-answered={session.entries[id]?.answer ? "" : undefined}
                onClick={() => jump(index)}
              >
                {byId.get(id)?.no}
              </button>
            ))}
          </div>
        </Modal>
      )}
    </section>
  );
}

export { ServerSolve } from "./server-solve";
export type { ServerSolveAction, ServerSolveSession } from "./server-solve";
