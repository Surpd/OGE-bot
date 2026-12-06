import { lazy, Suspense, useState, type ReactNode } from "react";
import { SegmentedRadioGroup } from "@next/gravity-segmented";
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Check,
  ChevronDown,
  Flag,
  Flame,
} from "./icons";
import { DayPicker } from "react-day-picker";
import { ru } from "react-day-picker/locale";
import { getDailyRankedRuns, getLeague, SEASON_NAMES } from "../rewards";
import {
  challengeIds,
  localDay,
  shiftedDate,
  type AppState,
  type Run,
} from "../store";
import type { NextScreen } from "./model";
import "./arena.css";

const ActivityChart = lazy(() => import("./ActivityChart"));

type ArenaProps = {
  screen: NextScreen;
  state: AppState;
  go: (screen: NextScreen) => void;
  launch: (mode: string, ids: string[], title: string) => void;
};

import { LeagueInsignia, StudioAward } from "./Insignia";
import { BopBeat } from "./BopBeat";

type ArenaPage = "league" | "daily" | "season" | "challenges";

const arenaPages: { id: ArenaPage; title: string }[] = [
  { id: "league", title: "Лига" },
  { id: "daily", title: "Вызов дня" },
  { id: "challenges", title: "Испытания" },
  { id: "season", title: "Сезон" },
];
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
      <section className="arena-event" aria-labelledby="arena-daily-title">
        <span className="arena-day-number" aria-hidden="true">
          {now.getDate().toString().padStart(2, "0")}
        </span>
        <p className="arena-kicker">{dayFormat.format(now)}</p>
        <h2 id="arena-daily-title">Вызов дня</h2>
        {todayRun ? (
          <p className="arena-scoreline">
            <Check size={18} aria-hidden="true" /> Зачёт · {todayRun.correct} из{" "}
            {todayRun.total} верно
          </p>
        ) : (
          <p className="arena-scoreline">
            {ids.length} задачи из разных тем ОГЭ
          </p>
        )}
      </section>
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

const milestones = [30, 75, 150, 300];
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
      <section
        className="arena-event arena-season"
        aria-labelledby="arena-season-title"
      >
        <div aria-hidden="true" className="arena-season-art">
          <StudioAward family="season" level={4} />
        </div>
        <p className="arena-kicker">
          <Flag size={15} aria-hidden="true" /> До {dayFormat.format(lastDay)}
        </p>
        <h2 id="arena-season-title">{title}</h2>
        <p className="arena-scoreline">
          {now.getMonth() % 2 === 1 ? "Геометрия" : "Алгебра"} · {ids.length}{" "}
          задач в подходе
        </p>
      </section>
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
        <div className="arena-season-xp">
          <strong>{current.xp}</strong> <span>XP за сезон</span>
        </div>
        <p className="arena-note">
          {goalReached
            ? "Цель сезона выполнена."
            : `До цели сезона ${awardGoal - current.xp} XP.`}
        </p>
        <ol className="arena-milestones" aria-label="Контрольные точки сезона">
          {milestones.map((xp) => (
            <li
              key={xp}
              className={current.xp >= xp ? "arena-reached" : undefined}
            >
              <span className="arena-milepoint" aria-hidden="true">
                {current.xp >= xp && <Check size={13} />}
              </span>
              <strong>
                {xp} <small>XP</small>
              </strong>
              <span>
                {current.xp >= xp
                  ? "Пройдено"
                  : xp === awardGoal
                    ? "Цель"
                    : "Впереди"}
              </span>
            </li>
          ))}
        </ol>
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

const metricIds = ["xp", "correct"] as const;
type MetricId = (typeof metricIds)[number];
const metrics: Record<MetricId, { title: string; unit: string }> = {
  xp: { title: "Опыт", unit: "XP" },
  correct: { title: "Верные ответы", unit: "верно" },
};

function makeActivity(history: Run[], today: string) {
  const days = new Map<string, { xp: number; correct: number; runs: Run[] }>();
  for (const run of history) {
    if (run.day > today || run.attempts === 0) continue;
    const current = days.get(run.day) ?? { xp: 0, correct: 0, runs: [] };
    current.xp += run.xp;
    current.correct += run.correct;
    current.runs.push(run);
    days.set(run.day, current);
  }
  return days;
}

function Progress({ now, state }: Pick<ArenaProps, "state"> & { now: Date }) {
  const [metricId, setMetricId] = useState<MetricId>("xp");
  const metric = metrics[metricId];
  const activity = makeActivity(state.history, localDay(now));
  const data = Array.from({ length: 7 }, (_, index) => {
    const day = localDay(shiftedDate(index - 6, now));
    return { day, value: activity.get(day)?.[metricId] ?? 0 };
  });
  const total = data.reduce((sum, item) => sum + item.value, 0);

  return (
    <>
      <header className="arena-head arena-progress-head">
        <h1>Прогресс</h1>
        <span>
          <Flame size={17} aria-hidden="true" /> Серия · {state.streak} дн.
        </span>
      </header>
      <section
        className="arena-section arena-chart-section"
        aria-labelledby="arena-tempo-title"
      >
        <div className="arena-section-lead">
          <h2 id="arena-tempo-title">Последние 7 дней</h2>
        </div>
        <SegmentedRadioGroup
          className="arena-metric-choice"
          aria-label="Показатель графика"
          value={metricId}
          onUpdate={setMetricId}
          size="xl"
          options={metricIds.map((id) => ({
            value: id,
            content: metrics[id].title,
          }))}
        />
        <div className="arena-chart-total" aria-live="polite">
          <strong>{total}</strong> <span>{metric.unit}</span>
        </div>
        <div className="arena-chart">
          <Suspense fallback={null}>
            <ActivityChart data={data} metric={metric} />
          </Suspense>
        </div>
        <Archive title="Значения по дням">
          <ul className="arena-records">
            {data.map(({ day, value }) => (
              <li key={day}>
                <span>{dayFormat.format(fromDay(day))}</span>
                <strong>
                  {value} {metric.unit}
                </strong>
              </li>
            ))}
          </ul>
        </Archive>
      </section>
      <section
        className="arena-section"
        aria-labelledby="arena-progress-calendar"
      >
        <div className="arena-section-lead">
          <h2 id="arena-progress-calendar">Календарь активности</h2>
        </div>
        <ActivityCalendar
          now={now}
          description="Календарь активности"
          events={new Set(activity.keys())}
        >
          {(day) => {
            const result = activity.get(day);
            return result ? (
              <>
                <span>
                  {result.xp} XP · {result.correct} верно
                </span>
                <ul className="arena-records">
                  {result.runs.map((run) => (
                    <li key={run.id}>
                      <span>{run.title}</span>
                      <strong>
                        {run.correct}/{run.total}
                      </strong>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <span>В этот день тренировок не было</span>
            );
          }}
        </ActivityCalendar>
      </section>
    </>
  );
}

export function Arena({ screen, state, go, launch }: ArenaProps) {
  const now = new Date();
  if (screen === "progress")
    return (
      <div className="next-arena">
        <Progress state={state} now={now} />
      </div>
    );
  if (
    screen !== "league" &&
    screen !== "daily" &&
    screen !== "season" &&
    screen !== "challenges"
  )
    return null;

  return (
    <div className="next-arena">
      <header className="arena-head">
        <h1>Арена</h1>
      </header>
      <nav className="arena-nav" aria-label="Разделы арены">
        {arenaPages.map((page) => (
          <button
            type="button"
            key={page.id}
            onClick={() => go(page.id)}
            aria-current={page.id === screen ? "page" : undefined}
          >
            {page.title}
          </button>
        ))}
      </nav>
      {screen === "league" &&
        (new URLSearchParams(location.search).get("demo") === "1" ? (
          <League state={state} go={go} now={now} />
        ) : (
          <section className="club-feature">
            <img src="./club/icons/league.webp" width="82" height="82" alt="" />
            <h2>Недельная лига</h2>
            <p>
              Для участия открой bop Math в Telegram. Здесь сохраняется личная
              практика на устройстве.
            </p>
            <LinkPractice go={go} />
          </section>
        ))}
      {screen === "challenges" && (
        <section className="club-feature">
          <img
            src="./club/icons/challenges.webp"
            width="82"
            height="82"
            alt=""
          />
          <h2>Испытания</h2>
          <p>
            Самостоятельно сегодня ·{" "}
            {Math.min(
              3,
              state.history
                .filter((r) => r.day === localDay(now))
                .reduce((n, r) => n + r.independent, 0),
            )}{" "}
            / 3
          </p>
          <p>
            Исправлено за неделю ·{" "}
            {Math.min(
              3,
              state.history
                .filter(
                  (r) =>
                    r.day >=
                    localDay(shiftedDate(-((now.getDay() + 6) % 7), now)),
                )
                .flatMap((r) => r.items)
                .filter((i) => i.correct && i.attempts > 1).length,
            )}{" "}
            / 3
          </p>
          <LinkPractice go={go} />
        </section>
      )}
      {screen === "daily" && <Daily state={state} launch={launch} now={now} />}
      {screen === "season" && (
        <Season state={state} launch={launch} now={now} />
      )}
    </div>
  );
}

function LinkPractice({ go }: Pick<ArenaProps, "go">) {
  return (
    <button className="arena-action" onClick={() => go("practice")}>
      К практике <ArrowRight />
    </button>
  );
}
