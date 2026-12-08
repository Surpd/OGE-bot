import { chromium } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
const base = process.env.MINI_APP_TEST_URL ?? "http://127.0.0.1:4189";
const dir = path.resolve("next-docs/club");
await mkdir(dir, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
const routes = {
  home: "Главная",
  practice: "Маршрут",
  exam: "Пробники",
  league: "Лига",
  daily: "Вызов дня",
  challenges: "Испытания",
  season: "Сезон",
  awards: "Коллекция",
  progress: "Учебный прогресс",
  profile: "Профиль",
  result: "Итог из истории",
  studio: "Студия",
};
const checks = [];
try {
  for (const width of [360, 390, 430, 1280]) {
    const context = await browser.newContext({
      viewport: { width, height: width > 500 ? 900 : 844 },
      reducedMotion: "reduce",
      deviceScaleFactor: 1,
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    for (const [route, title] of Object.entries(routes)) {
      await page.goto(base + "/next.html?demo=1#" + route);
      await page.locator("main h1").first().waitFor();
      await page.evaluate(async () => {
        await document.fonts.ready;
        await Promise.all(
          [...document.images]
            .filter((i) => i.loading !== "lazy")
            .map((i) => i.decode().catch(() => {})),
        );
      });
      await page
        .waitForFunction(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
          undefined,
          { timeout: 3500 },
        )
        .catch(async () => {
          const nodes = await page.evaluate(() =>
            [...document.querySelectorAll("main *")]
              .filter((e) => e.getBoundingClientRect().right > innerWidth + 1)
              .slice(0, 8)
              .map((e) => [
                e.tagName,
                e.className,
                e.getBoundingClientRect().width,
              ]),
          );
          throw Error(
            "horizontal overflow " +
              route +
              " at " +
              width +
              " " +
              JSON.stringify(nodes),
          );
        });
      if (width === 390 || route === "home")
        await page.screenshot({
          path: path.join(dir, route + "-" + width + ".png"),
        });
      checks.push({ width, route, title });
    }
    await page.goto(base + "/next.html#profile");
    await page.getByRole("button", { name: "Настройки профиля" }).click();
    await page.getByRole("dialog").waitFor();
    if (width === 390)
      await page.screenshot({ path: path.join(dir, "settings-390.png") });
    if (errors.length) throw Error(errors.join("\n"));
    await context.close();
  }
  await writeFile(
    path.join(dir, "visual-checks.json"),
    JSON.stringify(checks, null, 2) + "\n",
  );
} finally {
  await browser.close();
}
