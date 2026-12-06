import { derive, initialState, recommended } from "../store";
import { getAwardProgress } from "../rewards";
import { createSession } from "../session-model";

export const directions = ["sport", "adventure", "club"] as const;
export type Direction = (typeof directions)[number];
export const scenes = {
  new: "Первый день",
  streak: "Активная серия",
  resume: "Начатая тренировка",
  goal: "Цель выполнена",
  award: "Получена награда",
} as const;
export type Scene = keyof typeof scenes;
export function artOptions(search: string) {
  const params = new URLSearchParams(search);
  const direction = directions.find((key) => key === params.get("art"));
  const scene = params.get("scene") ?? "";
  return {
    direction,
    scene: Object.hasOwn(scenes, scene) ? (scene as Scene) : ("new" as Scene),
    theme:
      params.get("theme") === "dark" ? ("dark" as const) : ("light" as const),
  };
}
export function sceneState(scene: Scene) {
  const state = initialState();
  if (scene === "new") return derive({ ...state, history: [], lastAwards: [] });
  if (scene === "goal")
    return {
      ...state,
      prefs: { ...state.prefs, goal: Math.max(1, state.todaySolved) },
    };
  if (scene === "resume")
    return {
      ...state,
      active: createSession(
        "personal",
        recommended(state, 3),
        "Персональная тренировка",
      ),
    };
  if (scene === "award")
    return {
      ...state,
      lastAwards: getAwardProgress(state)
        .filter((a) => a.earned)
        .slice(0, 1)
        .map((a) => a.id),
    };
  return state;
}
