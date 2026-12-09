import type { ArtFamily } from "./ClubGallery";
import type { LiveAward } from "./api";
const series: Record<string, [string, ArtFamily, string]> = {
  runs: ["В ритме", "math", "Заверши в Mini App обычную тренировку хотя бы с одним верным ответом"],
  independent: [
    "Точный ход",
    "independent",
    "Реши с первой попытки без подсказки",
  ],
  corrections: ["Возвращение к задаче", "recovery", "Реши в режиме повтора вариант, в котором ошибся в предыдущий учебный день"],
  daily: ["Вызов принят", "challenge", "Реши вызовы дня в зачёт"],
  dailyChallenge: ["Три точных решения", "challenge", "Реши три задания самостоятельно за день"],
  streak: ["День за днём", "streak", "Сохраняй серию учебных дней"],
  xp: ["Опыт клуба", "math", "Набери XP"],
  exam: ["Экзаменационная форма", "exam", "Набери первичные баллы в пробнике"],
  territory: ["Знаток территории", "math", "Закрепи все типы территории"],
  weekly: ["Итог недели", "challenge", "За неделю реши в режиме повтора три разных варианта с ошибками прошлых дней"],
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
  const resultTitle = key === "league" || key === "territory" ? title
    : index >= 0 && editions.length > 1 ? `${name}, уровень ${index + 1}`
    : name;
  const collectible = key === "xp" ? "amber-" + tier
    : key === "territory" ? a.id
    : key === "runs" && tier === 5 ? "finish-bell"
    : key === "weekly" ? "keystone"
    : key === "dailyChallenge" ? "sundial"
    : key === "league" && a.id.includes("promotion") ? "chevrons"
    : undefined;
  return { family, tier, title, resultTitle, collectible, condition: key === "league"
    ? a.id.includes("promotion") ? "Заверши неделю с повышением в этот дивизион" : "Займи первое место по итогам недели в этом дивизионе"
    : condition };
}
