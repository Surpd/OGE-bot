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
test("live progress shows real outcomes and replays the original error", async ({ page }) => {
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: example }));
  await page.route("**/api/mini-app/v1/sessions", (route) => route.fulfill({
    status: 422, json: { detail: "not_available_on_test" },
  }));
  await page.goto("/next.html?mode=server#progress?node=6");
  await expect(page.getByRole("heading", { name: "Учебный прогресс" })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("75%")).toBeVisible();
  await expect(page.getByText("Закрепляется · 2/3 подряд")).toBeVisible();
  await page.getByRole("button", { name: "Все номера" }).click();
  await expect(page.getByRole("heading", { name: "Календарь занятий" })).toBeVisible();
  await page.getByRole("button", { name: /заданий с ответом: 4/ }).click();
  await expect(page.getByText("С ответом: 4 · верно: 3 · самостоятельно: 2")).toBeVisible();
  await page.getByRole("button", { name: "История", exact: true }).click();
  await expect(page.getByText("Верно со второй попытки")).toBeVisible();
  await page.getByRole("button", { name: "Ошибки", exact: true }).click();
  const request = page.waitForRequest("**/api/mini-app/v1/sessions");
  await page.getByRole("button", { name: "Повторить" }).click();
  expect((await request).postDataJSON()).toMatchObject({ mode: "mistakes", record_id: row.record_id });
  await page.getByRole("button", { name: "Пробники", exact: true }).click();
  await expect(page.getByText("11/19 баллов")).toBeVisible();
});
