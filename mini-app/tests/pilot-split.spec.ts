import { expect, test, type Page } from "@playwright/test";
import { createHmac } from "node:crypto";
import { readFile } from "node:fs/promises";
import type { Bootstrap } from "../src/next/api";
import type { ServerSolveSession } from "../src/next/server-solve";

const apiOrigin = "https://pilot-api.example.test";
const otherOrigin = "https://other.example.test";
const root = "/api/mini-app/pilot/v1";
const sessionPath = root + "/sessions/pilot-session";
const materialPath = sessionPath + "/items/pilot-item/materials/0";

function fixtureAuth() {
  const values = new URLSearchParams({
    auth_date: String(Math.floor(Date.now() / 1000)),
    user: JSON.stringify({ id: 42 }),
  });
  const key = createHmac("sha256", "WebAppData").update("123456:local-fixture").digest();
  const data = [...values].map(([name, value]) => name + "=" + value).join("\n");
  values.set("hash", createHmac("sha256", key).update(data).digest("hex"));
  return values.toString();
}

function fixture(material: string): ServerSolveSession {
  return {
    id: "pilot-session",
    mode: "number",
    status: "active",
    position: 1,
    count: 1,
    item: {
      id: "pilot-item",
      number: 15,
      family_id: "fixture-geometry",
      title: "Треугольник",
      prompt: "Найдите длину стороны по чертежу.",
      instruction: "Введите число.",
      input: "numeric",
      materials: [{ kind: "image", id: "0", title: "Чертёж к условию", url: material }],
      outcome: "issued",
      attempts: 0,
      hints_used: 0,
      draft: "",
      draft_revision: 0,
    },
  };
}

function snapshot(active_session: ServerSolveSession): Bootstrap {
  return {
    catalog: { numbers: [], stories: [] },
    progress: { families: {}, history: [], errors: [] },
    arena: {
      day: "2026-12-06", xp: 0, streak: 0,
      daily_goal: { progress: 0, target: 5 },
      daily_challenges: [], weekly_challenges: [],
      daily_challenge: { played: false, correct: null },
      league: { opted_in: false, participants: 0, rank: null, xp: 0, ends_on: "2026-12-07", entries: [] },
      season: { id: "fixture-season", ends_on: "2026-12-07", progress: 0, target: 1 },
      territories: [],
    },
    active_session,
    awards: [],
    preferences: { alias: "", avatar: "avatar", motion: false, favorites: [] },
    capabilities: { written: false, exam_max: 19 },
  };
}

async function setup(page: Page, baseURL: string, theme = "light") {
  const auth = fixtureAuth();
  await page.addInitScript(({ auth, theme }) => {
    window.Telegram = { WebApp: { initData: auth } };
    localStorage.setItem("bop.club.device.v1", JSON.stringify({ theme }));
  }, { auth, theme });
  const forbidden: string[] = [];
  await page.route(otherOrigin + "/**", (route) => {
    forbidden.push(route.request().url());
    return route.abort();
  });
  await page.route(baseURL + "/api/**", (route) => {
    forbidden.push(route.request().url());
    return route.abort();
  });
  const headers = {
    "access-control-allow-origin": baseURL,
    "access-control-allow-headers": "authorization, content-type",
    "access-control-allow-methods": "GET, PUT, POST",
  };
  return { auth, forbidden, headers };
}

test("bootstrap error offers a retry and restores the session", async ({ page, baseURL }) => {
  const { headers } = await setup(page, baseURL!);
  const session = fixture(materialPath);
  session.item!.materials = [];
  let attempts = 0;
  await page.route(apiOrigin + root + "/bootstrap", async (route) => {
    if (route.request().method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers });
      return;
    }
    attempts += 1;
    await route.fulfill(attempts === 1
      ? { status: 500, json: {}, headers }
      : { json: snapshot(session), headers });
  });
  await page.goto("/#solve");
  await expect(page.getByRole("alert")).toHaveText("Не удалось загрузить практику");
  await page.getByRole("button", { name: "Повторить", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Ответ", exact: true })).toBeVisible();
  expect(attempts).toBe(2);
});

test("public pilot displays only the Telegram entry even with demo/server inputs", async ({ page }) => {
  const apiCalls: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/")) apiCalls.push(request.url());
  });
  await page.goto("/?demo=1&mode=server#home-final-studio");
  await expect(page.getByRole("heading", { name: "Открой bop Math в Telegram" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Перейти к тестовому боту" })).toHaveAttribute("href", "https://t.me/Ogtestbotbot");
  await expect(page.getByRole("textbox")).toHaveCount(0);
  expect(apiCalls).toEqual([]);
});

test("production entry shows a Telegram prompt with no demo data", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/")) calls.push(request.url());
  });
  await page.goto("/public.html?demo=1&mode=server#home-final-studio");
  await expect(page.getByRole("heading", { name: "Открой bop Math в Telegram" })).toBeVisible();
  await expect(page.getByText("В главном меню бота подготовки к ОГЭ")).toBeVisible();
  await expect(page.getByRole("link", { name: "Перейти к тестовому боту" })).toHaveCount(0);
  expect(calls).toEqual([]);
});

test("production entry forwards signed launch only to the production API", async ({ page, baseURL }) => {
  const { auth, forbidden, headers } = await setup(page, baseURL!);
  const productionRoot = "/api/mini-app/v1";
  await page.route(apiOrigin + "/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path !== productionRoot + "/bootstrap") {
      forbidden.push(path);
      return route.abort();
    }
    expect(route.request().headers().authorization).toBe("tma " + auth);
    const boot = snapshot(fixture(materialPath));
    await route.fulfill({ json: { ...boot, active_session: null }, headers });
  });
  const bootstrap = page.waitForResponse(apiOrigin + productionRoot + "/bootstrap");
  await page.goto("/public.html?companion=1#home-final-studio");
  expect((await bootstrap).ok()).toBe(true);
  await expect(page.getByRole("heading", { name: "Открой bop Math в Telegram" })).toHaveCount(0);
  expect(forbidden).toEqual([]);
});

for (const theme of ["light", "dark"]) {
  test("pilot retries startup and saves and checks the answer with a private PNG in " + theme, async ({ page, baseURL }) => {
    const { auth, forbidden, headers } = await setup(page, baseURL!, theme);
    await page.context().addCookies([{ name: "fixture_cookie", value: "private", domain: "pilot-api.example.test", path: "/", secure: true, sameSite: "None" }]);
    const png = await readFile(new URL("../src/question-assets/23-1-condition.png", import.meta.url));
    const session = fixture(materialPath);
    const item = session.item!;
    let startup = 0;
    await page.route(apiOrigin + "/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (request.method() === "OPTIONS") {
        await route.fulfill({ status: 204, headers });
        return;
      }
      const sent = await request.allHeaders();
      expect(sent.authorization).toBe("tma " + auth);
      expect(sent.cookie).toBeUndefined();
      expect(sent.referer).toBeUndefined();
      if (path === root + "/bootstrap") {
        startup += 1;
        const boot = snapshot(session);
        boot.preferences.motion = theme === "dark";
        await route.fulfill(startup === 1 ? { status: 503, headers } : { json: boot, headers });
      } else if (path === materialPath) {
        await route.fulfill({ body: png, contentType: "image/png", headers });
      } else if (path === sessionPath + "/draft") {
        expect(request.method()).toBe("PUT");
        const draft = request.postDataJSON() as { answer: string; revision: number };
        expect(draft.revision).toBeGreaterThan(0);
        item.draft = draft.answer;
        item.draft_revision = draft.revision;
        await route.fulfill({ json: session, headers });
      } else if (path === sessionPath + "/answer") {
        expect(request.method()).toBe("POST");
        expect(request.postDataJSON()).toMatchObject({ answer: "5", item_id: item.id, attempt: 0 });
        Object.assign(item, { attempts: 1, outcome: "solved", feedback: { correct: true } });
        await route.fulfill({ json: session, headers });
      } else {
        throw new Error("Unexpected API path " + path);
      }
    });
    await page.goto("/#solve");
    await expect(page.getByText("Загружаем твою практику…")).toBeVisible();
    const image = page.getByRole("img", { name: "Чертёж к условию" });
    await expect(image).toBeVisible();
    await expect(image).toHaveAttribute("src", /^blob:/);
    await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    expect(startup).toBe(2);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    const field = page.getByRole("textbox", { name: "Ответ", exact: true });
    await field.fill("5");
    await expect.poll(() => item.draft).toBe("5");
    await page.reload();
    await expect(field).toHaveValue("5");
    await page.getByRole("button", { name: "Проверить" }).click();
    await expect(page.getByRole("button", { name: "К результату" })).toBeVisible();
    const response = page.locator('.bop-feedback[data-bop-event="correct"]');
    await expect(response.locator(".bop-bubble")).toBeVisible();
    const actor = response.locator('[data-pose="drawing"]');
    if (theme === "dark") {
      await expect(actor.locator("canvas")).toBeVisible();
    } else {
      await expect(actor.locator("img")).toBeVisible();
      await expect(actor.locator("canvas")).toBeHidden();
    }
    await expect(page.locator("audio, .bop-listen")).toHaveCount(0);
    expect(forbidden).toEqual([]);
  });
}

for (const material of ["external", "redirect"] as const) {
  test("pilot blocks " + material + " material without forwarding authentication", async ({ page, baseURL, browserName }) => {
    test.skip(material === "redirect" && browserName === "webkit", "WebKit cannot fulfill an intercepted request with a 302 response");
    const { auth, forbidden, headers } = await setup(page, baseURL!);
    const session = fixture(material === "external" ? otherOrigin + materialPath : materialPath);
    let authorizedMaterialRequests = 0;
    await page.route(apiOrigin + "/**", async (route) => {
      if (route.request().method() === "OPTIONS") {
        await route.fulfill({ status: 204, headers });
        return;
      }
      expect(route.request().headers().authorization).toBe("tma " + auth);
      if (route.request().url() === apiOrigin + root + "/bootstrap") {
        await route.fulfill({ json: snapshot(session), headers });
      } else {
        expect(route.request().url()).toBe(apiOrigin + materialPath);
        authorizedMaterialRequests += 1;
        await route.fulfill({ status: 302, headers: { ...headers, location: otherOrigin + materialPath } });
      }
    });
    await page.goto("/#solve");
    await expect(page.getByText("Не удалось загрузить материал.")).toBeVisible();
    await expect(page.getByRole("img", { name: "Чертёж к условию" })).toHaveCount(0);
    expect(authorizedMaterialRequests).toBe(material === "external" ? 0 : 1);
    expect(forbidden).toEqual([]);
  });
}
