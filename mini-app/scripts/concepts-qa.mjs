import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const base = process.env.CONCEPTS_URL || "http://127.0.0.1:4189/concepts.html";
const output = new URL("../public/concepts/", import.meta.url);
const capture = process.argv.includes("--capture");
if (capture) await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
const themes = ["arcade", "sport", "smart"];
const screens = ["home", "catalog", "solve", "result", "competition", "awards"];
const errors = [];
let count = 0;
try {
  for (const [width, height] of [
    [360, 780],
    [390, 844],
    [430, 932],
    [1440, 1000],
  ]) {
    const page = await browser.newPage({
      viewport: { width, height },
      reducedMotion: "reduce",
    });
    page.on("pageerror", (err) => errors.push(err.message));
    for (const name of themes) {
      for (const screen of screens) {
        await page.goto(base + "#" + name + "/" + screen);
        const surface =
          { arcade: ".arc-", sport: ".sp-screen-", smart: ".sm-" }[name] +
          screen;
        await expect(page.locator(surface).first()).toBeVisible();
        await expect(
          page.getByRole("heading", { level: 1 }).first(),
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
          name + " / " + screen + " / " + width,
        );
        await expect(
          page.getByRole("navigation", { name: "Основная навигация" }),
        ).toHaveCount(Number(screen !== "solve"));
        if (width === 390 && capture)
          await page.screenshot({
            path: fileURLToPath(new URL(name + "-" + screen + ".png", output)),
            animations: "disabled",
          });
        count++;
      }
    }
    await page.close();
  }
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    reducedMotion: "reduce",
  });
  page.on("pageerror", (err) => errors.push(err.message));
  for (const name of themes) {
    await page.goto(base + "#" + name + "/solve");
    const input = page.getByLabel("Твой ответ", { exact: true });
    await input.fill("xyz");
    await page.getByRole("button", { name: "Проверить ответ" }).click();
    await expect(page.getByRole("status")).toContainText("формат");
    await input.fill("1");
    await page.getByRole("button", { name: "Проверить ответ" }).click();
    await expect(page.getByRole("status")).toContainText("попытка");
    await page.getByRole("button", { name: "Подсказка", exact: true }).click();
    for (const key of ["−", "3", ",", "5"])
      await page.getByRole("button", { name: key, exact: true }).click();
    await page.getByRole("button", { name: "Проверить ответ" }).click();
    await expect(page.getByRole("status")).toContainText("Верно!");
    await page.getByRole("button", { name: "К результату" }).click();
    await expect(page).toHaveURL(new RegExp(name + "/result$"));
    await page.getByRole("link", { name: "Награды", exact: true }).click();
    const rarity = page.getByLabel("Редкость", { exact: true });
    await rarity.selectOption("secret");
    await page.locator(".wb-award").first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.goto(base + "#" + name + "/catalog");
    await page.getByRole("button", { name: "Сюжеты", exact: true }).click();
    await page.locator(".wb-types button").first().click();
    await expect(page.locator(".session-table table")).toBeVisible();
    await page.goto(base + "#" + name + "/catalog");
    await page.getByRole("button", { name: "Часть 2", exact: true }).click();
    await page.locator(".wb-types button").first().click();
    await page.getByLabel("Твоё решение").fill("Письменное решение");
    await page.getByRole("button", { name: "Сверить решение" }).click();
    await page
      .locator(".wb-feedback")
      .getByRole("button", { name: "2", exact: true })
      .click();
    await expect(page).toHaveURL(new RegExp(name + "/result$"));
    for (const extra of ["exam", "season", "daily", "profile"]) {
      await page.goto(base + "#" + name + "/" + extra);
      await expect(page.locator(".lab-extra h1")).toBeVisible();
    }
  }
  await page.goto(base + "#compare/home");
  await expect(page.getByRole("tab", { selected: true })).toHaveText("Главная");
  for (const title of [
    "Каталог",
    "Решение",
    "Результат",
    "Соревнования",
    "Достижения",
    "Главная",
  ]) {
    await page.getByRole("tab", { name: title, exact: true }).click();
    await expect(page.getByRole("tabpanel").locator(".gal-shot")).toHaveCount(
      3,
    );
    if (!capture)
      await page.evaluate(async () => {
        await Promise.all(
          [...document.querySelectorAll(".gal-shot img")].map((img) =>
            img.decode(),
          ),
        );
      });
  }
  for (const concept of themes) {
    await page
      .getByRole("group", { name: "Концепция для просмотра" })
      .getByRole("button", {
        name: concept[0].toUpperCase() + concept.slice(1),
        exact: true,
      })
      .click();
    await expect(page.locator(".gal-" + concept)).toBeVisible();
  }
  assert.equal(
    await page.evaluate(() => localStorage.getItem("bop-math.demo.v1")),
    null,
  );
  assert.deepEqual(errors, []);
  console.log(
    count +
      " responsive screens passed; keyboard, retries, hints, scenes, rubric, catalog, dialogs, secondary routes and gallery passed.",
  );
} finally {
  await browser.close();
}
