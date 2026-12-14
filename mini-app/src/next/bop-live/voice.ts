import type { Pose } from "./animate";

// The contract test checks this small client subset against the editorial bank.
export const lines = {
  1: "Пять из пяти. Без подсказок. Сильно.",
  6: "Вот это я понимаю.",
  7: "А вот это красиво.",
  8: "Вопросов нет.",
  11: "GG. Хорошая тренировка.",
  12: "Ты сегодня в ударе.",
  13: "Так, неплохо. Даже очень.",
  26: "Тут ещё есть над чем поработать.",
  106: "О, снова в деле.",
  107: "О, какие люди.",
  114: "Продолжим с того места, где остановились.",
  115: "Есть незаконченные дела.",
  116: "Продолжаем?",
  120: "Ну что, погнали?",
  126: "Красиво.",
  127: "Хорош.",
  146: "А вот теперь сошлось.",
  147: "Ага, теперь верно.",
  148: "Вот, теперь порядок.",
  151: "Не сходится. Попробуй ещё.",
  152: "Не тот ответ. Ещё попытка?",
  153: "Так, давай ещё раз.",
  171: "Нормально. Главное, что разобрался.",
} as const;

export type LineId = keyof typeof lines;
const options = {
  welcome: [120], return: [106, 107, 120], resume: [116, 115, 114],
  correct: [126, 127], repair: [146, 147, 148, 171],
  difficulty: [153, 152, 151], strong: [6, 7, 8], strongLong: [6, 7, 8, 11, 12, 13],
  perfectFive: [1, 6, 7, 8, 11, 12, 13], mixed: [26],
  hint: [], repeat: [], assisted: [], allCorrect: [], review: [], finish: [], plan: [], complete: [],
} satisfies Record<string, LineId[]>;
export type Cue = keyof typeof options;

export function outcome(correct: boolean, attempts: number, helped: boolean): Cue {
  if (!correct) return "review";
  if (helped) return "assisted";
  return attempts > 1 ? "repair" : "correct";
}

export function summary(total: number, independent: number, correct: number, hadErrors = false): Cue {
  if (total > 0 && independent === total) return total === 5 ? "perfectFive" : total >= 4 ? "strongLong" : "strong";
  if (total > 0 && correct === total) return "allCorrect";
  return independent > 0 && (correct > independent || hadErrors) ? "mixed" : "finish";
}

export function choose(cue: Cue, recent: readonly number[]) {
  // A factual prompt or a quiet gesture is preferable to repeating a line.
  const available: LineId[] = options[cue].filter(id => !recent.includes(id));
  if (cue === "perfectFive" && available.includes(1)) return 1;
  return available.length ? available[Math.floor(Math.random() * available.length)] : undefined;
}

const storageKey = "bop.next.lines.v1";
function readRecent(): number[] {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(storageKey) ?? "[]");
    if (Array.isArray(value)) return value.filter(n => Number.isInteger(n) && Object.hasOwn(lines, n)).slice(-5);
  } catch { /* Private webviews can disable storage. */ }
  return [];
}

let recent = readRecent();
const counts = new Map<Cue, number>();
// Keep visual variety even when there are no unused lines to say.
const poses: Record<Cue, readonly Pose[]> = {
  welcome: ["point", "wait"], return: ["wait", "point"], resume: ["map", "notebook"],
  plan: ["map"], complete: ["sit", "lean"],
  correct: ["approve", "mastery", "wait", "lean"],
  repair: ["mastery", "approve", "wait"], assisted: ["wait", "lean", "approve"],
  repeat: ["lean", "wait"], difficulty: ["support", "think"], hint: ["notebook", "map"], review: ["think", "notebook"],
  strong: ["trophy", "mastery"], strongLong: ["trophy", "mastery"], perfectFive: ["trophy"],
  mixed: ["map", "think"], allCorrect: ["think", "map"], finish: ["sit", "support"],
};
const recentPoses = new Map<Cue, Pose[]>();
let lastPose: Pose | undefined;

function pickPose(cue: Cue, geometry: boolean): Pose {
  const history = recentPoses.get(cue) ?? [];
  const pool = geometry && (cue === "correct" || cue === "hint")
    ? ["drawing" as const, ...poses[cue]] : poses[cue];
  const candidates = pool.filter(p => p !== lastPose);
  if (!candidates.length) return pool[0];
  const fresh = candidates.filter(p => !history.includes(p));
  if (!history.length || fresh[0] === "drawing") return fresh[0];
  if (fresh.length) return fresh[Math.floor(Math.random() * fresh.length)];
  return history.find(p => candidates.includes(p))!;
}

const seen = new Map<string, { id?: LineId; variant: number; pose: Pose }>();
export function select(cue: Cue, identity: string, geometry = false) {
  const key = cue + ":" + identity;
  const previous = seen.get(key);
  if (previous) return { ...previous, repeated: true, record() {} };
  const id = choose(cue, recent);
  const pose = pickPose(cue, geometry);
  const count = counts.get(cue) ?? 0;
  const offset = cue === "repair" ? 2 : ["assisted", "hint", "review", "finish"].includes(cue) ? 1 : 0;
  const variant = (count + offset) % 3;
  return {
    id, variant, pose, repeated: false,
    record() {
      if (seen.has(key)) return;
      counts.set(cue, count + 1);
      lastPose = pose;
      const previousPoses = recentPoses.get(cue) ?? [];
      recentPoses.set(cue, [...previousPoses.filter(p => p !== pose), pose]);
      seen.set(key, { id, variant, pose });
      if (seen.size > 64) seen.delete(seen.keys().next().value!);
      if (id === undefined) return;
      recent = [...recent, id].slice(-5);
      // Persist editorial IDs only. Session, exercise and answer data stay out of storage.
      try { sessionStorage.setItem(storageKey, JSON.stringify(recent)); } catch { /* in-memory only */ }
    },
  };
}
