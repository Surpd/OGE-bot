import type { LivePractice } from "./practice-model";

export interface ProgressMetrics {
  answered_tasks: number;
  correct: number;
  first_correct: number;
  success_rate: number | null;
}

export interface ProgressDay {
  day: string;
  answered: number;
  correct: number;
  independent: number;
}

export interface ExamResult {
  id: string;
  day: string;
  score: number;
  max_points: number;
}

export interface HistoryEntry {
  record_id: string;
  number: number;
  family_id?: string;
  family_name?: string;
  outcome: string;
  issued_at?: string;
  story_code?: string | null;
  correct_attempt_no?: number | null;
  correct_used_hint?: boolean | null;
  has_error?: boolean;
}

export type LiveProgressData = LivePractice["progress"] & {
  total?: ProgressMetrics;
  numbers?: Record<string, ProgressMetrics>;
  history: HistoryEntry[];
  errors: HistoryEntry[];
  history_total?: number;
  errors_total?: number;
  activity?: ProgressDay[];
  exams?: ExamResult[];
};

export function formatHistoryOutcome(entry: HistoryEntry) {
  if (entry.outcome === "solved") {
    if (entry.correct_attempt_no === 2) return "Верно со второй попытки";
    if (entry.has_error) return "Верно после ошибки";
    if (entry.correct_used_hint === true) return "Верно с подсказкой";
    return "Решено";
  }
  return ({
    issued: "Выдано", unfinished: "Не завершено", failed: "Неверно", skipped: "Пропущено",
    solution_viewed: "Открыт разбор", pending: "Ожидает проверки", submitted: "Ответ принят",
  } as Record<string, string>)[entry.outcome] ?? "Результат не указан";
}

export function activityDays(rows: ProgressDay[], end: string, count = 14) {
  const endDate = Date.parse(end + "T12:00:00Z");
  if (!Number.isFinite(endDate)) return [];
  const byDay = new Map(rows.map((row) => [row.day, row]));
  return Array.from({ length: count }, (_unused, i) => {
    const day = new Date(endDate - (count - i - 1) * 86_400_000).toISOString().slice(0, 10);
    return byDay.get(day) ?? { day, answered: 0, correct: 0, independent: 0 };
  });
}
