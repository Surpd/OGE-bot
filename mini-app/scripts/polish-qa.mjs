import assert from "node:assert/strict";
import { mkdir, mkdtemp, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { chromium, expect } from "@playwright/test";

const base = process.env.NEXT_URL || "http://127.0.0.1:5173/next.html";
const before = process.env.BEFORE_URL;
const capture = process.argv.includes("--capture");
const screens = fileURLToPath(new URL("../next-docs/polish/", import.meta.url));
const media = fileURLToPath(new URL("../public/review/", import.meta.url));
const bank = JSON.parse(
  await readFile(new URL("../src/question-bank.json", import.meta.url), "utf8"),
).questions;
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
const errors = [];
if (capture)
  await Promise.all([
    mkdir(screens, { recursive: true }),
    mkdir(media, { recursive: true }),
  ]);
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function render(url, previous = false, film = false) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
    locale: "ru-RU",
    reducedMotion: film ? "no-preference" : "reduce",
    ...(film
      ? {
          recordVideo: {
            dir: await mkdtemp(join(tmpdir(), "bop-film-")),
            size: { width: 390, height: 844 },
          },
        }
      : {}),
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => errors.push(error.message));
  const video = page.video();
  await page.clock.setFixedTime(new Date("2026-12-06T12:00:00+03:00"));
  async function shot(name) {
    if (!capture || film) return;
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].map((image) => image.decode()));
      window.scrollTo(0, 0);
    });
    await page.screenshot({
      path: join(screens, (previous ? "before-" : "") + name + ".png"),
    });
  }
  async function typeAnswer(answer) {
    if (!film) {
      await page.locator("#next-answer").fill(answer);
      return;
    }
    for (const char of answer) {
      await page.locator('.ln-keypad [data-skbtn="' + char + '"]').tap();
      await pause(150);
    }
    await expect(page.locator("#next-answer")).toHaveValue(answer);
  }
  try {
    await page.goto(url + "#home");
    await expect(
      page.getByRole("heading", { name: "Сегодня", exact: true }),
    ).toBeVisible();
    if (!previous)
      await expect(page.locator("[data-bop-event=welcome]")).toHaveAttribute(
        "data-bop-final",
        "true",
      );
    if (!previous)
      await page.evaluate(() => {
        window.bopRouteFallbacks = 0;
        new MutationObserver(() => {
          if (document.querySelector(".nx-loading")) window.bopRouteFallbacks++;
        }).observe(document.querySelector("main"), {
          childList: true,
          subtree: true,
        });
      });
    await shot("home");
    if (film) await pause(1000);
    await page.getByRole("button", { name: "Задачи", exact: true }).tap();
    const search = page.getByRole("combobox");
    await expect(search).toBeVisible();
    await shot("catalog");
    if (film) {
      await pause(750);
      await search.pressSequentially("Уравнения", { delay: 115 });
    } else await search.fill("Уравнения");
    const option = page
      .getByRole("option")
      .filter({ hasText: "Уравнения" })
      .first();
    if (film) await pause(620);
    await option.tap();
    const all = page
      .getByRole("dialog")
      .getByRole("button", { name: "Все варианты" });
    if (film) await pause(660);
    await all.tap();
    for (let index = 0; index < 3; index++) {
      await expect(page.locator("#next-answer")).toBeVisible();
      if (!index) {
        await shot("solve");
        if (film) await pause(800);
      }
      const id = await page.evaluate(() => {
        const s = JSON.parse(
          localStorage.getItem("bop.next.training.v1"),
        ).active;
        return s.ids[s.index];
      });
      const answer = bank.find((item) => item.id === id).answer;
      const check = page.getByRole("button", {
        name: "Проверить",
        exact: true,
      });
      if (film && !index) {
        await typeAnswer(answer === "0" ? "1" : "0");
        await check.tap();
        await expect(
          page.locator("[data-bop-event=difficulty]"),
        ).toHaveAttribute("data-bop-final", "true");
        await expect(page.locator("#next-answer")).toBeFocused();
        await pause(850);
      }
      await typeAnswer(answer);
      await check.tap();
      await expect(page.locator(".ln-correct")).toBeVisible();
      if (!previous)
        await expect(
          page.locator(
            '[data-bop-event="' +
              (film && !index ? "repair" : "correct") +
              '"]',
          ),
        ).toBeVisible();
      if (film) await pause(900);
      await page.locator(".ln-next").tap();
    }
    await expect(
      page.getByRole("heading", { name: "Тренировка завершена" }),
    ).toBeVisible();
    if (!previous) {
      await expect(
        page.locator(
          film
            ? ".ln-result-pose :is([data-bop-event=finish],[data-bop-event=mastery])"
            : ".ln-result-pose [data-bop-event=strong]",
        ),
      ).toHaveAttribute("data-bop-final", "true");
      await expect(page.locator(".ln-result-evidence")).toContainText("Было");
    }
    if (!previous)
      assert.equal(
        await page.evaluate(() => window.bopRouteFallbacks),
        0,
        "Intermediate loading screen during training",
      );
    await shot("result");
    if (film) {
      await pause(1600);
      await page
        .getByRole("heading", { name: "Следующий шаг" })
        .scrollIntoViewIfNeeded();
      await pause(1100);
    }
    if (!previous && !film) {
      await page.goto(url + "#studio");
      await expect(
        page.getByRole("heading", { name: "Студия Бопа" }),
      ).toBeVisible();
      await page.getByRole("button", { name: "Вариант 2" }).tap();
      await expect(
        page.getByRole("button", { name: "Вариант 2" }),
      ).toHaveAttribute("aria-pressed", "true");
      await shot("studio");
      const devtools = await context.newCDPSession(page);
      await devtools.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: 170, y: 650 }],
      });
      for (const y of [610, 540, 460, 370, 290]) {
        await devtools.send("Input.dispatchTouchEvent", {
          type: "touchMove",
          touchPoints: [{ x: 170, y }],
        });
        await pause(27);
      }
      await devtools.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(60);
      await devtools.detach();
      for (const name of ["Поддержка", "Сильный результат"]) {
        await page.getByRole("button", { name, exact: true }).tap();
        await expect(page.locator(".studio-scene .bop-beat")).toBeVisible();
      }
      await page.locator("#studio-answer").fill("12");
      await page
        .locator("#studio-controls")
        .getByRole("button", { name: "Проверить", exact: true })
        .tap();
      await expect(page.locator("#studio-feedback")).toContainText("Верно");
      const trigger = page.getByRole("button", {
        name: "Открыть",
        exact: true,
      });
      await trigger.scrollIntoViewIfNeeded();
      const bounds = await trigger.boundingBox();
      assert.ok(bounds && bounds.height >= 44);
      await page.mouse.move(
        bounds.x + bounds.width / 2,
        bounds.y + bounds.height / 2,
      );
      await page.mouse.down();
      await expect(trigger).toHaveAttribute("data-pressed", "true");
      await page.mouse.up();
      await expect(page.getByRole("dialog")).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      );
    }
  } finally {
    await context.close();
    if (video && capture) await video.saveAs(join(media, "training.webm"));
  }
}
try {
  if (before && capture) await render(before, true);
  await render(base);
  if (capture) await render(base, false, true);
  assert.deepEqual(errors, []);
  console.log(
    "Scenario, studio controls and feedback passed" +
      (capture ? ". Mobile recording and screen captures saved." : "."),
  );
} finally {
  await browser.close();
}
