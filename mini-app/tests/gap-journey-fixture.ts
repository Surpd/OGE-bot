import { expect, type APIRequestContext, type Locator, type Page, type TestInfo } from "@playwright/test";
import { execFile } from "node:child_process";
import { createHmac, randomInt, randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { promisify } from "node:util";
import type { ServerSolveSession } from "../src/next/server-solve";

const origin = process.env.EXAM_JOURNEY_LIVE_URL;
const captureDir = process.env.EXAM_JOURNEY_CAPTURE_DIR;
const run = promisify(execFile);
type Answer = { answer: string; fingerprint: string };

export async function makeLearner(page: Page, request: APIRequestContext) {
  function endpoint(site: string | undefined) {
    if (!site || !["127.0.0.1", "localhost"].includes(new URL(site).hostname)) {
      throw new Error("Требуется локальный стенд");
    }
    return site;
  }
  endpoint(origin);
  const id = randomInt(2 ** 40, 2 ** 41);
  const fields = new URLSearchParams({
    auth_date: String(Math.floor(Date.now() / 1000)), user: JSON.stringify({ id }),
  });
  const secret = createHmac("sha256", "WebAppData").update("123456:local-fixture").digest();
  fields.set("hash", createHmac("sha256", secret).update(
    Array.from(fields).sort(([a], [b]) => a.localeCompare(b))
      .map(([k, v]) => k + "=" + v).join("\n"),
  ).digest("hex"));
  const auth = fields.toString();
  const headers = { Authorization: "tma " + auth };
  await page.addInitScript((value) => {
    let back: (() => void) | undefined;
    window.Telegram = { WebApp: { initData: value, BackButton: {
      show() {},
      hide() {},
      onClick(callback) { back = callback; },
      offClick(callback) { if (back === callback) back = undefined; },
    } } };
    window.addEventListener("test-telegram-back", () => back?.());
  }, auth);
  await page.emulateMedia({ reducedMotion: "reduce" });
  async function db(...args: string[]) {
    const { stdout } = await run(process.env.EXAM_JOURNEY_PYTHON ?? "python",
      ["../scripts/mini_app_journey_db.py", String(id), ...args],
    );
    return stdout;
  }
  return {
    page,
    async open(hash: string, site = origin) { await page.goto(endpoint(site) + "/next.html?mode=server#" + hash); },
    async get<T>(path: string, site = origin): Promise<T> {
      const response = await request.get(endpoint(site) + "/api/mini-app/v1" + path, { headers });
      expect(response.status(), path).toBe(200);
      return response.json();
    },
    async post(path: string, data: object, site = origin): Promise<ServerSolveSession> {
      const response = await request.post(endpoint(site) + "/api/mini-app/v1" + path, {
        headers, data: { request_id: randomUUID(), ...data },
      });
      expect(response.status(), path).toBe(200);
      return response.json();
    },
    async answerFor(session: ServerSolveSession): Promise<Answer> {
      return JSON.parse(await db("--problem", session.item!.id));
    },
    async ageHistory() { await db("--age-history"); },
  };
}

export async function capture(page: Page, info: TestInfo, name: string) {
  await expect(page.locator("main")).toHaveAttribute("aria-busy", "false");
  await expect(page.locator(".training-status:visible")).toHaveCount(0);
  if (!captureDir) return;
  await mkdir(captureDir, { recursive: true });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(captureDir, info.project.name + "-" + name + ".png"), animations: "disabled" });
}

export async function clickSession(page: Page, button: Locator, path: string) {
  const [response] = await Promise.all([
    page.waitForResponse((response) =>
      response.request().method() === "POST" && response.url().endsWith(path)),
    button.click(),
  ]);
  expect(response.status(), path).toBe(200);
  return {
    session: await response.json() as ServerSolveSession,
    input: response.request().postDataJSON(),
  };
}

export async function submit(page: Page, answer: string) {
  await page.getByRole("textbox", { name: "Ответ", exact: true }).fill(answer);
  return (await clickSession(page, page.getByRole("button", { name: "Проверить", exact: true }), "/answer")).session;
}

export async function advance(page: Page) {
  const { session } = await clickSession(
    page, page.getByRole("button", { name: /^(Следующее задание|К результату)$/ }), "/next",
  );
  return session;
}
