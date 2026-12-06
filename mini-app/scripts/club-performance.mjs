import { chromium } from "@playwright/test";
import { writeFile } from "node:fs/promises";
const origin = process.env.MINI_APP_TEST_URL ?? "http://127.0.0.1:8021";
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
try {
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    reducedMotion: "reduce",
  });
  await page.goto(origin + "/next.html#home");
  await page
    .getByRole("button", { name: "Начать тренировку", exact: true })
    .waitFor();
  await page.evaluate(() => document.fonts.ready);
  const cold = await page.evaluate(() => {
    const resources = performance.getEntriesByType("resource");
    return {
      requests: resources.length,
      transfer_bytes: resources.reduce((v, r) => v + r.transferSize, 0),
      decoded_bytes: resources.reduce((v, r) => v + r.decodedBodySize, 0),
      duration_to_ready_ms: Math.round(performance.now()),
      longest_resources: resources
        .filter((r) => r.initiatorType === "script" || r.name.endsWith(".js"))
        .sort((a, b) => b.decodedBodySize - a.decodedBodySize)
        .slice(0, 4)
        .map((r) => [new URL(r.name).pathname, r.decodedBodySize]),
    };
  });
  const navigation = [];
  for (const [name, heading] of [
    ["Практика", "Практика"],
    ["Арена", "Арена"],
    ["Профиль", "Профиль"],
    ["Главная", "Сегодня"],
    ["Практика", "Практика"],
  ]) {
    const at = await page.evaluate(() => performance.now());
    await page
      .getByRole("navigation", { name: "Основная навигация" })
      .getByRole("button", { name, exact: true })
      .click();
    await page
      .getByRole("heading", { name: heading, exact: true })
      .first()
      .waitFor();
    navigation.push({
      screen: name,
      click_to_heading_ms: Math.round(
        (await page.evaluate(() => performance.now())) - at,
      ),
    });
  }
  await writeFile(
    "next-docs/club/local-performance.json",
    JSON.stringify(
      {
        environment:
          "Loopback static build, Chromium, 390x844, desktop host; one cold sample; no network shaping",
        cold,
        navigation,
      },
      null,
      2,
    ) + "\n",
  );
} finally {
  await browser.close();
}
