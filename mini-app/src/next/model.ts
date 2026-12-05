export const nextScreens = [
  "home",
  "catalog",
  "solve",
  "result",
  "exam",
  "progress",
  "daily",
  "league",
  "season",
  "awards",
  "profile",
  "studio",
] as const;
export type NextScreen = (typeof nextScreens)[number];
export type Launch = (mode: string, ids: string[], title: string) => void;
export const titles: Record<NextScreen, string> = {
  home: "Главная",
  catalog: "Каталог",
  solve: "Тренировка",
  result: "Результат",
  exam: "Пробники",
  progress: "Прогресс",
  daily: "Вызов дня",
  league: "Лига",
  season: "Сезон",
  awards: "Коллекция",
  profile: "Профиль",
  studio: "Дизайн-система",
};
