import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Check,
  ChevronRight,
  Crosshair,
  Flag,
  Flame,
  Layers3,
  ListChecks,
  RotateCcw,
  Target,
  Timer,
  Trophy,
  Zap,
} from "lucide-react";
import { Emblem } from "./Emblem";
import { getLeague } from "./rewards";
import {
  bank,
  localDay,
  recommended,
  shiftedDate,
  type AppState,
} from "./store";

export const asset = (name: string) =>
  import.meta.env.BASE_URL + "bop/" + name + ".webp";
export const qty = (n: number, one: string, few: string, many: string) =>
  n +
  " " +
  (n % 100 >= 11 && n % 100 <= 14
    ? many
    : n % 10 === 1
      ? one
      : n % 10 >= 2 && n % 10 <= 4
        ? few
        : many);
const dayFmt = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
});
function SectionLink({ page, label }: { page: string; label: string }) {
  return (
    <a className="textlink" href={"#" + page}>
      {label}
      <ChevronRight size={16} />
    </a>
  );
}
export function Home({
  state,
  go,
  begin,
}: {
  state: AppState;
  go: (p: string) => void;
  begin: (ids: string[], title: string) => void;
}) {
  const rec = recommended(state),
    active = state.active,
    league = getLeague(state).current;
  const days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
    day = (new Date().getDay() + 6) % 7;
  const topics = [...new Set(rec.map((id) => "№" + bank.get(id)!.no))].join(
    ", ",
  );
  const dates = new Set(
    state.history.filter((r) => r.attempts).map((r) => r.day),
  );
  const dailyDone = state.history.some(
    (r) => r.day === localDay() && r.mode === "daily",
  );
  const near = shiftedDate((6 - new Date().getDay() + 7) % 7);
  const practiceCards = [
    {
      label: "Каталог заданий",
      sub: "Выбор номера и типа",
      icon: Layers3,
      page: "practice",
    },
    {
      label: "Работа над ошибками",
      sub: "Вернуться к трудным задачам",
      icon: RotateCcw,
      page: "mistakes",
    },
    {
      label: "Пробный экзамен",
      sub: "Полный вариант на время",
      icon: Timer,
      page: "exam",
    },
  ];
  return (
    <div className="home">
      <div className="home-heading">
        <h1>Тренировочный центр</h1>
        <span className="home-date">
          <CalendarDays size={16} />
          {new Intl.DateTimeFormat("ru-RU", {
            weekday: "short",
            day: "numeric",
            month: "long",
          }).format(new Date())}
        </span>
      </div>
      <div className="dashboard">
        <div className="dash-primary">
          <section className="coach-card">
            <div className="arc-track" aria-hidden="true">
              <i />
              <i />
              <i />
            </div>
            <div className="coach-content">
              <div className="coach-label">
                <Crosshair size={15} /> Боп рекомендует
              </div>
              <h2>
                {active ? "Продолжим тренировку?" : "Персональная тренировка"}
              </h2>
              <p>
                {active
                  ? active.title
                  : "Закрепи " +
                    topics +
                    ". Боп подобрал задания по твоим ответам."}
              </p>
              <span className="coach-meta">
                <ListChecks size={16} />
                {qty(
                  active?.ids.length ?? rec.length,
                  "задание",
                  "задания",
                  "заданий",
                )}
                {!active && (
                  <>
                    <i />
                    Около 5 минут
                  </>
                )}
              </span>
              <button
                className="primary-btn"
                onClick={() =>
                  active ? go("session") : begin(rec, "Персональная тренировка")
                }
              >
                {active ? "Продолжить" : "Начать тренировку"}
                <ArrowRight size={18} />
              </button>
            </div>
            <img
              className="hero-bop"
              src={asset("coach")}
              alt="Боп указывает на персональную тренировку"
              fetchPriority="high"
            />
          </section>
          <section className="home-section">
            <div className="section-line">
              <h2>Быстрый старт</h2>
            </div>
            <div className="quick-links">
              {practiceCards.map(({ label, sub, icon: Icon, page }) => (
                <button
                  key={page}
                  className="quick-row"
                  onClick={() => go(page)}
                >
                  <span className={"quick-icon q-" + page}>
                    <Icon size={22} />
                  </span>
                  <span>
                    <b>{label}</b>
                    <small>{sub}</small>
                  </span>
                  <ArrowUpRight size={18} />
                </button>
              ))}
            </div>
          </section>
          <section className="home-section schedule">
            <div className="section-line">
              <h2>Ближайший пробник</h2>
            </div>
            <a href="#weekly" className="schedule-row">
              <span className="date-stamp">
                <b>{near.getDate()}</b>
                {new Intl.DateTimeFormat("ru-RU", { month: "short" }).format(
                  near,
                )}
              </span>
              <span>
                <b>Вариант недели</b>
                <small>Общий вариант · 25 заданий</small>
              </span>
              <ArrowRight size={19} />
            </a>
          </section>
        </div>
        <aside className="dash-side" aria-label="Активность">
          <section className="rhythm">
            <div className="section-line">
              <h2>Твой ритм</h2>
              <Flame size={22} className="accent-stroke" />
            </div>
            <div className="streak-number">
              {qty(state.streak, "день", "дня", "дней")} <span>подряд</span>
            </div>
            <div className="week-strip">
              {days.map((d, i) => {
                const done = dates.has(localDay(shiftedDate(i - day)));
                return (
                  <div key={d} className={i === day ? "is-today" : ""}>
                    <span>{d}</span>
                    <b
                      className={done ? "done" : ""}
                      aria-label={done ? "Есть занятие" : "Без занятия"}
                    >
                      {done ? <Check size={14} /> : <i />}
                    </b>
                  </div>
                );
              })}
            </div>
            <div className="goalline">
              <span>
                <Target size={15} /> Цель на день
              </span>
              <strong>
                {state.todaySolved} / {state.prefs.goal}
              </strong>
            </div>
            <progress
              value={state.todaySolved}
              max={state.prefs.goal}
              aria-label="Решено сегодня"
            />
            <small className="goal-note">
              {state.todaySolved >= state.prefs.goal
                ? "Цель достигнута"
                : qty(
                    Math.max(0, state.prefs.goal - state.todaySolved),
                    "задача до цели",
                    "задачи до цели",
                    "задач до цели",
                  )}
            </small>
          </section>
          <a className="league-tile" href="#league">
            <div className="field-lines" aria-hidden="true" />
            <Emblem tier={league.index} />
            <div>
              <span className="small-marker">
                <Trophy size={14} /> Лиги
              </span>
              <h2>{league.league.title}</h2>
              <small>
                {league.xp} XP за неделю · {league.rank}-е место
              </small>
            </div>
            <ChevronRight size={18} />
          </a>
          <section className="day-tile">
            <div className="section-line">
              <span className="tiny-symbol">
                <Zap size={18} />
              </span>
              <span className="day-tag">{dayFmt.format(new Date())}</span>
            </div>
            <h2>Испытание дня</h2>
            <p>
              {dailyDone
                ? "Твой результат уже в зачёте."
                : "Три задачи для общего зачёта."}
            </p>
            <SectionLink
              page="daily"
              label={dailyDone ? "Посмотреть результат" : "К испытанию"}
            />
          </section>
          <div className="season-short">
            <Flag size={16} />
            <SectionLink label="Сезонные события" page="season" />
          </div>
        </aside>
      </div>
    </div>
  );
}
