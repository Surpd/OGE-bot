import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";
const base = process.env.NEXT_URL || "http://127.0.0.1:5173/next.html";
const capture = process.argv.includes("--capture");
const output = new URL("../next-docs/screens/", import.meta.url);
const bank = JSON.parse(
  await readFile(new URL("../src/question-bank.json", import.meta.url), "utf8"),
).questions;
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
const errors = [];
if (capture) await mkdir(output, { recursive: true });
let checked = 0;
async function open(page, screen) {
  await page.goto(base + "#" + screen);
  await expect(page.locator(".nx-main")).toHaveClass(
    new RegExp("nx-screen-" + screen),
  );
  const marker =
    screen === "solve"
      ? ".ln-solve"
      : screen === "league"
        ? ".arena-duel"
        : screen === "progress"
          ? ".arena-calendar"
          : screen === "awards"
            ? ".nx-aw-card"
            : "h1";
  await expect(page.locator(".nx-main").locator(marker).first()).toBeVisible();
}
async function inspect(page, screen, width) {
  if (screen === "progress")
    await expect(
      page.locator(".recharts-bar-rectangle path").first(),
    ).toBeVisible();
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].map((img) => img.decode()));
    window.scrollTo(0, 0);
  });
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
    true,
    screen + " overflow at " + width,
  );
  assert.equal(
    await page.getByRole("navigation", { name: "Основная навигация" }).count(),
    Number(screen !== "solve"),
  );
  if (width === 390 && capture)
    await page.screenshot({
      path: fileURLToPath(new URL(screen + ".png", output)),
      animations: "disabled",
    });
  checked++;
}
async function startEquations(page, all = false) {
  await open(page, "catalog");
  await page.getByRole("combobox").fill("Уравнения");
  await page
    .getByRole("option")
    .filter({ hasText: "Уравнения" })
    .first()
    .click();
  const d = page.getByRole("dialog");
  if (all) await d.getByRole("button", { name: "Все варианты" }).click();
  else await d.locator(".ln-variant-row").nth(1).click();
  await expect(page.locator("#next-answer")).toBeVisible();
}
async function finishEquation(page) {
  const session = await page.evaluate(
    () => JSON.parse(localStorage.getItem("bop.next.training.v1")).active,
  );
  const id = session.ids[session.index];
  await page.locator("#next-answer").fill(bank.find((q) => q.id === id).answer);
  await page.getByRole("button", { name: "Проверить", exact: true }).click();
  await expect(page.locator(".ln-correct")).toBeVisible();
  await page.locator(".ln-next").click();
}
try {
  for (const [width, height] of [
    [360, 780],
    [390, 844],
    [430, 932],
    [1280, 900],
  ]) {
    const p = await browser.newPage({
      viewport: { width, height },
      reducedMotion: "reduce",
      locale: "ru-RU",
    });
    p.on("pageerror", (err) => errors.push(err.message));
    for (const s of [
      "home",
      "catalog",
      "exam",
      "league",
      "daily",
      "season",
      "progress",
      "awards",
      "profile",
    ]) {
      await open(p, s);
      await inspect(p, s, width);
      if (s === "home") {
        const ring = await p.locator(".nx-ring").boundingBox();
        assert.ok(
          ring &&
            ring.width >= 75 &&
            ring.width <= 85 &&
            ring.height === ring.width,
          "goal ring",
        );
      }
    }
    await startEquations(p);
    await inspect(p, "solve", width);
    await finishEquation(p);
    await expect(p).toHaveURL(/#result$/);
    await expect(
      p.getByRole("heading", { name: "Тренировка завершена" }),
    ).toBeVisible();
    await inspect(p, "result", width);
    if (width === 390) {
      await open(p, "home");
      await p.getByRole("button", { name: "Состав тренировки" }).click();
      await expect(p.getByRole("dialog").getByRole("tab")).toHaveCount(3);
      await p.getByRole("dialog").getByRole("tab").nth(1).click();
      await p.keyboard.press("Escape");
      await expect(p.getByRole("dialog")).toHaveCount(0);
      await open(p, "profile");
      await p.getByRole("button", { name: "Настройки профиля" }).click();
      await p.getByRole("button", { name: "10", exact: true }).click();
      await p.getByRole("switch").click();
      await p.keyboard.press("Escape");
      await expect(p.getByRole("dialog")).toHaveCount(0);
      await p.reload();
      await expect
        .poll(() =>
          p.evaluate(
            () =>
              JSON.parse(localStorage.getItem("bop.next.training.v1")).prefs
                .goal,
          ),
        )
        .toBe(10);
      await open(p, "catalog");
      await startEquations(p, true);
      for (let i = 0; i < 3; i++) await finishEquation(p);
      await expect(p).toHaveURL(/#result$/);
      await expect(p.locator(".nx-award-alert")).toBeVisible();
      if (capture)
        await p.screenshot({
          path: fileURLToPath(new URL("result.png", output)),
          animations: "disabled",
        });
      const claim = p.locator(".nx-award-alert");
      await expect(claim).toBeVisible();
      await claim.click();
      await expect(p.getByRole("dialog")).toBeVisible();
      if (capture)
        await p.screenshot({
          path: fileURLToPath(new URL("reveal.png", output)),
          animations: "disabled",
        });
      await open(p, "awards");
      await expect(p.locator(".nx-aw-card")).toHaveCount(137);
      await p.locator(".nx-aw-card.is-earned").first().click();
      const dialog = p.getByRole("dialog");
      await dialog
        .getByRole("button", { name: /Добавить в избранное/ })
        .click();
      await p.keyboard.press("Escape");
      await expect(p.getByRole("dialog")).toHaveCount(0);
      await open(p, "profile");
      await p.reload();
      await expect(p.locator(".nx-pin-grid button")).toHaveCount(1);
      assert.equal(
        await p.evaluate(() => localStorage.getItem("bop-math.demo.v1")),
        null,
      );
    }
    await p.close();
  }
  assert.deepEqual(errors, []);
  console.log(
    checked +
      " screen/viewport checks passed; equations, progress, recently unlocked award, favorites, plan sheet and preferences verified.",
  );
} finally {
  await browser.close();
}
