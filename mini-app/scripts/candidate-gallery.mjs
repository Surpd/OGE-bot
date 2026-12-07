import { chromium, expect } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const root = new URL("../next-docs/candidate/", import.meta.url);
const base = process.env.NEXT_URL ?? "http://127.0.0.1:4187/next.html";
const baseline = process.argv.includes("--baseline");
const screens = ["home", "practice", "exam", "daily", "challenges", "league", "season", "profile", "progress", "awards"];
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH });
await mkdir(root, { recursive: true });

try {
  const page = await browser.newPage({ viewport: { width: 390, height: 760 }, locale: "ru-RU", reducedMotion: "reduce" });
  page.setDefaultTimeout(45000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  async function capture(screen, theme, name, scene = "streak") {
    await page.goto(`${base}?home=final&scene=${scene}&theme=${theme}#${screen}`, { waitUntil: "domcontentloaded" });
    await expect(page.locator("main h1").first()).toBeVisible({ timeout: 18000 });
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].filter(img => img.loading !== "lazy").map(img => img.decode()));
    });
    await page.screenshot({ path: fileURLToPath(new URL(name + ".jpg", root)), animations: "disabled", timeout: 90000, quality: 91 });
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) throw new Error("Overflow: " + screen);
  }
  for (const screen of (process.env.ONLY_SCREEN ? [process.env.ONLY_SCREEN] : screens)) {
    await capture(screen, "light", (baseline ? "before-" : "") + screen);
    if (!baseline) await capture(screen, "dark", screen + "-dark");
  }
  if (!baseline) {
    await page.setViewportSize({ width: 360, height: 640 });
    await capture("home", "dark", "long-title", "long");
    await page.setViewportSize({ width: 390, height: 760 });
    await capture("result", "dark", "result-dark");
    await page.setViewportSize({ width: 1440, height: 900 });
    await capture("home", "light", "desktop");
  }
  if (errors.length) throw new Error(errors.join("\n"));
} finally { await browser.close(); }
