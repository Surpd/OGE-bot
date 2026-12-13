import { expect as playwrightExpect, test } from "@playwright/test";
import type { Bootstrap } from "../src/next/api";

const expect = playwrightExpect.configure({ timeout: 15000 });
const scenes = ["new", "streak", "resume", "goal", "award", "long", "partial"] as const;
const viewports = [
  { width: 360, height: 640 },
  { width: 390, height: 680 },
  { width: 430, height: 715 },
];

const serverData: Bootstrap = {
  personal_plan: [{
    family_id: "OGE06-F003-UNIT-SUM",
    number: 6,
    title: "Сложение дробей с разными знаменателями",
    reason: "Повторение",
  }],
  awards: [],
  preferences: { alias: "", avatar: "avatar", motion: false, favorites: [] },
  catalog: {
    stories: [],
    numbers: [{
      number: 6,
      title: "Вычисления",
      families: [{ id: "OGE06-F003-UNIT-SUM", title: "Действия с дробями", available: true }],
    }],
  },
  progress: {
    total: { correct: 7, answered_tasks: 9, first_correct: 6, success_rate: 78 },
    families: { "OGE06-F003-UNIT-SUM": { stage: "practice", practice: 2, target: 3, attempts: 4 } },
    history: [], errors: [], history_total: 0, errors_total: 0, activity: [], exams: [],
  },
  arena: {
    day: "2026-12-01",
    xp: 0,
    streak: 13,
    daily_goal: { progress: 3, target: 8 },
    daily_challenges: [{ progress: 1, target: 3 }],
    weekly_challenges: [{ progress: 2, target: 5 }],
    daily_challenge: { played: false, correct: null },
    league: { opted_in: false, participants: 0, rank: null, xp: 0, ends_on: "2026-12-06", entries: [] },
    season: { id: "2026-Q4", progress: 0, target: 500, ends_on: "2027-01-01" },
    territories: [],
  },
  active_session: null,
  capabilities: { written: false, exam_max: 19 },
};

test("финальная главная помещает основные действия и данные в короткое окно", async ({ page }) => {
  test.setTimeout(90000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  for (const [index, scene] of scenes.entries()) {
    const viewport = viewports[index % viewports.length];
    const theme = index % 2 === 0 ? "light" : "dark";
    await page.setViewportSize(viewport);
    await page.goto(`/next.html?home=final&scene=${scene}&theme=${theme}#home`);
    const home = page.locator(".hybrid-home");
    await expect(home).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await page.evaluate(() => document.fonts.ready);
    const copy = await home.locator(".hybrid-training-copy").boundingBox();
    const pose = await home.locator(".hybrid-bop").boundingBox();
    expect(copy!.x + copy!.width).toBeLessThanOrEqual(pose!.x + 1);
    const primary = home.locator(".hybrid-primary");
    const goal = home.locator(".hybrid-goal");
    const study = home.locator(".hybrid-progress");
    const nav = page.getByRole("navigation", { name: "Основная навигация" });
    await expect(nav.getByRole("button")).toHaveCount(4);
    if (scene === "partial") {
      await expect(primary).toBeDisabled();
      await expect(goal).toHaveAttribute("data-state", "unavailable");
      await expect(study).toHaveAttribute("data-state", "unavailable");
    } else {
      await expect(primary).toHaveText(scene === "resume" ? /Продолжить/ : /Начать/);
    }
    if (scene === "new") await expect(goal).toHaveAttribute("data-state", "empty");
    if (scene === "goal") await expect(goal).toHaveAttribute("data-state", "complete");
    if (scene === "award") await expect(home.locator(".hybrid-award")).toHaveAttribute("data-state", "earned");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width + 1);
    const navBox = await nav.boundingBox();
    for (const target of [primary, goal, study]) {
      await expect(target).toBeVisible();
      const box = await target.boundingBox();
      expect(box!.y + box!.height).toBeLessThanOrEqual(navBox!.y);
    }
  }
  expect(errors).toEqual([]);
});

test("увеличенный текст, состав начатой тренировки и возврат через нижнюю навигацию", async ({ page }) => {
  await page.setViewportSize(viewports[0]);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/next.html?home=final&scene=resume&theme=dark#home");
  await page.addStyleTag({
    content: "html { font-size: 125% !important; --tg-content-safe-area-inset-bottom: 24px; }",
  });
  await expect(page.locator(".hybrid-primary")).toHaveText(/Продолжить/);
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
  const nav = page.getByRole("navigation", { name: "Основная навигация" });
  await nav.getByRole("button", { name: "Практика", exact: true }).click();
  await expect(page).toHaveURL(/#practice$/);
  await nav.getByRole("button", { name: "Главная", exact: true }).click();
  await expect(page).toHaveURL(/#home$/);

  await page.getByRole("button", { name: "Состав тренировки" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Состав тренировки" }).click();
  const resume = dialog.getByRole("button", { name: "Продолжить" });
  await expect(resume).toBeInViewport({ ratio: 1 });
  await dialog.locator("li").last().scrollIntoViewIfNeeded();
  await expect(resume).toBeInViewport({ ratio: 1 });
  await resume.click();
  await expect(page).toHaveURL(/#solve$/);
  await expect(page.getByRole("textbox", { name: "Ответ", exact: true })).toBeVisible();
});

test("серверная главная показывает ответ bootstrap и точный состав тренировки", async ({ page }) => {
  let bootstrapRequests = 0;
  await page.route("**/api/mini-app/v1/bootstrap", (route) => {
    bootstrapRequests++;
    return route.fulfill({ json: serverData });
  });
  await page.goto("/next.html?mode=server&scene=award#home");
  const home = page.locator(".hybrid-home");
  await expect(home).toBeVisible();
  expect(bootstrapRequests).toBeGreaterThan(0);
  await expect(home.locator(".hybrid-goal")).toHaveAttribute("data-state", "partial");
  await expect(home.locator(".hybrid-goal")).toContainText(/3\s*\/\s*8/);
  await expect(page.locator(".hybrid-streak")).toContainText("13");
  await expect(home.locator(".hybrid-league")).toContainText("Вне рейтинга");
  await expect(home.locator('.hybrid-award[data-state="earned"]')).toHaveCount(0);
  await page.getByRole("button", { name: "Состав тренировки" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(serverData.personal_plan![0].title);
});

test("галерея компонентов переключает компонент и состояние", async ({ page }) => {
  await page.setViewportSize(viewports[1]);
  await page.goto("/next.html#home-final-studio");
  await expect(page.getByRole("heading", { name: "Компоненты главной" })).toBeVisible();
  await page.getByRole("combobox", { name: "Компонент", exact: true }).selectOption({ label: "Цель дня" });
  const states = page.getByRole("combobox", { name: "Состояние", exact: true });
  await states.selectOption({ label: "Достигнута" });
  await expect(page.locator(".hybrid-goal")).toHaveAttribute("data-state", "complete");
});

test("обычная ссылка открывает кандидат, техническая галерея сохраняет исходную главную", async ({ page }) => {
  await page.goto("/next.html#home");
  await expect(page.locator("[data-home-final]")).toBeVisible();
  await page.goto("/next.html#home-art");
  await page.getByRole("link", { name: /Исходная главная/ }).click();
  await expect(page).toHaveURL(/home=legacy#home$/);
  await expect(page.locator("main.nx-screen-home h1")).toBeVisible();
  await expect(page.locator("[data-home-final]")).toHaveCount(0);
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Три главные" })).toBeVisible();
  await page.goForward();
  await expect(page.locator("main.nx-screen-home h1")).toBeVisible();
});

test("дневная цель и счётчики испытаний отражают независимые результаты", async ({ page }) => {
  await page.setViewportSize({ width: 346, height: 530 });
  let target = 5, progress = 0;
  const daily_challenges = [{ progress: 3, target: 3 }, { progress: 0, target: 1 }];
  const weekly_challenges = [{ progress: 5, target: 5 }, { progress: 3, target: 3 }, { progress: 0, target: 3 }];
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...serverData, arena: { ...serverData.arena, daily_goal: { progress, target }, daily_challenges, weekly_challenges },
  } }));
  await page.route("**/api/mini-app/v1/preferences", (route) => {
    target = route.request().postDataJSON().daily_goal;
    return route.fulfill({ json: { saved: true } });
  });
  await page.goto("/next.html?mode=server#home");
  const goal = page.locator(".hybrid-goal");
  for (const [actual, state] of [[0, "empty"], [3, "partial"], [5, "complete"], [23, "exceeded"]] as const) {
    progress = actual;
    await page.reload();
    await expect(goal).toHaveAttribute("data-state", state);
    await expect(goal.getByRole("meter")).toHaveAttribute("aria-valuenow", String(Math.min(actual, target)));
  }
  await expect(goal).toContainText("23 задания");
  await expect(goal.locator(".hybrid-ratio")).toHaveText("5/5");
  await goal.getByRole("button", { name: "Цель дня выполнена" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "10 заданий" }).click();
  await expect(goal.locator(".hybrid-ratio")).toHaveText("10/10");
  const quests = page.locator(".hybrid-challenges");
  await expect(quests).toContainText("Сегодня1/2");
  await expect(quests).toContainText("Неделя2/3");
  await quests.click();
  await expect(page.locator(".sport-challenge")).toHaveCount(5);
});
