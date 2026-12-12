import { getAwardProgress, getChallengeProgress, getDailyRankedRuns, SEASON_NAMES } from "../rewards";
import { topics } from "../questions";
import { bank, challengeIds, derive, localDay, recommended, shiftedDate, type AppState } from "../store";
import type { Bootstrap } from "./api";
import { examMaximum } from "./exam-score";
import { examHomeGoal, examTotals, examTypeNext } from "./exam-progress";
import { directions, sceneState, scenes, type Scene } from "./art-scenes";
import type { HybridHomeData } from "./HybridHome";
import { describeAward } from "./live-award-model";
import { practiceNodes, projectPreview } from "./practice-model";
import type { ServerSolveSession } from "./server-solve";

type Training = HybridHomeData["training"];
const bronze = "Бронзовая лига";
const tiers = { bronze, silver: "Серебряная лига", gold: "Золотая лига", diamond: "Алмазная лига" };
const quarters = ["январь–март", "апрель–июнь", "июль–сентябрь", "октябрь–декабрь"];
function seasonTitle(id: string) {
  const quarter = /^\d{4}-Q([1-4])$/.exec(id);
  if (quarter) return `Сезон · ${quarters[Number(quarter[1]) - 1]}`;
  const month = /^\d{4}-(0[1-9]|1[0-2])$/.exec(id);
  return month ? SEASON_NAMES[Number(month[1]) - 1] : "Сезон";
}

export function hybridOptions(search: string) {
  const params = new URLSearchParams(search);
  const finalPreview = params.get("home") === "final";
  const archived = directions.some((direction) => direction === params.get("art"));
  const enabled = finalPreview || (params.get("home") !== "legacy" && !archived);
  const scene = params.get("scene") ?? "";
  const fixture = finalPreview && (Object.hasOwn(scenes, scene) || scene === "long" || scene === "partial")
    ? scene as Scene | "long" | "partial"
    : undefined;
  const theme = params.get("theme");
  return {
    enabled, fixture,
    theme: theme === "light" || theme === "dark" ? theme : undefined,
  } as const;
}

export function hybridFixture(scene: NonNullable<ReturnType<typeof hybridOptions>["fixture"]>) {
  const state = sceneState(scene === "long" || scene === "partial" ? "streak" : scene);
  if (scene !== "resume" || !state.active || state.active.ids.length < 2) return state;
  const id = state.active.ids[0];
  return {
    ...state,
    active: {
      ...state.active, index: 1,
      entries: { [id]: { attempts: 1, correct: true, hinted: false, outcome: "solved" as const } },
    },
  };
}

function chooseAward<T extends { id: string; earned: boolean; current: number; target: number }>(awards: T[], revealed: string[]) {
  const justEarned = revealed.map((id) => awards.find((award) => award.id === id && award.earned)).find(Boolean);
  return justEarned ?? awards
    .filter((award) => !award.earned && award.target > 0 && award.current > 0)
    .sort((a, b) => b.current / b.target - a.current / a.target)[0];
}

export function offlineHybridData(
  state: AppState,
  count: number,
  now = new Date(),
  fixture?: ReturnType<typeof hybridOptions>["fixture"],
): HybridHomeData {
  const day = localDay(now);
  const active = state.active;
  const ids = active?.ids ?? recommended(state, count);
  const recent = state.history[0];
  const recentPersonal = recent?.mode === "practice" && recent.title === "Тренировка с Бопом" && recent.day === day;
  const priorPlan = !active && recent && !recentPersonal && recent.day === day
    ? recommended(derive({ ...state, history: state.history.slice(1) }, now), count)
    : undefined;
  const updated = priorPlan && ids.some((id, index) => id !== priorPlan[index]);
  const training: Training = {
    state: active ? "resume" : !ids.length ? "unavailable" : recentPersonal ? "complete"
      : updated ? "updated" : recent ? "ready" : "new",
    count: ids.length,
    title: fixture === "long" ? "Персональная тренировка по алгебре и геометрии" : undefined,
    position: active ? active.index + 1 : undefined,
    plan: ids.flatMap((id, index) => {
      const task = bank.get(id);
      if (!task) return [];
      return [{
        id, number: task.no, title: task.type, topic: topics[task.no - 1],
        position: index + 1,
        status: active?.index === index ? "current" : active?.entries[id]?.outcome ? "done" : "upcoming",
      }];
    }),
  };
  const available = new Set(practiceNodes().filter((node) => (node.number ?? 1) <= 19)
    .flatMap((node) => node.families.filter((family) => family.available).map((family) => family.id)));
  const confirmed = (source: AppState) => Object.entries(projectPreview(source).families)
    .filter(([id, value]) => available.has(id) && value.stage === "confirmed").length;
  const mastered = confirmed(state);
  const week = localDay(shiftedDate(-6, now));
  const earlier = confirmed({ ...state, history: state.history.filter((run) => run.day < week) });
  const exam = state.history.find((run) => run.mode === "exam" && run.attempts > 0);
  const seasonKey = day.slice(0, 7);
  const seasonXp = state.history.filter((run) => run.mode === "season" && run.day <= day && run.day.startsWith(seasonKey))
    .reduce((sum, run) => sum + run.xp, 0);
  const daily = getDailyRankedRuns(state.history).get(day);
  const challenges = getChallengeProgress(state.history, now);
  const award = chooseAward(getAwardProgress(state).filter((entry) => entry.earned || entry.rarity !== "secret"), state.lastAwards);
  const data: HybridHomeData = {
    day, training,
    goal: { progress: state.todaySolved, target: state.prefs.goal }, streak: state.streak,
    progress: {
      confirmed: mastered, total: available.size || undefined,
      hasHistory: state.history.some((run) => run.attempts > 0),
      change: mastered !== earlier ? { value: mastered - earlier, label: "за 7 дней" } : undefined,
      exam: exam ? { score: exam.score, max: examMaximum(exam) } : undefined,
    },
    daily: { date: day, count: challengeIds("daily", now).length, result: daily?.correct, active: active?.mode === "daily" },
    challenges: {
      daily: { progress: challenges.daily, target: challenges.target },
      weekly: { progress: challenges.weekly, target: challenges.target },
    },
    league: { title: "Недельная лига", participating: false },
    season: {
      title: SEASON_NAMES[now.getMonth()],
      until: localDay(new Date(now.getFullYear(), now.getMonth() + 1, 0)),
      meter: { progress: seasonXp, target: 150 },
      winter: now.getMonth() === 11,
    },
    award: award && { title: award.title, earned: award.earned, meter: { progress: award.current, target: award.target }, art: { offline: award } },
  };
  return fixture === "partial" ? {
    ...data, training: { state: "unavailable", plan: [] }, goal: undefined, progress: undefined, challenges: { weekly: data.challenges?.weekly }, award: undefined,
  } : data;
}

function completedChallenges(goals: { progress: number; target: number }[]) {
  return goals.length ? { progress: goals.filter((goal) => goal.progress >= goal.target).length, target: goals.length } : undefined;
}

export function liveHybridData(
  data: Bootstrap,
  session: ServerSolveSession | null,
  count: number,
  busy: boolean,
  freshAwards: string[],
  recommendationChanged = false,
): HybridHomeData {
  const active = session?.status === "active" ? session : null;
  const { arena, progress } = data;
  const plan = data.personal_plan?.slice(0, count) ?? [];
  const current = active?.item;
  const fallbackCount = data.personal_plan ? plan.length : undefined;
  const training: Training = {
    state: active ? "resume" : fallbackCount === 0 ? "unavailable"
      : session?.status === "completed" && session.mode === "personal" ? "complete"
      : recommendationChanged ? "updated" : progress.history.length ? "ready" : "new",
    position: active?.position,
    number: progress.exam ? current?.number : undefined,
    reason: progress.exam ? plan[0]?.reason : undefined,
    count: active?.count ?? fallbackCount,
    plan: active ? current ? [{
      id: current.id, number: current.number, title: current.title, position: active.position, status: current.outcome === "issued" ? "current" : "done",
    }] : [] : plan.map((item, index) => ({
      id: `${item.family_id}-${index}`, number: item.number, title: item.title,
      topic: topics[item.number - 1], reason: progress.exam ? item.reason : undefined, position: index + 1, status: "upcoming",
    })),
    partialPlan: !!active && (!current || active.count > 1),
    busy,
  };
  const examProgress = progress.exam && examTotals(progress.exam);
  const preferredNumber = current?.number ?? progress.history[0]?.number;
  const goal = progress.exam && examHomeGoal(progress.exam, preferredNumber, active ? undefined : plan[0]?.number);
  const numberCatalog = goal && data.catalog.numbers.find(({ number }) => number === goal.number);
  const types = goal ? goal.number <= 5
    ? data.catalog.stories.flatMap(({ families }) => families
      .filter(({ number }) => number === goal.number).map(({ id, title }) => ({ id, title, family_ids: [id] })))
    : numberCatalog?.topics?.flatMap(({ types, skills }) => types ?? skills)
      ?? numberCatalog?.families.map(({ id, title }) => ({ id, title, family_ids: [id] })) ?? [] : [];
  const typeStates = types.flatMap(({ id }) => progress.exam?.types[id] ? [progress.exam.types[id]] : []);
  const family = current?.family_id ?? progress.history[0]?.family_id ?? plan[0]?.family_id;
  const preferred = types.find(({ id, family_ids }) => family && (id === family || family_ids.includes(family)));
  const preferredState = preferred && progress.exam?.types[preferred.id];
  const focus = preferredState && (preferredState.stage !== "confirmed" || preferredState.review_due)
    ? preferredState : typeStates.find(({ stage }) => stage === "gap" || stage === "check")
    ?? typeStates.find(({ stage }) => stage === "practice")
    ?? typeStates.find(({ review_due }) => review_due);
  const closestStep = focus && (focus.practice > 0 && focus.stage !== "confirmed"
    ? `Зачтено ${focus.practice} · цель ${focus.target} из ${focus.window}`
    : examTypeNext(focus));
  const focusTitle = focus && types.find(({ id }) => progress.exam?.types[id] === focus)?.title;
  const totals = examProgress ?? arena.territories.reduce((acc, item) => ({
    confirmed: acc.confirmed + item.confirmed, total: acc.total + item.target,
  }), { confirmed: 0, total: 0 });
  const exam = progress.exams?.[0];
  const award = chooseAward(data.awards, freshAwards);
  const art = award && describeAward(award, data.awards);
  return {
    day: arena.day, training, goal: arena.daily_goal, streak: arena.streak,
    progress: {
      confirmed: totals.confirmed, total: totals.total || undefined,
      ...(examProgress && { examNumbers: true }),
      goal: goal ? { ...goal, first: goal.stage === "unchecked" && !progress.total?.answered_tasks,
        next: closestStep && closestStep !== training.reason
          ? focusTitle ? `${focusTitle} · ${closestStep}` : closestStep : undefined } : undefined,
      hasHistory: !!(progress.total?.answered_tasks || progress.history.length || totals.confirmed || exam),
      exam: exam ? { score: exam.score, max: exam.max_points } : undefined,
    },
    daily: { date: arena.day, count: 1, result: arena.daily_challenge.played && arena.daily_challenge.correct !== null
      ? Number(arena.daily_challenge.correct) : undefined, active: active?.mode === "challenge" },
    challenges: { daily: completedChallenges(arena.daily_challenges), weekly: completedChallenges(arena.weekly_challenges) },
    league: {
      title: arena.league.tier ? tiers[arena.league.tier] : "Недельная лига", participating: arena.league.opted_in || !!arena.league.legacy_participation,
      rank: arena.league.rank ?? undefined, xp: arena.league.xp,
    },
    season: { title: seasonTitle(arena.season.id), until: arena.season.ends_on, meter: arena.season, winter: arena.day.slice(5, 7) === "12" },
    award: art && award ? {
      title: art.title, earned: award.earned,
      meter: { progress: award.current, target: award.target }, art,
    } : undefined,
  };
}
