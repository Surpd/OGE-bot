import { describe, expect, it, vi } from "vitest";
import { initialState, type Run, type RunItem } from "../src/store";
import {
  findNodes, launchPersonalPractice, nodeChildren, practiceContext, practiceHash,
  practiceNodeForFamily, practiceNodes, previewCards, projectPreview, summarizeNode, territories, typeResultLabel,
  type LivePractice, type PracticeNode,
} from "../src/next/practice-model";

function aRun(...items: RunItem[]): Run {
  return {
    id: "route-test", day: "2026-12-01", mode: "practice", title: "Тренировка",
    attempts: 0, correct: 0, independent: 0, total: items.length, xp: 0, score: 0, items,
  };
}

const sample: PracticeNode = {
  id: "7", title: "Координаты", number: 7,
  families: [
    { id: "public-a", title: "Первый тип", available: true },
    { id: "held-b", title: "Подготовка", available: false },
  ],
};

describe("practice map", () => {
  it("shows all 20 numbered points, 7 stories and the full written taxonomy", () => {
    const nodes = practiceNodes();
    expect(territories.map((territory) => nodeChildren(nodes, territory).length)).toEqual([7, 9, 5, 6]);
    expect(nodes.filter(({ number }) => (number ?? 0) >= 20).flatMap(({ families }) => families)).toHaveLength(81);
    expect(nodes.find(({ id }) => id === "ROUTE")?.families.every((family) => !family.available)).toBe(true);
    expect(nodes.find(({ id }) => id === "PAPER")?.families.some((family) => family.available)).toBe(true);
    expect(nodes.find(({ id }) => id === "PAPER")?.families.flatMap(previewCards)).toEqual([]);
  });

  it("finds details by number, story, and nested mathematical type", () => {
    const nodes = practiceNodes();
    expect(findNodes(nodes, "№16").map(({ id }) => id)).toEqual(["16"]);
    expect(findNodes(nodes, "бумага").map(({ id }) => id)).toEqual(["PAPER"]);
    expect(findNodes(nodes, "№3")).toHaveLength(7);
    expect(findNodes(nodes, "многочлен и разложение").map(({ id }) => id)).toContain("20");
    expect(practiceContext(practiceHash("TYRES"))).toEqual({ node: "TYRES", training: false });
    expect(practiceContext("#catalog?view=training")).toEqual({ node: null, training: true });
  });

  it("counts attempts without confirmed skills and excludes held skills from completion", () => {
    expect(summarizeNode(sample, { families: {} })).toEqual({
      status: "unstarted", label: "Закреплено 0 из 1 навыков", completed: 0, total: 1,
    });
    const row = { stage: "unchecked", practice: 0, target: 3, attempts: 2 };
    expect(summarizeNode(sample, { families: { "public-a": row } }).status).toBe("in-progress");
    expect(summarizeNode(sample, { families: { "public-a": { ...row, stage: "confirmed" } } })).toEqual({
      status: "mastered", label: "Закреплено 1 из 1 навыков", completed: 1, total: 1,
    });
  });

  it("shares the skill count between route and composition without inheriting mastery on types", () => {
    const item = { id: "number-skill", title: "Навык", family_ids: ["family-a", "family-b"] };
    const catalog: LivePractice["catalog"] = {
      stories: [],
      numbers: [{ number: 7, title: sample.title, families: [], topics: [{
        id: "topic", title: "Тема", skills: [item],
        types: [
          { id: "type-a", title: "Тип A", family_ids: ["family-a"] },
          { id: "type-b", title: "Тип Б", family_ids: ["family-b"] },
        ],
      }] }],
    };
    const progress: LivePractice["progress"] = {
      families: {},
      skills: { "number-skill": { stage: "confirmed", practice: 3, target: 3, attempts: 3 } },
      types: { "type-a": { answered_tasks: 3, correct: 3 } },
    };
    const live = { catalog, progress, launch: vi.fn() };
    for (const showTypes of [false, true]) {
      const node = practiceNodes(live, showTypes).find(({ id }) => id === "7")!;
      expect(summarizeNode(node, progress)).toMatchObject({ completed: 1, total: 1 });
    }
    expect(typeResultLabel(progress, "type-a")).toBe("Решено верно 3 из 3");
    expect(typeResultLabel(progress, "type-b")).toBe("Ещё нет ответов");
  });

  it("records repeat activity without counting a static problem twice", () => {
    const initial = initialState();
    const item = { id: "7-1", no: 7, correct: true, hinted: false, attempts: 1 };
    const repeated = { ...item, correct: false };
    const next = { ...item, id: "7-3" };
    const result = projectPreview({
      ...initial,
      history: [aRun(repeated), aRun(next), aRun(item)],
    });
    expect(result.families["OGE07-C01"]).toMatchObject({
      attempts: 3, stage: "practice", practice: 2, target: 3,
    });
  });

  it("shows the written first-work statistic separately from mastery", () => {
    const initial = initialState();
    const written = { id: "20-1", no: 20, correct: true, hinted: false, attempts: 1, selfScore: 2 };
    const node = practiceNodes().find(({ id }) => id === "20");
    const result = projectPreview({ ...initial, history: [aRun(written), aRun(written)] });
    expect(node && summarizeNode(node, result)).toEqual({
      status: "in-progress", label: "1/1 на 2 балла",
    });
  });

  it("uses live availability and routes the common personal action to the same API", async () => {
    const live: LivePractice = {
      catalog: { stories: [], numbers: [{ number: 7, title: sample.title, families: [] }] },
      progress: { families: {} }, launch: vi.fn(),
    };
    expect(practiceNodes(live).find(({ number }) => number === 7)?.families.every(({ available }) => !available)).toBe(true);
    const go = vi.fn(), launch = vi.fn();
    await launchPersonalPractice(initialState(), go, launch, 10, live);
    expect(live.launch).toHaveBeenCalledWith({ mode: "personal", count: 10 });
    expect(launch).not.toHaveBeenCalled();
    await launchPersonalPractice(initialState(), go, launch, 10, { ...live, activeMode: "personal" });
    expect(go).toHaveBeenCalledWith("solve");
    expect(live.launch).toHaveBeenCalledTimes(1);
  });

  it("places a personal recommendation near its available story family", () => {
    const catalog = {
      stories: [{ id: "TYRES", title: "Шины", families: sample.families }],
      numbers: [],
    };
    expect(practiceNodeForFamily(catalog, "public-a")).toBe("TYRES");
    expect(practiceNodeForFamily(catalog, "held-b")).toBeUndefined();
  });
});
