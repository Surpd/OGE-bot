import type { Question } from "../questions";
import type { AppState, Run } from "../store";
import type { AwardProgress, getLeague } from "../rewards";

export const screens = [
  "home",
  "catalog",
  "solve",
  "result",
  "competition",
  "awards",
  "profile",
  "exam",
  "daily",
  "season",
] as const;
export type Screen = (typeof screens)[number];
export const titles: Record<Screen, string> = {
  home: "Главная",
  catalog: "Каталог",
  solve: "Решение",
  result: "Результат",
  competition: "Соревнования",
  awards: "Достижения",
  profile: "Профиль",
  exam: "Пробники",
  daily: "Испытание дня",
  season: "Сезон",
};
export const concepts = ["arcade", "sport", "smart"] as const;
export type Concept = (typeof concepts)[number];
export const names: Record<Concept, string> = {
  arcade: "Arcade",
  sport: "Sport",
  smart: "Smart",
};
export const date = new Date(2026, 11, 5, 12);
export interface ConceptProps {
  screen: Screen;
  go: (screen: Screen) => void;
  start: (id?: string) => void;
  question: Question;
  result: Run;
  state: AppState;
  awards: AwardProgress[];
  league: ReturnType<typeof getLeague>["current"];
  finish: (
    correct: boolean,
    hinted: boolean,
    attempts: number,
    answer: string,
    selfScore?: number,
  ) => void;
}
