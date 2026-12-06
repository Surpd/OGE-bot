import { expect as playwrightExpect, test } from "@playwright/test";

const directions = ["sport", "adventure", "club"] as const;
const scenes = ["new", "streak", "resume", "goal", "award"] as const;
const expect = playwrightExpect.configure({ timeout: 12000 });
const compositionSections = {
  sport: {
    goal: ".sport-score",
    training: ".sport-start",
    progress: ".sport-layout >",
  },
  adventure: {
    goal: ".route-next",
    training: ".route-camp",
    progress: ".route-origin",
  },
  club: {
    goal: ".club-session",
    training: ".club-session",
    progress: ".club-bill",
  },
};

for (const direction of directions) {
  test(`${direction}: пять состояний на коротком мобильном экране`, async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));

    for (const [index, scene] of scenes.entries()) {
      const { width, height } = [
        { width: 360, height: 640 },
        { width: 390, height: 680 },
        { width: 430, height: 715 },
      ][index % 3];
      await page.setViewportSize({ width, height });
      const theme = index % 2 === 0 ? "light" : "dark";
      await page.goto(`/next.html?art=${direction}&scene=${scene}&theme=${theme}#home`);
      const preview = page.locator(`.home-art[data-direction="${direction}"]`);
      await expect(preview).toBeVisible();
      await expect(preview.locator(".composition-stage")).toHaveCSS("display", "grid");
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      const primary = preview.locator(".home-art-primary");
      await expect(primary).toHaveText(scene === "resume" ? /Продолжить/ : /Начать/);
      const goal = preview.locator(".home-art-goal");
      const progress = preview.locator(".home-art-progress");
      if (scene === "streak") {
        const sections = compositionSections[direction];
        await expect(preview.locator(`${sections.goal} .home-art-goal`)).toHaveCount(1);
        await expect(preview.locator(`${sections.training} .home-art-primary`)).toHaveCount(1);
        await expect(preview.locator(`${sections.progress} .home-art-progress`)).toHaveCount(1);
      }
      await expect(goal).toBeVisible();
      await expect(progress).toBeVisible();
      if (scene === "new") await expect(progress).toContainText("Первые результаты");
      if (scene === "goal") await expect(goal).toHaveAttribute("data-complete", "true");
      if (scene === "award") {
        await expect(preview.locator('[data-event="awards"]')).toHaveAttribute("data-status", "earned");
      }
      const nav = page.getByRole("navigation", { name: "Основная навигация" });
      await expect(nav.getByRole("button")).toHaveCount(4);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width + 1);
      const navBox = await nav.boundingBox();
      const primaryBox = await primary.boundingBox();
      expect(navBox).not.toBeNull();
      expect(primaryBox).not.toBeNull();
      expect(primaryBox!.y + primaryBox!.height).toBeLessThan(navBox!.y);
      for (const indicator of [goal, progress]) {
        const box = await indicator.boundingBox();
        expect(box).not.toBeNull();
        expect(box!.y + box!.height).toBeLessThan(navBox!.y);
      }

      if (scene === "award") {
        await page.addStyleTag({ content: ":root { --tg-content-safe-area-inset-bottom: 24px; }" });
        const lastEvent = preview.locator(".home-art-event").last();
        await lastEvent.scrollIntoViewIfNeeded();
        await expect(lastEvent).toBeInViewport();
        await lastEvent.click({ trial: true });
      }
    }

    await page.setViewportSize({ width: 360, height: 640 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`/next.html?art=${direction}&scene=resume&theme=dark#home`);
    await page.addStyleTag({ content: "html { font-size: 125% !important; }" });
    const primary = page.locator(".home-art-primary");
    await expect(primary).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
    expect(await primary.evaluate((button) => {
      const label = [...button.childNodes].find((node) =>
        node.nodeType === Node.TEXT_NODE && node.textContent?.includes("Продолжить"),
      );
      if (!label) return false;
      const range = document.createRange();
      const start = label.textContent!.indexOf("Продолжить");
      range.setStart(label, start);
      range.setEnd(label, start + "Продолжить".length);
      return range.getClientRects().length === 1;
    })).toBe(true);

    if (direction === "sport") {
      await page.locator(".home-art-plan").click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.locator(".home-art-composition")).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(dialog).toHaveCount(0);
    }

    expect(errors).toEqual([]);
  });
}

test("галерея переключает вариант, состояние и тему", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 680 });
  await page.goto("/next.html#home-art");
  await expect(page.getByRole("heading", { name: "Три главные" })).toBeVisible();
  await page.getByRole("button", { name: "Adventure", exact: true }).click();
  await page.getByLabel("Состояние ученика").selectOption("resume");
  await page.getByLabel("Оформление").selectOption("dark");
  const frame = page.frameLocator('iframe[src*="art=adventure"]');
  await expect(frame.locator(".home-art-primary")).toHaveText(/Продолжить/);
  await expect(frame.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("нижняя навигация возвращает к составу текущей тренировки", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.goto("/next.html?art=sport&scene=resume#home");
  const nav = page.getByRole("navigation", { name: "Основная навигация" });
  await nav.getByRole("button", { name: "Практика", exact: true }).click();
  await expect(page).toHaveURL(/#practice$/);
  await nav.getByRole("button", { name: "Главная", exact: true }).click();
  await expect(page).toHaveURL(/#home$/);

  await page.getByRole("button", { name: "Состав тренировки" }).click();
  const dialog = page.getByRole("dialog");
  const current = dialog.locator('[aria-current="step"]');
  await expect(current).toHaveCount(1);
  const questionType = await current.locator("b").innerText();
  await dialog.getByRole("button", { name: "Продолжить" }).click();
  await expect(page).toHaveURL(/#solve$/);
  await expect(page.getByRole("heading", {
    name: questionType,
    exact: true,
    level: 1,
  })).toBeVisible();
});

test("обычная главная и серверный вход не получают демоданные", async ({ page }) => {
  await page.goto("/next.html?scene=award#home");
  await expect(page.locator("main.nx-screen-home")).toBeVisible();
  await expect(page.locator(".home-art")).toHaveCount(0);

  await page.route("**/api/mini-app/v1/bootstrap", (route) =>
    route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "invalid_telegram_session" }),
    }),
  );
  await page.goto("/next.html?mode=server&art=club&scene=award#home");
  await expect(page.getByRole("alert")).toContainText("Telegram");
  await expect(page.locator(".home-art")).toHaveCount(0);
});
