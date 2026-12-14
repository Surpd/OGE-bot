import { Coach } from "./bop-live/Coach";
import { progressHash } from "./practice-model";
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { animate as tween, motion as Motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import type { AwardProgress } from "../rewards";
import { Action, haptic, Sheet } from "./controls";
import { ArrowRight, Check, ListOrdered, ProductIcon } from "./icons";
import { LeagueInsignia, StudioAward } from "./Insignia";
import { AwardArt } from "./awardArt";
import { ClubMedal, type ArtFamily } from "./ClubGallery";
import type { NextScreen } from "./model";
import "./hybrid.css";
export { StreakBadge } from "./HybridStreak";

type Meter = { progress: number; target: number };
type ActionProps = { onOpen: () => void };
type PlanEntry = {
  id: string;
  number: number;
  title: string;
  topic?: string;
  reason?: string;
  position: number;
  status: "current" | "done" | "upcoming";
};
type Training = {
  state: "new" | "ready" | "resume" | "complete" | "updated" | "unavailable";
  count?: number;
  position?: number;
  title?: string;
  number?: number;
  reason?: string;
  plan: PlanEntry[];
  partialPlan?: boolean;
  busy?: boolean;
};
type Study = {
  confirmed: number;
  total?: number;
  hasHistory: boolean;
  examNumbers?: boolean;
  goal?: { number: number; confirmed: number; total: number; next?: string; first: boolean };
  change?: { value: number; label: string };
  exam?: { score: number; max?: number };
};
type Daily = { date: string; count: number; result?: number; active?: boolean };
type Challenges = { daily?: Meter; weekly?: Meter };
type League = { title: string; participating: boolean; rank?: number; xp?: number };
type Season = { title: string; until: string; meter?: Meter; winter?: boolean };
type Award = {
  title: string;
  earned: boolean;
  meter?: Meter;
  art: { offline: AwardProgress } | { family: ArtFamily; tier: number };
};
export type HybridHomeData = {
  day: string;
  training: Training;
  goal?: Meter;
  progress?: Study;
  streak?: number;
  daily?: Daily;
  challenges?: Challenges;
  league?: League;
  season?: Season;
  award?: Award;
};

const dayFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "long", weekday: "long", timeZone: "UTC",
});
const shortDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "short", timeZone: "UTC",
});
const plurals = new Intl.PluralRules("ru-RU");
const taskForms: Record<string, string> = { one: "задание", few: "задания" };
const itemCount = (count: number) => `${count} ${taskForms[plurals.select(count)] ?? "заданий"}`;
function displayDate(day: string, formatter: Intl.DateTimeFormat) {
  const date = new Date(day + "T12:00:00Z");
  return Number.isFinite(date.getTime()) ? formatter.format(date) : undefined;
}
function buttonLabel(training: Training) {
  return training.state === "resume" ? "Продолжить" : "Начать тренировку";
}
function useAnimate(enabled = true) {
  const reduced = useReducedMotion();
  return enabled && !reduced;
}
function Ratio({ value, max }: { value: number; max?: number }) {
  return (
    <span className="hybrid-ratio">
      <strong>{value}</strong>{max !== undefined && <small>/{max}</small>}
    </span>
  );
}
function StudyCount({ value, max, from, animate }: {
  value: number; max?: number; from: number; animate: boolean;
}) {
  const count = useMotionValue(animate ? from : value);
  const rounded = useTransform(count, Math.round);
  useEffect(() => {
    if (!animate) {
      count.set(value);
      return;
    }
    const transition = tween(count, value, { duration: 0.4, ease: "easeOut" });
    return () => transition.stop();
  }, [animate, count, value]);
  return (
    <span className="hybrid-ratio" role="img" aria-label={max ? `${value} из ${max}` : String(value)}>
      <Motion.strong aria-hidden="true">{rounded}</Motion.strong>
      {max !== undefined && <small aria-hidden="true">/{max}</small>}
    </span>
  );
}
function Bar({ meter, label, animate, segmented }: {
  meter: Meter; label: string; animate?: boolean; segmented?: boolean;
}) {
  const value = Math.min(meter.target, Math.max(0, meter.progress));
  const fill = meter.target > 0 ? 100 * value / meter.target : 0;
  return (
    <div className="hybrid-meter" data-segmented={!!segmented} data-motion={animate ? "on" : "off"}
      style={{ "--fill": fill + "%" } as CSSProperties}
      role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={meter.target}
      aria-valuenow={value} aria-valuetext={`${value} из ${meter.target}`}
    >
      {segmented ? Array.from({ length: meter.target }, (_, index) => (
        <span key={index} data-filled={index < value} />
      )) : <span />}
    </div>
  );
}

export function TrainingTile({ training, onStart, onComposition, motion, returning = false }: {
  returning?: boolean;
  training: Training; onStart: () => void; onComposition: () => void; motion?: boolean;
}) {
  const animate = useAnimate(motion);
  const resume = training.state === "resume";
  const unavailable = training.state === "unavailable";
  const task = training.plan.find(item => item.status === "current") ?? training.plan.find(item => item.status !== "done");
  const cue = resume ? "resume" : training.state === "complete" ? "complete"
    : training.state === "updated" || unavailable ? "plan" : returning ? "return" : "welcome";
  return (
    <section className="hybrid-training" data-state={training.state}>
      <Coach location="home" identity={training.state + "-" + (training.position ?? 0)} cue={cue} moving={animate && !unavailable}>
        <h2>{training.title ?? (resume ? "Начатая тренировка" : "Персональная тренировка")}</h2>
        <p>{unavailable ? "Подборка недоступна" : resume && training.position && training.count
          ? `${training.number ? `№${training.number} · ` : ""}Задание ${training.position} из ${training.count}`
          : training.state === "complete" ? training.count ? `Ещё ${itemCount(training.count)}` : "Тренировка завершена"
          : training.state === "updated" && training.count ? `Новая подборка · ${itemCount(training.count)}`
          : training.count ? itemCount(training.count) : "Подборка готова"}</p>
        {task && !training.reason && !unavailable && !training.title && (
          <p className="bop-topic">{resume ? "Сейчас" : "Старт"} · №{task.number} {task.title}</p>
        )}
        {training.reason && !resume && !unavailable && <p>{training.reason}</p>}
      </Coach>
      {!unavailable && <button className="bop-open-plan" type="button" onClick={onComposition}
        aria-label="Посмотреть план с Бопом" aria-haspopup="dialog" />}
      <div className="hybrid-training-actions">
        <Motion.button type="button" className="hybrid-primary"
          disabled={unavailable || training.busy} whileTap={animate ? { y: 1, scale: 0.98 } : undefined}
          onClick={() => { haptic(); onStart(); }}
        >
          {buttonLabel(training)} <ArrowRight size={18} />
        </Motion.button>
        <button type="button" className="hybrid-plan" aria-label="Состав тренировки" aria-haspopup="dialog"
          disabled={unavailable} onClick={() => { haptic(); onComposition(); }}>
          <ListOrdered size={21} />
        </button>
      </div>
    </section>
  );
}

export function GoalTile({ goal, motion, onEdit, showUnit }: {
  goal?: Meter; motion?: boolean; onEdit?: () => void; showUnit?: boolean;
}) {
  const animate = useAnimate(motion);
  const value = goal?.progress ?? 0;
  const state = !goal?.target ? "unavailable" : value === 0 ? "empty"
    : value > goal.target ? "exceeded" : value === goal.target ? "complete" : "partial";
  const label = goal && value >= goal.target ? "Цель дня выполнена" : "Цель дня";
  return (
    <section className="hybrid-goal" data-state={state}>
      <h2>{onEdit ? <button className="hybrid-goal-edit" type="button" aria-haspopup="dialog" onClick={onEdit}>
        {label}
      </button> : label}{showUnit && <small className="hybrid-goal-unit"> · задания с ответом</small>}</h2>
      {goal && goal.target > 0 ? (
        <>
          <div className="hybrid-goal-value" aria-hidden="true">
            <Ratio value={Math.min(value, goal.target)} max={goal.target} />
            {(state === "complete" || state === "exceeded") && <Check size={18} />}
          </div>
          <Bar meter={goal} label={showUnit ? "Цель дня · задания с ответом" : "Цель дня"} animate={animate} segmented={goal.target <= 15} />
          {value > goal.target && <small className="hybrid-goal-total">С ответом за день — {itemCount(value)}</small>}
        </>
      ) : <span className="hybrid-label">Нет данных</span>}
    </section>
  );
}

export function ProgressTile({ progress, onOpen, motion }: { progress?: Study; motion?: boolean } & ActionProps) {
  const animate = useAnimate(motion);
  const study = progress?.goal ?? progress;
  return (
    <button type="button" className="hybrid-progress" onClick={onOpen}
      data-state={!progress ? "unavailable" : progress.hasHistory ? "active" : "empty"}>
      <span className="hybrid-tile-art" aria-hidden="true"><ProductIcon name="practice" size={64} /></span>
      <span className="hybrid-progress-copy">
        <b>Учебный прогресс <ArrowRight size={17} /></b>
        {progress?.goal?.first ? (
          <span className="hybrid-label">Начнём с №{progress.goal.number}</span>
        ) : study && (progress?.hasHistory || study.total !== undefined) ? (
          <>
            <StudyCount value={study.confirmed} max={study.total} animate={animate}
              from={study.confirmed - (progress?.change?.value ?? 0)} />
            <span className="hybrid-label">{progress?.goal ? `№${progress.goal.number} · типов закреплено`
              : progress?.examNumbers ? "Номеров ОГЭ закреплено" : "Навыков закреплено"}</span>
            {progress?.goal?.next && <span className="hybrid-label hybrid-focus-copy">{progress.goal.next}</span>}
            {!!study.total && (
              <span className="hybrid-progress-track" aria-hidden="true"
                style={{ "--fill": `${100 * Math.min(study.total, study.confirmed) / study.total}%` } as CSSProperties}>
                <span />
              </span>
            )}
          </>
        ) : <span className="hybrid-label">{progress ? "Начни практику, чтобы увидеть результаты" : "Статистика пока недоступна"}</span>}
      </span>
      {(progress?.change || progress?.exam) && (
        <span className="hybrid-progress-extras">
          {progress.change && <span className="hybrid-stat" data-positive={progress.change.value > 0}><strong>{progress.change.value > 0 ? "+" : ""}{progress.change.value}</strong><small>{progress.change.label}</small></span>}
          {progress.exam && <span className="hybrid-stat"><Ratio value={progress.exam.score} max={progress.exam.max} /><small>Пробник</small></span>}
        </span>
      )}
    </button>
  );
}

function Tile({ name, title, art, state, onOpen, children }: {
  name: string; title: string; art: ReactNode; state?: string; children?: ReactNode;
} & ActionProps) {
  return (
    <button type="button" className={`hybrid-tile hybrid-${name}`} data-state={state} onClick={onOpen}>
      <span className="hybrid-tile-art" aria-hidden="true">{art}</span>
      <span className="hybrid-tile-copy"><b>{title}</b>{children}</span>
      <ArrowRight className="hybrid-tile-arrow" size={15} />
    </button>
  );
}

export function DailyTile({ daily, onOpen }: { daily?: Daily } & ActionProps) {
  return (
    <Tile name="daily" title="Вызов дня" art={<img src="./club/home-final/daily-target.webp" width="64" height="64" alt="" />}
      state={!daily ? "unavailable" : daily.result !== undefined ? "complete" : daily.active ? "active" : "available"} onOpen={onOpen}>
      {daily ? (
        <span className="hybrid-tile-metrics">
          {daily.result !== undefined ? <><Ratio value={daily.result} max={daily.count} /><span className="hybrid-label">В зачёте</span></>
            : <><Ratio value={daily.count} /><span className="hybrid-label">{taskForms[plurals.select(daily.count)] ?? "заданий"}</span></>}
        </span>
      ) : <span className="hybrid-label">Нет данных</span>}
    </Tile>
  );
}

export function ChallengesTile({ challenges, onOpen }: { challenges?: Challenges } & ActionProps) {
  const meters = [["Сегодня", challenges?.daily], ["Неделя", challenges?.weekly]] as const;
  return (
    <Tile name="challenges" title="Испытания" art={<ProductIcon name="challenges" size={50} />} onOpen={onOpen}>
      <span className="hybrid-tile-metrics">
        {meters.map(([label, meter]) => meter && meter.target > 0 && (
          <span key={label} className="hybrid-challenge-meter" data-complete={meter.progress >= meter.target}>
            <small>{label}</small>
            <Ratio value={Math.min(meter.progress, meter.target)} max={meter.target} />
            <span className="hybrid-mini-meter" aria-hidden="true" style={{ "--fill": `${100 * Math.min(1, meter.progress / meter.target)}%` } as CSSProperties} />
          </span>
        ))}
        {!meters.some(([, meter]) => meter && meter.target > 0) && <span className="hybrid-label">Нет данных</span>}
      </span>
    </Tile>
  );
}

export function LeagueTile({ league, onOpen }: { league?: League } & ActionProps) {
  return (
    <Tile name="league" title={league?.title ?? "Лига"} state={league?.participating ? "active" : "inactive"}
      art={league?.participating ? <LeagueInsignia league={league.title} decorative /> : <ProductIcon name="league" size={45} />} onOpen={onOpen}>
      <span className="hybrid-tile-metrics">
        {!league?.participating ? <span className="hybrid-label">{league ? "Вне рейтинга" : "Нет данных"}</span>
          : league.rank !== undefined ? <><Ratio value={league.rank} /><span className="hybrid-label">место</span></>
          : <span className="hybrid-label">{league.xp ? `${league.xp} XP` : "Без места"}</span>}
      </span>
    </Tile>
  );
}
export function SeasonTile({ season, onOpen }: { season?: Season } & ActionProps) {
  const art = season?.winter
    ? <img src="./club/home-final/winter-cup.webp" width="56" height="56" alt="" />
    : <StudioAward family="season" level={4} decorative />;
  return (
    <Tile name="season" title={season?.title ?? "Сезон"} art={art} onOpen={onOpen}>
      <span className="hybrid-tile-metrics">
        {season?.meter && <><Ratio value={season.meter.progress} max={season.meter.target} /><span className="hybrid-label">XP</span></>}
        {season && <span className="hybrid-label">До {displayDate(season.until, shortDate) ?? season.until}</span>}
        {!season && <span className="hybrid-label">Нет данных</span>}
      </span>
      {!!season?.meter?.target && <span className="hybrid-mini-meter" aria-hidden="true"
        style={{ "--fill": `${100 * Math.min(1, season.meter.progress / season.meter.target)}%` } as CSSProperties} />}
    </Tile>
  );
}
export function AwardTile({ award, onOpen }: { award: Award } & ActionProps) {
  const art = "offline" in award.art ? <AwardArt award={award.art.offline} /> : <ClubMedal {...award.art} title={award.title} />;
  return (
    <Tile name="award" title={award.title} art={art} state={award.earned ? "earned" : "active"} onOpen={onOpen}>
      <span className="hybrid-tile-metrics">
        {award.earned ? <span className="hybrid-label"><Check size={15} /> Получена</span>
          : award.meter && <Ratio value={award.meter.progress} max={award.meter.target} />}
      </span>
    </Tile>
  );
}

export function TrainingComposition({ training, open, onOpenChange, onStart }: {
  training: Training; open: boolean; onOpenChange: (open: boolean) => void; onStart: () => void;
}) {
  return (
    <Sheet title="Состав тренировки" description={training.state === "resume" ? "Текущий подход" : undefined} open={open} onOpenChange={onOpenChange}>
      <div className="hybrid-composition">
        {training.plan.length > 0 && (
          <ol className="hybrid-plan-list">
            {training.plan.map((item) => (
              <li key={item.id} value={item.position} data-status={item.status} aria-current={item.status === "current" ? "step" : undefined}>
                <span>№{item.number}</span>
                <div><b>{item.title}</b>{(item.reason || item.topic) && <small>{item.reason || item.topic}</small>}</div>
                {item.status === "done" ? <span aria-label="Выполнено"><Check size={18} /></span>
                  : item.status === "current" && <small>Сейчас</small>}
              </li>
            ))}
          </ol>
        )}
        {training.partialPlan && <p>Остальные задания открываются по порядку.</p>}
        {!training.plan.length && !training.partialPlan && <p>Состав появится, когда будет готова подборка.</p>}
        <Action isDisabled={training.busy || training.state === "unavailable"} onPress={onStart}>
          {buttonLabel(training)} <ArrowRight size={17} />
        </Action>
      </div>
    </Sheet>
  );
}

export default function HybridHome({ data, go, onPersonal, onGoal, motion = true, returning = false }: {
  returning?: boolean;
  data: HybridHomeData; go: (screen: NextScreen) => void; onPersonal: () => void; onGoal?: (goal: number) => Promise<void>; motion?: boolean;
}) {
  const [editingGoal, setEditingGoal] = useState(false);
  const [savingGoal, setSavingGoal] = useState(false);
  const [composition, setComposition] = useState(false);
  const start = () => { setComposition(false); onPersonal(); };
  return (
    <div className="hybrid-home" data-home-final="" data-motion={useAnimate(motion) ? "on" : "off"}>
      <div className="hybrid-masthead">
        <header className="hybrid-heading">
          <h1>Сегодня</h1>
          <time dateTime={data.day}>{displayDate(data.day, dayFormat)}</time>
        </header>
        <div className="hybrid-row-top">
          <TrainingTile returning={returning} training={data.training} onStart={start} onComposition={() => setComposition(true)} motion={motion} />
        </div>
      </div>
      <GoalTile goal={data.goal} showUnit={data.progress?.examNumbers} motion={motion} onEdit={onGoal ? () => setEditingGoal(true) : undefined} />
      {onGoal && <Sheet title="Цель дня" open={editingGoal} onOpenChange={setEditingGoal}>
        <p>Засчитываются задания, на которые ты ответил в боте или приложении. Несколько попыток в одном задании считаются один раз.</p>
        <div className="nx-goal-choices">
          {[3, 5, 10].map((n) => <button key={n} type="button" disabled={savingGoal} aria-pressed={data.goal?.target === n}
            onClick={async () => {
              setSavingGoal(true);
              try { await onGoal(n); setEditingGoal(false); }
              finally { setSavingGoal(false); }
            }}>{itemCount(n)}</button>)}
        </div>
      </Sheet>}
      <ProgressTile progress={data.progress} onOpen={() => {
        if (data.progress?.goal) location.hash = progressHash(data.progress.goal.number);
        else go("progress");
      }} motion={motion} />
      <section className="hybrid-events" aria-label="События">
        <h2>События</h2>
        <div className="hybrid-row-events">
          <DailyTile daily={data.daily} onOpen={() => go("daily")} />
          <ChallengesTile challenges={data.challenges} onOpen={() => go("challenges")} />
        </div>
        <div className="hybrid-row-club">
          <SeasonTile season={data.season} onOpen={() => go("season")} />
          <LeagueTile league={data.league} onOpen={() => go("league")} />
          {data.award && <AwardTile award={data.award} onOpen={() => go("awards")} />}
        </div>
      </section>
      <TrainingComposition training={data.training} open={composition} onOpenChange={setComposition} onStart={start} />
    </div>
  );
}
