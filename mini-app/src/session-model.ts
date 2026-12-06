import { questions } from "./questions";
import type { Question } from "./questions";

type Outcome =
  | "solved"
  | "failed"
  | "solution_viewed"
  | "skipped"
  | "self_checked";

export type SessionEntry = {
  attempts: number;
  correct: boolean;
  hinted: boolean;
  draft?: string;
  answer?: string;
  outcome?: Outcome;
  awaitingScore?: boolean;
  selfScore?: number;
};

export type SessionData = {
  mode: string;
  title: string;
  ids: string[];
  entries: Record<string, SessionEntry>;
  index: number;
  startedAt: number;
  deadline: number | null;
  finishedAt?: number;
  selectedMaterials?: Record<string, string>;
};

export const byId = new Map(
  questions.map((question) => [question.id, question]),
);

export function createSession(
  mode: string,
  ids: string[],
  title: string,
  now = Date.now(),
): SessionData {
  return {
    mode,
    ids: [...new Set(ids)].filter((id) => byId.has(id)),
    title,
    index: 0,
    entries: {},
    startedAt: now,
    deadline: mode === "exam" ? now + 235 * 60_000 : null,
  };
}

function decimal(value: string) {
  const parts = /^([+-]?)(\d*)(?:[,.](\d+))?$/.exec(value);
  if (!parts || !(parts[2] || parts[3])) return null;
  const whole = (parts[2] || "0").replace(/^0+(?=\d)/, "");
  const fraction = (parts[3] ?? "").replace(/0+$/, "");
  return `${parts[1] === "-" && (whole !== "0" || fraction) ? "-" : ""}${whole}${fraction ? "." + fraction : ""}`;
}

export function canonical(question: Question, raw: string) {
  const value = raw.trim().replace(/−/g, "-");
  if (question.format === "written") return value || null;
  if (question.options)
    return /^[1-4]$/.test(value) && Number(value) <= question.options.length
      ? value
      : null;
  if (question.no === 11)
    return /^[123]{3}$/.test(value) && new Set(value).size === 3 ? value : null;
  if (question.no === 19) {
    return /^[123]{1,3}$/.test(value) && new Set(value).size === value.length
      ? [...value].sort().join("")
      : null;
  }
  if (question.id === "1-2")
    return /^[1-8]{4}$/.test(value) && new Set(value).size === 4 ? value : null;
  if (question.format === "code") return /^\d{4,8}$/.test(value) ? value : null;
  return decimal(value);
}

export function checkAnswer(question: Question, raw: string): boolean | null {
  const value = canonical(question, raw);
  return value === null || question.format === "written"
    ? null
    : value === canonical(question, question.answer);
}
