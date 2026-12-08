import { useState } from "react";
import { ArrowLeft, ArrowRight, Check, Clock3, ProductIcon } from "./icons";
import "./exam-entry.css";

type ExamOption = { id: string; title: string; description: string };
type ExamHistory = { id: string; title: string; date: string; score: number; maximum?: number };

interface Props {
  title: string;
  taskTotal?: number;
  scoreMaximum?: number;
  time?: string;
  instructions?: string;
  modes?: ExamOption[];
  selected?: string;
  select?: (id: string) => void;
  history?: ExamHistory[];
  readResult?: (id: string) => Promise<{ correct: number; missed: number; total: number }>;
  resume?: () => void;
  start: () => void;
  busy?: boolean;
}

export default function ExamEntry({
  title, taskTotal, scoreMaximum, time, instructions, modes = [], selected, select, history = [], readResult, resume, start, busy,
}: Props) {
  const [results, setResults] = useState<Record<string, string>>({});
  async function showResult(id: string) {
    if (!readResult) return;
    setResults((current) => ({ ...current, [id]: "Загружаем результат…" }));
    try {
      const result = await readResult(id);
      const note = `Верно: ${result.correct} из ${result.total}. Ошибки и пропуски: ${result.missed}.`;
      setResults((current) => ({ ...current, [id]: note }));
    } catch {
      setResults((current) => ({ ...current, [id]: "Не удалось загрузить. Нажми ещё раз." }));
    }
  }
  return (
    <section className="pp-exams">
      <header className="pp-exam-head">
        <a href="#practice?view=training" aria-label="К тренировкам"><ArrowLeft size={20} /></a>
        <h1>Пробники</h1>
      </header>
      <article className="pp-exam-stage">
        <ProductIcon name="exam" size={140} className="pp-exam-art" />
        <div className="pp-exam-stage-copy">
          {time && <p className="pp-exam-time"><Clock3 size={16} /> {time}</p>}
          <h2>{title}</h2>
          <dl className="pp-exam-metrics">
            {taskTotal !== undefined && <div><dt>Заданий</dt><dd>{taskTotal}</dd></div>}
            {scoreMaximum !== undefined && <div><dt>Макс. балл</dt><dd>{scoreMaximum}</dd></div>}
          </dl>
        </div>
        <div className="pp-exam-actions">
          {resume && <button className="pp-exam-action" type="button" disabled={busy} onClick={resume}>Продолжить <ArrowRight size={17} /></button>}
          <button className="pp-exam-action" type="button" data-secondary={!!resume || undefined} disabled={busy} onClick={start}>{resume ? "Новый пробник" : "Начать пробник"} <ArrowRight size={17} /></button>
        </div>
      </article>
      {instructions && <p className="pp-exam-instructions">{instructions}</p>}
      {modes.length > 1 && <div className="pp-exam-options" role="group" aria-label="Формат пробника">
        {modes.map(({ id, title, description }) => (
          <button type="button" key={id} aria-pressed={id === selected} onClick={() => select?.(id)}>
            <span className="pp-exam-radio">{id === selected && <Check size={14} />}</span>
            <span><strong>{title}</strong><small>{description}</small></span>
          </button>
        ))}
      </div>}
      {history.length > 0 && <section className="pp-exam-history">
        <h2>Последние пробники</h2>
        <ul>{history.map(({ id, title, date, score, maximum }) =>
          <li key={id}>
            <span>{readResult
              ? <button className="pp-exam-history-open" type="button" onClick={() => void showResult(id)}
                  disabled={results[id] === "Загружаем результат…"}>{title}</button>
              : <strong>{title}</strong>}<small>{date}</small>
              {results[id] && <small role="status">{results[id]}</small>}</span>
            <span className="pp-exam-score">{score}{maximum !== undefined && <small>/{maximum}</small>}</span>
          </li>)}
        </ul>
      </section>}
    </section>
  );
}
