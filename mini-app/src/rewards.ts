import { localDay, shiftedDate, type AppState, type Run } from "./store";

export function getChallengeProgress(history: Run[], now: Date) {
  const today = localDay(now);
  const weekStart = localDay(shiftedDate(-((now.getDay() + 6) % 7), now));
  const target = 3;
  const independent = history
    .filter((run) => run.day === today)
    .reduce((sum, run) => sum + run.independent, 0);
  const repaired = history
    .filter((run) => run.day >= weekStart)
    .flatMap((run) => run.items)
    .filter((item) => item.correct && item.attempts > 1).length;
  return {
    daily: Math.min(target, independent),
    weekly: Math.min(target, repaired),
    target,
  };
}

export type Rarity = "common" | "rare" | "epic" | "legendary" | "secret";
export type AwardCategory =
  | "practice"
  | "topics"
  | "daily"
  | "season"
  | "secret";

export interface Award {
  id: string;
  title: string;
  description: string;
  rarity: Rarity;
  icon: string;
  category: AwardCategory;
  target: number;
}

export interface AwardProgress extends Award {
  current: number;
  earned: boolean;
}

export const LEAGUES = [
  { title: "Бронзовая лига" },
  { title: "Серебряная лига" },
  { title: "Золотая лига" },
  { title: "Алмазная лига" },
];

const DEMO_GROUP = [
  { name: "Лис", initials: "Л", xp: 280 },
  { name: "Панда", initials: "П", xp: 225 },
  { name: "Сокол", initials: "С", xp: 185 },
  { name: "Рысь", initials: "Р", xp: 125 },
  { name: "Кит", initials: "К", xp: 80 },
  { name: "Клевер", initials: "К", xp: 30 },
];
const DAY_MS = 86_400_000;

function mondayIndex(day: number) {
  return day - ((((day + 3) % 7) + 7) % 7);
}

function leagueWeek(monday: number, index: number, xp: number) {
  const weekSeed = Math.floor(monday / 7);
  const participants = DEMO_GROUP.map((row, seed) => ({
    ...row,
    xp: row.xp + 25 * index + ((((weekSeed + seed * 13) % 23) + 23) % 23) - 11,
    player: false,
  }));
  participants.push({ name: "Ты", initials: "Я", xp, player: true });
  participants.sort(
    (a, b) => b.xp - a.xp || Number(b.player) - Number(a.player),
  );
  const rows = participants.map((row, position) => {
    const change =
      position < 2 && index < LEAGUES.length - 1
        ? 1
        : position >= participants.length - 2 && index > 0
          ? -1
          : 0;
    return { ...row, rank: position + 1, change };
  });
  const player = rows.find((row) => row.player)!;
  return {
    week: new Date(monday * DAY_MS).toISOString().slice(0, 10),
    league: LEAGUES[index],
    index,
    xp,
    rows,
    rank: player.rank,
    nextIndex: index + player.change,
    nextLeague: LEAGUES[index + player.change],
  };
}

export function getLeague(
  { history }: Pick<AppState, "history">,
  now = new Date(),
) {
  const today = Date.parse(localDay(now)) / DAY_MS;
  const thisMonday = mondayIndex(today);
  const weeklyXp = new Map<number, number>();
  for (const run of history) {
    const day = Date.parse(run.day) / DAY_MS;
    if (!Number.isInteger(day) || day > today || run.attempts <= 0) continue;
    const week = mondayIndex(day);
    weeklyXp.set(week, (weeklyXp.get(week) ?? 0) + run.xp);
  }
  const archive: ReturnType<typeof leagueWeek>[] = [];
  let index = 0;
  const firstMonday = Math.min(thisMonday, ...weeklyXp.keys());
  for (let week = firstMonday; week < thisMonday; week += 7) {
    const result = leagueWeek(week, index, weeklyXp.get(week) ?? 0);
    archive.push(result);
    index = result.nextIndex;
  }
  return {
    current: leagueWeek(thisMonday, index, weeklyXp.get(thisMonday) ?? 0),
    archive: archive.reverse(),
  };
}

export function getDailyRankedRuns(history: Run[]) {
  const ranked = new Map<string, Run>();
  // The store prepends runs. Keep the oldest completed attempt with at least one answer.
  for (const run of history) {
    if (run.mode === "daily" && run.items.some((item) => item.attempts > 0)) {
      ranked.set(run.day, run);
    }
  }
  return ranked;
}

const TIER: Rarity[] = ["common", "rare", "epic", "legendary", "legendary"];
const TOPICS = [
  "Практическая задача I",
  "Практическая задача II",
  "Практическая задача III",
  "Практическая задача IV",
  "Практическая задача V",
  "Числа и вычисления",
  "Числовая прямая",
  "Степени и корни",
  "Уравнения",
  "Вероятность",
  "Графики",
  "Формулы",
  "Неравенства",
  "Прогрессии",
  "Треугольники",
  "Окружности",
  "Четырёхугольники",
  "Клетчатая бумага",
  "Геометрические утверждения",
];
const TOPIC_TITLES = [
  "Читаю условие",
  "Вижу связи",
  "Перехожу к расчётам",
  "Собираю данные",
  "Делаю вывод",
  "Счёт в уме",
  "На прямой",
  "Сила степени",
  "Нахожу неизвестное",
  "Считаю шансы",
  "Читаю график",
  "Подставляю точно",
  "Держу знак",
  "Ловлю закономерность",
  "Три вершины",
  "Полный круг",
  "Четыре стороны",
  "По клеточкам",
  "Проверяю утверждения",
];

interface AwardSet {
  metric: string;
  category: AwardCategory;
  icon: string;
  targets: number[];
  titles: string[];
  description: (target: number) => string;
}

function ranked(set: AwardSet): Award[] {
  return set.targets.map((target, index) => ({
    id: `${set.metric}-${target}`,
    title: set.titles[index],
    description: set.description(target),
    rarity: TIER[index],
    icon: set.icon,
    category: set.category,
    target,
  }));
}

export const SEASON_NAMES = [
  "Зимний разгон",
  "Курс на финиш",
  "Весенний старт",
  "Ускорение",
  "Экзаменационный темп",
  "Летний зачёт",
  "Большая дистанция",
  "Новый рекорд",
  "Осенний старт",
  "Месяц точности",
  "Время набирать форму",
  "Зимний кубок",
];
export const AWARDS: Award[] = [
  ...SEASON_NAMES.map(
    (title, index): Award => ({
      id: "cup" + (index + 1) + "-150",
      title,
      description: "Набери 150 XP в одном сезоне «" + title + "».",
      rarity: "legendary",
      icon: "trophy",
      category: "season",
      target: 150,
    }),
  ),
  ...ranked({
    metric: "runs",
    category: "practice",
    icon: "flag",
    targets: [1, 5, 15, 30, 75],
    titles: [
      "Первая тренировка",
      "Вхожу в ритм",
      "Держу темп",
      "Тренировочный лагерь",
      "Большая дистанция",
    ],
    description: (n) => `Заверши тренировок с начислением XP: ${n}.`,
  }),
  ...ranked({
    metric: "independent",
    category: "practice",
    icon: "target",
    targets: [1, 5, 15, 30, 50],
    titles: [
      "Мой первый ответ",
      "Точно в цель",
      "Решаю сам",
      "Тридцать своими силами",
      "Мастер точности",
    ],
    description: (n) =>
      `Реши с первой попытки и без подсказок разных задач: ${n}.`,
  }),
  ...ranked({
    metric: "perfect",
    category: "practice",
    icon: "trophy",
    targets: [1, 3, 10, 20, 40],
    titles: [
      "Чистый подход",
      "Три чистых",
      "Планка точности",
      "Золотой стандарт",
      "Безупречный сезон",
    ],
    description: (n) =>
      `Заверши чистый подход с начислением XP в ${n} разных днях.`,
  }),
  ...ranked({
    metric: "xp",
    category: "practice",
    icon: "zap",
    targets: [50, 200, 500, 1000, 2500],
    titles: [
      "Искра",
      "Разогрев",
      "На полной мощности",
      "Киловатт",
      "Энергия чемпиона",
    ],
    description: (n) => `Набери ${n} XP за тренировки.`,
  }),
  ...ranked({
    metric: "streak",
    category: "practice",
    icon: "flame",
    targets: [2, 3, 7, 14, 30],
    titles: [
      "Снова в строю",
      "Три дня подряд",
      "Неделя огня",
      "Держу серию",
      "Месяц в игре",
    ],
    description: (n) => `Тренируйся ${n} дней подряд.`,
  }),
  ...ranked({
    metric: "daily",
    category: "daily",
    icon: "calendar",
    targets: [1, 3, 7, 15, 30],
    titles: [
      "Вызов принят",
      "Три вызова",
      "Недельный зачёт",
      "Герой дня",
      "Марафон вызовов",
    ],
    description: (n) =>
      `Заверши вызов хотя бы с одним самостоятельным ответом в ${n} разных днях.`,
  }),
  ...ranked({
    metric: "dailyPerfect",
    category: "daily",
    icon: "medal",
    targets: [1, 3, 7, 15, 30],
    titles: [
      "День без ошибок",
      "Золотые три",
      "Чистая неделя",
      "Золотые дни",
      "Большой шлем",
    ],
    description: (n) =>
      `Пройди вызовы без ошибок и подсказок в разные дни: ${n}.`,
  }),
  ...ranked({
    metric: "season",
    category: "season",
    icon: "medal",
    targets: [1, 3, 7, 15, 30],
    titles: [
      "Первый старт",
      "На пьедестале",
      "В форме",
      "Иду за кубком",
      "Кубок дистанции",
    ],
    description: (n) =>
      `Заверши сезонный подход хотя бы с одним самостоятельным ответом в ${n} разных днях.`,
  }),
  ...ranked({
    metric: "breadth",
    category: "topics",
    icon: "layers",
    targets: [3, 6, 10, 15, 19],
    titles: [
      "Три дисциплины",
      "Универсал",
      "Десятиборец",
      "Почти полный комплект",
      "Вся дистанция ОГЭ",
    ],
    description: (n) =>
      `Реши без подсказок хотя бы одну задачу в ${n} разных номерах ОГЭ.`,
  }),
  ...TOPICS.flatMap((topic, index) =>
    ranked({
      metric: `topic${index + 1}`,
      category: "topics",
      icon: "target",
      targets: [1, 2, 3],
      titles: [
        TOPIC_TITLES[index],
        `№${index + 1} · Серебро`,
        `№${index + 1} · Золото`,
      ],
      description: (n) =>
        `№${index + 1}. ${topic}. Реши с первой попытки и без подсказок разных задач: ${n}.`,
    }),
  ),
  ...TOPICS.map(
    (topic, index): Award => ({
      id: `topicSpaced${index + 1}-3`,
      category: "topics",
      rarity: "legendary",
      title: `№${index + 1} · Мастер`,
      description: `№${index + 1}. ${topic}. Реши все три разных задачи с первой попытки и без подсказок. Потренируй номер таким образом в три разных дня.`,
      icon: "medal",
      target: 3,
    }),
  ),
  {
    id: "secret-return-1",
    title: "Второе дыхание",
    description:
      "После тренировки с ошибками пройди следующую без ошибок и подсказок.",
    category: "secret",
    rarity: "secret",
    icon: "orbit",
    target: 1,
  },
  {
    id: "secret-modes-1",
    title: "Тройной старт",
    description:
      "Заверши в один день вызов дня, сезонный подход и любую другую тренировку.",
    category: "secret",
    rarity: "secret",
    icon: "orbit",
    target: 1,
  },
  {
    id: "secret-range-1",
    title: "От края до края",
    description: "За один подход реши без подсказок задачи №1 и №19.",
    category: "secret",
    rarity: "secret",
    icon: "orbit",
    target: 1,
  },
  {
    id: "secret-season-1",
    title: "Календарь чемпиона",
    description:
      "Набери 150 XP на сезонных подходах в одном календарном месяце.",
    category: "secret",
    rarity: "secret",
    icon: "orbit",
    target: 1,
  },
];

function isPerfect(run: AppState["history"][number]) {
  return (
    run.total > 0 &&
    run.items.length === run.total &&
    run.items.every(
      (item) => item.correct && !item.hinted && item.attempts === 1,
    )
  );
}

export function getAwardProgress(state: AppState): AwardProgress[] {
  const { history, xp } = state;
  const topics = Array.from({ length: 19 }, () => new Set<string>());
  const topicDays = Array.from({ length: 19 }, () => new Set<string>());
  const daily = new Set<string>();
  const dailyPerfect = new Set<string>();
  const perfect = new Set<string>();
  const season = new Set<string>();
  const modesByDay = new Map<string, Set<string>>();
  const seasonXp = new Map<string, number>();
  let runs = 0;
  let range = false;
  for (const run of history) {
    if (run.mode === "season") {
      const month = run.day.slice(0, 7);
      seasonXp.set(month, (seasonXp.get(month) ?? 0) + run.xp);
    }
    if (
      !run.items.some(
        (item) =>
          item.correct && !item.hinted && item.attempts === 1 && item.no <= 19,
      )
    )
      continue;
    if (run.xp > 0) {
      runs += 1;
      if (isPerfect(run)) perfect.add(run.day);
    }
    const solvedNumbers = new Set<number>();
    for (const item of run.items) {
      if (item.correct && !item.hinted && item.attempts === 1) {
        topics[item.no - 1]?.add(item.id);
        topicDays[item.no - 1]?.add(run.day);
        solvedNumbers.add(item.no);
      }
    }
    range ||= solvedNumbers.has(1) && solvedNumbers.has(19);
    if (run.mode === "daily") {
      daily.add(run.day);
      if (isPerfect(run)) dailyPerfect.add(run.day);
    }
    if (run.mode === "season") {
      season.add(run.day);
    }
    const modes = modesByDay.get(run.day) ?? new Set<string>();
    modes.add(run.mode);
    modesByDay.set(run.day, modes);
  }
  const days = [...modesByDay.keys()].sort();
  let longest = 0;
  let chain = 0;
  let previous = -Infinity;
  for (const day of days) {
    const time = Date.parse(day);
    chain = time - previous === 86_400_000 ? chain + 1 : 1;
    longest = Math.max(longest, chain);
    previous = time;
  }
  const records = [...history]
    .reverse()
    .sort((a, b) => a.day.localeCompare(b.day));
  const metrics: Record<string, number> = {
    runs,
    independent: topics.reduce((sum, items) => sum + items.size, 0),
    perfect: perfect.size,
    xp,
    streak: longest,
    daily: daily.size,
    dailyPerfect: dailyPerfect.size,
    season: season.size,
    breadth: topics.filter((solved) => solved.size > 0).length,
    "secret-return": Number(
      records.some(
        (run, index) =>
          index > 0 &&
          records[index - 1].attempts > 0 &&
          records[index - 1].correct < records[index - 1].total &&
          run.xp > 0 &&
          isPerfect(run),
      ),
    ),
    "secret-modes": Number(
      [...modesByDay.values()].some(
        (modes) => modes.size >= 3 && modes.has("daily") && modes.has("season"),
      ),
    ),
    "secret-range": Number(range),
    "secret-season": Number(
      [...seasonXp.values()].some((total) => total >= 150),
    ),
  };
  for (const [month, points] of seasonXp) {
    const id = "cup" + Number(month.slice(5));
    metrics[id] = Math.max(metrics[id] ?? 0, points);
  }
  topics.forEach((items, index) => {
    metrics[`topic${index + 1}`] = items.size;
    metrics[`topicSpaced${index + 1}`] = Math.min(
      items.size,
      topicDays[index].size,
    );
  });
  return AWARDS.map((award) => {
    const metric = award.id.slice(0, award.id.lastIndexOf("-"));
    const current = Math.min(award.target, metrics[metric] ?? 0);
    return { ...award, current, earned: current >= award.target };
  });
}

export function getNewAwards(before: AppState, after: AppState): Award[] {
  const earnedBefore = new Set(
    getAwardProgress(before)
      .filter((award) => award.earned)
      .map((award) => award.id),
  );
  return getAwardProgress(after).filter(
    (award) => award.earned && !earnedBefore.has(award.id),
  );
}
