import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  ChevronRight,
  Clock3,
  Minus,
  X,
} from "lucide-react";
import { asset } from "../Home";
import { topics } from "../questions";
import { Formula, MathText, WorkedSolution } from "../Session";
import { bank } from "../store";
import type { ConceptProps } from "./model";
import { Album, Catalog, Solver } from "./Workbench";
import "./sport.css";

const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  timeZone: "UTC",
});
const shortDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});
const dayFormat = new Intl.DateTimeFormat("ru-RU", {
  weekday: "short",
  timeZone: "UTC",
});
const slots = ["I", "II", "III", "IV"];

function twoDigits(value: number) {
  return String(value).padStart(2, "0");
}

function byDate(day: string) {
  return new Date(day + "T12:00:00Z");
}

function runFigures(run: ConceptProps["result"]) {
  const written = run.items.filter(
    (item) => bank.get(item.id)?.format === "written",
  );
  const writtenScore = written.reduce(
    (score, item) => score + (item.selfScore ?? 0),
    0,
  );
  const writtenMax = written.reduce(
    (max, item) => max + (bank.get(item.id)?.maxScore ?? 0),
    0,
  );
  const writtenOnly = written.length > 0 && written.length === run.total;
  return {
    writtenScore,
    writtenMax,
    writtenOnly,
    featuredScore: writtenOnly ? writtenScore : run.correct,
    featuredMax: writtenOnly ? writtenMax : run.total - written.length,
  };
}

export default function Sport(props: ConceptProps) {
  const content = {
    home: <SportHome {...props} />,
    catalog: <SportCatalog {...props} />,
    solve: <SportSolve {...props} />,
    result: <SportResult {...props} />,
    competition: <SportCompetition {...props} />,
    awards: <SportAwards {...props} />,
  };
  return (
    <div className={`sp-root sp-screen-${props.screen}`}>
      {content[props.screen as keyof typeof content]}
    </div>
  );
}

function TrackLines() {
  return (
    <div className="sp-track-lines" aria-hidden="true">
      <i />
      <i />
      <i />
      <i />
    </div>
  );
}

function SportHome({
  state,
  league,
  result,
  question,
  go,
  start,
}: ConceptProps) {
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = byDate(league.week);
    date.setUTCDate(date.getUTCDate() + index);
    const key = date.toISOString().slice(0, 10);
    const count = state.history.filter(
      (run) => run.day === key && run.attempts > 0,
    ).length;
    return { date, key, count };
  });
  const goal = state.prefs.goal;
  const max = Math.max(1, ...days.map((day) => day.count));
  const lastRun = runFigures(result);
  return (
    <>
      <header className="sp-pagehead sp-home-head">
        <div>
          <p className="sp-index">Математика ОГЭ</p>
          <h1>На старт</h1>
        </div>
        <button
          className="sp-profile-link"
          onClick={() => go("profile")}
          aria-label="Открыть профиль"
        >
          <img width="40" height="40" src={asset(state.prefs.avatar)} alt="" />
          <span>
            <b>{state.xp} XP</b>
            <small>Мой профиль</small>
          </span>
          <ChevronRight size={17} aria-hidden="true" />
        </button>
      </header>
      <div className="sp-home-grid">
        <section className="sp-hero" aria-labelledby="sp-training-title">
          <div className="sp-start-title">
            <h2 id="sp-training-title">Следующий подход</h2>
            <span>Тренировка</span>
          </div>
          <div className="sp-start-position">
            <div className="sp-start-number">
              <span>Номер ОГЭ</span>
              <b>{twoDigits(question.no)}</b>
            </div>
            <div className="sp-start-event">
              <TrackLines />
              <div className="sp-start-coach">
                <img src={asset("tablet")} alt="" width="94" height="104" />
                <span>Боп рекомендует</span>
              </div>
              <h3>{topics[question.no - 1]}</h3>
              <p>{question.type}</p>
            </div>
          </div>
          <div className="sp-start-action">
            <button className="sp-button" onClick={() => start()}>
              Начать тренировку <ArrowRight size={19} aria-hidden="true" />
            </button>
            <span className="sp-start-lines" aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
            </span>
          </div>
        </section>
        <section className="sp-log" aria-labelledby="sp-log-title">
          <div className="sp-log-head">
            <h2 id="sp-log-title">Тренировки за неделю</h2>
            <span>
              {shortDate.format(days[0].date)} –{" "}
              {shortDate.format(days[6].date)}
            </span>
          </div>
          <div
            className="sp-week"
            role="list"
            aria-label="Число тренировок по дням"
          >
            {days.map(({ date, key, count }) => (
              <div
                className="sp-day"
                key={key}
                role="listitem"
                aria-label={`${dateFormat.format(date)}: ${count} тренировок`}
              >
                <b
                  aria-hidden="true"
                  className={count ? "sp-day-count" : "sp-day-empty"}
                >
                  {count || "–"}
                </b>
                <span className="sp-hourbar" aria-hidden="true">
                  <i style={{ blockSize: `${(count * 100) / max}%` }} />
                </span>
                <small aria-hidden="true">{dayFormat.format(date)}</small>
              </div>
            ))}
          </div>
          <div className="sp-goal">
            <label htmlFor="sp-daily-goal">Цель на день</label>
            <strong>
              {state.todaySolved} / {goal}
            </strong>
          </div>
          <progress
            id="sp-daily-goal"
            className="sp-progress"
            max={goal}
            value={Math.min(goal, state.todaySolved)}
          />
          <div className="sp-log-streak">
            <span>Дней подряд</span>
            <strong>{state.streak}</strong>
          </div>
        </section>
      </div>
      <div className="sp-home-end">
        <section aria-labelledby="sp-formats">
          <h2 id="sp-formats">Форматы тренировки</h2>
          <div className="sp-lane-menu">
            <button onClick={() => go("catalog")}>
              <span className="sp-lane-start" aria-hidden="true" />
              <span>
                <b>Каталог задач</b>
                <small>Выбери номер или тип</small>
              </span>
              <ArrowRight size={19} aria-hidden="true" />
            </button>
            <button onClick={() => go("exam")}>
              <span className="sp-lane-start" aria-hidden="true" />
              <span>
                <b>Пробный экзамен</b>
                <small>Варианты ОГЭ и результаты</small>
              </span>
              <ArrowRight size={19} aria-hidden="true" />
            </button>
            <button onClick={() => go("daily")}>
              <span className="sp-lane-start" aria-hidden="true" />
              <span>
                <b>Вызов дня</b>
                <small>Ежедневная подборка</small>
              </span>
              <ArrowRight size={19} aria-hidden="true" />
            </button>
          </div>
        </section>
        <section className="sp-last">
          <p className="sp-index">Последний результат</p>
          <strong>
            {lastRun.featuredScore}
            <small> / {lastRun.featuredMax}</small>
          </strong>
          {lastRun.writtenOnly && <span>Баллы по критериям</span>}
          <p>{result.title}</p>
          <button className="sp-link" onClick={() => go("result")}>
            Открыть протокол <ArrowRight size={16} aria-hidden="true" />
          </button>
        </section>
      </div>
    </>
  );
}

function SportCatalog({ start, go }: ConceptProps) {
  return (
    <>
      <header className="sp-pagehead sp-pagehead-line">
        <div>
          <h1>Каталог задач</h1>
          <p>Выбери номер ОГЭ, затем тип задания.</p>
        </div>
        <button className="sp-link" onClick={() => go("exam")}>
          К пробникам <ArrowRight size={17} aria-hidden="true" />
        </button>
      </header>
      <div className="sp-catalog">
        <Catalog start={start} />
      </div>
    </>
  );
}

function SportSolve(props: ConceptProps) {
  return (
    <>
      <header className="sp-solve-head">
        <button className="sp-link" onClick={() => props.go("catalog")}>
          <ArrowLeft size={17} aria-hidden="true" /> Каталог
        </button>
        <div>
          <span>{props.question.type}</span>
          <h1 aria-label={`Задание №${props.question.no}`}>
            <small>№</small>
            {twoDigits(props.question.no)}
          </h1>
        </div>
      </header>
      <Solver key={props.question.id} {...props} />
    </>
  );
}

function SportResult({ result, go, start }: ConceptProps) {
  const figures = runFigures(result);
  const review = result.items.find(
    (item) =>
      bank.get(item.id)?.format !== "written" &&
      (!item.correct || item.hinted || item.attempts > 1),
  );
  return (
    <>
      <header className="sp-finish">
        <TrackLines />
        <div className="sp-finish-copy">
          <p className="sp-index">
            {result.mode === "exam"
              ? "Пробный экзамен"
              : figures.writtenOnly
                ? "Самопроверка"
                : "Тренировка"}
          </p>
          <h1>Результат</h1>
          <strong>
            {figures.featuredScore}
            <small> / {figures.featuredMax}</small>
          </strong>
          <p>{figures.writtenOnly ? "Баллы по критериям" : "Заданий верно"}</p>
        </div>
        <img
          src={asset(figures.featuredScore ? "win" : "think")}
          alt=""
          width="200"
          height="230"
        />
      </header>
      <div className="sp-finish-log">
        <dl className="sp-finish-stats">
          {!figures.writtenOnly && (
            <div>
              <dt>Самостоятельно</dt>
              <dd>{result.independent}</dd>
            </div>
          )}
          <div>
            <dt>Попыток</dt>
            <dd>{result.attempts}</dd>
          </div>
          <div>
            <dt>Опыт</dt>
            <dd>
              +{result.xp} <small>XP</small>
            </dd>
          </div>
          {result.mode === "exam" && (
            <div>
              <dt>Баллы</dt>
              <dd>{result.score}</dd>
            </div>
          )}
          {!figures.writtenOnly && figures.writtenMax > 0 && (
            <div>
              <dt>Самопроверка</dt>
              <dd>
                {figures.writtenScore} / {figures.writtenMax}
              </dd>
            </div>
          )}
        </dl>
        <section className="sp-splits" aria-labelledby="sp-splits-title">
          <div className="sp-splits-head">
            <h2 id="sp-splits-title">По заданиям</h2>
            <time dateTime={result.day}>
              {dateFormat.format(byDate(result.day))}
            </time>
          </div>
          {result.items.map((item) => {
            const question = bank.get(item.id);
            const outcome =
              question?.format === "written"
                ? item.selfScore === undefined
                  ? "Без самооценки"
                  : `Самопроверка · ${item.selfScore}/${question.maxScore}`
                : item.correct
                  ? item.hinted
                    ? "С подсказкой"
                    : "Верно"
                  : item.attempts
                    ? "Ошибка"
                    : "Пропуск";
            return (
              <details key={item.id} className="sp-split">
                <summary>
                  <span className="sp-split-no">{twoDigits(item.no)}</span>
                  <strong>{question?.type ?? topics[item.no - 1]}</strong>
                  <span className={item.correct ? "sp-split-good" : ""}>
                    {outcome}
                  </span>
                  <ChevronRight size={16} aria-hidden="true" />
                </summary>
                {question && (
                  <div>
                    <p>
                      <MathText text={question.prompt} />
                    </p>
                    {question.formula && (
                      <Formula value={question.formula} block />
                    )}
                    <WorkedSolution question={question} />
                  </div>
                )}
              </details>
            );
          })}
        </section>
        <div className="sp-result-actions">
          <button className="sp-button" onClick={() => start(review?.id)}>
            {review ? "Повторить задание" : "Следующая тренировка"}{" "}
            <ArrowRight size={18} aria-hidden="true" />
          </button>
          <button className="sp-link" onClick={() => go("home")}>
            На главную
          </button>
        </div>
      </div>
    </>
  );
}

function SportCompetition({ league, go }: ConceptProps) {
  const first = byDate(league.week);
  const last = byDate(league.week);
  last.setUTCDate(last.getUTCDate() + 6);
  const dateSpan = `${shortDate.format(first)} – ${shortDate.format(last)}`;
  return (
    <>
      <header className="sp-pagehead sp-pagehead-line">
        <div>
          <h1>Соревнования</h1>
          <p>Недельный зачёт · {dateSpan}</p>
        </div>
        <button className="sp-link" onClick={() => go("season")}>
          Текущий сезон <ArrowRight size={17} aria-hidden="true" />
        </button>
      </header>
      <div className="sp-competition-grid">
        <section className="sp-league-mark">
          <div className="sp-engraved" aria-hidden="true">
            <span>ЛИГА</span>
            <b>{slots[league.index]}</b>
          </div>
          <h2>{league.league.title}</h2>
          <div className="sp-league-place">
            <strong>{league.rank}</strong>
            <p>
              Твоё место
              <br />
              <small>{league.xp} XP за неделю</small>
            </p>
          </div>
        </section>
        <section
          className="sp-scoreboard"
          aria-labelledby="sp-scoreboard-title"
        >
          <div className="sp-board-top">
            <h2 id="sp-scoreboard-title">Таблица недели</h2>
            <span>Демогруппа</span>
          </div>
          <table>
            <thead>
              <tr>
                <th scope="col">Место</th>
                <th scope="col">Участник</th>
                <th scope="col">XP</th>
                <th scope="col">
                  <span className="sp-sr">Переход</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {league.rows.map(({ name, rank, xp, player, change }) => (
                <tr key={rank} className={player ? "sp-player" : ""}>
                  <td>{twoDigits(rank)}</td>
                  <th scope="row">{name}</th>
                  <td>{xp}</td>
                  <td>
                    {change > 0 ? (
                      <ArrowUp size={17} aria-label="Повышение" />
                    ) : change < 0 ? (
                      <ArrowDown size={17} aria-label="Понижение" />
                    ) : (
                      <Minus size={15} aria-label="Остаётся в лиге" />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sp-board-key">
            <ArrowUp size={14} aria-hidden="true" /> Повышение{" "}
            <ArrowDown size={14} aria-hidden="true" /> Понижение
          </p>
        </section>
      </div>
      <div className="sp-comp-next">
        <button className="sp-link" onClick={() => go("daily")}>
          <Clock3 size={17} aria-hidden="true" /> Вызов дня{" "}
          <ArrowRight size={17} aria-hidden="true" />
        </button>
      </div>
    </>
  );
}

function SportAwards({ awards, go }: ConceptProps) {
  const count = awards.filter((award) => award.earned).length;
  const sample = awards.find((award) => award.earned);
  return (
    <>
      <header className="sp-pagehead sp-pagehead-line">
        <div>
          <h1>Достижения</h1>
          <p>Награды за тренировки, испытания и сезоны.</p>
        </div>
        <button className="sp-link" onClick={() => go("profile")}>
          Мой профиль <ArrowRight size={17} aria-hidden="true" />
        </button>
      </header>
      <div className="sp-awards-summary">
        <div>
          <p className="sp-index">Открыто наград</p>
          <strong>
            {count}
            <small> / {awards.length}</small>
          </strong>
        </div>
        {sample && (
          <div className="sp-awards-sample">
            <Check size={20} aria-hidden="true" />
            <span>
              <small>Из коллекции</small>
              <b>{sample.title}</b>
            </span>
          </div>
        )}
        {!sample && (
          <span className="sp-awards-sample">
            <X size={17} aria-hidden="true" /> Ещё нет наград
          </span>
        )}
      </div>
      <div className="sp-album">
        <Album awards={awards} />
      </div>
    </>
  );
}
