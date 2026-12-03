import { useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  Award,
  CalendarDays,
  Check,
  ChevronRight,
  Flag,
  Flame,
  Layers3,
  LockKeyhole,
  Medal,
  Orbit,
  Settings2,
  Star,
  Target,
  Trophy,
  Zap,
} from "lucide-react";
import { Emblem } from "./Emblem";
import {
  SEASON_NAMES,
  getAwardProgress,
  getDailyRankedRuns,
  getLeague,
  type AwardCategory,
  type AwardProgress,
  type Rarity,
} from "./rewards";
import type { AppState, Preferences } from "./store";
import "./community.css";

type CommunityPage = "daily" | "league" | "season" | "awards" | "profile";
type CommunityProps = {
  page: CommunityPage;
  state: AppState;
  go: (page: string) => void;
  start: (mode: "daily" | "season", title: string) => void;
  settings: (patch: Partial<Preferences>) => void;
};

const RARITY: Record<Rarity, string> = {
  common: "Обычная",
  rare: "Редкая",
  epic: "Эпическая",
  legendary: "Легендарная",
  secret: "Секретная",
};
const FILTERS: { id: "all" | "earned" | AwardCategory; label: string }[] = [
  { id: "all", label: "Все" },
  { id: "earned", label: "Получены" },
  { id: "practice", label: "Тренировки" },
  { id: "topics", label: "Номера ОГЭ" },
  { id: "daily", label: "Вызовы" },
  { id: "season", label: "Сезон" },
  { id: "secret", label: "Секретные" },
];
const AWARD_ICONS = {
  flag: Flag,
  target: Target,
  trophy: Trophy,
  zap: Zap,
  flame: Flame,
  calendar: CalendarDays,
  medal: Medal,
  layers: Layers3,
  orbit: Orbit,
};
const DATE_FORMAT = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
});
const MONTH_FORMAT = new Intl.DateTimeFormat("ru-RU", {
  month: "long",
  year: "numeric",
});
const DAY_FORMAT = new Intl.DateTimeFormat("ru-RU", { weekday: "short" });
const AVATARS = [
  { id: "avatar", name: "Боп" },
  { id: "coach", name: "Боп-тренер" },
  { id: "win", name: "Боп-чемпион" },
  { id: "think", name: "Боп-стратег" },
  { id: "phone", name: "Боп с телефоном" },
];

function dayKey(date: Date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function shiftDay(date: Date, amount: number) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + amount);
}

function mascot(id: string) {
  return `${import.meta.env.BASE_URL}bop/${id}.webp`;
}

function PageTitle({
  icon: Icon,
  title,
  caption,
}: {
  icon: typeof Flag;
  title: string;
  caption: string;
}) {
  return (
    <header className="sc-title">
      <span className="sc-title-icon">
        <Icon size={20} aria-hidden="true" />
      </span>
      <h1>{title}</h1>
      <p>{caption}</p>
    </header>
  );
}

function Daily({ state, start }: CommunityProps) {
  const today = new Date();
  const todayKey = dayKey(today);
  const byDay = getDailyRankedRuns(state.history);
  const todayRun = byDay.get(todayKey);
  const [weekOffset, setWeekOffset] = useState(0);
  const monday = shiftDay(
    shiftDay(today, weekOffset * 7),
    -((today.getDay() + 6) % 7),
  );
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
  const recent = [...byDay.values()]
    .sort((a, b) => b.day.localeCompare(a.day))
    .slice(0, 5);
  return (
    <>
      <PageTitle
        icon={Zap}
        title="Вызов дня"
        caption="Короткая тренировка каждый день."
      />
      <section className="sc-feature sc-daily">
        <div>
          <p className="sc-eyebrow">{DATE_FORMAT.format(today)}</p>
          <h2>{todayRun ? "Вызов пройден!" : "Готов к вызову?"}</h2>
          <p>
            {todayRun
              ? `Зачётный результат — ${todayRun.correct} из ${todayRun.total}. Повторение доступно вне зачёта.`
              : "Реши задачи из разных номеров ОГЭ в одном подходе."}
          </p>
          <button
            className="sc-primary"
            onClick={() => start("daily", "Вызов дня")}
          >
            {todayRun ? "Повторить вызов" : "Начать вызов"}{" "}
            <ArrowRight size={17} aria-hidden="true" />
          </button>
        </div>
        <img src={mascot(todayRun ? "win" : "tablet")} alt="" />
      </section>
      <section className="sc-card">
        <div className="sc-section-heading">
          <CalendarDays size={20} aria-hidden="true" />
          <h2>Неделя вызовов</h2>
        </div>
        <div className="calendar-arrows">
          <button
            aria-label="Предыдущая неделя"
            onClick={() => setWeekOffset((n) => n - 1)}
          >
            <ArrowLeft size={17} />
          </button>
          <span>
            {DATE_FORMAT.format(monday)} –{" "}
            {DATE_FORMAT.format(shiftDay(monday, 6))}
          </span>
          <button
            aria-label="Следующая неделя"
            disabled={weekOffset === 0}
            onClick={() => setWeekOffset((n) => n + 1)}
          >
            <ArrowRight size={17} />
          </button>
        </div>
        <div className="sc-calendar">
          {Array.from({ length: 7 }, (_, index) => {
            const date = shiftDay(monday, index);
            const key = dayKey(date);
            const run = byDay.get(key);
            return (
              <div
                key={key}
                className={`sc-calendar-day ${key === todayKey ? "sc-current-day" : ""} ${run ? "sc-completed-day" : ""}`}
                aria-label={`${DATE_FORMAT.format(date)}${run ? ", пройден" : ""}`}
              >
                <span>{DAY_FORMAT.format(date)}</span>
                <strong>
                  {run ? (
                    <Check size={17} aria-hidden="true" />
                  ) : (
                    date.getDate()
                  )}
                </strong>
              </div>
            );
          })}
        </div>
      </section>
      <section className="sc-card">
        <div className="sc-section-heading">
          <Medal size={20} aria-hidden="true" />
          <h2>Рейтинг дня</h2>
        </div>
        <p className="sc-muted">
          В зачёт идёт первый завершённый подход с ответом. Место определяют
          самостоятельные ответы, затем все верные. Соперники демонстрационные.
        </p>
        <ol className="sc-rows">
          {standings.map((row) => (
            <li className={row.name === "Ты" ? "sc-my-row" : ""} key={row.name}>
              <b>
                {1 +
                  standings.findIndex(
                    (s) =>
                      s.independent === row.independent &&
                      s.correct === row.correct,
                  )}
                . {row.name}
              </b>
              <span>
                {row.independent} самостоятельно · {row.correct} верно
              </span>
            </li>
          ))}
        </ol>
      </section>
      <section className="sc-card">
        <div className="sc-section-heading">
          <CalendarDays size={20} />
          <h2>Недавние зачётные результаты</h2>
        </div>
        {recent.length ? (
          <ul className="sc-rows">
            {recent.map((run) => (
              <li key={run.id}>
                <span>
                  {DATE_FORMAT.format(new Date(`${run.day}T12:00:00`))}
                </span>
                <strong>
                  {run.correct}/{run.total} · {run.independent} самостоятельно
                </strong>
              </li>
            ))}
          </ul>
        ) : (
          <p className="sc-muted">Здесь появится результат первого вызова.</p>
        )}
      </section>
    </>
  );
}

function League({ state, go }: CommunityProps) {
  const { current, archive } = getLeague(state);
  const { league, index, rows, rank, xp, nextIndex, nextLeague } = current;
  const sunday = shiftDay(new Date(`${current.week}T12:00:00`), 6);
  const recent = archive.slice(0, 5);
  return (
    <>
      <PageTitle
        icon={Trophy}
        title="Лига"
        caption={`Текущая неделя до ${DATE_FORMAT.format(sunday)}.`}
      />
      <section className="sc-feature sc-league">
        <div>
          <p className="sc-eyebrow">Недельный зачёт</p>
          <h2>{league.title}</h2>
          <p>
            {rank}-е место из {rows.length} · {xp} XP
          </p>
          <p>
            {nextIndex === index
              ? "На текущем месте ты останешься в этой лиге."
              : `На текущем месте следующая лига — «${nextLeague.title}».`}
          </p>
        </div>
        <div className="sc-hero-medal">
          <Emblem kind="league" tier={index} />
        </div>
      </section>
      <section className="sc-card">
        <div className="sc-section-heading">
          <Layers3 size={20} aria-hidden="true" />
          <h2>Таблица недели</h2>
        </div>
        <p className="sc-muted">
          В понедельник первые два места повышаются, последние два понижаются,
          если есть соседняя лига. При равном XP твоё место выше. Соперники
          демонстрационные.
        </p>
        <ol className="sc-rows sc-ranking">
          {rows.map((row) => (
            <li key={row.name} className={row.player ? "sc-my-row" : ""}>
              <strong className="sc-rank">{row.rank}</strong>
              <span className="sc-row-avatar">{row.initials}</span>
              <span>
                {row.name}
                <small>
                  {row.change > 0
                    ? "Зона повышения"
                    : row.change < 0
                      ? "Зона понижения"
                      : "Остаётся в лиге"}
                </small>
              </span>
              <strong>{row.xp} XP</strong>
            </li>
          ))}
        </ol>
      </section>
      <section className="sc-card">
        <div className="sc-section-heading">
          <CalendarDays size={20} aria-hidden="true" />
          <h2>Прошлые недели</h2>
        </div>
        {recent.length ? (
          <ul className="sc-rows">
            {recent.map((result) => {
              const from = new Date(`${result.week}T12:00:00`);
              return (
                <li key={result.week}>
                  <span>
                    <strong>
                      {result.league.title}
                      {result.nextIndex !== result.index
                        ? ` → ${result.nextLeague.title}`
                        : ""}
                    </strong>
                    <small>
                      {DATE_FORMAT.format(from)} –{" "}
                      {DATE_FORMAT.format(shiftDay(from, 6))}
                    </small>
                  </span>
                  <strong>
                    {result.rank}-е место · {result.xp} XP
                  </strong>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="sc-muted">Здесь появятся итоги завершённых недель.</p>
        )}
      </section>
      <button className="sc-secondary" onClick={() => go("daily")}>
        Открыть вызов дня <ChevronRight size={17} aria-hidden="true" />
      </button>
    </>
  );
}

const SEASON_MILESTONES = [30, 75, 150, 300];

function Season({ state, start }: CommunityProps) {
  const now = new Date();
  const monthKey = dayKey(now).slice(0, 7);
  const title = SEASON_NAMES[now.getMonth()];
  const [archive, setArchive] = useState(false);
  const records = new Map<string, { runs: number; xp: number }>();
  for (const run of state.history) {
    if (run.mode !== "season" || run.attempts === 0) continue;
    const key = run.day.slice(0, 7);
    const record = records.get(key) ?? { runs: 0, xp: 0 };
    records.set(key, { runs: record.runs + 1, xp: record.xp + run.xp });
  }
  const current = records.get(monthKey) ?? { runs: 0, xp: 0 };
  const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  const archived = [...records.entries()]
    .filter(([key]) => key < monthKey)
    .sort(([a], [b]) => b.localeCompare(a));
  return (
    <>
      <PageTitle
        icon={Flag}
        title="Сезон"
        caption="Участвуй в сезонных тренировках и набирай XP."
      />
      <div className="sc-filters">
        <button
          type="button"
          aria-pressed={!archive}
          onClick={() => setArchive(false)}
        >
          Текущий сезон
        </button>
        <button
          type="button"
          aria-pressed={archive}
          onClick={() => setArchive(true)}
        >
          Архив
        </button>
      </div>
      {archive ? (
        <section className="sc-card">
          <div className="sc-section-heading">
            <CalendarDays size={20} aria-hidden="true" />
            <h2>Прошлые сезоны</h2>
          </div>
          {archived.length ? (
            <ul className="sc-rows">
              {archived.map(([key, result]) => {
                const month = new Date(`${key}-01T12:00:00`);
                return (
                  <li key={key}>
                    <span>
                      <strong>{SEASON_NAMES[month.getMonth()]}</strong>
                      <small>{MONTH_FORMAT.format(month)}</small>
                    </span>
                    <strong>
                      {result.runs} трен. · {result.xp} XP
                    </strong>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="sc-muted">
              Здесь появятся результаты завершённых сезонов.
            </p>
          )}
        </section>
      ) : (
        <>
          <section className="sc-feature sc-season">
            <div>
              <p className="sc-eyebrow">До {DATE_FORMAT.format(lastDay)}</p>
              <h2>{title}</h2>
              <p>
                {now.getMonth() % 2 === 1
                  ? "Геометрическая пятёрка"
                  : "Алгебраическая пятёрка"}
                . Собери 150 XP за сезон и получи значок «{title}».
              </p>
              <button
                className="sc-primary"
                onClick={() => start("season", title)}
              >
                На старт <ArrowRight size={17} aria-hidden="true" />
              </button>
            </div>
            <img src={mascot("win")} alt="" />
          </section>
          <section className="sc-card">
            <div className="sc-section-heading">
              <Target size={20} aria-hidden="true" />
              <h2>Этапы сезона</h2>
              <strong>{current.xp} XP</strong>
            </div>
            <progress
              max={SEASON_MILESTONES.at(-1)}
              value={current.xp}
              aria-label="XP в текущем сезоне"
            />
            <ul className="sc-milestones">
              {SEASON_MILESTONES.map((xp, index) => (
                <li className={current.xp >= xp ? "sc-reached" : ""} key={xp}>
                  <span>
                    {current.xp >= xp ? (
                      <Check size={17} aria-hidden="true" />
                    ) : (
                      <Medal size={17} aria-hidden="true" />
                    )}
                  </span>
                  <strong>{xp} XP</strong>
                  <small>{["Разминка", "Темп", "Финиш", "Кубок"][index]}</small>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </>
  );
}

function AwardBadge({ award }: { award: AwardProgress }) {
  const hidden = award.rarity === "secret" && !award.earned;
  const Icon = hidden
    ? LockKeyhole
    : (AWARD_ICONS[award.icon as keyof typeof AWARD_ICONS] ?? Award);
  return (
    <article
      className={`sc-award sc-rarity-${award.rarity}${award.earned ? " sc-earned" : ""}`}
    >
      <svg className="collection-patch" viewBox="0 0 74 78" aria-hidden="true">
        <path
          d="m22 45-6 28 12-6 7 9 5-27m11-4 8 28-12-5-7 8-7-28"
          fill="var(--sc-accent)"
        />
        {award.icon === "target" || award.icon === "orbit" ? (
          <>
            <circle
              cx="37"
              cy="31"
              r="26"
              fill="var(--sc-badge)"
              stroke="var(--sc-accent)"
              strokeWidth="3"
            />
            <circle
              cx="37"
              cy="31"
              r="21"
              fill="none"
              stroke="var(--sc-accent)"
              strokeDasharray="28 4"
            />
          </>
        ) : (
          <>
            <path
              d="m37 3 26 12-2 26c-2 8-14 17-24 22C26 57 16 49 14 41l-2-26z"
              fill="var(--sc-badge)"
              stroke="var(--sc-accent)"
              strokeWidth="3"
            />
            <path
              d="m37 9 20 9-2 21c-1 6-10 14-18 18-9-5-16-12-18-18l-2-21z"
              fill="none"
              stroke="var(--sc-accent)"
            />
          </>
        )}
        <Icon
          x="24"
          y="18"
          width="26"
          height="26"
          strokeWidth="2"
          color="var(--sc-accent)"
        />
      </svg>
      <div>
        <span className="sc-rarity-label">{RARITY[award.rarity]}</span>
        <h3>{hidden ? "Секретная награда" : award.title}</h3>
      </div>
      <p>{hidden ? "Условие откроется после получения." : award.description}</p>
      {!hidden && (
        <div className="sc-award-progress">
          <progress
            max={award.target}
            value={award.current}
            aria-label={`Прогресс — ${award.title}`}
          />
          <span>
            {award.earned ? "Получена" : `${award.current}/${award.target}`}
          </span>
        </div>
      )}
    </article>
  );
}

function Collection({ state }: CommunityProps) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["id"]>("all");
  const [limit, setLimit] = useState(12);
  const awards = getAwardProgress(state);
  const count = awards.filter((award) => award.earned).length;
  const visible = awards
    .filter(
      (award) =>
        filter === "all" ||
        (filter === "earned" ? award.earned : award.category === filter),
    )
    .sort((a, b) => Number(b.earned) - Number(a.earned));
  return (
    <>
      <PageTitle
        icon={Award}
        title="Коллекция"
        caption="Открывай награды за свои результаты."
      />
      <section className="sc-feature sc-collection">
        <div>
          <p className="sc-eyebrow">Собрано</p>
          <h2>
            {count} / {awards.length}
          </h2>
          <progress
            value={count}
            max={awards.length}
            aria-label="Получено наград"
          />
        </div>
        <div className="sc-hero-medal">
          <Emblem kind="season" />
        </div>
      </section>
      <div className="sc-filters" aria-label="Категории наград">
        {FILTERS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            aria-pressed={filter === id}
            onClick={() => {
              setFilter(id);
              setLimit(12);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      {visible.length ? (
        <div className="sc-awards-grid">
          {visible.slice(0, limit).map((award) => (
            <AwardBadge key={award.id} award={award} />
          ))}
        </div>
      ) : (
        <section className="sc-card">
          <p className="sc-muted">Полученные награды появятся здесь.</p>
        </section>
      )}
      {visible.length > limit && (
        <button className="sc-secondary" onClick={() => setLimit(limit + 12)}>
          Показать ещё <ArrowDown size={17} aria-hidden="true" />
        </button>
      )}
    </>
  );
}

function Profile({ state, go, settings }: CommunityProps) {
  const awards = getAwardProgress(state).filter((award) => award.earned);
  const titleOptions = [
    ...new Set([
      state.prefs.title,
      "Новичок",
      ...awards.map((award) => award.title),
    ]),
  ].filter(Boolean);
  const goalOptions = [...new Set([3, 5, 10, 15, state.prefs.goal])]
    .filter((goal) => goal > 0)
    .sort((a, b) => a - b);
  const avatar =
    AVATARS.find((item) => item.id === state.prefs.avatar) ?? AVATARS[0];
  return (
    <>
      <PageTitle
        icon={Star}
        title="Профиль"
        caption="Демопрофиль на этом устройстве. Новый уровень каждые 150 XP."
      />
      <section className="sc-feature sc-profile">
        <div className="sc-profile-summary">
          <div className="sc-profile-avatar">
            <img src={mascot(avatar.id)} alt={avatar.name} />
          </div>
          <div>
            <p className="sc-eyebrow">Титул</p>
            <h2>{state.prefs.title || "Новичок"}</h2>
          </div>
        </div>
        <dl className="sc-profile-stats">
          <div>
            <dt>Уровень</dt>
            <dd>{1 + Math.floor(state.xp / 150)}</dd>
          </div>
          <div>
            <dt>Всего XP</dt>
            <dd>{state.xp}</dd>
          </div>
          <div>
            <dt>Серия дней</dt>
            <dd>{state.streak}</dd>
          </div>
          <div>
            <dt>Награды</dt>
            <dd>{awards.length}</dd>
          </div>
        </dl>
      </section>
      <section className="sc-card">
        <div className="sc-section-heading">
          <Settings2 size={20} aria-hidden="true" />
          <h2>Настройки</h2>
        </div>
        <p className="sc-field-label">Аватар</p>
        <div className="sc-avatar-picker">
          {AVATARS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-label={item.name}
              aria-pressed={avatar.id === item.id}
              onClick={() => settings({ avatar: item.id })}
            >
              <img src={mascot(item.id)} alt="" />
            </button>
          ))}
        </div>
        <label className="sc-setting">
          <span>Титул</span>
          <select
            value={state.prefs.title || "Новичок"}
            onChange={(event) => settings({ title: event.target.value })}
          >
            {titleOptions.map((title) => (
              <option key={title}>{title}</option>
            ))}
          </select>
        </label>
        <label className="sc-setting">
          <span>
            Задач в день <small>Сегодня решено: {state.todaySolved}</small>
          </span>
          <select
            value={state.prefs.goal}
            onChange={(event) => settings({ goal: Number(event.target.value) })}
          >
            {goalOptions.map((goal) => (
              <option key={goal} value={goal}>
                {goal}
              </option>
            ))}
          </select>
        </label>
        <label className="sc-setting">
          <span>Анимации</span>
          <input
            type="checkbox"
            checked={state.prefs.motion}
            onChange={(event) => settings({ motion: event.target.checked })}
          />
        </label>
      </section>
      <button className="sc-secondary" onClick={() => go("awards")}>
        Открыть коллекцию <ChevronRight size={17} aria-hidden="true" />
      </button>
    </>
  );
}

export default function Community(props: CommunityProps) {
  const pages = {
    daily: Daily,
    league: League,
    season: Season,
    awards: Collection,
    profile: Profile,
  };
  const Screen = pages[props.page];
  return (
    <div className="sport-community">
      <button
        className="sc-back"
        type="button"
        onClick={() => props.go("home")}
      >
        <ArrowLeft size={17} aria-hidden="true" /> Главная
      </button>
      <Screen {...props} />
    </div>
  );
}
