import { useEffect, useState, type ReactNode } from "react";
import {
  TrainingTile,
  GoalTile,
  ProgressTile,
  StreakBadge,
  DailyTile,
  ChallengesTile,
  LeagueTile,
  SeasonTile,
  AwardTile,
  TrainingComposition,
  type HybridHomeData,
} from "./HybridHome";
import { hybridFixture, offlineHybridData } from "./hybrid-data";
import "./hybrid-studio.css";

// Review-only fixtures. Production and offline home adapters never import this module.
const library = {
  training: [
    "Тренировка",
    [
      "Первый запуск",
      "Рекомендация",
      "Продолжение",
      "Завершена",
      "Новая подборка",
      "Недоступна",
    ],
  ],
  goal: [
    "Цель дня",
    ["Начало", "Часть цели", "Достигнута", "Превышена", "Нет данных"],
  ],
  progress: [
    "Учебный прогресс",
    ["Без истории", "Есть динамика", "Без динамики", "Частичные данные"],
  ],
  streak: ["Серия", ["Начало", "Три дня", "Рубеж"]],
  daily: ["Вызов дня", ["Доступен", "Начат", "Завершён", "Нет данных"]],
  challenges: [
    "Испытания",
    ["Начало", "В процессе", "Выполнены", "Нет данных"],
  ],
  league: ["Лига", ["Вне рейтинга", "Ожидает места", "Рейтинг", "Нет данных"]],
  season: [
    "Сезон",
    ["Зимний кубок", "Весенний сезон", "Без показателя", "Нет данных"],
  ],
  award: ["Награда", ["Близка", "Получена", "Нет актуальной награды"]],
  plan: [
    "Состав тренировки",
    ["Подборка", "В процессе", "Длинные названия", "Частичная подборка"],
  ],
} as const;
type Part = keyof typeof library;
const reviewTraining = offlineHybridData(hybridFixture("resume"), 3).training;
const plan = reviewTraining.plan;
const assets = [
  ["home-final/hero", "Материал тренировки"],
  ["home-final/winter-cup", "Зимний кубок"],
  ["poses/point", "Боп предлагает начать"],
  ["poses/notebook", "Боп изучает план"],
  ["poses/approve", "Цель достигнута"],
  ["poses/support", "Поддержка"],
  ["icons/personal", "Тренировка"],
  ["icons/streak", "Серия"],
  ["icons/progress", "Прогресс"],
  ["icons/daily", "Вызов"],
  ["icons/challenges", "Испытания"],
  ["icons/league", "Лига"],
];
function frameUrl(scene = "streak", screen = "home") {
  return "./next.html?home=final&scene=" + scene + "#" + screen;
}
export default function HybridStudio() {
  const [part, setPart] = useState<Part>("training");
  const [index, setIndex] = useState(0),
    [open, setOpen] = useState(false);
  const [theme, setTheme] = useState(
    document.documentElement.dataset.theme === "dark" ? "dark" : "light",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  const [, options] = library[part];
  const sampleState =
    (["new", "ready", "resume", "complete", "updated", "unavailable"] as const)[
      index
    ] ?? "ready";
  const training: HybridHomeData["training"] = {
    state:
      part === "training"
        ? sampleState
        : part === "plan" && index > 0
          ? "resume"
          : "ready",
    count: plan.length,
    position: reviewTraining.position,
    plan: (part === "plan" && index === 3 ? plan.slice(0, 1) : plan).map(
      (item) => ({
        ...item,
        status:
          (part === "plan" && index === 0) ||
          (part === "training" && index !== 2)
            ? "upcoming"
            : item.status,
        title:
          part === "plan" && index === 2 && item.position === 2
            ? "Сравнение значений выражений с обыкновенными и десятичными дробями"
            : item.title,
      }),
    ),
    partialPlan: part === "plan" && index === 3,
  };
  const goto = (screen: string) => location.assign(frameUrl("streak", screen));
  const start = () => location.assign(frameUrl("resume", "solve"));
  const motion = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const samples: Record<Part, () => ReactNode> = {
    training: () => (
      <TrainingTile
        {...{ training, motion }}
        onStart={start}
        onComposition={() => setOpen(true)}
      />
    ),
    goal: () => (
      <GoalTile
        goal={
          index === 4 ? undefined : { progress: [0, 2, 5, 7][index], target: 5 }
        }
        motion={motion}
      />
    ),
    progress: () => (
      <ProgressTile
        progress={
          index === 3
            ? undefined
            : {
                confirmed: index === 0 ? 0 : 12,
                total: 48,
                hasHistory: index > 0,
                change:
                  index === 1 ? { value: 3, label: "за 7 дней" } : undefined,
              }
        }
        onOpen={() => goto("progress")}
        motion={motion}
      />
    ),
    streak: () => <StreakBadge days={[0, 3, 14][index]} />,
    daily: () => (
      <DailyTile
        daily={
          index === 3
            ? undefined
            : {
                date: "2026-12-06",
                count: 1,
                result: index === 2 ? 1 : undefined,
                active: index === 1,
              }
        }
        onOpen={() => goto("daily")}
      />
    ),
    challenges: () => (
      <ChallengesTile
        challenges={
          index === 3
            ? undefined
            : {
                daily: { progress: [0, 2, 3][index], target: 3 },
                weekly: { progress: [0, 1, 3][index], target: 3 },
              }
        }
        onOpen={() => goto("challenges")}
      />
    ),
    league: () => (
      <LeagueTile
        league={
          index === 3
            ? undefined
            : {
                title: "Серебряная лига",
                participating: index > 0,
                rank: index === 2 ? 4 : undefined,
              }
        }
        onOpen={() => goto("league")}
      />
    ),
    season: () => (
      <SeasonTile
        season={
          index === 3
            ? undefined
            : {
                title: index === 1 ? "Весенний сезон" : "Зимний кубок",
                winter: index !== 1,
                until: index === 1 ? "2027-03-31" : "2026-12-31",
                meter: index === 2 ? undefined : { progress: 80, target: 120 },
              }
        }
        onOpen={() => goto("season")}
      />
    ),
    award: () =>
      index === 2 ? (
        <p>В этом состоянии главная скрывает блок награды.</p>
      ) : (
        <AwardTile
          award={{
            title: "Самостоятельный ход",
            earned: index === 1,
            meter: { progress: index === 1 ? 5 : 4, target: 5 },
            art: { family: "independent", tier: 1 },
          }}
          onOpen={() => goto("awards")}
        />
      ),
    plan: () => (
      <button className="hy-studio-trigger" onClick={() => setOpen(true)}>
        Открыть состав тренировки
      </button>
    ),
  };
  return (
    <main className="hy-studio">
      <header>
        <img src="./bop/wordmark.png" width="100" alt="bop Math" />
        <a href={frameUrl()}>Открыть главную ↗</a>
      </header>
      <h1>Компоненты главной</h1>
      <div className="hy-studio-controls">
        <label>
          Компонент
          <select
            value={part}
            onChange={(e) => {
              setPart(e.target.value as Part);
              setIndex(0);
              setOpen(false);
            }}
          >
            {Object.entries(library).map(([id, [label]]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Состояние
          <select
            value={index}
            onChange={(e) => setIndex(Number(e.target.value))}
          >
            {options.map((label, i) => (
              <option value={i} key={label}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Оформление
          <select value={theme} onChange={(e) => setTheme(e.target.value)}>
            <option value="light">Светлое</option>
            <option value="dark">Тёмное</option>
          </select>
        </label>
      </div>
      <p>Демонстрационные данные</p>
      <div
        className="hy-studio-stage hybrid-home"
        data-home-final=""
        data-studio-part={part}
        data-motion={motion ? "on" : "off"}
      >
        {samples[part]()}
      </div>
      <TrainingComposition
        training={training}
        open={open}
        onOpenChange={setOpen}
        onStart={start}
      />
      <section data-library="">
        <h2>Предметная графика и позы</h2>
        <div className="hy-studio-assets">
          {assets.map(([path, label]) => (
            <figure key={path}>
              <img loading="lazy" src={"./club/" + path + ".webp"} alt="" />
              <figcaption>{label}</figcaption>
            </figure>
          ))}
        </div>
      </section>
      <footer>
        <nav>
          <a href="./next-docs/home-final/index.html">Сравнение и видео</a>
          <a href="./next.html#home-art">Предыдущие композиции</a>
          <a href="./next-docs/home-final/references/component-library.png">
            Исходный макет
          </a>
        </nav>
      </footer>
    </main>
  );
}
