import { test, expect } from "@playwright/test";
import { createHmac, randomInt, randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import type { ServerSolveSession } from "../src/next/server-solve";

const origin = process.env.MINI_APP_LIVE_URL;
test.skip(!origin, "Требуется изолированный локальный сервер с PostgreSQL");
test("ученик открывает реальное задание, сохраняет черновик и завершает занятие", async ({
  page,
  request,
}) => {
  if (!origin || !["localhost", "127.0.0.1"].includes(new URL(origin).hostname))
    throw Error("Требуется локальный стенд");
  const user = randomInt(1, 2 ** 40);
  const fields = new URLSearchParams({
    auth_date: String(Math.floor(Date.now() / 1000)),
    user: JSON.stringify({ id: user }),
  });
  const secret = createHmac("sha256", "WebAppData")
    .update("123456:local-fixture")
    .digest();
  const message = Array.from(fields)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([k, v]) => k + "=" + v)
    .join("\n");
  fields.set(
    "hash",
    createHmac("sha256", secret).update(message).digest("hex"),
  );
  const auth = fields.toString();
  await page.addInitScript((value) => {
    window.Telegram = { WebApp: { initData: value } };
  }, auth);
  const base = origin + "/api/mini-app/v1";
  await page.goto(origin + "/next.html?mode=server#home");
  await expect(page.getByRole("heading", { name: "Главная" })).toBeVisible({
    timeout: 30000,
  });
  const sessionResponse = await request.post(base + "/sessions", {
    headers: { Authorization: "tma " + auth },
    data: { mode: "number", number: 6, count: 1, request_id: randomUUID() },
  });
  expect(sessionResponse.ok()).toBeTruthy();
  const session: ServerSolveSession = await sessionResponse.json();
  await page.reload();
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: session.item!.title }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Основная навигация" }),
  ).toHaveCount(0);
  await page.getByRole("textbox", { name: "Ответ", exact: true }).fill("17");
  await expect
    .poll(async () => {
      const r = await request.get(base + "/sessions/" + session.id, {
        headers: { Authorization: "tma " + auth },
      });
      return (await r.json()).item?.draft;
    })
    .toBe("17");
  await page.reload();
  await expect(
    page.getByRole("textbox", { name: "Ответ", exact: true }),
  ).toHaveValue("17");
  if (process.env.CLUB_CAPTURE_DIR) {
    await mkdir(process.env.CLUB_CAPTURE_DIR, { recursive: true });
    await page.screenshot({
      path: process.env.CLUB_CAPTURE_DIR + "/live-snapshot.png",
    });
  }
  await page.getByRole("button", { name: "Пропустить" }).click();
  await page
    .getByRole("button", { name: /К результату|Завершить|К итогу|Итог/ })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: "Тренировка завершена" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Тренировка завершена" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "К практике" }).click();
  await expect(
    page.getByRole("heading", { name: "Практика", exact: true }),
  ).toBeVisible();
  await page.evaluate(() => {
    location.hash = "awards";
  });
  const medal = page.locator(".club-collectible").first();
  await expect(medal).toBeVisible();
  const box = await medal.locator("img").boundingBox(),
    label = await medal.locator("b").boundingBox();
  expect(box!.y + box!.height).toBeLessThanOrEqual(label!.y + 1);
});
