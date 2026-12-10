import { test, expect } from "@playwright/test";
import { createHmac, randomInt, randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import type { ServerSolveSession } from "../src/next/server-solve";

const origin = process.env.MINI_APP_LIVE_URL;
test.skip(!origin, "Требуется изолированный локальный сервер с PostgreSQL");
function signedLearner() {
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
  return fields.toString();
}

test("ученик открывает реальное задание, сохраняет черновик и завершает занятие", async ({
  page,
  request,
}) => {
  if (!origin || !["localhost", "127.0.0.1"].includes(new URL(origin).hostname))
    throw Error("Требуется локальный стенд");
  const auth = signedLearner();
  await page.addInitScript((value) => {
    let back: (() => void) | undefined;
    window.Telegram = { WebApp: {
      initData: value,
      BackButton: {
        show() {},
        hide() {},
        onClick(callback) { back = callback; },
        offClick(callback) { if (back === callback) back = undefined; },
      },
    } };
    window.addEventListener("test-telegram-back", () => back?.());
  }, auth);
  const base = origin + "/api/mini-app/v1";
  await page.goto(origin + "/next.html?mode=server#home");
  await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible({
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
    page.getByRole("heading", { name: session.item!.number_title ?? session.item!.title }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Основная навигация" }),
  ).toHaveCount(0);
  const field = page.getByRole("textbox", { name: "Ответ", exact: true });
  async function storedDraft() {
    const r = await request.get(base + "/sessions/" + session.id, {
      headers: { Authorization: "tma " + auth },
    });
    expect(r.ok()).toBeTruthy();
    return (await r.json()).item?.draft;
  }
  await field.fill("17");
  await page.getByRole("button", { name: "Выйти из занятия" }).click();
  await expect(page).toHaveURL(/#home$/);
  expect(await storedDraft()).toBe("17");
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  await expect(field).toHaveValue("17");

  await field.fill("23");
  await page.evaluate(() => window.dispatchEvent(new Event("test-telegram-back")));
  await expect(page).toHaveURL(/#home$/);
  expect(await storedDraft()).toBe("23");
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  await expect(field).toHaveValue("23");
  const capture = process.env.CLUB_CAPTURE_DIR;
  if (capture) {
    await mkdir(capture, { recursive: true });
    await page.screenshot({
      path: capture + "/live-draft-resumed.png",
    });
  }
  await page.reload();
  await expect(field).toHaveValue("23");
  await page.getByRole("button", { name: "Пропустить" }).click();
  await page
    .getByRole("button", { name: /К результату|Завершить|К итогу|Итог/ })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: "Тренировка завершена" }),
  ).toBeVisible();
  if (capture) await page.screenshot({ path: capture + "/live-result.png" });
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

test("№13 открывает выбранную тему без фильтра сложности и продолжает план", async ({ page }) => {
  if (!origin || !["localhost", "127.0.0.1"].includes(new URL(origin).hostname))
    throw Error("Требуется локальный стенд");
  await page.addInitScript((auth) => {
    window.Telegram = { WebApp: { initData: auth } };
  }, signedLearner());
  await page.goto(origin + "/next.html?mode=server#practice?node=13");
  const sheet = page.getByRole("dialog");
  const whole = sheet.getByRole("button", { name: /^Весь номер/ });
  const quadratic = sheet.getByRole("button", { name: /^Квадратные неравенства/ });
  const configure = sheet.getByRole("button", { name: /Настроить состав/ });
  await expect(whole).toHaveAttribute("aria-pressed", "true");
  await expect(configure).toHaveAttribute("aria-expanded", "false");
  await quadratic.click();
  await expect(quadratic).toHaveAttribute("aria-pressed", "true");
  await expect(whole).toHaveAttribute("aria-pressed", "false");
  await configure.click();
  const quadraticTypes = sheet.locator(".pp-family-group").filter({ has: page.getByRole("heading", { name: "Квадратные неравенства", exact: true }) });
  const firstType = quadraticTypes.locator(".pp-family").first();
  await expect(firstType.getByRole("checkbox")).toBeChecked();
  await firstType.click();
  await expect(firstType.getByRole("checkbox")).not.toBeChecked();
  await firstType.click();
  await configure.click();
  await expect(sheet.getByRole("checkbox")).toHaveCount(0);
  await sheet.getByRole("group", { name: "Количество заданий" }).getByRole("button", { name: "3", exact: true }).click();
  await page.reload();
  await expect(quadratic).toHaveAttribute("aria-pressed", "true");
  await expect(sheet.getByRole("group", { name: "Количество заданий" }).getByRole("button", { name: "3", exact: true }))
    .toHaveAttribute("aria-pressed", "true");
  await configure.click();
  const enabledTypes = quadraticTypes.getByRole("checkbox", { disabled: false });
  const typeCount = await enabledTypes.count();
  expect(typeCount).toBeGreaterThan(0);
  for (const type of await enabledTypes.all()) await expect(type).toBeChecked();
  const start = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/api/mini-app/v1/sessions"),
  );
  await sheet.getByRole("button", { name: "Начать", exact: true }).click();
  const response = await start;
  expect(response.ok()).toBe(true);
  const first: ServerSolveSession = await response.json();
  expect(first.count).toBe(3);
  expect(first.item?.family_id).toMatch(/^OGE13-Q/);
  expect(response.request().postDataJSON()).not.toHaveProperty("level");
  expect(response.request().postDataJSON()).not.toHaveProperty("skill_ids");
  expect(response.request().postDataJSON().type_ids).toHaveLength(typeCount);
  expect(response.request().postDataJSON().type_ids).toContain("oge13_type_quadratic_reverse");
  await expect(page.getByRole("heading", { name: first.item!.number_title ?? first.item!.title })).toBeVisible();
  const resumed = page.waitForResponse((response) =>
    response.url().endsWith("/api/mini-app/v1/bootstrap"),
  );
  await page.reload();
  const restored = await (await resumed).json();
  expect(restored.active_session?.item?.id).toBe(first.item?.id);
  expect(restored.active_session?.count).toBe(first.count);
});
