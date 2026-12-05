import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Check,
  ChevronRight,
  Flag,
  Flame,
  Play,
  Target,
  Ticket,
  Trophy,
  Zap,
} from "lucide-react";
import { questions, topics } from "../questions";
import { getDailyRankedRuns } from "../rewards";
import { localDay, shiftedDate } from "../store";
import { date, type ConceptProps } from "./model";
import { Album, Catalog, Solver } from "./Workbench";
import "./arcade.css";

const bop = (pose: "coach" | "win" | "think") =>
  `${import.meta.env.BASE_URL}bop/${pose}.webp`;
const dateLabel = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
});

function ArcadeHome({ start, go, question, state }: ConceptProps) {
  const rankedToday = getDailyRankedRuns(state.history).get(localDay(date));
  return (
    <>
      <div className="arc-lobby-bar">
        <span>Тренажёр ОГЭ</span>
        <div>
          <span>
            <Flame size={16} aria-hidden="true" /> {state.streak} дн.
          </span>
          <span>
            <Zap size={16} aria-hidden="true" /> {state.xp} XP
          </span>
        </div>
      </div>
      <section className="arc-lobby" aria-labelledby="arc-lobby-title">
        <div className="arc-lobby-flare" aria-hidden="true" />
        <img
          className="arc-lobby-bop"
          src={bop("coach")}
          alt=""
          width={657}
          height={680}
          fetchPriority="high"
        />
        <div className="arc-lobby-copy">
          <p>Раунд с Бопом</p>
          <h1 id="arc-lobby-title">
            Твой <br />
            ход!
          </h1>
          <p className="arc-lobby-task">
            №{question.no} · {topics[question.no - 1]}
          </p>
        </div>
        <button
          className="arc-main-button arc-lobby-action"
          onClick={() => start(question.id)}
        >
          <Play size={18} fill="currentColor" aria-hidden="true" /> Начать раунд
        </button>
      </section>
      <section className="arc-missions" aria-label="Режимы игры">
        <button onClick={() => go("daily")}>
          <CalendarDays size={23} aria-hidden="true" />
          <span>
            <b>Вызов дня</b>
            <small>
              {rankedToday
                ? `${rankedToday.correct}/${rankedToday.total} в зачёте`
                : "Один зачётный подход"}
            </small>
          </span>
          <ChevronRight size={18} aria-hidden="true" />
        </button>
        <button onClick={() => go("catalog")}>
          <Target size={23} aria-hidden="true" />
          <span>
            <b>Выбрать задание</b>
            <small>Номера ОГЭ 1–25</small>
          </span>
          <ChevronRight size={18} aria-hidden="true" />
        </button>
        <button onClick={() => go("exam")}>
          <Flag size={23} aria-hidden="true" />
          <span>
            <b>Пробник</b>
            <small>Решение на время</small>
          </span>
          <ChevronRight size={18} aria-hidden="true" />
        </button>
      </section>
    </>
  );
}

function ArcadeCatalog({ start }: ConceptProps) {
  return (
    <>
      <header className="arc-screen-title arc-level-head">
        <div>
          <p>Практика по номерам</p>
          <h1>Выбор задания</h1>
        </div>
        <span className="arc-level-index">01–25</span>
      </header>
      <Catalog start={start} />
    </>
  );
}

function ArcadeSolve(props: ConceptProps) {
  return (
    <>
      <header className="arc-screen-title arc-round-head">
        <div>
          <p>{topics[props.question.no - 1]}</p>
          <h1>Игровой раунд</h1>
        </div>
      </header>
      <Solver {...props} />
    </>
  );
}

function ArcadeResult({ result, go, start, question }: ConceptProps) {
  const item = result.items.at(-1);
  const exam = result.mode === "exam";
  const selfScored =
    !exam && result.total === 1 && item?.selfScore !== undefined;
  const points = exam || selfScored;
  const score = exam
    ? result.score
    : selfScored
      ? (item.selfScore ?? 0)
      : result.correct;
  const max = points
    ? result.items.reduce(
        (total, entry) =>
          total + (questions.find(({ id }) => id === entry.id)?.maxScore ?? 1),
        0,
      )
    : result.total;
  const success = score > 0;
  const advance = selfScored ? score === max : success;
  const tryAgain = item?.id ?? question.id;
  const nextIndex =
    (questions.findIndex(({ id }) => id === tryAgain) + 1) % questions.length;
  const nextQuestion = questions[nextIndex]?.id ?? question.id;
  return (
    <>
      <header className="arc-screen-title arc-result-head">
        <h1>{exam ? "Результат пробника" : "Результат раунда"}</h1>
        <p>{result.title}</p>
      </header>
      <section className="arc-result-stage" data-success={success}>
        <div className="arc-result-burst" aria-hidden="true" />
        <img
          src={bop(success ? "win" : "think")}
          alt=""
          width={success ? 444 : 680}
          height={success ? 680 : 631}
        />
        <div className="arc-result-score">
          <p>
            {selfScored
              ? "Самооценка"
              : exam
                ? "По итогам пробника"
                : success
                  ? "Есть точное попадание!"
                  : "Попробуем ещё раз?"}
          </p>
          <strong>
            {score}
            <small>из {max}</small>
          </strong>
          <span>{points ? "баллов" : "верно"}</span>
        </div>
        <div className="arc-result-gain">
          <Zap size={19} aria-hidden="true" /> <b>+{result.xp} XP</b>
        </div>
      </section>
      <ul className="arc-result-facts">
        <li>
          <Check size={17} aria-hidden="true" />
          <span>Самостоятельно</span>
          <strong>{result.independent}</strong>
        </li>
        <li>
          <Target size={17} aria-hidden="true" />
          <span>Попыток</span>
          <strong>{result.attempts}</strong>
        </li>
      </ul>
      <div className="arc-result-actions">
        <button
          className="arc-main-button"
          onClick={() =>
            exam ? go("exam") : start(advance ? nextQuestion : tryAgain)
          }
        >
          {exam
            ? "К пробникам"
            : advance
              ? "Следующий раунд"
              : "Повторить задание"}{" "}
          <ArrowRight size={18} aria-hidden="true" />
        </button>
        <button className="arc-text-action" onClick={() => go("awards")}>
          <Ticket size={17} aria-hidden="true" /> В коллекцию
        </button>
      </div>
    </>
  );
}

function ArcadeCompetition({ league, go }: ConceptProps) {
  const week = new Date(`${league.week}T12:00:00`);
  const sunday = dateLabel.format(shiftedDate(6, week));
  const podium = league.rows.slice(0, 3);
  return (
    <>
      <header className="arc-screen-title arc-arena-head">
        <p>Зачёт до {sunday}</p>
        <h1>Турниры</h1>
      </header>
      <div className="arc-arena-columns">
        <section className="arc-arena">
          <header>
            <Trophy size={22} aria-hidden="true" />
            <h2>{league.league.title}</h2>
          </header>
          <ol className="arc-podium" aria-label="Первые три места">
            {podium.map((row) => (
              <li
                className="arc-podium-player"
                data-rank={row.rank}
                data-player={row.player}
                key={row.rank}
              >
                <span>{row.name}</span>
                <b>{row.rank}</b>
                <small>{row.xp} XP</small>
              </li>
            ))}
          </ol>
          <div className="arc-arena-foot">
            <span>
              Твоё место <strong>{league.rank}</strong>
            </span>
            <span>
              <strong>{league.xp}</strong> XP
            </span>
          </div>
        </section>
        <section className="arc-standings">
          <h2>Таблица недели</h2>
          <p>Демонстрационные соперники</p>
          <ol>
            {league.rows.map(({ rank, xp, player, name, change }) => (
              <li key={rank} data-player={player}>
                <b>{rank}</b>
                <span>{name}</span>
                {change > 0 ? (
                  <ArrowUpRight size={15} aria-label="Зона повышения" />
                ) : change < 0 ? (
                  <ArrowDownRight size={15} aria-label="Зона понижения" />
                ) : (
                  <span aria-hidden="true" />
                )}
                <strong>{xp} XP</strong>
              </li>
            ))}
          </ol>
        </section>
      </div>
      <div className="arc-arena-links">
        <button onClick={() => go("daily")}>
          <CalendarDays size={19} aria-hidden="true" /> Вызов дня{" "}
          <ChevronRight size={17} aria-hidden="true" />
        </button>
        <button onClick={() => go("season")}>
          <Flag size={19} aria-hidden="true" /> Текущий сезон{" "}
          <ChevronRight size={17} aria-hidden="true" />
        </button>
      </div>
    </>
  );
}

function ArcadeAwards({ awards }: ConceptProps) {
  const earned = awards.filter((award) => award.earned).length;
  return (
    <>
      <header className="arc-screen-title arc-album-head">
        <div>
          <p>Награды за тренировки</p>
          <h1>Коллекция</h1>
        </div>
        <div className="arc-album-count">
          <strong>{earned}</strong>
          <span>из {awards.length}</span>
        </div>
      </header>
      <Album awards={awards} />
    </>
  );
}

export default function Arcade(props: ConceptProps) {
  const { screen } = props;
  return (
    <div
      className={`arc-board arc-${screen}`}
      data-motion={props.state.prefs.motion ? "on" : "off"}
    >
      {screen === "home" && <ArcadeHome {...props} />}
      {screen === "catalog" && <ArcadeCatalog {...props} />}
      {screen === "solve" && <ArcadeSolve {...props} />}
      {screen === "result" && <ArcadeResult {...props} />}
      {screen === "competition" && <ArcadeCompetition {...props} />}
      {screen === "awards" && <ArcadeAwards {...props} />}
    </div>
  );
}
