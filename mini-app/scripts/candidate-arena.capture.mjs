import { chromium, expect } from "@playwright/test";
import { mkdir, mkdtemp, rmdir, unlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const output = fileURLToPath(new URL("../next-docs/candidate/", import.meta.url));
const base = process.env.NEXT_URL ?? "http://127.0.0.1:4215/next.html";
await mkdir(output, { recursive: true });
const staging = await mkdtemp(join(tmpdir(), "bop-arena-"));
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH });

try {
  const size = { width: 390, height: 760 };
  const ctx = await browser.newContext({
    viewport: size, isMobile: true, hasTouch: true, locale: "ru-RU",
    recordVideo: { dir: staging, size },
  });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(`${base}?demo=1#league`);
  await expect(page.getByRole("heading", { name: "Арена", exact: true })).toBeVisible({ timeout: 50_000 });
  await expect(page.getByRole("heading", { name: "Таблица недели" })).toBeVisible();
  await page.waitForTimeout(1100);
  const links = page.getByRole("navigation", { name: "Разделы арены" });
  await links.getByRole("link", { name: "Вызов дня" }).click();
  await expect(page.getByRole("heading", { name: "Календарь вызовов" })).toBeVisible();
  await page.waitForTimeout(1100);
  await links.getByRole("link", { name: "Испытания" }).click();
  await expect(page.getByRole("heading", { name: "Исправить ошибки" })).toBeVisible();
  await page.waitForTimeout(850);
  await links.getByRole("link", { name: "Сезон", exact: true }).click();
  await expect(page.getByRole("progressbar", { name: "Опыт сезона" })).toBeVisible();
  await page.getByText("Архив сезонов").click();
  await page.waitForTimeout(950);
  await page.getByRole("button", { name: "Профиль", exact: true }).click();
  await expect(page.getByLabel("Игровой аккаунт")).toBeVisible();
  await page.waitForTimeout(950);
  await page.getByRole("link", { name: "Учебный прогресс" }).click();
  await expect(page.getByRole("heading", { name: "Закрепление типов" })).toBeVisible();
  await page.getByRole("heading", { name: "Что уже получается" }).scrollIntoViewIfNeeded();
  await page.waitForTimeout(950);
  await page.getByRole("button", { name: "История", exact: true }).click();
  await expect(page.getByRole("heading", { name: "История тренировок" })).toBeVisible();
  await page.waitForTimeout(1100);
  const video = page.video();
  await ctx.close();
  await video.saveAs(join(output, "arena-profile-progress.webm"));
  await unlink(await video.path());

  const checks = await browser.newContext({ viewport: { width: 360, height: 620 }, colorScheme: "dark", isMobile: true, hasTouch: true });
  const short = await checks.newPage();
  short.on("pageerror", (error) => errors.push(error.message));
  await short.goto(`${base}?theme=dark#challenges`);
  await expect(short.getByRole("heading", { name: "Исправить ошибки" })).toBeVisible();
  await short.evaluate(async () => { document.documentElement.style.fontSize = "125%"; await document.fonts.ready; });
  const navigation = short.locator(".sport-arena-nav");
  const heights = await navigation.getByRole("link").evaluateAll((items) => items.map((item) => item.getBoundingClientRect().top));
  if (new Set(heights).size !== 1) throw new Error("Arena navigation wrapped");
  if (await short.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) throw new Error("Short screen overflow");
  await short.screenshot({path: join(output, "arena-short-dark-large.jpg"), quality: 90});
  await checks.close();
  if (errors.length) throw new Error(errors.join("\n"));
} finally {
  await browser.close();
  await rmdir(staging).catch(() => {});
}
