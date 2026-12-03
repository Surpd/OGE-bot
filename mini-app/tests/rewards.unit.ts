import { describe, expect, it } from "vitest";
import {
  AWARDS,
  getAwardProgress,
  getDailyRankedRuns,
  getLeague,
  getNewAwards,
} from "../src/rewards";
import type { AppState, Run, RunItem } from "../src/store";

function state(history: Run[] = []): AppState {
  return {
    version: 1,
    prefs: { avatar: "avatar", title: "Новичок", goal: 5, motion: true },
    xp: history.reduce((total, run) => total + run.xp, 0),
    streak: 0,
    todaySolved: 0,
    weekXp: 0,
    history,
    mastery: [],
    active: null,
    lastAwards: [],
  };
}

function run(
  id: string,
  day: string,
  items: RunItem[],
  changes: Partial<Run> = {},
): Run {
  return {
    id,
    day,
    mode: "practice",
    title: "Тренировка",
    total: items.length,
    correct: items.filter((item) => item.correct).length,
    independent: items.filter(
      (item) => item.correct && !item.hinted && item.attempts === 1,
    ).length,
    attempts: items.reduce((total, item) => total + item.attempts, 0),
    items,
    xp: 0,
    score: 0,
    ...changes,
  };
}

function correct(id: string, no = 6): RunItem {
  return { id, no, correct: true, hinted: false, attempts: 1 };
}

const ids = (awards: { id: string }[]) => awards.map((award) => award.id);

describe("reward collection", () => {
  it("has a unique stable ID for each award", () => {
    expect(AWARDS).toHaveLength(137);
    expect(new Set(ids(AWARDS)).size).toBe(AWARDS.length);
    expect(AWARDS.filter((award) => award.rarity === "secret")).toHaveLength(4);
  });

  it("counts unique first-attempt answers and requires three distinct practice days for topic mastery", () => {
    const first = run(
      "a",
      "2026-03-01",
      [correct("61"), correct("62"), correct("63")],
      { xp: 36 },
    );
    const sameDayRepeat = run("b", first.day, [correct("63")]);
    const hinted = run(
      "c",
      "2026-03-02",
      [{ ...correct("63"), hinted: true }],
      { xp: 4 },
    );
    const retried = run(
      "d",
      "2026-03-02",
      [{ ...correct("63"), attempts: 2 }],
      { xp: 4 },
    );
    const reviewed = run("e", "2026-03-03", [correct("61")], { xp: 12 });
    const finalReview = run("f", "2026-03-04", [correct("62")], { xp: 12 });
    const before = state([reviewed, retried, hinted, sameDayRepeat, first]);
    const progress = getAwardProgress(before);
    expect(progress.find((award) => award.id === "topic6-3")).toMatchObject({
      earned: true,
    });
    expect(
      progress.find((award) => award.id === "topicSpaced6-3"),
    ).toMatchObject({ current: 2, earned: false });
    expect(
      progress.find((award) => award.id === "independent-5"),
    ).toMatchObject({ current: 3, earned: false });
    expect(
      ids(getNewAwards(before, state([finalReview, ...before.history]))),
    ).toContain("topicSpaced6-3");
  });

  it("never counts empty, incorrect, or same-day duplicate sessions as earned practice", () => {
    const day = "2026-03-05";
    const empty = run("empty", day, [], { mode: "daily" });
    const failed = run("failed", day, [{ ...correct("61"), correct: false }], {
      mode: "season",
    });
    expect(
      getAwardProgress(state([failed, empty])).some((award) => award.earned),
    ).toBe(false);

    const valid = run("valid", day, [correct("61")], { mode: "daily", xp: 12 });
    const repeat = run("repeat", day, [correct("61")], { mode: "daily" });
    const original = state([valid]);
    expect(ids(getNewAwards(state(), original))).toEqual(
      expect.arrayContaining(["daily-1", "dailyPerfect-1", "runs-1"]),
    );
    expect(getNewAwards(original, state([repeat, valid]))).toEqual([]);
  });

  it("retains the best historical streak and groups season XP within its month", () => {
    const seed = [
      run("outside", "2026-02-28", [correct("61")], {
        mode: "season",
        xp: 120,
      }),
      run("start", "2026-03-01", [correct("61")], { mode: "season", xp: 60 }),
      run("second", "2026-03-02", [correct("62")], { mode: "season", xp: 60 }),
    ];
    const before = state(seed);
    const progress = getAwardProgress(before);
    expect(progress.find((award) => award.id === "streak-3")).toMatchObject({
      earned: true,
    });
    expect(
      progress.find((award) => award.id === "secret-season-1"),
    ).toMatchObject({ earned: false });
    const after = state([
      ...seed,
      run("next", "2026-03-05", [correct("63")], { mode: "season", xp: 30 }),
    ]);
    expect(ids(getNewAwards(before, after))).toContain("secret-season-1");
  });
});

describe("weekly leagues", () => {
  const weekDates = ["2026-03-02", "2026-03-09", "2026-03-16", "2026-03-23"];

  it("closes on Monday and uses the same rank for current, projected and archived results", () => {
    const seeded = state([
      run("winner", weekDates[0], [correct("61")], { xp: 500 }),
    ]);
    const sunday = getLeague(seeded, new Date(2026, 2, 8, 23, 59));
    const monday = getLeague(seeded, new Date(2026, 2, 9));
    expect(sunday.current).toMatchObject({ index: 0, rank: 1, nextIndex: 1 });
    expect(monday.archive[0]).toEqual(sunday.current);
    expect(monday.current).toMatchObject({
      week: weekDates[1],
      index: 1,
      rank: 7,
      nextIndex: 0,
      xp: 0,
    });
    expect(
      monday.current.rows
        .filter((row) => row.change > 0)
        .map((row) => row.rank),
    ).toEqual([1, 2]);
    expect(
      monday.current.rows
        .filter((row) => row.change < 0)
        .map((row) => row.rank),
    ).toEqual([6, 7]);
    expect(getLeague(seeded, new Date(2026, 2, 16)).current.index).toBe(0);
  });

  it("does not promote past the top league or demote past the bottom league", () => {
    const seeded = state(
      weekDates.map((day) => run(day, day, [correct("61")], { xp: 500 })),
    );
    const top = getLeague(seeded, new Date(2026, 2, 30));
    expect(top.archive[0]).toMatchObject({ index: 3, rank: 1, nextIndex: 3 });
    expect(top.archive[0].rows.some((row) => row.change === 1)).toBe(false);
    const bottom = getLeague(state(), new Date(2026, 2, 30)).current;
    expect(bottom).toMatchObject({ index: 0, rank: 7, nextIndex: 0 });
    expect(bottom.rows.some((row) => row.change === -1)).toBe(false);
  });

  it("puts the learner first on equal XP and applies that tie-break in the archive", () => {
    const date = new Date(2026, 2, 5);
    const demoRunnerUp = getLeague(state(), date).current.rows[1];
    const tie = state([
      run("tie", weekDates[0], [correct("61")], { xp: demoRunnerUp.xp }),
    ]);
    expect(getLeague(tie, date).current).toMatchObject({
      rank: 2,
      nextIndex: 1,
    });
    expect(getLeague(tie, new Date(2026, 2, 9)).archive[0]).toMatchObject({
      rank: 2,
      nextIndex: 1,
    });
  });
});

describe("daily ranking", () => {
  it("keeps the first attempt with an answer, even when a later replay is better", () => {
    const day = "2026-03-05";
    const start = run(
      "no-answer",
      day,
      [{ ...correct("61"), correct: false, attempts: 0 }],
      { mode: "daily" },
    );
    const first = run("first", day, [{ ...correct("61"), correct: false }], {
      mode: "daily",
    });
    const replay = run("better", day, [correct("61")], { mode: "daily" });
    const nextDay = run("tomorrow", "2026-03-06", [correct("61")], {
      mode: "daily",
    });
    const ranked = getDailyRankedRuns([nextDay, replay, first, start]);
    expect(ranked.get(day)).toBe(first);
    expect(ranked.get(nextDay.day)).toBe(nextDay);
    expect(getDailyRankedRuns([start]).size).toBe(0);
  });
});
