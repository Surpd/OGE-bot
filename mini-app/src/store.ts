import { questions } from "./questions";
import type { SessionData } from "./session-model";

export interface Preferences {
  alias?: string;
  avatar: string;
  title: string;
  goal: number;
  motion: boolean;
}
export interface RunItem {
  id: string;
  no: number;
  correct: boolean;
  hinted: boolean;
  attempts: number;
  selfScore?: number;
  answer?: string;
  outcome?: string;
}
export interface Run {
  id: string;
  day: string;
  mode: string;
  title: string;
  correct: number;
  independent: number;
  attempts: number;
  total: number;
  xp: number;
  score: number;
  items: RunItem[];
}
export interface AppState {
  version: 1;
  prefs: Preferences;
  xp: number;
  streak: number;
  todaySolved: number;
  weekXp: number;
  history: Run[];
  mastery: number[];
  active: SessionData | null;
  lastAwards: string[];
}
export interface LearningRepository {
  load(): AppState | Promise<AppState>;
  save(state: AppState): boolean | Promise<boolean>;
}
export function localDay(date = new Date()) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}
export function shiftedDate(days: number, base = new Date()) {
  const d = new Date(base);
  d.setDate(d.getDate() + days);
  return d;
}
export const bank = new Map(questions.map((q) => [q.id, q]));
function summarize(items: RunItem[]) {
  return {
    total: items.length,
    correct: items.filter((i) => i.correct).length,
    independent: items.filter(
      (i) => i.no <= 19 && i.correct && !i.hinted && i.attempts === 1,
    ).length,
    attempts: items.reduce((sum, i) => sum + i.attempts, 0),
  };
}
function experience(items: RunItem[], history: Run[], day: string) {
  const seen = new Set(
    history
      .filter((r) => r.day === day)
      .flatMap((r) => r.items.filter((i) => i.correct).map((i) => i.id)),
  );
  return items.reduce(
    (sum, i) =>
      sum +
      (i.correct && !seen.has(i.id) && i.no <= 19
        ? i.hinted || i.attempts > 1
          ? 4
          : 12
        : 0),
    0,
  );
}
export function derive(state: AppState, now = new Date()): AppState {
  const today = localDay(now),
    weekStart = localDay(shiftedDate(-((now.getDay() + 6) % 7), now));
  const days = new Set(
    state.history.filter((r) => r.attempts > 0).map((r) => r.day),
  );
  const first = days.has(today) ? 0 : 1;
  let streak = 0;
  while (days.has(localDay(shiftedDate(-first - streak, now)))) streak++;
  const evidence = Array.from({ length: 25 }, () => new Map<string, number>());
  for (const run of state.history)
    for (const item of run.items) {
      const topic = evidence[item.no - 1];
      if (!topic || item.no > 19 || !item.attempts || topic.has(item.id))
        continue;
      topic.set(
        item.id,
        item.correct ? (!item.hinted && item.attempts === 1 ? 1 : 0.45) : 0,
      );
    }
  return {
    ...state,
    streak,
    mastery: evidence.map((m) =>
      Math.round(
        (100 * [...m.values()].reduce((a, b) => a + b, 0)) /
          Math.max(m.size, 3),
      ),
    ),
    xp: state.history.reduce((sum, r) => sum + r.xp, 0),
    weekXp: state.history
      .filter((r) => r.day >= weekStart && r.day <= today)
      .reduce((sum, r) => sum + r.xp, 0),
    todaySolved: new Set(
      state.history
        .filter((r) => r.day === today)
        .flatMap((r) => r.items.filter((i) => i.correct).map((i) => i.id)),
    ).size,
  };
}
export function initialState(now = new Date()): AppState {
  const history: Run[] = [];
  for (const [age, threshold] of [
    [17, 10],
    [10, 14],
  ]) {
    const items = Array.from({ length: 19 }, (_, i) => ({
      id: i + 1 + "-2",
      no: i + 1,
      correct: i < threshold,
      hinted: false,
      attempts: 1,
    }));
    const day = localDay(shiftedDate(-age, now));
    history.unshift({
      id: "demo-exam-" + age,
      mode: "exam",
      title: "Первая часть",
      day,
      ...summarize(items),
      items,
      xp: experience(items, history, day),
      score: threshold,
    });
  }
  const numbers = [
    [6, 7, 9, 10],
    [8, 9, 11, 12],
    [12, 13, 14, 15],
    [6, 9, 11, 16],
    [7, 10, 14, 18],
    [8, 11, 12, 17],
    [6, 9],
  ];
  numbers.forEach((group, index) => {
    const day = localDay(shiftedDate(index - 6, now));
    const ids =
      index === 1 || index === 4
        ? challengeIds(
            index === 1 ? "season" : "daily",
            shiftedDate(index - 6, now),
          )
        : group.map((no) => no + "-1");
    const items = ids.flatMap((id, j) => {
      const q = bank.get(id);
      const no = q?.no ?? 0;
      return q
        ? [
            {
              id: q.id,
              no,
              correct: j !== 2,
              hinted: j === 3,
              attempts: j === 2 ? 2 : 1,
            },
          ]
        : [];
    });
    history.unshift({
      id: "demo-" + index,
      mode: index === 1 ? "season" : index === 4 ? "daily" : "practice",
      title:
        index === 1
          ? "Сезонный подход"
          : index === 4
            ? "Вызов дня"
            : index === 6
              ? "Утренняя разминка"
              : "Смешанная тренировка",
      day,
      ...summarize(items),
      items,
      xp: experience(items, history, day),
      score: 0,
    });
  });
  return derive(
    {
      version: 1,
      prefs: { avatar: "avatar", title: "Новичок", goal: 5, motion: true },
      xp: 0,
      weekXp: 0,
      streak: 0,
      todaySolved: 0,
      mastery: [],
      history,
      active: null,
      lastAwards: [],
    },
    now,
  );
}
export function completeSession(
  state: AppState,
  s: SessionData,
  now = new Date(),
) {
  const id = "run-" + s.startedAt;
  if (state.history.some((r) => r.id === id)) return state;
  const items = s.ids.map((id) => ({
    id,
    no: bank.get(id)!.no,
    attempts: s.entries[id]?.attempts ?? 0,
    correct: !!s.entries[id]?.correct,
    hinted: !!s.entries[id]?.hinted,
    selfScore: s.entries[id]?.selfScore,
    answer: s.entries[id]?.answer,
    outcome: s.entries[id]?.outcome,
  }));
  const day = localDay(now);
  const score =
    s.mode === "exam"
      ? items.reduce(
          (sum, i) =>
            sum +
            (i.no > 19 ? (s.entries[i.id]?.selfScore ?? 0) : Number(i.correct)),
          0,
        )
      : 0;
  const run: Run = {
    id,
    day,
    mode: s.mode,
    title: s.title,
    ...summarize(items),
    items,
    xp: experience(items, state.history, day),
    score,
  };
  return derive(
    { ...state, active: null, history: [run, ...state.history] },
    now,
  );
}
export function recommended(state: AppState, count = 3) {
  const misses = new Set<string>(),
    latest = new Set<string>();
  for (const run of state.history)
    for (const i of run.items) {
      if (!latest.has(i.id) && i.attempts > 0) {
        latest.add(i.id);
        if (!i.correct || i.hinted) misses.add(i.id);
      }
    }
  return questions
    .filter((q) => q.no >= 6 && q.no <= 19)
    .sort(
      (a, b) =>
        Number(misses.has(b.id)) - Number(misses.has(a.id)) ||
        state.mastery[a.no - 1] - state.mastery[b.no - 1] ||
        a.no - b.no,
    )
    .slice(0, count)
    .map((q) => q.id);
}
export function challengeIds(mode: "daily" | "season", date = new Date()) {
  const seasonGeometry = date.getMonth() % 2 === 1;
  const pool = questions
    .filter((q) =>
      mode === "daily"
        ? q.no >= 6 && q.no <= 19
        : seasonGeometry
          ? q.no >= 15 && q.no <= 19
          : q.no >= 6 && q.no <= 14,
    )
    .sort(
      (a, b) =>
        a.id.split("-")[1].localeCompare(b.id.split("-")[1]) || a.no - b.no,
    );
  const key = mode + localDay(date);
  const offset =
    Array.from(key).reduce((a, s) => (a * 31 + s.charCodeAt(0)) >>> 0, 0) %
    pool.length;
  return Array.from(
    { length: Math.min(mode === "daily" ? 3 : 5, pool.length) },
    (_, i) => pool[(offset + i) % pool.length].id,
  );
}
const KEY = "bop-math.demo.v1";
function validRun(r: Run) {
  return (
    r &&
    typeof r.id === "string" &&
    typeof r.title === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(r.day) &&
    ["practice", "daily", "exam", "season"].includes(r.mode) &&
    [r.xp, r.score, r.correct, r.total, r.attempts, r.independent].every(
      (n) => Number.isSafeInteger(n) && n >= 0,
    ) &&
    Array.isArray(r.items) &&
    r.items.every(
      (i) =>
        i &&
        bank.get(i.id)?.no === i.no &&
        typeof i.correct === "boolean" &&
        typeof i.hinted === "boolean" &&
        Number.isInteger(i.attempts) &&
        i.attempts >= 0,
    )
  );
}
export function mockRepository(
  storage: Pick<Storage, "getItem" | "setItem"> | null,
  fallback = initialState,
) {
  return {
    load() {
      try {
        const raw = storage?.getItem(KEY);
        if (raw) {
          const s = JSON.parse(raw) as AppState;
          if (
            s.version === 1 &&
            s.prefs &&
            Array.isArray(s.history) &&
            s.history.every(validRun) &&
            Array.isArray(s.lastAwards) &&
            typeof s.prefs.title === "string" &&
            ["avatar", "win", "coach", "think", "phone"].includes(
              s.prefs.avatar,
            ) &&
            [3, 5, 10, 15].includes(s.prefs.goal) &&
            typeof s.prefs.motion === "boolean"
          ) {
            if (
              s.active &&
              (!s.active.ids?.length ||
                !s.active.ids.every((id) => bank.has(id)) ||
                !s.active.entries ||
                !Number.isFinite(s.active.startedAt) ||
                !["practice", "exam", "daily", "season","scene","mixed","mistakes"].includes(
                  s.active.mode,
                ) ||
                typeof s.active.title !== "string" ||
                !Number.isInteger(s.active.index) ||
                s.active.index < 0 ||
                s.active.index >= s.active.ids.length)
            )
              s.active = null;
            return derive(s);
          }
        }
      } catch {
        /* An unavailable or stale browser store starts a fresh local demo. */
      }
      return fallback();
    },
    save(s: AppState) {
      try {
        if (!storage) return false;
        storage.setItem(KEY, JSON.stringify(s));
        return true;
      } catch {
        return false;
      }
    },
  } satisfies LearningRepository;
}
