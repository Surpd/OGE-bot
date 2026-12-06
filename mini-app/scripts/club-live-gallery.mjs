import { chromium, expect } from "@playwright/test";
const base = new URL(process.env.MINI_APP_LIVE_URL ?? "http://127.0.0.1:8019");
if (!["127.0.0.1", "localhost"].includes(base.hostname))
  throw Error("Требуется loopback-стенд");
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
try {
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    reducedMotion: "reduce",
  });
  await page.goto(base.origin + "/next.html?mode=server#home");
  await page.getByLabel("Ключ локального стенда").fill("oge-mini-local-qa");
  await page.getByRole("button", { name: "Подключиться" }).click();
  const shots = {
    home: "Главная",
    league: "Арена",
    progress: "Учебный прогресс",
    awards: "Коллекция",
    profile: "Профиль",
  };
  for (const [section, title] of Object.entries(shots)) {
    await page.evaluate((s) => {
      location.hash = s;
    }, section);
    await expect(
      page.getByRole("heading", { name: title, exact: true }),
    ).toBeVisible({ timeout: 20000 });
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all(
        [...document.images]
          .filter((el) => el.getBoundingClientRect().top < innerHeight)
          .map((el) => el.decode().catch(() => {})),
      );
    });
    await page.screenshot({ path: "next-docs/club/live-" + section + ".png" });
  }
} finally {
  await browser.close();
}
