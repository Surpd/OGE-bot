export type ExamStage = "unchecked" | "practice" | "check" | "gap" | "confirmed";

export type ExamGroup = { stage: ExamStage; confirmed: number; total: number };

export type ExamType = {
  stage: ExamStage;
  practice: number;
  target: number;
  window: number;
  missing: string[];
  review_due: boolean;
};

export type ExamProgress = {
  numbers: Record<string, ExamGroup>;
  topics: Record<string, ExamGroup>;
  types: Record<string, ExamType>;
};

export type ExamChange = { number: number; title: string; before: ExamType; after: ExamType };

export const examStageLabel: Record<ExamStage, string> = {
  unchecked: "Не проверено",
  practice: "В процессе",
  check: "Нужно проверить",
  gap: "Нужно потренировать",
  confirmed: "Закреплено",
};

export function examTotals(exam: ExamProgress) {
  const stages = Object.values(exam.numbers).map(({ stage }) => stage);
  return {
    total: stages.length,
    confirmed: stages.filter((stage) => stage === "confirmed").length,
    attention: stages.filter((stage) => stage === "check" || stage === "gap").length,
    practicing: stages.filter((stage) => stage === "practice").length,
  };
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
  return type.review_due ? "Закреплено · пора повторить" : examStageLabel[type.stage];
}

export function examTypeEvidence(type: ExamType) {
  return `Зачтено самостоятельных решений — ${type.practice}. Цель — ${type.target} из последних ${type.window}.`;
}

export function examTypeNext(type: ExamType) {
  if (type.review_due) return "Реши свежую задачу этого типа.";
  if (type.stage === "confirmed") return "";
  if (type.stage === "gap") return "Разбери ошибку и попробуй новый вариант.";
  if (type.stage === "unchecked") return "Попробуй решить первую задачу этого типа.";
  if (type.missing.length && type.practice >= type.target) return `Следующая постановка для тренировки — ${type.missing[0]}.`;
  return "Реши новый вариант с первой попытки без подсказки.";
}
