import { describe, expect, it } from "vitest";
import {
  bank,
  challengeIds,
  completeSession,
  derive,
  initialState,
  localDay,
  mockRepository,
  recommended,
} from "../src/store";
import type { SessionData } from "../src/Session";
const date = new Date(2026, 11, 3, 14);
function fixture(
  id: string,
  starts: number,
  correct: boolean,
  hinted = false,
  attempts = 1,
): SessionData {
  return {
    mode: "practice",
    ids: [id],
    index: 0,
    title: "Проверка",
    startedAt: starts,
    deadline: null,
    entries: { [id]: { correct, hinted, attempts } },
  } as SessionData;
}
describe("learning state", () => {
  it("uses the same verifiable question bank for calendar, recommendations and seed history", () => {
    const s = initialState(date);
    expect(s.mastery).toHaveLength(25);
    for (const run of s.history)
      for (const i of run.items) expect(bank.get(i.id)?.no).toBe(i.no);
    const ids = challengeIds("daily", date);
    expect(ids).toEqual(challengeIds("daily", new Date(2026, 11, 3, 22)));
    expect(new Set(ids.map((id) => bank.get(id)?.no)).size).toBe(3);
    expect(recommended(s)).toHaveLength(3);
    expect(new Set(bank.values()).size).toBe(63);
  });
  it("keeps mastery separate from XP, exam points and assisted work", () => {
    const s = derive({ ...initialState(date), history: [] }, date);
    const first = completeSession(s, fixture("6-1", 1, true), date);
    expect(first.xp).toBe(12);
    expect(first.mastery[5]).toBe(33);
    const second = completeSession(first, fixture("6-1", 2, true), date);
    expect(second.xp).toBe(12);
    expect(second.mastery[5]).toBe(33);
    expect(second.todaySolved).toBe(1);
    const help = completeSession(second, fixture("6-2", 3, true, true), date);
    expect(help.history[0].independent).toBe(0);
    expect(help.history[0].xp).toBe(4);
    expect(help.history[0].score).toBe(0);
    expect(help.mastery[5]).toBe(48);
    const exam = fixture("20-1", 4, true);
    exam.mode = "exam";
    exam.entries["20-1"].selfScore = 2;
    const reviewed = completeSession(help, exam, date);
    expect(reviewed.history[0].score).toBe(2);
    expect(reviewed.mastery[19]).toBe(0);
    expect(reviewed.xp).toBe(help.xp);
    expect(completeSession(reviewed, exam, date)).toBe(reviewed);
  });
  it("recomputes local periods on reopening across dates", () => {
    const s = initialState(date);
    expect(s.streak).toBe(7);
    const later = derive(s, new Date(2026, 11, 7));
    expect(later.streak).toBe(0);
    expect(later.todaySolved).toBe(0);
    expect(later.weekXp).toBe(0);
    expect(localDay(date)).toBe("2026-12-03");
  });
  it("round-trips an active run and tolerates missing or damaged storage", () => {
    const memory = new Map<string, string>();
    const repo = mockRepository({
      getItem: (k) => memory.get(k) ?? null,
      setItem: (k, v) => {
        memory.set(k, v);
      },
    });
    const s = repo.load();
    s.active = fixture("6-1", 123, false);
    expect(repo.save(s)).toBe(true);
    expect(repo.load().active).toEqual(s.active);
    memory.set("bop-math.demo.v1", "{");
    expect(repo.load().prefs.goal).toBe(5);
    expect(mockRepository(null).save(s)).toBe(false);
  });
});
