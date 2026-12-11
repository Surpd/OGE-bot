import { useMemo, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { topics } from "../questions";
import {
  getAwardProgress,
  getChallengeProgress,
  getDailyRankedRuns,
  getLeague,
  SEASON_NAMES,
} from "../rewards";
import {
  bank,
  challengeIds,
  localDay,
  recommended,
  shiftedDate,
  type AppState,
} from "../store";
import { Action, haptic, Sheet } from "./controls";
import { ArrowRight, Check, ListOrdered, ProductIcon } from "./icons";
import { LeagueInsignia } from "./Insignia";
import { AwardArt } from "./awardArt";
import type { Launch, NextScreen } from "./model";
import { launchPersonalPractice, projectPreview } from "./practice-model";
import "./home-art.css";

export type HomeArtDirection = "sport" | "adventure" | "club";

type Props = {
  direction: HomeArtDirection;
  theme?: "light" | "dark";
  still?: boolean;
  count: number;
  state: AppState;
  go: (screen: NextScreen) => void;
  launch: Launch;
};

const poses = {
  sport: { ready: "point", resume: "notebook", complete: "approve" },
  adventure: { ready: "map", resume: "think", complete: "approve" },
  club: { ready: "lean", resume: "notebook", complete: "trophy" },
} as const;

const headerDate = new Intl.DateTimeFormat("ru-RU", {
  weekday: "long",
  day: "numeric",
  month: "long",
});
const shortDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
});
const plurals = new Intl.PluralRules("ru-RU");
const taskForms: Record<string, string> = { one: "задание", few: "задания" };
const masteryForms: Record<string, string> = {
  one: "навык закреплён",
  few: "навыка закреплено",
};

function taskCount(count: number) {
  return `${count} ${taskForms[plurals.select(count)] ?? "заданий"}`;
}

function masteryOverview(state: AppState, today: string, weekAgo: string) {
  const confirmed = Object.entries(projectPreview(state).families).filter(
    ([, evidence]) => evidence.stage === "confirmed",
  );
  const before = Object.values(
    projectPreview({
      ...state,
      history: state.history.filter((run) => run.day < weekAgo),
    }).families,
  ).filter((evidence) => evidence.stage === "confirmed").length;
  const topicsTried = new Set<number>();
  for (const run of state.history) {
    for (const item of run.items) {
      if (item.no <= 19 && item.attempts) topicsTried.add(item.no);
    }
  }
  return {
    confirmed: confirmed.length,
    delta: confirmed.length - before,
    tried: topicsTried.size,
    exam: state.history.find(
      (run) => run.mode === "exam" && run.day <= today && run.attempts > 0,
    ),
  };
}

export default function HomeArt({
  direction,
  theme,
  still,
  count,
  state,
  go,
  launch,
}: Props) {
  const [plan, setPlan] = useState(false);
  const reduce = useReducedMotion();
  const animate = state.prefs.motion && !still && !reduce;
  const now = new Date();
  const today = localDay(now);
  const weekAgo = localDay(shiftedDate(-6, now));
  const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  const colorScheme =
    theme ??
    (document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  const active = state.active;
  const ids = active?.ids ?? recommended(state, count);
  const goal = state.prefs.goal;
  const solved = Math.min(goal, state.todaySolved);
  const complete = solved === goal;
  const begin = () => {
    setPlan(false);
    if (active) go("solve");
    else if (ids.length) launchPersonalPractice(state, go, launch, count);
  };
  const poseState = complete ? "complete" : active ? "resume" : "ready";
  const title = active ? "Начатая тренировка" : "Персональная тренировка";
  const primary = active ? "Продолжить" : "Начать тренировку";
  const mastery = useMemo(
    () => masteryOverview(state, today, weekAgo),
    [state, today, weekAgo],
  );
  const daily = getDailyRankedRuns(state.history).get(today);
  const league = getLeague(state, now).current;
  const awards = getAwardProgress(state);
  const earned = awards.find(
    (award) => award.earned && state.lastAwards.includes(award.id),
  );
  const nextAward = awards
    .filter((award) => !award.earned && award.rarity !== "secret")
    .sort((a, b) => b.current / b.target - a.current / a.target)[0];
  const challenges = getChallengeProgress(state.history, now);
  const seasonPlayed = state.history.some(
    (run) =>
      run.mode === "season" &&
      run.attempts > 0 &&
      run.day <= today &&
      run.day.startsWith(today.slice(0, 7)),
  );
  const challengeStatus =
    challenges.daily === challenges.target &&
    challenges.weekly === challenges.target
      ? "complete"
      : challenges.daily || challenges.weekly
        ? "active"
        : "available";
  const homeAward = earned ?? nextAward;
  const awardEvent =
    homeAward &&
    ({
      id: "awards",
      title: homeAward.title,
      status: homeAward.earned ? "earned" : "active",
      note: homeAward.earned
        ? "Награда получена"
        : `До награды · ${homeAward.current}/${homeAward.target}`,
    } as const);
  const events = [
    {
      id: "daily",
      title: "Вызов дня",
      status: daily ? "complete" : "available",
      note: daily
        ? `В зачёте ${daily.correct}/${daily.total}`
        : `${taskCount(challengeIds("daily", now).length)} · в зачёт`,
    },
    {
      id: "challenges",
      title: "Испытания",
      status: challengeStatus,
      note: `День ${challenges.daily}/${challenges.target} · неделя ${challenges.weekly}/${challenges.target}`,
    },
    {
      id: "league",
      title: league.league.title,
      status: "available",
      note: `${league.xp} XP за неделю`,
    },
    {
      id: "season",
      title: SEASON_NAMES[now.getMonth()],
      status: seasonPlayed ? "active" : "available",
      note: `${seasonPlayed ? "В процессе" : "Сезон"} · до ${shortDate.format(lastDay)}`,
    },
    ...(awardEvent ? [awardEvent] : []),
  ] as const;

  const heading = (
    <header className="home-art-header">
      <div>
        <p className="home-art-date">{headerDate.format(now)}</p>
        <h1>
          {direction === "sport"
            ? "Тренировочный день"
            : direction === "adventure"
              ? "Твой маршрут"
              : "Мой клуб"}
        </h1>
      </div>
      <span
        className="home-art-streak"
        aria-label={`Серия дней: ${state.streak}`}
      >
        <ProductIcon name="streak" size={23} />
        {state.streak} {plurals.select(state.streak) === "one" ? "день" : "дн."}
      </span>
    </header>
  );
  const portrait = (
    <motion.img
      key={poses[direction][poseState]}
      className="home-art-pose"
      src={`./club/poses/${poses[direction][poseState]}.webp`}
      alt=""
      aria-hidden="true"
      draggable={false}
      initial={animate && complete ? { clipPath: "inset(0 0 16% 0)" } : false}
      animate={{ clipPath: "inset(0 0 0% 0)" }}
      transition={{ duration: animate ? 0.27 : 0 }}
    />
  );
  const actions = (
    <div className="home-art-hero-actions">
      <motion.button
        type="button"
        className="home-art-primary"
        disabled={!ids.length}
        whileTap={animate ? { scale: 0.97, y: 1 } : undefined}
        onClick={() => {
          haptic();
          begin();
        }}
      >
        {primary} <ArrowRight size={17} />
      </motion.button>
      <button
        type="button"
        className="home-art-plan"
        aria-label="Состав тренировки"
        aria-haspopup="dialog"
        onClick={() => {
          haptic();
          setPlan(true);
        }}
      >
        <ListOrdered size={20} />
      </button>
    </div>
  );
  const progress = (
    <button
      type="button"
      className="home-art-progress"
      onClick={() => go("progress")}
    >
      <span>
        Учебный прогресс <ArrowRight size={15} />
      </span>
      {mastery.tried ? (
        <>
          <span className="home-art-progress-value">
            <motion.strong
              key={mastery.confirmed}
              initial={animate ? { y: 3 } : false}
              animate={{ y: 0 }}
              transition={{ duration: 0.25 }}
            >
              {mastery.confirmed}
            </motion.strong>{" "}
            {masteryForms[plurals.select(mastery.confirmed)] ??
              "навыков закреплено"}
          </span>
          <small className="home-art-progress-note">
            {mastery.delta > 0 ? "+" : ""}
            {mastery.delta} за 7 дней · {mastery.tried}/19 тем
            {mastery.exam && (
              <>
                <br />
                Пробник · {mastery.exam.score} б.
              </>
            )}
          </small>
        </>
      ) : (
        <small className="home-art-progress-note">
          Первые результаты появятся после практики
        </small>
      )}
    </button>
  );
  const goalMeter = (
    <section className="home-art-goal" data-complete={complete}>
      <h2>Цель дня</h2>
      <div
        className="home-art-goal-value"
        role="meter"
        aria-label="Решённые задачи"
        aria-valuemin={0}
        aria-valuemax={goal}
        aria-valuenow={solved}
        aria-valuetext={`${solved} из ${goal}${complete ? ". Цель выполнена" : ""}`}
      >
        <strong>{solved}</strong>
        <span> / {goal}</span>
        {complete && <Check size={18} />}
      </div>
      <div className="home-art-goal-bar" aria-hidden="true">
        {Array.from({ length: goal }, (_, i) => (
          <motion.span
            key={i}
            data-filled={i < solved}
            initial={animate && i < solved ? { scaleX: 0.35 } : false}
            animate={{ scaleX: 1 }}
            transition={{ duration: 0.24, delay: animate ? i * 0.025 : 0 }}
          />
        ))}
      </div>
    </section>
  );

  const training = (
    <div className="training-copy">
      <h2>{title}</h2>
      <p>
        {active
          ? `Задание ${active.index + 1} из ${ids.length}`
          : `${taskCount(ids.length)} из ОГЭ`}
      </p>
    </div>
  );
  const eventButton = (event: (typeof events)[number]) => (
    <motion.button
      key={event.id}
      type="button"
      className="home-art-event"
      data-event={event.id}
      data-status={event.status}
      whileTap={animate ? { scale: 0.97 } : undefined}
      initial={animate && event.status === "earned" ? { y: 4 } : false}
      animate={{ y: 0 }}
      onClick={() => go(event.id)}
    >
      <span className="home-art-event-art" aria-hidden="true">
        {event.id === "league" ? (
          <LeagueInsignia league={league.league.title} decorative />
        ) : event.id === "awards" && homeAward ? (
          <AwardArt award={homeAward} />
        ) : (
          <ProductIcon name={event.id} size={49} />
        )}
      </span>
      <span className="home-art-event-copy">
        <b>{event.title}</b>
        <small>{event.note}</small>
      </span>
    </motion.button>
  );
  const featuredEvent = (id: NextScreen) =>
    events.filter((event) => event.id === id).map(eventButton);
  const eventShelf = (exclude: string[] = []) => (
    <section className="home-art-events">
      <h2>События</h2>
      <div className="home-art-event-grid">
        {events.filter((event) => !exclude.includes(event.id)).map(eventButton)}
      </div>
    </section>
  );

  return (
    <div
      className="home-art"
      data-home-art=""
      data-direction={direction}
      data-theme={colorScheme}
      data-motion={animate ? "on" : "off"}
    >
      {direction === "sport" && (
        <div className="composition-stage sport-layout">
          {heading}
          <section className="sport-score">
            {goalMeter}
            {portrait}
          </section>
          <section className="sport-start">
            {training}
            {actions}
          </section>
          {progress}
          {eventShelf()}
        </div>
      )}
      {direction === "adventure" && (
        <div className="composition-stage adventure-layout">
          {heading}
          <div className="route-stops">
            <div className="route-stop route-origin">{progress}</div>
            <section className="route-stop route-camp">
              {portrait}
              {training}
              {actions}
            </section>
            <div className="route-stop route-next">
              {goalMeter}
              {featuredEvent("season")}
            </div>
          </div>
          {eventShelf(["season"])}
        </div>
      )}
      {direction === "club" && (
        <div className="composition-stage club-layout">
          <section className="club-membership">
            {portrait}
            {heading}
            {featuredEvent("league")}
          </section>
          <section className="club-session">
            {training}
            {actions}
            {goalMeter}
          </section>
          <div className="club-bill">
            {featuredEvent("daily")}
            {progress}
          </div>
          {eventShelf(["league", "daily"])}
        </div>
      )}
      <Sheet
        open={plan}
        onOpenChange={setPlan}
        title="Состав тренировки"
        description={
          active ? "Текущий подход" : "Персональная подборка из банка ОГЭ"
        }
      >
        <div
          className="home-art-composition"
          data-direction={direction}
          data-theme={colorScheme}
        >
          <ol className="home-art-plan-list">
            {ids.map((id, i) => {
              const question = bank.get(id);
              return (
                question && (
                  <li
                    key={`${id}-${i}`}
                    aria-current={active?.index === i ? "step" : undefined}
                  >
                    <span>№{question.no}</span>
                    <div>
                      <b>{question.type}</b>
                      <small>{topics[question.no - 1]}</small>
                    </div>
                    {active?.index === i && <small>Текущее</small>}
                  </li>
                )
              );
            })}
          </ol>
          <Action onPress={begin} isDisabled={!ids.length}>
            {primary} <ArrowRight size={17} />
          </Action>
        </div>
      </Sheet>
    </div>
  );
}
