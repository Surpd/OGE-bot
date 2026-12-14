import { expect, test } from "@playwright/test";

test("Боп доступен по обычной ссылке, без озвучки и с учётом настроек движения", async ({ page }) => {
  const sounds: string[] = [];
  page.on("request", r => { if (r.resourceType() === "media") sounds.push(r.url()); });
  await page.goto("/next.html#home");
  const home = page.locator(".hybrid-home");
  await expect(home.locator(".hybrid-bop canvas")).toBeVisible({ timeout: 15000 });
  await expect(home.locator("audio, .bop-listen")).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await expect(home.locator(".hybrid-bop img")).toBeVisible();
  await expect(home.locator(".hybrid-bop canvas")).toBeHidden();
  expect(sounds).toEqual([]);
});

test("Боп реагирует после проверки, а в награде не закрывает рисунок", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.addInitScript(() => {
    localStorage.setItem("bop.next.training.v1", JSON.stringify({
      version: 1, xp: 0, weekXp: 0, streak: 0, todaySolved: 0, history: [], mastery: [], lastAwards: [],
      prefs: { avatar: "avatar", title: "Новичок", goal: 5, motion: true },
      active: { mode: "practice", ids: ["6-1"], index: 0, title: "Вычисления",
        entries: {}, startedAt: Date.now(), deadline: null },
    }));
  });
  await page.goto("/next.html?demo=1#solve");
  const field = page.getByRole("textbox", { name: "Ответ" });
  await expect(field).toBeVisible({ timeout: 15000 });
  await field.fill("10,5");
  await expect(page.locator(".live-bop")).toHaveCount(0);
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.locator('.ln-solve-pose [data-pose="approve"] canvas')).toBeVisible();
  const next = page.getByRole("button", { name: "К результату" });
  await expect(next).toBeInViewport();
  await next.click();
  await expect(page.locator('.ln-result-pose [data-pose="trophy"] canvas')).toBeVisible();
  await page.locator(".nx-award-alert").click();
  const bob = page.locator(".nx-aw-bop canvas");
  await expect(bob).toBeVisible();
  await expect.poll(async () => {
    const [character, award] = await Promise.all([
      bob.boundingBox(), page.locator(".nx-aw-bop + div").boundingBox(),
    ]);
    return character && award && character.x + character.width <= award.x + 1;
  }).toBe(true);
});



test("Боп открывает план, а после ошибки даёт подсказку к текущей задаче", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.goto("/next.html?home=final&scene=new#home");
  const home = page.locator(".bop-home");
  await expect(home.locator(".bop-bubble")).toHaveText("Ну что, погнали?");
  await expect(home.locator("canvas")).toBeVisible();
  expect((await home.locator("canvas").boundingBox())!.width).toBeGreaterThan(150);
  await page.getByRole("button", { name: "Посмотреть план с Бопом" }).click();
  await expect(page.locator(".hybrid-plan-list li")).toHaveCount(3);
  await page.getByRole("dialog").getByRole("button", { name: "Начать тренировку" }).click();
  const field = page.getByRole("textbox", { name: "Ответ" });
  await field.fill("8");
  const check = page.getByRole("button", { name: "Проверить" });
  await check.click();
  const feedback = page.locator(".bop-feedback");
  await expect(feedback).toHaveAttribute("data-voice", /BOP-15[123]/);
  await expect(feedback.locator(".bop-bubble")).toBeVisible();
  await expect(feedback.locator("audio, .bop-listen")).toHaveCount(0);
  await feedback.getByRole("button", { name: "Подсказка" }).click();
  await expect(feedback).toContainText("сумму дробей");
  await expect(feedback.locator('[data-pose="notebook"] canvas')).toBeVisible();
  await field.fill("10,5");
  await check.click();
  await expect(feedback).toHaveAttribute("data-bop-event", "assisted");
  await expect(feedback).toContainText("с подсказкой");
  await expect(feedback.locator(".bop-bubble")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Следующее задание" })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});



test("в одной тренировке за три верных ответа Боп показывает три разных жеста", async ({ page }) => {
  await page.goto("/next.html?home=final&scene=new#home");
  await page.locator(".hybrid-primary").click();
  const poses = new Set<string | null>();
  for (const answer of ["10,5", "18,87", "3"]) {
    if (poses.size) await page.getByRole("button", { name: "Следующее задание" }).click();
    // The solver focuses the new task heading on mount. Let that finish before typing.
    await expect(page.getByRole("heading", { name: /^Задание №6 ·/ })).toBeFocused();
    const field = page.getByRole("textbox", { name: "Ответ" });
    await field.click();
    await field.fill(answer);
    await expect(field).toHaveValue(answer);
    await page.getByRole("button", { name: "Проверить" }).click();
    const actor = page.locator('[data-bop-event="correct"] .live-bop');
    await expect(actor.locator("canvas")).toBeVisible();
    poses.add(await actor.getAttribute("data-pose"));
  }
  expect(poses.size).toBe(3);
  await page.getByRole("button", { name: "К результату" }).click();
  await expect(page.locator('.bop-result [data-pose=trophy]')).toBeVisible();
});


test("при повторном переходе на главную приветствие не дублируется", async ({ page }) => {
  await page.goto("/next.html?home=final&scene=new#home");
  const home = page.locator(".bop-home");
  await expect(home.locator(".bop-bubble")).toBeVisible();
  await expect(home.locator("canvas")).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Основная навигация" });
  await nav.getByRole("button", { name: "Практика", exact: true }).click();
  await expect(home).toHaveCount(0);
  await nav.getByRole("button", { name: "Главная", exact: true }).click();
  await expect(home).toBeVisible();
  await expect(home.locator(".bop-bubble")).toHaveCount(0);
  await expect(home.locator("img")).toBeVisible();
  await expect(home.locator("canvas")).toBeHidden();
});
