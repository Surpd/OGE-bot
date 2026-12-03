import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Check,
  Flag,
  Layers3,
  Zap,
} from "lucide-react";
import { bank, recommended, type AppState } from "./store";
import { asset } from "./Home";
import { AWARDS } from "./rewards";
import { Emblem } from "./Emblem";
import { MathText, Formula } from "./MathText";
import { Materials, WorkedSolution } from "./Session";
import { useState } from "react";
export default function Results({
  state,
  start,
}: {
  state: AppState;
  start: (ids: string[]) => void;
}) {
  const [openId, setOpenId] = useState<string | null>(null);
  const run = state.history[0],
    awards = AWARDS.filter((a) => state.lastAwards.includes(a.id));
  if (!run || !run.id.startsWith("run-"))
    return (
      <section>
        <h1>Результаты</h1>
        <a href="#practice">Начать тренировку</a>
      </section>
    );
  const needs = run.items.filter(
    (i) => !i.correct || i.hinted || i.attempts !== 1,
  );
  const exam = run.mode === "exam",
    maxPoints = run.items.reduce(
      (sum, i) => sum + (bank.get(i.id)?.maxScore ?? 1),
      0,
    );
  const fraction =
    (exam ? run.score / maxPoints : run.correct / run.total) || 0;
  const reaction = exam
    ? "Пробник завершён"
    : run.correct === run.total
      ? "Отличный финиш!"
      : run.correct
        ? "Есть прогресс!"
        : "Попробуем ещё раз?";
  return (
    <section className="results">
      <a href="#home" className="textlink">
        <ArrowLeft size={16} /> На главную
      </a>
      <h1>Результат {run.mode === "exam" ? "пробника" : "тренировки"}</h1>
      <div className="result-hero">
        <div>
          <p>{run.title}</p>
          <h2>{reaction}</h2>
          <div className="finish-gauge">
            <svg aria-hidden="true" viewBox="0 0 84 48">
              <path d="M6 42a36 36 0 0 1 72 0" pathLength="100" />
              <path
                className="gauge-fill"
                d="M6 42a36 36 0 0 1 72 0"
                pathLength="100"
                strokeDasharray={fraction * 100 + " 100"}
              />
            </svg>
            <strong>
              {exam
                ? run.score + " из " + maxPoints + " баллов"
                : run.correct + " из " + run.total + " верно"}
            </strong>
          </div>
        </div>
        <img
          src={asset(run.correct ? "win" : "think")}
          alt="Боп реагирует на результат"
        />
      </div>
      <div className="result-stats">
        {[
          [Check, "Самостоятельно", run.independent],
          [Activity, "Попыток", run.attempts],
          [Zap, "Опыт", "+" + run.xp + " XP"],
          ...(exam
            ? [[Flag, "Задания", run.correct + " из " + run.total + " верно"]]
            : []),
        ].map(([Icon, label, val]) => {
          const I = Icon as typeof Check;
          return (
            <div key={String(label)}>
              <I size={18} />
              <b>{String(val)}</b>
              <small>{String(label)}</small>
            </div>
          );
        })}
      </div>
      {awards.length > 0 && (
        <div className="award-reveal" role="status">
          <Emblem kind="season" />
          <div>
            <small>Новая награда</small>
            <h2>{awards[0].title}</h2>
            <a href="#awards" className="textlink">
              В коллекцию <ArrowRight size={15} />
            </a>
          </div>
        </div>
      )}
      <div className="result-next">
        <div>
          <h2>
            {needs.length ? "Закрепить материал" : "Следующая тренировка"}
          </h2>
          <p>
            {needs.length
              ? "Вернись к заданиям, где понадобилась помощь или ещё одна попытка."
              : "Боп обновил подборку по твоим ответам."}
          </p>
        </div>
        <button
          className="primary-btn"
          onClick={() =>
            start(needs.length ? needs.map((i) => i.id) : recommended(state))
          }
        >
          Начать закрепление <ArrowRight size={17} />
        </button>
      </div>
      <h2>По заданиям</h2>
      {run.items.map((i) => {
        const q = bank.get(i.id)!;
        const verdict =
          i.no > 19 && i.selfScore !== undefined
            ? "Самооценка · " + i.selfScore + " / 2"
            : i.correct
              ? "Верно"
              : i.outcome === "solution_viewed"
                ? "Просмотрен разбор"
                : i.outcome === "skipped" || !i.attempts
                  ? "Пропуск"
                  : "Ошибка";
        return (
          <details
            key={i.id}
            className="result-item"
            open={openId === i.id}
            onToggle={(event) => {
              if (event.currentTarget.open) setOpenId(i.id);
              else setOpenId((current) => (current === i.id ? null : current));
            }}
          >
            <summary>
              <Layers3 size={16} /> №{i.no} · {q.type}
              <span>{verdict}</span>
            </summary>
            {openId === i.id && (
              <>
                <Materials question={q} />
                <p>
                  <MathText text={q.prompt} />
                </p>
                {q.formula && <Formula value={q.formula} block />}
                {q.options && (
                  <ol>
                    {q.options.map((option, n) => (
                      <li key={n}>
                        <MathText text={option} />
                      </li>
                    ))}
                  </ol>
                )}
                {i.answer && (
                  <p>
                    <b>Твой ответ</b> · {i.answer}
                  </p>
                )}
                <WorkedSolution question={q} />
              </>
            )}
          </details>
        );
      })}
    </section>
  );
}
