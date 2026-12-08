import { useState, type ReactNode } from "react";
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  ChevronDown,
  Flag,
} from "./icons";
import { DayPicker } from "react-day-picker";
import { ru } from "react-day-picker/locale";
import { getChallengeProgress, getDailyRankedRuns, getLeague, SEASON_NAMES } from "../rewards";
import {
  challengeIds,
  localDay,
  shiftedDate,
  type AppState,
} from "../store";
import type { NextScreen } from "./model";
import { ArenaFrame, ChallengeTrack, EventHero, MetricRail, until } from "./ArenaPresentation";


type ArenaProps = {
  screen: NextScreen;
  state: AppState;
  go: (screen: NextScreen) => void;
  launch: (mode: string, ids: string[], title: string) => void;
};

import { LeagueInsignia } from "./Insignia";
import { BopBeat } from "./BopBeat";

const dayFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
});
const shortDay = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
});
const fullDay = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  weekday: "long",
  year: "numeric",
});
const monthFormat = new Intl.DateTimeFormat("ru-RU", {
  month: "long",
  year: "numeric",
});

function fromDay(day: string) {
  return new Date(`${day}T12:00:00`);
}

function Action({
  children,
  onClick,
}: {
  children: ReactNode;
  onClick: () => void;
}) {
  return (
    <button className="arena-action" type="button" onClick={onClick}>
      {children}
      <ArrowRight size={19} aria-hidden="true" />
    </button>
  );
}

function Archive({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="arena-archive">
      <summary>
        {title}
        <ChevronDown size={18} aria-hidden="true" />
      </summary>
      {children}
    </details>
  );
}

function League({
  now,
  state,
  go,
}: Pick<ArenaProps, "state" | "go"> & { now: Date }) {
  const { current, archive } = getLeague(state, now);
  const { league, index, rows, rank, xp, nextIndex, nextLeague } = current;
  const rival = rows[rank === 1 ? 1 : rank - 2];
  const gap = Math.abs(rival.xp - xp);
  const weekStart = fromDay(current.week);
  const weekEnd = shiftedDate(6, weekStart);

  return (
    <>
      <section className="arena-race" aria-labelledby="arena-league-title">
        <LeagueInsignia
          league={league.title}
          className="arena-insignia"
          decorative
        />
        <div className="arena-kicker">
          <Flag size={15} aria-hidden="true" />{" "}
          {shortDay.formatRange(weekStart, weekEnd)}
        </div>
        <h2 id="arena-league-title">{league.title}</h2>
        {archive[0] && index > archive[0].index && (
          <div className="arena-promoted">
            <BopBeat event="promotion" />
            Повышение за прошлую неделю
          </div>
        )}
        <div className="arena-position">
          <strong>{rank}</strong>
          <span>
            место
            <br />
            из {rows.length}
          </span>
        </div>
        <div
          className="arena-duel"
          role="group"
          aria-label="Сравнение с ближайшим демо-соперником"
        >
          <div>
            <span>Ты</span>
            <strong>
              {xp} <small>XP</small>
            </strong>
          </div>
          <p>
            {gap === 0
              ? "Равный счёт"
              : rank === 1
                ? `Отрыв ${gap} XP`
                : `До соперника ${gap} XP`}
          </p>
          <div>
            <span>{rival.name} · демо</span>
            <strong>
              {rival.xp} <small>XP</small>
            </strong>
          </div>
        </div>
      </section>
      <Action onClick={() => go("daily")}>Набрать XP</Action>
      <section className="arena-section" aria-labelledby="arena-table-title">
        <div className="arena-section-lead">
          <h2 id="arena-table-title">Таблица недели</h2>
          <p>
            {nextIndex === index
              ? "Сейчас ты сохраняешь лигу."
              : `На этой позиции в понедельник — ${nextLeague.title.toLocaleLowerCase("ru")}.`}
          </p>
        </div>
        <ol className="arena-standings">
          {rows.map((row, i) => {
            const showZone =
              row.change !== 0 && rows[i - 1]?.change !== row.change;
            return (
              <li
                key={row.name}
                className={row.player ? "arena-self" : undefined}
              >
                {showZone && (
                  <div
                    className={`arena-zone ${row.change < 0 ? "arena-zone-down" : ""}`}
                  >
                    {row.change > 0 ? (
                      <ArrowUp size={13} aria-hidden="true" />
                    ) : (
                      <ArrowDown size={13} aria-hidden="true" />
                    )}
                    {row.change > 0 ? "Зона повышения" : "Зона понижения"}
                  </div>
                )}
                <div className="arena-rank-row">
                  <span className="arena-rank-number">{row.rank}</span>
                  <span className="arena-initial" aria-hidden="true">
                    {row.initials}
                  </span>
                  <strong>{row.name}</strong>
                  <strong>
                    {row.xp} <small>XP</small>
                  </strong>
                </div>
              </li>
            );
          })}
        </ol>
        <p className="arena-note">
          Соперники демонстрационные. При равном XP твоё место выше.
        </p>
      </section>
      <Archive title="Прошлые недели">
        {archive.length > 0 ? (
          <ul className="arena-records">
            {archive.slice(0, 5).map((result) => (
              <li key={result.week}>
                <span>
                  <strong>{result.league.title}</strong>
                  <small>
                    {shortDay.formatRange(
                      fromDay(result.week),
                      shiftedDate(6, fromDay(result.week)),
                    )}
                  </small>
                </span>
                <strong>
                  {result.rank}-е место · {result.xp} XP
                </strong>
              </li>
            ))}
          </ul>
        ) : (
          <p className="arena-note">
            Итоги появятся после первой завершённой недели.
          </p>
        )}
      </Archive>
    </>
  );
}

function ActivityCalendar({
  now,
  events,
  description,
  children,
}: {
  now: Date;
  events: ReadonlySet<string>;
  description: string;
  children: (day: string) => ReactNode;
}) {
  const [selected, setSelected] = useState(now);
  const selectedKey = localDay(selected);
  return (
    <div className="arena-calendar" role="group" aria-label={description}>
      <DayPicker
        mode="single"
        required
        today={now}
        endMonth={now}
        disabled={{ after: now }}
        defaultMonth={now}
        selected={selected}
        onSelect={setSelected}
        weekStartsOn={1}
        locale={ru}
        navLayout="around"
        modifiers={{ activity: (day) => events.has(localDay(day)) }}
        labels={{
          labelPrevious: () => "Предыдущий месяц",
          labelNext: () => "Следующий месяц",
          labelDayButton: (day, modifiers) =>
            [
              fullDay.format(day),
              modifiers.today && "сегодня",
              modifiers.activity && "есть результат",
              modifiers.selected && "выбрано",
            ]
              .filter(Boolean)
              .join(", "),
        }}
        footer={
          <div className="arena-calendar-detail">
            <strong>
              {selectedKey === localDay(now)
                ? "Сегодня"
                : dayFormat.format(selected)}
            </strong>
            {children(selectedKey)}
          </div>
        }
      />
    </div>
  );
}

function Daily({
  now,
  state,
  launch,
}: Pick<ArenaProps, "state" | "launch"> & { now: Date }) {
  const ids = challengeIds("daily", now);
  const byDay = getDailyRankedRuns(state.history);
  const todayRun = byDay.get(localDay(now));
  const standings = [
    { name: "Лис", independent: 3, correct: 3 },
    { name: "Панда", independent: 2, correct: 3 },
    { name: "Клевер", independent: 1, correct: 2 },
    ...(todayRun
      ? [
          {
            name: "Ты",
            independent: todayRun.independent,
            correct: todayRun.correct,
          },
        ]
      : []),
  ].sort((a, b) => b.independent - a.independent || b.correct - a.correct);

  return (
    <>
      <EventHero art="./club/home-final/daily-target.webp" title="Вызов дня" variant="sport-event-daily"
        label={dayFormat.format(now) + " · до обновления " + until(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1).getTime())}>
        <div className="sport-hero-stats"><div>
          <strong>{todayRun ? `${todayRun.correct}/${todayRun.total}` : ids.length}</strong>
          <span>{todayRun ? "верно в зачёт" : "задач в вызове"}</span>
        </div></div>
      </EventHero>
      <Action onClick={() => launch("daily", ids, "Вызов дня")}>
        {todayRun ? "Повторить вне зачёта" : "Начать вызов"}
      </Action>
      {new URLSearchParams(location.search).get("demo")==="1" &&       <section className="arena-section" aria-labelledby="arena-daily-ranking">
        <div className="arena-section-lead">
          <h2 id="arena-daily-ranking">Рейтинг дня</h2>
          <p>
            В зачёте первый подход с ответом. Выше тот, кто решил больше
            самостоятельно, затем — кто дал больше верных ответов.
          </p>
        </div>
        <ol className="arena-standings">
          {standings.map((row) => {
            const rank =
              standings.findIndex(
                (entry) =>
                  entry.independent === row.independent &&
                  entry.correct === row.correct,
              ) + 1;
            return (
              <li
                key={row.name}
                className={row.name === "Ты" ? "arena-self" : undefined}
              >
                <div className="arena-rank-row arena-daily-row">
                  <span className="arena-rank-number">{rank}</span>
                  <strong>{row.name}</strong>
                  <span>
                    {row.independent} сам. · {row.correct} верно
                  </span>
                </div>
              </li>
            );
          })}
        </ol>
        <p className="arena-note">Соперники демонстрационные.</p>
      </section>}
      <section className="arena-section" aria-labelledby="arena-daily-calendar">
        <div className="arena-section-lead">
          <h2 id="arena-daily-calendar">Календарь вызовов</h2>
        </div>
        <ActivityCalendar
          now={now}
          description="Календарь вызовов"
          events={new Set(byDay.keys())}
        >
          {(day) => {
            const run = byDay.get(day);
            return (
              <span>
                {run
                  ? `${run.correct}/${run.total} верно · ${run.independent} самостоятельно`
                  : "Нет зачётного результата"}
              </span>
            );
          }}
        </ActivityCalendar>
      </section>
    </>
  );
}

const awardGoal = 150;

function Season({
  now,
  state,
  launch,
}: Pick<ArenaProps, "state" | "launch"> & { now: Date }) {
  const ids = challengeIds("season", now);
  const title = SEASON_NAMES[now.getMonth()];
  const today = localDay(now);
  const monthKey = today.slice(0, 7);
  const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  const records = new Map<string, { runs: number; xp: number }>();

  for (const run of state.history) {
    if (run.mode !== "season" || run.attempts === 0 || run.day > today)
      continue;
    const key = run.day.slice(0, 7);
    const previous = records.get(key) ?? { runs: 0, xp: 0 };
    records.set(key, { runs: previous.runs + 1, xp: previous.xp + run.xp });
  }

  const current = records.get(monthKey) ?? { runs: 0, xp: 0 };
  const past = [...records]
    .filter(([key]) => key < monthKey)
    .sort(([a], [b]) => b.localeCompare(a));
  const goalReached = current.xp >= awardGoal;

  return (
    <>
      <EventHero art={now.getMonth() === 11 ? "./club/home-final/winter-cup.webp" : "./club/awards/season-4.webp"} title={title} variant="sport-event-season"
        label={`До ${dayFormat.format(lastDay)} · ${ids.length} задач в подходе`}>
        <div className="sport-hero-stats"><div><strong>{current.xp}<small>/{awardGoal}</small></strong><span>XP за сезон</span></div></div>
      </EventHero>
      <Action onClick={() => launch("season", ids, title)}>
        На старт сезона
      </Action>
      <section
        className="arena-section"
        aria-labelledby="arena-season-distance"
      >
        <div className="arena-section-lead">
          <h2 id="arena-season-distance">Дистанция сезона</h2>
        </div>
        <MetricRail progress={current.xp} target={awardGoal} label="Опыт сезона" checkpoints />
        <div className="sport-season-finish" data-earned={goalReached}>
          <img src="./club/awards/season-4.webp" alt="" width="68" height="68" />
          <div><strong>Кубок сезона</strong><p>{goalReached ? "Цель достигнута" : `Осталось ${awardGoal - current.xp} XP`}</p></div>
        </div>
      </section>
      <Archive title="Архив сезонов">
        {past.length ? (
          <ul className="arena-records">
            {past.map(([key, result]) => {
              const date = fromDay(`${key}-01`);
              return (
                <li key={key}>
                  <span>
                    <strong>{SEASON_NAMES[date.getMonth()]}</strong>
                    <small>{monthFormat.format(date)}</small>
                  </span>
                  <strong>
                    {result.runs} трен. · {result.xp} XP
                  </strong>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="arena-note">Здесь появятся пройденные сезоны.</p>
        )}
      </Archive>
    </>
  );
}

export function Arena({ screen, state, go, launch }: ArenaProps) {
  const now = new Date();
  const challenges = screen === "challenges" ? getChallengeProgress(state.history, now) : null;
  if (
    screen !== "league" &&
    screen !== "daily" &&
    screen !== "season" &&
    screen !== "challenges"
  )
    return null;

  return (
    <ArenaFrame active={screen}>
      {screen === "league" &&
        (new URLSearchParams(location.search).get("demo") === "1" ? (
          <League state={state} go={go} now={now} />
        ) : <>
          <EventHero art="./club/awards/league-1.webp" label="Твоя неделя" title="Лиги bop Math">
            <div className="sport-hero-stats"><div><strong>{state.weekXp} <small>XP</small></strong><span>на устройстве</span></div></div>
          </EventHero>
          <section className="sport-entry">
            <img src="./club/poses/promote.webp" width="70" height="70" alt="" />
            <div><h2>Вступай в лигу</h2><p>Открой bop Math в Telegram, чтобы соревноваться под игровым именем.</p></div>
          </section>
          <Action onClick={() => go("daily")}>Открыть вызов дня</Action>
        </>)}
      {challenges && <div className="sport-challenges">
        <ChallengeTrack title="Решить самостоятельно" icon="challenges"
          period="Сегодня" progress={challenges.daily} target={challenges.target} />
        <ChallengeTrack title="Исправить ошибки" icon="errors"
          period="На этой неделе" progress={challenges.weekly} target={challenges.target} />
        <Action onClick={() => go("practice")}>К практике</Action>
      </div>}
      {screen === "daily" && <Daily state={state} launch={launch} now={now} />}
      {screen === "season" && <Season state={state} launch={launch} now={now} />}
    </ArenaFrame>
  );
}
