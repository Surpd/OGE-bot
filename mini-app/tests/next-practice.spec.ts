import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";

const captures = process.env.PRACTICE_CAPTURE_DIR;
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

test("route keeps its scroll, searches all territories and opens tasks without gates", async ({ page }) => {
  await page.goto("/next.html#catalog");
  await expect(page.getByRole("heading", { name: "Практика", exact: true })).toBeVisible();
  const map = page.locator(".pp-map");
  await expect(map.locator(".pp-territory")).toHaveCount(4);
  await expect(map.locator(".pp-node")).toHaveCount(27);
  await expect(map.locator(".pp-personal-node")).toHaveCount(1);
  await expect(map.locator("#practice-node-ROUTE .pp-node")).toHaveClass(/pp-unavailable/);

  if (captures) {
    await mkdir(captures, { recursive: true });
    await page.screenshot({ path: join(captures, "practice-mobile.png") });
  }
  await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
  await page.getByLabel("К номеру").selectOption("16");
  const target = map.locator("#practice-node-16");
  await expect(target).toBeInViewport();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(600);
  await page.waitForFunction(() => {
    const node = document.getElementById("practice-node-16");
    return Math.abs((node?.getBoundingClientRect().top ?? 0) - 132) < 3;
  });
  const position = await page.evaluate(() => window.scrollY);
  if (captures) await page.screenshot({ path: join(captures, "practice-geometry.png") });
  await page.getByRole("button", { name: "Тренировки", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Персональная тренировка" })).toBeVisible();
  if (captures) await page.screenshot({ path: join(captures, "practice-modes.png") });
  await page.getByRole("button", { name: "Маршрут", exact: true }).click();
  await expect.poll(() => page.evaluate((before) => Math.abs(window.scrollY - before), position)).toBeLessThan(5);

  await page.getByRole("searchbox", { name: "Номер, сюжет или тема" }).fill("многочлен и разложение");
  await page.getByRole("button", { name: "№20 Уравнения и неравенства" }).click();
  const details = page.getByRole("dialog");
  await expect(details.getByText("Многочлен и разложение", { exact: true })).toBeVisible();
  await expect(details.getByRole("checkbox").first()).toBeVisible();
});

test("the personal branch resumes a run and restores the map on exit", async ({ page }) => {
  await page.goto("/next.html#practice");
  await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
  await page.getByRole("button", { name: "Персональная тренировка", exact: true }).click();
  const personal = page.locator(".pp-personal-node");
  await expect(personal).toBeInViewport();
  await expect(personal).toBeFocused();
  await personal.click();
  await expect(page).toHaveURL(/#solve$/);
  await page.getByRole("button", { name: "Выйти из занятия" }).click();
  await expect(page).toHaveURL(/#practice$/);
  await expect(personal).toBeInViewport();
  await expect(personal).toHaveText("Продолжить");
  await personal.click();
  await expect(page).toHaveURL(/#solve$/);
});

test("personal launch and custom type selection reach the shared solver", async ({ page }) => {
  await page.goto("/next.html#practice?view=training");
  await page.getByRole("button", { name: "Своя подборка" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Номер или сюжет").selectOption("6");
  const options = dialog.getByRole("checkbox", { disabled: false });
  await expect(options.first()).not.toBeChecked();
  const start = dialog.getByRole("button", { name: "Начать", exact: true });
  await expect(start).toBeDisabled();
  await options.first().check();
  await dialog.getByLabel("Заданий").selectOption("1");
  await expect(start).toBeEnabled();
  if (captures) await page.screenshot({ path: join(captures, "practice-selection.png") });
  await dialog.getByRole("button", { name: "Закрыть" }).click();
  await page.getByRole("button", { name: "Начать", exact: true }).click();
  await expect(page).toHaveURL(/#solve$/);
});
