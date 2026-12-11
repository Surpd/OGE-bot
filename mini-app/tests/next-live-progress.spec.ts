import { expect, test } from "@playwright/test";
import type { Bootstrap } from "../src/next/api";

const row = {
  record_id: "o:practice-example", number: 6, family_name: "Действия с дробями",
  outcome: "solved", issued_at: "2026-11-30T12:00:00Z", correct_attempt_no: 2, has_error: true,
};

const example: Bootstrap = {
  awards: [],
  preferences: { alias: "", avatar: "avatar", motion: false, favorites: [] },
  catalog: {
    stories: [], numbers: [{ number: 6, title: "Вычисления",
      families: [{ id: "OGE06-F003-UNIT-SUM", title: "Действия с дробями", available: true }] }],
  },
  progress: {
    total: { correct: 3, answered_tasks: 4, first_correct: 2, success_rate: 75 },
    families: { "OGE06-F003-UNIT-SUM": { stage: "practice", practice: 2, target: 3, attempts: 4 } },
    history: [row], errors: [row], history_total: 4, errors_total: 1,
    activity: [{ day: "2026-11-30", answered: 4, correct: 3, independent: 2 }],
    exams: [{ id: "exam1", day: "2026-11-30", score: 11, max_points: 19 }],
  },
  arena: {
    day: "2026-12-01", xp: 0, streak: 1,
    daily_goal: { progress: 0, target: 3 }, daily_challenges: [], weekly_challenges: [],
    daily_challenge: { played: false, correct: null },
    league: { opted_in: false, participants: 0, rank: null, xp: 0, ends_on: "2026-12-06", entries: [] },
    season: { id: "2026-Q4", progress: 0, target: 500, ends_on: "2027-01-01" },
    territories: [{ id: "algebra", confirmed: 0, target: 1, earned: false }],
  },
  active_session: null,
  capabilities: { written: false, exam_max: 19 },
};

test.use({ viewport: { width: 390, height: 844 }, isMobile: true });
for (const width of [346, 390]) {
test(`live progress shows real outcomes and replays the original error at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 844 });
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: example }));
  const older = { ...row, record_id: "o:older-example", family_name: "Дробь и целое число" };
  await page.route("**/api/mini-app/v1/journal?*", (route) => {
    const query = new URL(route.request().url()).searchParams;
    if (query.has("before_id")) {
      return route.fulfill({ json: { entries: [older], total: 2, next: null } });
    }
    const narrowed = query.has("family") || query.get("section") === "errors";
    return route.fulfill({ json: {
      entries: [row], total: narrowed ? 1 : 2,
      next: narrowed ? null : { before_id: row.record_id, before_at: row.issued_at },
    } });
  });
  await page.route(/\/api\/mini-app\/v1\/journal\/o(?:%3A|:)practice-example$/, (route) =>
    route.fulfill({ json: {
      ...row, display_prompt: "Вычислите 2 + 2.", context: "", materials: [],
      attempts: [{ number: 1, answer: "5", correct: false }, { number: 2, answer: "4", correct: true }],
      correct_answer: "4", solution: ["Сложите два и два."], drawing_unavailable: false,
    } }),
  );
  await page.route("**/api/mini-app/v1/sessions", (route) => route.fulfill({
    status: 422, json: { detail: "not_available_on_test" },
  }));
  await page.goto("/next.html?mode=server#progress?node=6");
  await expect(page.getByRole("heading", { name: "Учебный прогресс" })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("75%")).toBeVisible();
  await expect(page.getByText("Закрепляется · 2/3 подряд")).toBeVisible();
  await page.getByRole("button", { name: "Все номера" }).click();
  await expect(page.getByRole("heading", { name: "Календарь занятий" })).toHaveCount(0);
  await page.getByRole("button", { name: "История", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Календарь занятий" })).toBeVisible();
  await page.getByRole("button", { name: /заданий с ответом: 4/ }).click();
  await expect(page.getByText("С ответом: 4 · верно: 3 · самостоятельно: 2")).toBeVisible();
  await page.getByRole("button", { name: "История", exact: true }).click();
  await expect(page.getByText("Верно со второй попытки")).toBeVisible();
  await expect(page.getByText("Показано 1 из 2")).toBeVisible();
  await page.getByRole("button", { name: "Загрузить ещё" }).click();
  await expect(page.getByText("Показано 2 из 2")).toBeVisible();
  await expect(page.getByText("Дробь и целое число")).toBeVisible();
  await page.getByLabel("Номер").selectOption("6");
  const filtered = page.waitForRequest((request) =>
    new URL(request.url()).searchParams.get("family") === "OGE06-F003-UNIT-SUM");
  await page.getByLabel("Тип", { exact: true }).selectOption("OGE06-F003-UNIT-SUM");
  await filtered;
  await expect(page.getByText("Показано 1 из 1")).toBeVisible();
  await page.getByRole("button", { name: "Ошибки", exact: true }).click();
  await page.getByRole("button", { name: /Открыть №6/ }).click();
  const detail = page.getByRole("dialog");
  await expect(detail.getByText("Вычислите 2 + 2.")).toBeVisible();
  await expect(detail.getByText("5 · неверно")).toBeVisible();
  await detail.getByText("Разбор", { exact: true }).click();
  await expect(detail.getByText("Сложите два и два.")).toBeVisible();
  const request = page.waitForRequest("**/api/mini-app/v1/sessions");
  await detail.getByRole("button", { name: "Повторить задание" }).click();
  expect((await request).postDataJSON()).toMatchObject({ mode: "mistakes", record_id: row.record_id });
  await page.getByRole("button", { name: "Пробники", exact: true }).click();
  await expect(page.getByText("11/19 баллов")).toBeVisible();
});
}

test("mobile arena uses real league, challenge, and season records", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 620 });
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...example,
    awards: [
      { id: "season:2026-Q3", current: 500, target: 500, earned: true },
      { id: "season:2026-Q4", current: 100, target: 500, earned: false },
    ],
    arena: {
      ...example.arena,
      league: { opted_in: true, participants: 3, rank: 2, xp: 40, ends_on: "2026-12-07",
        promotion_boundary: 1, promotion_target_xp: 60, xp_to_promotion: 20,
        minimum_participants: 3, entries: [
          { name: "Альфа", rank: 1, xp: 60, is_you: false },
          { name: "Ты", rank: 2, xp: 40, is_you: true },
          { name: "Бета", rank: 3, xp: 30, is_you: false },
        ] },
      daily_challenge: { played: true, correct: false },
      daily_challenges: [{ id: "independent_three", progress: 3, target: 3 }],
      season: { ...example.arena.season, progress: 100 },
    },
  }}));
  await page.goto("/next.html?mode=server#league");
  const navigation = page.getByRole("navigation", { name: "Разделы арены" });
  await expect(navigation.getByRole("link")).toHaveCount(4, { timeout: 25_000 });
  expect(await navigation.getByRole("link").evaluateAll((links) =>
    new Set(links.map((link) => link.getBoundingClientRect().top)).size,
  )).toBe(1);
  await expect(page.getByText("Зона повышения · топ-1")).toBeVisible();
  await expect(page.getByText("Альфа")).toBeVisible();
  await expect(page.getByText(/До границы ещё 20 XP/)).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "XP относительно границы повышения" })).toHaveAttribute("max", "60");
  await expect(page.getByRole("button", { name: "Начать тренировку" })).toBeVisible();
  await page.getByRole("button", { name: "Выйти из рейтинга" }).click();
  const confirmation = page.getByRole("dialog", { name: "Выйти из рейтинга?" });
  await expect(confirmation).toContainText("набранные очки сохранятся");
  await confirmation.getByRole("button", { name: "Остаться в рейтинге" }).click();
  await expect(confirmation).toBeHidden();
  if (process.env.CLUB_CAPTURE_DIR) await page.screenshot({ path: process.env.CLUB_CAPTURE_DIR + "/league-server-fixture.jpg", fullPage: true });
  await navigation.getByRole("link", { name: "Вызов дня" }).click();
  await expect(page.getByText("0/1", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Повторить вне зачёта" })).toBeVisible();
  await navigation.getByRole("link", { name: "Испытания" }).click();
  await expect(page.getByText("Выполнено", { exact: true })).toBeVisible();
  await navigation.getByRole("link", { name: "Сезон", exact: true }).click();
  await expect(page.getByRole("progressbar", { name: "Опыт сезона" })).toHaveAttribute("value", "100");
  await page.getByText("Архив сезонов").click();
  await expect(page.getByText("Сезон 2026-Q3")).toBeVisible();
  await page.getByRole("button", { name: "Профиль", exact: true }).click();
  await expect(page.getByRole("button", { name: "Настройки профиля" })).toBeVisible();
  await page.getByRole("link", { name: "История тренировок" }).click();
  await expect(page.getByRole("heading", { name: "Журнал заданий" })).toBeVisible();
});

test("completed exam result can be reopened after a temporary network error", async ({ page }) => {
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: example }));
  let attempts = 0;
  await page.route("**/api/mini-app/v1/sessions/exam1", (route) => {
    attempts += 1;
    return attempts === 1 ? route.abort() : route.fulfill({ json: { result: { exam_score: 11, exam_max: 19 } } });
  });
  await page.goto("/next.html?mode=server#exam");
  const open = page.getByRole("button", { name: "Первая часть ОГЭ" });
  await open.click();
  await expect(page.getByRole("status")).toContainText("Нажми ещё раз");
  await open.click();
  await expect(page.getByRole("status")).toHaveText("Верно: 11 из 19. Ошибки и пропуски: 8.");
});

test("collection groups quest editions and opens the previous award", async ({ page }) => {
  const editions = ["2026-12-01", "2026-12-03"].map((day) => ({
    id: `daily:${day}:independent_three`, current: 3, target: 3, earned: true,
    quest_title: "Решить три задачи самостоятельно", seen_at: day + "T12:00:00Z",
  }));
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...example, awards: editions, preferences: { ...example.preferences, favorites: [editions[0].id] },
  } }));
  await page.goto("/next.html?mode=server#awards");
  const series = page.getByRole("button", { name: /Три точных решения/ });
  await expect(series).toHaveCount(1);
  await series.click();
  const period = page.getByRole("combobox", { name: "Период" });
  await expect(period).toHaveValue(editions[1].id);
  await period.selectOption(editions[0].id);
  await expect(page.getByRole("button", { name: "Убрать из профиля" })).toBeVisible();
});
