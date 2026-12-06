import { describe, expect, it } from "vitest";
import { activityDays, formatHistoryOutcome } from "../src/next/live-progress-model";

describe("live progress display", () => {
  it("places only recorded activity on the right Moscow calendar days", () => {
    const row = { day: "2026-11-30", answered: 5, correct: 3, independent: 2 };
    expect(activityDays([row], "2026-12-01", 3)).toEqual([
      { day: "2026-11-29", answered: 0, correct: 0, independent: 0 },
      row,
      { day: "2026-12-01", answered: 0, correct: 0, independent: 0 },
    ]);
  });

  it("distinguishes an issued task, a correct retry, and help", () => {
    const row = { record_id: "o:a", number: 6, outcome: "solved" };
    expect(formatHistoryOutcome({ ...row, outcome: "issued" })).toBe("Выдано");
    expect(formatHistoryOutcome({ ...row, correct_attempt_no: 2 })).toBe("Верно со второй попытки");
    expect(formatHistoryOutcome({ ...row, correct_used_hint: true })).toBe("Верно с подсказкой");
    expect(formatHistoryOutcome({ ...row, outcome: "unknown" })).toBe("Результат не указан");
  });
});
