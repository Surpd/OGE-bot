import { chromium, expect } from "@playwright/test";
import { mkdir, mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
const dir = resolve("next-docs/club");
await mkdir(dir, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});
const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
  recordVideo: {
    dir: await mkdtemp(join(tmpdir(), "bop-route-")),
    size: { width: 390, height: 844 },
  },
});
const page = await context.newPage();
const video = page.video();
try {
  await page.addInitScript(() =>
    localStorage.setItem(
      "bop.club.device.v1",
      JSON.stringify({ count: 3, theme: "light" }),
    ),
  );
  await page.goto(
    (process.env.MINI_APP_TEST_URL ?? "http://127.0.0.1:4189") +
      "/next.html#home",
  );
  await page
    .getByRole("navigation", { name: "Основная навигация" })
    .getByRole("button", { name: "Практика" })
    .click();
  const map = page.locator(".pp-map");
  await expect(map).toBeVisible();
  await page.getByRole("button", { name: "Тренировки", exact: true }).click();
  await page.getByRole("button", { name: "Начать", exact: true }).click();
  const input = page.getByRole("textbox", { name: "Ответ", exact: true });
  await input.fill("8");
  await page.getByRole("button", { name: "Проверить", exact: true }).click();
  await expect(input).toBeFocused();
  await input.fill("10,5");
  await page.getByRole("button", { name: "Проверить", exact: true }).click();
  for (const answer of ["18,87", "3"]) {
    await page.getByRole("button", { name: "Следующее задание" }).click();
    await input.fill(answer);
    await page.getByRole("button", { name: "Проверить", exact: true }).click();
  }
  await page.getByRole("button", { name: "К результату" }).click();
  await page.getByRole("button", { name: /Открыта награда/ }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.waitForTimeout(800);
  await page.screenshot({ path: join(dir, "award-earned.png") });
  const collect=page.getByRole("button",{name:"Забрать",exact:true});
  for(let n=0;n<12&&await collect.isVisible();n++)await collect.click();
  await page.getByRole("navigation",{name:"Основная навигация"}).getByRole("button",{name:"Практика",exact:true}).click();
  await page.getByRole("button",{name:"Маршрут",exact:true}).click();
  const changed=page.locator("#practice-node-6 button");
  await changed.scrollIntoViewIfNeeded();
  await expect(changed).toHaveClass(/pp-in-progress|pp-mastered/);
  await page.waitForTimeout(600);
  await page.screenshot({path:join(dir,"route-after-training.png")});
  await context.close();
  await video.saveAs(join(dir, "training-and-award.webm"));
} finally {
  await browser.close();
}
