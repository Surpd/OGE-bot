import { describe, expect, it } from "vitest";
import type { Bootstrap } from "../src/next/api";
import { hybridFixture, hybridOptions, liveHybridData, offlineHybridData } from "../src/next/hybrid-data";
import { recommended } from "../src/store";

const server: Bootstrap = {
  personal_plan: [{ family_id: "fraction", number: 6, title: "Действия с дробями", reason: "Практика" }],
  awards: [{ id: "runs-5", current: 2, target: 5, earned: false }],
  preferences: { alias: "", avatar: "avatar", motion: false, favorites: [] },
  catalog: { stories: [], numbers: [] },
  progress: {
    families: {}, history: [], errors: [],
    exams: [{ id: "exam", day: "2026-12-01", score: 15, max_points: 31 }],
  },
  arena: {
    day: "2026-12-06", xp: 0, streak: 2,
    daily_goal: { progress: 7, target: 5 },
    daily_challenges: [{ progress: 1, target: 3 }], weekly_challenges: [],
    daily_challenge: { played: true, correct: 0 },
    league: { opted_in: false, tier: "silver", ends_on: "2026-12-07", rank: null, xp: 0, participants: 0, entries: [] },
    season: { id: "2026-Q4", ends_on: "2027-01-01", progress: 7, target: 500 },
    territories: [{ id: "algebra", confirmed: 2, target: 9, earned: false }],
  },
  active_session: null,
  capabilities: { written: true, exam_max: 31 },
};

describe("данные гибридной главной", () => {
  it("разделяет настоящий локальный режим и явные демонстрационные сценарии", () => {
    expect(hybridOptions("")).toMatchObject({ enabled: true, fixture: undefined });
    expect(hybridOptions("?home=legacy").enabled).toBe(false);
    expect(hybridOptions("?art=adventure").enabled).toBe(false);
    expect(hybridOptions("?scene=resume").fixture).toBeUndefined();
    expect(hybridOptions("?home=final").fixture).toBeUndefined();
    expect(hybridOptions("?home=final&scene=constructor").fixture).toBeUndefined();
    expect(hybridOptions("?home=final&scene=partial&theme=dark")).toMatchObject({
      enabled: true, fixture: "partial", theme: "dark",
    });
  });

  it("показывает реальный порядок и состояние заданий локальной тренировки", () => {
    const state = hybridFixture("resume");
    const data = offlineHybridData(state, 3);
    expect(data.training.plan.map((item) => item.id)).toEqual(recommended(state, 3));
    expect(data.training).toMatchObject({ state: "resume", position: 2 });
    expect(data.training.plan.map((item) => item.status)).toEqual(["done", "current", "upcoming"]);
    expect(data.league).toEqual({ title: "Недельная лига", participating: false });
  });

  it("вычисляет максимум по заданиям сохранённого варианта и опускает его для неполной истории", () => {
    const state = hybridFixture("streak");
    expect(offlineHybridData(state, 3).progress?.exam).toEqual({ score: 14, max: 19 });
    const run = state.history.find((entry) => entry.mode === "exam")!;
    expect(offlineHybridData({ ...state, history: [{ ...run, items: [] }] }, 3).progress?.exam)
      .toEqual({ score: run.score, max: undefined });
  });

  it("сохраняет серверные цели и счёт, локализует сезон и не выдумывает динамику", () => {
    const data = liveHybridData(server, null, 3, false, []);
    expect(data.goal).toEqual({ progress: 7, target: 5 });
    expect(data.training.count).toBe(1);
    expect(data.daily).toMatchObject({ result: 0, count: 1 });
    expect(data.progress).toEqual({ confirmed: 2, total: 9, hasHistory: true, exam: { score: 15, max: 31 } });
    expect(data.challenges?.weekly).toBeUndefined();
    expect(data.league).toMatchObject({ title: "Серебряная лига", participating: false, rank: undefined });
    expect(data.season).toMatchObject({ title: "Сезон · октябрь–декабрь", winter: true });
    expect(data.award?.meter).toEqual({ progress: 2, target: 5 });
  });

  it("не выдаёт предварительный персональный план за состав активной серверной сессии", () => {
    const current = { id: "session", mode: "personal", position: 2, count: 4, status: "active" } as const;
    const data = liveHybridData(server, current, 3, false, []);
    expect(data.training).toMatchObject({
      state: "resume", count: 4, position: 2, plan: [], partialPlan: true,
    });
  });
});
