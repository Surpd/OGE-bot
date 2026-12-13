export type ExamStage = "unchecked" | "practice" | "check" | "gap" | "confirmed";

export type ExamGroup = { stage: ExamStage; confirmed: number; total: number };

export type ExamType = {
  stage: ExamStage;
  practice: number;
  target: number;
  window: number;
  missing: string[];
  review_due: boolean;
  expanded?: boolean;
  focus?: string[];
  next?: string;
  last?: string;
};

export type ExamProgress = {
  numbers: Record<string, ExamGroup>;
  topics: Record<string, ExamGroup>;
  types: Record<string, ExamType>;
};

export type ExamChange = { number: number; title: string; type_id?: string; before: ExamType; after: ExamType };

export type ExamOutcome = {
  number: number;
  title: string;
  type_id: string | null;
  task?: string;
  reason: "correct" | "review" | "recheck" | "corrected" | "helped" | "wrong" | "solution" | "skipped" |
    "repeat" | "unknown" | "diagnostic" | "pending";
  text: string;
  credited: boolean;
  solved: boolean;
};

export type ExamFocus = { number: number; title: string; focus: string[]; next: string; type_id: string };

export const examRules = "Для закрепления решай новые задачи верно с первой попытки без подсказки. В зависимости от типа нужно 3 из 4, 4 из 5 или 5 из 6 последних задач. Если у типа несколько действий, каждое нужно выполнить самостоятельно. Знакомое условие обычно не влияет на зачёт. После полного круга и перерыва не меньше 24 часов оно может засчитаться для повторной проверки, без XP. Ошибка, решение с подсказкой или просмотр разбора могут занять место среди последних задач. Через 14 дней без проверки тип стоит повторить, зачёт сохраняется. Номер закрепляется, когда закреплены все его основные типы.";

export const examStageLabel: Record<ExamStage, string> = {
  unchecked: "Ещё не проверено",
  practice: "Закрепляется",
  check: "Нужно проверить",
  gap: "Нужно потренировать",
  confirmed: "Закреплено",
};

export function examTotals(exam: ExamProgress) {
  const stages = Object.values(exam.numbers).map(({ stage }) => stage);
  return {
    total: stages.length,
    confirmed: stages.filter((stage) => stage === "confirmed").length,
    started: stages.filter((stage) => stage !== "unchecked").length,
    typesConfirmed: Object.values(exam.types).filter((type) => type.stage === "confirmed").length,
  };
}

export function examHomeGoal(exam: ExamProgress, recent?: number, planned?: number) {
  const number = [recent, planned].find((candidate) => candidate !== undefined && exam.numbers[candidate]?.total)
    ?? Number(Object.entries(exam.numbers).find(([, group]) => group.stage !== "unchecked" && group.total)?.[0]);
  const group = exam.numbers[number];
  return group && { number, ...group };
}

export function examGroupLabel(group: ExamGroup) {
  return `${examStageLabel[group.stage]} · ${examTypeCount(group.confirmed, group.total)}`;
}

export function examTypeCount(confirmed: number, total: number) {
  return `${confirmed} из ${total} ${total % 10 === 1 && total % 100 !== 11 ? "типа" : "типов"}`;
}

export function examGroupForTypes(exam: ExamProgress, ids: string[]): ExamGroup | undefined {
  const states = ids.flatMap((id) => exam.types[id] ? [exam.types[id].stage] : []);
  if (!states.length) return undefined;
  const confirmed = states.filter((stage) => stage === "confirmed").length;
  const stage = states.includes("gap") ? "gap" : states.includes("check") ? "check"
    : confirmed === states.length ? "confirmed" : states.every((state) => state === "unchecked") ? "unchecked" : "practice";
  return { stage, confirmed, total: states.length };
}

export function examDiagnostic(id: string) {
  return id === "oge19_type_all" || id === "OGE19-MIXED";
}

export function examTypeLabel(type?: ExamType) {
  if (!type) return "Нет данных";
  return examStageLabel[type.stage];
}

export function examTypeEvidence(type: ExamType) {
  return `Зачтено ${type.practice} · цель ${type.target} из последних ${type.window}`;
}

export const examExpansionNote = "В этот тип добавили новое действие. Прежние решения сохранены.";

export function examTypeGoal(type: ExamType) {
  return `Верно с первой попытки без подсказки: ${type.target} из последних ${type.window} новых задач.`;
}

export function examOutcomeLabel(outcome: ExamOutcome) {
  return ({
    correct: "Верно с первой попытки",
    review: "Повторено самостоятельно",
    recheck: "Проверено повторно",
    corrected: "Ошибка исправлена",
    helped: "Решено с подсказкой",
    wrong: "Была ошибка",
    solution: "Открыт разбор",
    skipped: "Пропущено",
    repeat: outcome.solved ? "Старый вариант решён" : "Повтор старого варианта",
    unknown: "Самостоятельность не проверена",
    diagnostic: "Смешанная проверка",
    pending: "Задание осталось незавершённым",
  })[outcome.reason];
}

export function examMissingNote(type: ExamType) {
  const startsWithAction = type.next?.startsWith("Осталось проверить · ");
  if (startsWithAction) return type.missing.length > 1 ? `Ещё действия · ${type.missing.slice(1).join(", ")}` : "";
  return type.missing.length && type.next !== undefined
    ? `Для закрепления осталось проверить · ${type.missing.join(", ")}` : "";
}

export function examTypeNext(type: ExamType) {
  if (type.next !== undefined) return type.next;
  if (type.review_due) return "Реши свежую задачу этого типа.";
  if (type.stage === "confirmed") return "";
  if (type.missing.length) return `Осталось проверить: ${type.missing.join(", ")}.`;
  if (type.stage === "gap") return "Разбери ошибку и попробуй новый вариант.";
  if (type.stage === "unchecked") return "Попробуй новую задачу самостоятельно";
  return "Реши новый вариант с первой попытки без подсказки.";
}
