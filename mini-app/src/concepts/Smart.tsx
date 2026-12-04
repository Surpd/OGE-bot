import { useId, useState } from "react";
import {
  ArrowDownRight,
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronRight,
  Minus,
  Plus,
} from "lucide-react";
import { asset } from "../Home";
import { Formula, MathText } from "../MathText";
import { Materials, WorkedSolution } from "../Session";
import { bank } from "../store";
import { Album, Catalog, Solver } from "./Workbench";
import type { ConceptProps } from "./model";
import "./smart.css";

function GraphExperiment({ start }: Pick<ConceptProps, "start">) {
  const [slope, setSlope] = useState(1);
  const clip = useId();
  const slopeText =
    slope === -1
      ? "−x"
      : slope === 0
        ? "0"
        : slope === 1
          ? "x"
          : `${String(slope).replace("-", "−")}x`;
  const extent = Math.min(5.85, 3.9 / (Math.abs(slope) || 1));
  const pointX = 1;
  const pointY = slope;
  return (
    <section className="sm-graph" aria-labelledby="sm-graph-title">
      <header className="sm-graph-heading">
        <div>
          <h2 id="sm-graph-title">Наклон прямой</h2>
          <p>Меняй коэффициент k и следи за точкой.</p>
        </div>
        <output className="sm-equation" aria-live="polite">
          y = {slopeText}
        </output>
      </header>
      <svg
        viewBox="0 0 312 196"
        role="img"
        aria-label={`График y = ${slopeText}. Отмечена точка (1; ${slope}).`}
      >
        <defs>
          <clipPath id={clip}>
            <rect x="25" y="12" width="262" height="172" />
          </clipPath>
        </defs>
        <g className="sm-grid-line">
          {Array.from({ length: 11 }, (_, i) => (
            <line key={i} x1={46 + i * 22} y1="15" x2={46 + i * 22} y2="183" />
          ))}
          {Array.from({ length: 7 }, (_, i) => (
            <line key={i} x1="25" y1={33 + i * 22} x2="287" y2={33 + i * 22} />
          ))}
        </g>
        <g className="sm-axes">
          <path d="M25 99H293m-5-4 5 4-5 4M156 184V8m-4 5 4-5 4 5" />
        </g>
        <g className="sm-axis-label">
          <text x="298" y="108">
            x
          </text>
          <text x="163" y="15">
            y
          </text>
          <text x="144" y="113">
            0
          </text>
          <text x="197" y="113">
            2
          </text>
          <text x="106" y="113">
            −2
          </text>
          <text x="141" y="57">
            2
          </text>
          <text x="137" y="146">
            −2
          </text>
        </g>
        <g clipPath={`url(#${clip})`}>
          <path
            className="sm-plot"
            d={`M${156 - extent * 22} ${99 + slope * extent * 22}L${156 + extent * 22} ${99 - slope * extent * 22}`}
          />
          <path
            className="sm-guide"
            d={`M156 ${99 - pointY * 22}H${156 + pointX * 22}V99`}
          />
          <circle
            className="sm-dot"
            cx={156 + pointX * 22}
            cy={99 - pointY * 22}
            r="5"
          />
        </g>
      </svg>
      <div className="sm-graph-controls">
        <div
          className="sm-stepper"
          role="group"
          aria-label="Коэффициент наклона"
        >
          <button
            type="button"
            aria-label="Уменьшить коэффициент"
            onClick={() => setSlope(slope - 1)}
            disabled={slope <= -2}
          >
            <Minus size={17} />
          </button>
          <output>k = {slope < 0 ? `−${-slope}` : slope}</output>
          <button
            type="button"
            aria-label="Увеличить коэффициент"
            onClick={() => setSlope(slope + 1)}
            disabled={slope >= 2}
          >
            <Plus size={17} />
          </button>
        </div>
        <button
          className="sm-text-button"
          type="button"
          onClick={() => start("11-1")}
        >
          Задание №11 <ArrowDownRight size={17} />
        </button>
      </div>
    </section>
  );
}

function Tutor({
  children,
  result = false,
}: {
  children: string;
  result?: boolean;
}) {
  return (
    <aside className="sm-tutor">
      <img
        alt=""
        src={asset(result ? "win" : "think")}
        width="82"
        height="82"
      />
      <p>
        <strong>Боп</strong>
        {children}
      </p>
    </aside>
  );
}

function SmartHome({ go, start, state }: ConceptProps) {
  const remaining = Math.max(0, state.prefs.goal - state.todaySolved);
  return (
    <>
      <div className="sm-home-spread">
        <header className="sm-home-intro">
          <h1>
            Математика
            <br />в действии
          </h1>
          <p>Проверь идею на графике и закрепи её заданием ОГЭ.</p>
          <button className="sm-primary" type="button" onClick={() => start()}>
            К практике <ArrowRight size={18} />
          </button>
          <Tutor>
            Если k меняет знак, прямая начинает наклоняться в другую сторону.
            Проверь!
          </Tutor>
        </header>
        <GraphExperiment start={start} />
      </div>
      <section className="sm-today">
        <header>
          <h2>План на сегодня</h2>
          <span>
            {state.todaySolved} из {state.prefs.goal}
          </span>
        </header>
        <progress
          max={state.prefs.goal}
          value={Math.min(state.prefs.goal, state.todaySolved)}
          aria-label="Решено заданий сегодня"
        />
        <p>
          {remaining
            ? `До цели осталось: ${remaining}`
            : "Цель на сегодня выполнена"}
        </p>
        <div className="sm-shortcuts">
          <button type="button" onClick={() => go("daily")}>
            <span>
              <b>Вызов дня</b>
              <small>Короткий набор задач</small>
            </span>
            <ChevronRight size={18} />
          </button>
          <button type="button" onClick={() => go("exam")}>
            <span>
              <b>Пробный экзамен</b>
              <small>Задания ОГЭ на время</small>
            </span>
            <ChevronRight size={18} />
          </button>
        </div>
      </section>
    </>
  );
}

function SmartCatalog({ start, go }: ConceptProps) {
  return (
    <>
      <header className="sm-page-heading sm-catalog-heading">
        <div>
          <h1>Каталог задач</h1>
          <p>Выбери раздел, номер и нужный тип задания.</p>
        </div>
        <button
          className="sm-text-button"
          type="button"
          onClick={() => go("exam")}
        >
          К пробникам <ArrowRight size={17} />
        </button>
      </header>
      <Catalog start={start} />
    </>
  );
}

function SmartSolve(props: ConceptProps) {
  return (
    <div className="sm-worksheet">
      <header className="sm-sheet-heading">
        <button
          className="sm-text-button"
          aria-label="Вернуться в каталог"
          type="button"
          onClick={() => props.go("catalog")}
        >
          <ArrowLeft size={18} /> Каталог
        </button>
        <h1>Решение задачи</h1>
      </header>
      <Solver key={props.question.id} {...props} />
    </div>
  );
}

function SmartResult({ result, go, start }: ConceptProps) {
  const short = result.items.filter((item) => item.no <= 19);
  const written = result.items.filter((item) => item.no > 19);
  const writtenScore = written.reduce(
    (sum, item) => sum + (item.selfScore ?? 0),
    0,
  );
  const writtenReviewed = written.filter(
    (item) => item.selfScore !== undefined,
  ).length;
  const finished =
    short.every((item) => item.correct) && writtenReviewed === written.length;
  const retry = short.find(
    (item) => !item.correct || item.hinted || item.attempts > 1,
  );
  const returnTo =
    result.mode === "daily"
      ? "daily"
      : result.mode === "season"
        ? "season"
        : "catalog";
  const returnLabel =
    returnTo === "daily"
      ? "К вызову дня"
      : returnTo === "season"
        ? "К сезону"
        : "Выбрать тему";
  return (
    <>
      <header className="sm-page-heading">
        <h1>Разбор тренировки</h1>
        <p>{result.title}</p>
      </header>
      <div className="sm-result-spread">
        <section className="sm-result-review" aria-label="Разбор по заданиям">
          {result.items.map((item, index) => {
            const task = bank.get(item.id);
            if (!task) return null;
            const reviewed = item.no > 19 && item.selfScore !== undefined;
            const status = reviewed
              ? `Самооценка ${item.selfScore}/2`
              : item.correct
                ? "Верно"
                : item.attempts
                  ? "К разбору"
                  : "Без ответа";
            return (
              <details
                className="sm-proof"
                key={item.id}
                open={index === 0 || undefined}
              >
                <summary>
                  <span className="sm-task-number">{item.no}</span>
                  <b>{task.type}</b>
                  <span
                    className={
                      reviewed
                        ? "sm-proof-reviewed"
                        : item.correct
                          ? "sm-proof-correct"
                          : "sm-proof-status"
                    }
                  >
                    {item.correct && <Check size={15} />}
                    {status}
                  </span>
                  <ChevronRight
                    size={17}
                    className="sm-proof-chevron"
                    aria-hidden="true"
                  />
                </summary>
                <div className="sm-proof-body">
                  <p>
                    <MathText text={task.prompt} />
                  </p>
                  {task.formula && <Formula value={task.formula} block />}
                  <Materials question={task} />
                  {item.answer && (
                    <p>
                      <strong>Твой ответ:</strong>{" "}
                      <MathText text={item.answer} />
                    </p>
                  )}
                  {task.solutionImage ? (
                    <WorkedSolution question={task} />
                  ) : (
                    <>
                      <p>
                        <strong>Ход решения</strong>
                        <br />
                        <MathText text={task.solution} />
                      </p>
                      <p className="sm-proof-answer">
                        <b>Ответ</b>
                        <MathText text={task.answer} />
                      </p>
                    </>
                  )}
                </div>
              </details>
            );
          })}
        </section>
        <aside className="sm-result-summary">
          <h2>
            {short.length
              ? `${short.filter((item) => item.correct).length} из ${short.length} верно`
              : "Письменная часть"}
          </h2>
          <dl>
            {!!short.length && (
              <div>
                <dt>Самостоятельно</dt>
                <dd>{result.independent}</dd>
              </div>
            )}
            <div>
              <dt>Попыток</dt>
              <dd>{result.attempts}</dd>
            </div>
            {!!written.length && (
              <>
                <div>
                  <dt>Самопроверка</dt>
                  <dd>
                    {writtenReviewed} из {written.length}
                  </dd>
                </div>
                <div>
                  <dt>Баллы по самооценке</dt>
                  <dd>
                    {writtenScore} из {written.length * 2}
                  </dd>
                </div>
              </>
            )}
            {result.mode === "exam" && (
              <div>
                <dt>Первичные баллы</dt>
                <dd>{result.score}</dd>
              </div>
            )}
          </dl>
          <Tutor result={finished}>
            {finished
              ? "Хорошая работа. Сверь свои шаги с разбором."
              : "Разверни задачу и найди шаг, с которого стоит начать повторение."}
          </Tutor>
          {retry && (
            <button
              className="sm-primary"
              type="button"
              onClick={() => start(retry.id)}
            >
              Повторить задание <ArrowRight size={17} />
            </button>
          )}
          <button
            className={retry ? "sm-text-button" : "sm-primary"}
            type="button"
            onClick={() => go(returnTo)}
          >
            {returnLabel} <ArrowRight size={17} />
          </button>
        </aside>
      </div>
    </>
  );
}

function SmartCompetition({ go, league }: ConceptProps) {
  return (
    <>
      <header className="sm-page-heading">
        <h1>Соревнования</h1>
        <p>В ежедневном вызове важны верные ответы, в лиге — опыт за неделю.</p>
      </header>
      <div className="sm-competition-grid">
        <section className="sm-challenges" aria-label="Турниры">
          <div className="sm-challenge-main">
            <h2>Вызов дня</h2>
            <p>Реши ежедневную подборку и узнай свой результат.</p>
            <button
              className="sm-primary"
              type="button"
              onClick={() => go("daily")}
            >
              Открыть вызов <ArrowRight size={17} />
            </button>
          </div>
          <button
            className="sm-season"
            type="button"
            onClick={() => go("season")}
          >
            <span>
              <b>Сезон</b>
              <small>Тематическая подборка</small>
            </span>
            <ArrowRight size={18} />
          </button>
        </section>
        <section className="sm-league" aria-labelledby="sm-league-title">
          <header>
            <div>
              <h2 id="sm-league-title">{league.league.title}</h2>
              <p>Недельный рейтинг · демогруппа</p>
            </div>
            <span className="sm-league-place">{league.rank}-е место</span>
          </header>
          <table aria-labelledby="sm-league-title">
            <thead>
              <tr>
                <th scope="col">Место</th>
                <th scope="col">Участник</th>
                <th scope="col">XP</th>
              </tr>
            </thead>
            <tbody>
              {league.rows.map((row) => (
                <tr
                  key={row.name}
                  className={row.player ? "sm-rank-self" : undefined}
                >
                  <td>{row.rank}</td>
                  <th scope="row">
                    {row.name}
                    {row.change === 1 && (
                      <span className="sm-promotion">Повышение</span>
                    )}
                  </th>
                  <td>{row.xp}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </>
  );
}

function SmartAwards({ awards }: ConceptProps) {
  const earned = awards.filter((award) => award.earned).length;
  return (
    <>
      <header className="sm-page-heading sm-album-heading">
        <div>
          <h1>Коллекция</h1>
          <p>Достижения за темы, тренировки и испытания.</p>
        </div>
        <p className="sm-album-count">
          <strong>{earned}</strong> из {awards.length} получено
        </p>
      </header>
      <Album awards={awards} />
    </>
  );
}

export default function Smart(props: ConceptProps) {
  return (
    <div className={`sm-shell sm-${props.screen}`}>
      {props.screen === "home" && <SmartHome {...props} />}
      {props.screen === "catalog" && <SmartCatalog {...props} />}
      {props.screen === "solve" && <SmartSolve {...props} />}
      {props.screen === "result" && <SmartResult {...props} />}
      {props.screen === "competition" && <SmartCompetition {...props} />}
      {props.screen === "awards" && <SmartAwards {...props} />}
    </div>
  );
}
