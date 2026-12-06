import { describe, expect, it } from "vitest";
import { artOptions, sceneState } from "../src/next/art-scenes";
import { recommended } from "../src/store";
describe("изолированные художественные превью", () => {
  it("включает только известные направления по явной ссылке", () => {
    expect(artOptions("").direction).toBeUndefined();
    expect(artOptions("?art=other").direction).toBeUndefined();
    expect(artOptions("?art=club&scene=constructor").scene).toBe("new");
    expect(artOptions("?art=sport&scene=goal&theme=dark")).toEqual({
      direction: "sport",
      scene: "goal",
      theme: "dark",
    });
  });
  it("задаёт пять различных состояний из общей учебной модели", () => {
    expect(sceneState("new").history).toHaveLength(0);
    expect(sceneState("streak").streak).toBeGreaterThan(1);
    const resume = sceneState("resume");
    expect(resume.active?.ids).toEqual(recommended(resume, 3));
    const goal = sceneState("goal");
    expect(goal.todaySolved).toBe(goal.prefs.goal);
    expect(sceneState("award").lastAwards).toHaveLength(1);
  });
});
