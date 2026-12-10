import type { ArtFamily } from "./ClubGallery";
import type { LiveAward } from "./api";
const series: Record<string, [string, ArtFamily, string]> = {
  level: ["Новая ступень", "math", "Достигни игрового уровня"],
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
const questNames: Record<string, string> = {
  independent_three: "Три точных решения",
  numbers_three: "Три номера",
  attempt_five: "Пять вариантов",
  daily_success: "Вызов принят",
  correct_one: "Работа над ошибкой",
  active_five: "Пять учебных дней",
  numbers_ten: "Десять номеров",
  numbers_six: "Шесть номеров",
  independent_thirty: "Тридцать точных решений",
  xp_three_hundred: "300 XP за неделю",
  correct_three: "Три исправления",
};
export function describeAward(a: LiveAward, all: LiveAward[]) {
  const key = a.id.startsWith("daily:") ? "dailyChallenge" : a.id.split(/[:-]/)[0],
    [name, family, condition] = series[key] ?? [
      "Достижение клуба",
      "math",
      "Выполни условие",
    ];
  if (key === "level") {
    const title = `Уровень ${a.target}`;
    return { family, tier: Math.min(5, Math.ceil(a.target / 5)), title, resultTitle: title, condition };
  }
  if (key === "season") {
    const [, quarter, step] = a.id.split(":");
    const tiers = ["bronze", "silver", "gold", "cup"];
    const index = tiers.indexOf(step);
    const label = ["Бронза сезона", "Серебро сезона", "Золото сезона", "Главный кубок"][index] ?? name;
    return { family, tier: index < 0 ? 4 : index + 1, title: label + " · " + quarter, resultTitle: label, condition };
  }
  if (key === "weekly" || key === "dailyChallenge") {
    const title = questNames[a.id.split(":")[2]] ?? a.quest_title ?? name;
    return { family, tier: 1, title, resultTitle: title,
      collectible: key === "weekly" ? "keystone" : "sundial", condition: a.quest_title ?? condition };
  }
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
      : key === "territory"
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
    : key === "league" && a.id.includes("promotion") ? "chevrons"
    : undefined;
  return { family, tier, title, resultTitle, collectible, condition: key === "league"
    ? a.id.includes("promotion") ? "Заверши неделю с повышением в этот дивизион" : "Займи первое место по итогам недели в этом дивизионе"
    : condition };
}
