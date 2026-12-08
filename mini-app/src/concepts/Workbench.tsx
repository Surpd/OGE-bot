import { useRef, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Delete } from "lucide-react";
import { Dialog } from "@base-ui/react/dialog";
import { questions, topics } from "../questions";
import { Formula, MathText, Materials, WorkedSolution } from "../Session";
import { canonical, checkAnswer } from "../session-model";
import type { AwardCategory, AwardProgress, Rarity } from "../rewards";
import type { ConceptProps } from "./model";

export function Solver({ question: q, finish }: ConceptProps) {
  const [answer, setAnswer] = useState(""),
    [attempts, setAttempts] = useState(0),
    [hint, setHint] = useState(false);
  const [phase, setPhase] = useState<"edit" | "correct" | "failed" | "rubric">(
      "edit",
    ),
    [message, setMessage] = useState("");
  const written = q.format === "written";
  function submit() {
    if (canonical(q, answer) === null) {
      setMessage(
        q.options
          ? "Выбери вариант ответа."
          : written
            ? "Запиши своё решение."
            : q.format === "code"
              ? "Проверь количество цифр и их порядок."
              : "Проверь формат ответа.",
      );
      return;
    }
    const count = attempts + 1;
    setAttempts(count);
    setMessage("");
    if (written) {
      setPhase("rubric");
      return;
    }
    if (checkAnswer(q, answer)) {
      setPhase("correct");
      return;
    }
    if (count === 2) {
      setPhase("failed");
      return;
    }
    setMessage("Пока не получилось. Осталась одна попытка.");
    setAnswer("");
  }
  return (
    <div className="wb-solver">
      <section className="wb-condition">
        <div className="wb-meta">
          № {q.no} · {q.type}
        </div>
        <h2>
          <MathText text={q.prompt} />
        </h2>
        {q.formula && <Formula value={q.formula} block />}
        <Materials question={q} />
      </section>
      {phase === "edit" ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          {q.options && (
            <div className="wb-options">
              {q.options.map((s, i) => (
                <button
                  type="button"
                  aria-pressed={answer === String(i + 1)}
                  key={s}
                  onClick={() => setAnswer(String(i + 1))}
                >
                  {i + 1}. <MathText text={s} />
                </button>
              ))}
            </div>
          )}
          <label className="wb-label" htmlFor="wb-answer">
            {written ? "Твоё решение" : "Твой ответ"}
          </label>
          {written ? (
            <textarea
              id="wb-answer"
              className="wb-answer"
              rows={4}
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
            />
          ) : (
            <input
              id="wb-answer"
              className="wb-answer"
              autoComplete="off"
              inputMode="none"
              value={answer}
              placeholder={
                q.options
                  ? "Номер варианта"
                  : q.format === "code"
                    ? "Цифры подряд"
                    : "Введите ответ"
              }
              onChange={(e) => setAnswer(e.target.value)}
            />
          )}
          {!written && !q.options && (
            <div className="wb-keys" aria-label="Математическая клавиатура">
              {[
                "1",
                "2",
                "3",
                "−",
                "4",
                "5",
                "6",
                ",",
                "7",
                "8",
                "9",
                "⌫",
                "0",
              ].map((k) => (
                <button
                  type="button"
                  key={k}
                  aria-label={k === "⌫" ? "Стереть последнюю цифру" : k}
                  onClick={() =>
                    setAnswer((v) => (k === "⌫" ? v.slice(0, -1) : v + k))
                  }
                >
                  {k === "⌫" ? <Delete size={19} /> : k}
                </button>
              ))}
            </div>
          )}
          {message && (
            <p role="status" className="wb-feedback">
              {message}
            </p>
          )}
          {hint && (
            <aside className="wb-feedback">
              <strong>Подсказка Бопа</strong>
              <p>
                <MathText text={q.hint} />
              </p>
            </aside>
          )}
          <div className="wb-actions">
            <button className="wb-primary" type="submit">
              {written ? "Сверить решение" : "Проверить ответ"}{" "}
              <ArrowRight size={17} />
            </button>
            {!hint && (
              <button type="button" onClick={() => setHint(true)}>
                Подсказка
              </button>
            )}
          </div>
        </form>
      ) : (
        <div className="wb-feedback" role="status" data-state={phase}>
          <h2>
            {phase === "correct"
              ? "Верно!"
              : phase === "failed"
                ? "Разберём решение"
                : "Сверь своё решение"}
          </h2>
          <p>Твой ответ · {answer}</p>
          <WorkedSolution question={q} />
          {phase === "rubric" ? (
            <>
              <p>{q.criteria?.join(" ")}</p>
              <strong>Сколько баллов по критериям?</strong>
              <div className="wb-actions">
                {Array.from({ length: (q.maxScore ?? 2) + 1 }, (_, i) => (
                  <button
                    key={i}
                    onClick={() => finish(false, hint, attempts, answer, i)}
                  >
                    {i}
                  </button>
                ))}
              </div>
            </>
          ) : (
            <button
              className="wb-primary"
              onClick={() =>
                finish(phase === "correct", hint, attempts, answer)
              }
            >
              К результату <ArrowRight size={17} />
            </button>
          )}
        </div>
      )}
    </div>
  );
}

const groups = [
  { title: "Сюжеты", from: 1, to: 5 },
  { title: "Алгебра", from: 6, to: 14 },
  { title: "Геометрия", from: 15, to: 19 },
  { title: "Часть 2", from: 20, to: 25 },
];
export function Catalog({ start }: { start: ConceptProps["start"] }) {
  const [number, select] = useState(9);
  const group = groups.find((g) => number >= g.from && number <= g.to)!;
  const variants = questions.filter((q) => q.no === number);
  return (
    <div className="wb-catalog">
      <div className="wb-groups">
        {groups.map((g) => (
          <button
            key={g.from}
            aria-pressed={group === g}
            onClick={() => select(g.from)}
          >
            {g.title}
          </button>
        ))}
      </div>
      <div className="wb-numbers" aria-label="Номер ОГЭ">
        {Array.from(
          { length: group.to - group.from + 1 },
          (_, i) => i + group.from,
        ).map((n) => (
          <button
            key={n}
            aria-label={"Номер " + n}
            aria-pressed={number === n}
            onClick={() => select(n)}
          >
            {String(n).padStart(2, "0")}
          </button>
        ))}
      </div>
      <div className="wb-types">
        <h2>
          № {number} · {topics[number - 1]}
        </h2>
        {variants.map((q, i) => {
          const siblings = variants.filter((v) => v.type === q.type);
          return (
            <button key={q.id} onClick={() => start(q.id)}>
              <span className="wb-serial">
                {String(i + 1).padStart(2, "0")}
              </span>
              <span>
                {q.type}
                <small>
                  {siblings.length > 1
                    ? "Вариант " + (siblings.indexOf(q) + 1) + " · "
                    : ""}
                  {q.format === "written"
                    ? "Развёрнутое решение"
                    : "Короткий ответ"}
                </small>
              </span>
              <ArrowRight size={17} />
            </button>
          );
        })}
      </div>
    </div>
  );
}

const categories: Record<AwardCategory, string> = {
  practice: "Практика",
  topics: "Номера",
  daily: "Испытания",
  season: "Сезоны",
  secret: "Секреты",
};
const rarities: Record<Rarity, string> = {
  common: "Обычная",
  rare: "Редкая",
  epic: "Эпическая",
  legendary: "Легендарная",
  secret: "Секретная",
};
const marks: Record<AwardCategory, string> = {
  practice: "ПР",
  topics: "№",
  daily: "ДН",
  season: "СЗ",
  secret: "?",
};
export function Album({ awards }: { awards: AwardProgress[] }) {
  const [category, setCategory] = useState("all"),
    [rarity, setRarity] = useState("all"),
    [page, setPage] = useState(0),
    [detail, setDetail] = useState<AwardProgress | null>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  const family = (a: AwardProgress) =>
    a.id.split("-")[0].replace(/^topicSpaced/, "topic");
  const series = detail
    ? awards.filter((a) => family(a) === family(detail))
    : [];
  const sorted = [...awards].sort(
    (a, b) => Number(b.earned) - Number(a.earned),
  );
  const list = sorted.filter(
    (a) =>
      (category === "all" || category === a.category) &&
      (rarity === "all" || rarity === a.rarity),
  );
  const pages = Math.ceil(list.length / 8);
  const hidden = (a: AwardProgress) => a.rarity === "secret" && !a.earned;
  return (
    <div className="wb-album">
      <div className="wb-filter">
        <label>
          Серия
          <select
            aria-label="Серия"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(0);
            }}
          >
            <option value="all">Все серии</option>
            {Object.entries(categories).map(([v, n]) => (
              <option key={v} value={v}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <label>
          Редкость
          <select
            aria-label="Редкость"
            value={rarity}
            onChange={(e) => {
              setRarity(e.target.value);
              setPage(0);
            }}
          >
            <option value="all">Любая</option>
            {Object.entries(rarities).map(([v, n]) => (
              <option key={v} value={v}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="wb-awards">
        {list.slice(8 * page, 8 * page + 8).map((a) => (
          <button
            className="wb-award"
            key={a.id}
            data-rarity={a.rarity}
            data-earned={a.earned}
            onClick={(e) => {
              opener.current = e.currentTarget;
              setDetail(a);
            }}
          >
            <span className="wb-stamp" aria-hidden="true">
              <small>{marks[a.category]}</small>
              <b>{String(awards.indexOf(a) + 1).padStart(3, "0")}</b>
            </span>
            <span>
              <strong>{hidden(a) ? "Секретная награда" : a.title}</strong>
              <small>
                {rarities[a.rarity]} ·{" "}
                {a.earned
                  ? "получена"
                  : hidden(a)
                    ? "скрыта"
                    : Math.min(a.current, a.target) + " / " + a.target}
              </small>
            </span>
          </button>
        ))}
      </div>
      {!list.length && <p>В этой серии пока нет наград выбранной редкости.</p>}
      {pages > 0 && (
        <div className="wb-pages">
          <button
            aria-label="Предыдущая страница"
            disabled={page === 0}
            onClick={() => setPage((p) => p - 1)}
          >
            <ChevronLeft />
          </button>
          <span>
            {page + 1} / {pages} · {list.length} наград
          </span>
          <button
            aria-label="Следующая страница"
            disabled={page + 1 >= pages}
            onClick={() => setPage((p) => p + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      )}
      <Dialog.Root
        open={!!detail}
        onOpenChange={(v) => {
          if (!v) setDetail(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Backdrop className="lab-overlay" />
          <Dialog.Popup className="lab-dialog" finalFocus={opener}>
            {detail && (
              <>
                <small>
                  {rarities[detail.rarity]} · {categories[detail.category]}
                </small>
                <Dialog.Title>
                  {hidden(detail) ? "Секретная награда" : detail.title}
                </Dialog.Title>
                {!hidden(detail) && series.length > 1 && (
                  <strong>
                    Ступень {series.indexOf(detail) + 1} из {series.length}
                  </strong>
                )}
                <Dialog.Description>
                  {hidden(detail)
                    ? "Условие откроется после получения."
                    : detail.description}
                </Dialog.Description>
                {!hidden(detail) && (
                  <p>
                    {Math.min(detail.current, detail.target)} из {detail.target}{" "}
                    · {detail.earned ? "Получена" : "В процессе"}
                  </p>
                )}
                <Dialog.Close>Закрыть</Dialog.Close>
              </>
            )}
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
