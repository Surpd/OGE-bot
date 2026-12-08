import { chromium, expect } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const output = new URL("../next-docs/candidate/", import.meta.url);
const base = process.env.NEXT_URL ?? "http://127.0.0.1:4215/next.html";
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH });
const screen = { width: 390, height: 760 };
const file = (name) => fileURLToPath(new URL(name, output));
await mkdir(output, { recursive: true });

async function ready(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].filter((img) => !img.loading).map((img) => img.decode()));
  });
}
async function capture(page, name) {
  await ready(page);
  await page.screenshot({ path: file(name + ".jpg"), quality: 91 });
  const overflowing = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  if (overflowing) throw new Error("Horizontal overflow: " + name);
}

try {
  const page = await browser.newPage({ viewport: screen, isMobile: true, hasTouch: true, locale: "ru-RU", reducedMotion: "reduce" });
  await page.goto(base + "?home=final&theme=light#practice?view=training");
  await expect(page.getByRole("heading", { name: "Персональная тренировка" })).toBeVisible();
  await capture(page, "practice-training");
  await page.getByRole("button", { name: "Своя подборка" }).click();
  await page.getByLabel("Номер или сюжет").selectOption("11");
  await page.getByRole("checkbox", { disabled: false }).first().check();
  await capture(page, "practice-selection");
  await page.getByRole("button", { name: "Закрыть" }).click();
  await page.getByRole("button", { name: "Смешанная" }).click();
  await page.getByRole("button", { name: "10", exact: true }).click();
  await capture(page, "practice-mixed");
  await page.getByRole("button", { name: "Закрыть" }).click();
  await page.getByRole("button", { name: "Пробники" }).click();
  await expect(page.getByRole("heading", { name: "Полный вариант" })).toBeVisible();
  await capture(page, "practice-exams");
  await page.setViewportSize({ width: 360, height: 565 });
  await page.goto(base + "?home=final&theme=dark#practice");
  await expect(page.locator(".pp-node")).toHaveCount(27);
  await page.evaluate(() => { document.documentElement.style.fontSize = "125%"; });
  await capture(page, "practice-small-dark-125");
  await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
  await page.getByLabel("К номеру").selectOption("13");
  await expect(page.locator("#practice-node-13")).toBeInViewport();
  await page.locator("#practice-node-13 button").click();
  await expect(page.getByRole("dialog").getByRole("checkbox").first()).toBeInViewport();
  await page.waitForTimeout(280);
  await capture(page, "practice-selection-small-dark-125");
  await page.setViewportSize({ width: 430, height: 860 });
  await page.goto(base + "?home=final&theme=light#practice");
  await expect(page.locator(".pp-node")).toHaveCount(27);
  await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
  await page.getByLabel("К номеру").selectOption("16");
  await expect(page.locator("#practice-node-16")).toBeInViewport();
  await capture(page, "practice-geometry-430");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(base + "?home=final&theme=light#practice");
  await expect(page.locator(".pp-node")).toHaveCount(27);
  await capture(page, "practice-desktop");
  await page.close();

  const context = await browser.newContext({ viewport: screen, isMobile: true, hasTouch: true, locale: "ru-RU", recordVideo: { dir: file("."), size: screen } });
  const film = await context.newPage();
  const video = film.video();
  try {
    await film.goto(base + "?home=final&theme=light#practice");
    await expect(film.locator(".pp-personal-node")).toBeVisible();
    await ready(film);
    await film.waitForTimeout(600);
    for (const distance of [290, 420, 470, 450]) {
      await film.mouse.move(215, 475);
      await film.mouse.wheel(0, distance);
      await film.waitForTimeout(480);
    }
    await film.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
    await film.waitForTimeout(420);
    await film.getByRole("button", { name: "Персональная тренировка", exact: true }).click();
    await expect(film.locator(".pp-personal-node")).toBeInViewport();
    await film.waitForTimeout(850);
    await film.locator(".pp-personal-node").click();
    await expect(film).toHaveURL(/#solve$/);
    await expect(film.getByRole("button", { name: "Выйти из занятия" })).toBeVisible();
    await film.waitForTimeout(800);
  } finally {
    await context.close();
    if (video) {
      await video.saveAs(file("practice-route-personal.webm"));
      await video.delete();
    }
  }
} finally {
  await browser.close();
}
