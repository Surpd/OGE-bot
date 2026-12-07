import type { ArtFamily } from "./ClubGallery";
import type { LiveAward } from "./api";
const series: Record<string, [string, ArtFamily, string]> = {
  runs: ["В ритме", "math", "Заверши тренировки с зачётным решением"],
  independent: [
    "Точный ход",
    "independent",
    "Реши с первой попытки без подсказки",
  ],
  corrections: ["Вторая попытка", "recovery", "Исправь ошибку"],
  daily: ["Вызов принят", "challenge", "Реши вызовы дня в зачёт"],
  dailyChallenge: ["Три точных решения", "challenge", "Реши три задания самостоятельно за день"],
  dailyPerfect: [
    "Точно в цель",
    "challenge",
    "Заверши вызовы с верным ответом",
  ],
  streak: ["День за днём", "streak", "Сохраняй серию учебных дней"],
  xp: ["Опыт клуба", "math", "Набери XP"],
  exam: ["Экзаменационная форма", "exam", "Набери первичные баллы в пробнике"],
  territory: ["Знаток территории", "math", "Закрепи все типы территории"],
  weekly: ["Итог недели", "challenge", "Исправь ошибки за неделю"],
  season: ["Кубок сезона", "season", "Набери опыт в этом сезоне"],
  league: ["На пьедестале", "league", "Выполни условие лиги"],
};
export function describeAward(a: LiveAward, all: LiveAward[]) {
  const key = a.id.startsWith("daily:") ? "dailyChallenge" : a.id.split(/[:-]/)[0],
    [name, family, condition] = series[key] ?? [
      "Достижение клуба",
      "math",
      "Выполни условие",
    ];
  const editions = all
    .filter(
      (b) =>
        b.id.split(/[:-]/)[0] === key &&
        b.id.includes("-") &&
        !b.id.includes(":"),
    )
    .sort((x, y) => x.target - y.target);
  const index = editions.findIndex((b) => b.id === a.id);
  const leagueTier = ["bronze", "silver", "gold", "diamond"].indexOf(
    a.id.split("-").at(-1) ?? "",
  );
  const tier =
    key === "league" && leagueTier >= 0
      ? leagueTier + 1
      : key === "territory" || key === "season"
        ? 4
        : Math.min(5, Math.max(1, index + 1));
  const territory: Record<string, string> = {
    scenarios: "Практическая математика",
    algebra: "Алгебра",
    geometry: "Геометрия",
  };
  const title =
    key === "league"
      ? (a.id.includes("promotion") ? "Повышение" : "Победа в лиге") +
        " · " +
        ["Бронза", "Серебро", "Золото", "Алмаз"][Math.max(0, leagueTier)]
      : key === "territory"
        ? (territory[a.id.slice(10)] ?? name)
        : a.id.includes(":")
          ? name + " · " + a.id.split(":")[1]
          : name + " · " + a.target;
  return { family, tier, title, condition };
}
