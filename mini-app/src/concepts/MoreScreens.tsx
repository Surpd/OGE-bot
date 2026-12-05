import { ArrowRight } from "lucide-react";
import { getDailyRankedRuns, SEASON_NAMES } from "../rewards";
import { challengeIds, localDay, shiftedDate } from "../store";
import { date, titles, type ConceptProps } from "./model";

export default function MoreScreens({
  screen,
  state,
  awards,
  go,
  launch,
}: ConceptProps & {
  launch: (mode: string, ids: string[], title: string) => void;
}) {
  const exams = state.history.filter((r) => r.mode === "exam");
  const week = Array.from({ length: 7 }, (_, i) =>
    localDay(shiftedDate(i - 6, date)),
  );
  const daily = getDailyRankedRuns(state.history),
    season = state.history.filter(
      (r) =>
        r.mode === "season" && r.day.startsWith(localDay(date).slice(0, 7)),
    );
  const mode = screen === "season" ? "season" : "daily",
    ids = challengeIds(mode, date);
  return (
    <article className="lab-extra">
      <h1>
        {screen === "season" ? SEASON_NAMES[date.getMonth()] : titles[screen]}
      </h1>
      {screen === "profile" && (
        <>
          <img
            className="lab-portrait"
            src="./bop/avatar.webp"
            alt="Боп"
            width="100"
            height="100"
          />
          <h2>Уровень {1 + Math.floor(state.xp / 150)}</h2>
          <p>
            {state.xp} XP · ещё {150 - (state.xp % 150)} XP до следующего уровня
          </p>
          <progress
            value={state.xp % 150}
            max={150}
            aria-label="Опыт текущего уровня"
          />
          <dl>
            <div>
              <dt>Дней подряд</dt>
              <dd>{state.streak}</dd>
            </div>
            <div>
              <dt>Завершено тренировок</dt>
              <dd>{state.history.length}</dd>
            </div>
            <div>
              <dt>Получено наград</dt>
              <dd>
                {awards.filter((a) => a.earned).length} / {awards.length}
              </dd>
            </div>
          </dl>
          <button onClick={() => go("awards")}>
            Открыть коллекцию <ArrowRight />
          </button>
          <button onClick={() => go("exam")}>
            Результаты пробников <ArrowRight />
          </button>
        </>
      )}
      {screen === "exam" && (
        <>
          <p>Первая часть · 19 заданий</p>
          <h2>Баллы за пробники</h2>
          <div className="lab-trend">
            {[...exams].reverse().map((r) => (
              <div key={r.id}>
                <span>
                  {r.day.slice(8)}.{r.day.slice(5, 7)}
                </span>
                <meter
                  min={0}
                  max={r.total}
                  value={r.score}
                  aria-label="Баллы"
                />
                <strong>
                  {r.score} / {r.total}
                </strong>
              </div>
            ))}
          </div>
          <button
            onClick={() =>
              launch(
                "exam",
                Array.from({ length: 19 }, (_, i) => i + 1 + "-1"),
                "Первая часть",
              )
            }
          >
            Начать пробник <ArrowRight />
          </button>
        </>
      )}
      {screen === "daily" && (
        <>
          <p>5 декабря · {ids.length} заданий</p>
          <h2>Твоя неделя</h2>
          <ol className="lab-days">
            {week.map((d) => (
              <li key={d}>
                <b>{d.slice(8)}</b>
                <span>{daily.has(d) ? "Зачёт" : "—"}</span>
              </li>
            ))}
          </ol>
          <p>В зачёт идёт первый завершённый подход за день.</p>
          <button onClick={() => launch(mode, ids, "Вызов дня")}>
            Начать подход <ArrowRight />
          </button>
        </>
      )}
      {screen === "season" && (
        <>
          <p>1–31 декабря · Сезонная коллекция</p>
          <h2>{season.reduce((sum, r) => sum + r.xp, 0)} / 150 XP</h2>
          <p>Набирай опыт в сезонных подходах, чтобы получить кубок декабря.</p>
          <button onClick={() => launch(mode, ids, "Сезонный подход")}>
            Начать подход <ArrowRight />
          </button>
          <button onClick={() => go("awards")}>
            Посмотреть награды <ArrowRight />
          </button>
        </>
      )}
    </article>
  );
}
