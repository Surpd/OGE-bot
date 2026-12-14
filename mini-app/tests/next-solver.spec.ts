import { readFile } from "node:fs/promises";
import type { Bootstrap } from "../src/next/api";
import type { ServerSolveSession } from "../src/next/server-solve";
import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import type { AppState } from "../src/store";

async function openSession(page: Page, ids: string[], mode = "practice", theme?: "dark") {
  const now = Date.now();
  const snapshot: AppState = {
    version: 1,
    prefs: { avatar: "avatar", title: "Новичок", goal: 5, motion: false },
    xp: 0,
    weekXp: 0,
    streak: 0,
    todaySolved: 0,
    history: [],
    mastery: [],
    active: {
      mode,
      ids,
      index: 0,
      title: "Проверка решателя",
      entries: {},
      startedAt: now,
      deadline: mode === "exam" ? now + 235 * 60_000 : null,
    },
    lastAwards: [],
  };
  await page.addInitScript(({ state, theme }) => {
    if (theme) localStorage.setItem("bop.club.device.v1", JSON.stringify({ theme }));
    if (sessionStorage.getItem("test-seeded")) return;
    localStorage.setItem("bop.next.training.v1", JSON.stringify(state));
    sessionStorage.setItem("test-seeded", "1");
  }, { state: snapshot, theme });
  await page.goto("/next.html?demo=1#solve");
  await expect(page.locator(".ln-solve")).toBeVisible({ timeout: 15_000 });
}

async function capture(page: Page, name: string) {
  const directory = process.env.BOP_SOLVER_QA_PATH;
  if (!directory) return;
  const browser = test.info().project.name === "webkit" ? "webkit" : "";
  await page.evaluate(async () => {
    await Promise.allSettled([document.fonts.ready, ...Array.from(document.images, (image) => image.decode())]);
  });
  await page.screenshot({ path: join(directory, browser, name + ".png"), animations: "disabled" });
}

test.describe("Решатель next.html", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("короткая задача сохраняет положение основной кнопки и фокус при проверке", async ({ page }) => {
    await openSession(page, ["6-1", "9-1"]);
    const field = page.getByRole("textbox", { name: "Ответ" });
    const check = page.getByRole("button", { name: "Проверить" });
    await expect(check).toBeInViewport();
    await capture(page, "01-short-answer");
    await expect(page.getByRole("group", { name: "Клавиатура" })).toHaveCount(0);
    await field.fill("8");
    const y = (await check.boundingBox())!.y;
    await check.click();
    await expect(page.getByText("Пока неверно. Осталась одна попытка.")).toBeVisible();
    await expect(field).toBeFocused();
    expect((await check.boundingBox())!.y).toBeCloseTo(y, 0);
    await field.fill("10,5");
    await check.click();
    const next = page.getByRole("button", { name: "Следующее задание" });
    await expect(next).toBeFocused();
    expect((await next.boundingBox())!.y).toBeCloseTo(y, 0);
    await next.click();
    await expect(page.getByRole("heading", { name: "Задание №9 · Квадратное уравнение" })).toBeFocused();
  });

  test("в коротком WebView тёмная тема сохраняет доступ к клавишам и проверке", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 610 });
    await openSession(page, ["15-1"], "practice", "dark");
    await page.evaluate(() => { document.documentElement.style.fontSize = "125%"; });
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await capture(page, "geometry-dark-360-short");
    const field = page.getByRole("textbox", { name: "Ответ" });
    await field.click();
    const keypad = page.getByRole("group", { name: "Клавиатура" });
    await expect(keypad.locator(".hg-row")).toHaveCount(3);
    await capture(page, "geometry-dark-360-keypad");
    const digits = keypad.getByRole("button", { name: /^[0-9]$/ });
    await expect(digits).toHaveCount(10);
    for (const digit of await digits.all()) {
      const bounds = await digit.boundingBox();
      expect(bounds?.width).toBeGreaterThanOrEqual(44);
      expect(bounds?.height).toBeGreaterThanOrEqual(44);
    }
    await keypad.getByRole("button", { name: "0", exact: true }).click();
    await keypad.getByRole("button", { name: "Запятая" }).click();
    await keypad.getByRole("button", { name: "5", exact: true }).click();
    await expect(field).toHaveValue("0,5");
    await expect(page.getByRole("button", { name: "Проверить" })).toBeInViewport();
    await field.press("Escape");
    await expect(keypad).toHaveCount(0);
    await page.getByRole("button", { name: "Проверить" }).click();
    await expect(page.getByRole("button", { name: "К результату" })).toBeInViewport();
  });

  test("графики открываются в оригинале, увеличиваются и перемещаются", async ({ page }) => {
    await openSession(page, ["11-1"]);
    const image = page.getByRole("img", { name: "Графики функций" });
    await expect(image).toBeVisible();
    const source = await image.getAttribute("src");
    const open = page.getByRole("button", { name: /На весь экран.*Графики функций/ });
    await open.click();
    const dialog = page.getByRole("dialog", { name: "Графики функций" });
    const enlarged = dialog.getByRole("img", { name: "Графики функций" });
    await expect(enlarged).toHaveAttribute("src", source!);
    const start = (await enlarged.boundingBox())!;
    for (let count = 0; count < 4; count++) await dialog.getByRole("button", { name: "Увеличить", exact: true }).click();
    const zoomed = (await enlarged.boundingBox())!;
    expect(zoomed.width).toBeGreaterThan(start.width * 4);
    await capture(page, "05-graphs-zoom");
    await dialog.getByRole("region").press("ArrowRight");
    expect((await enlarged.boundingBox())!.x).toBeLessThan(zoomed.x);
    await dialog.getByRole("button", { name: "Закрыть просмотр" }).click();
    await expect(open).toBeFocused();
    await page.getByRole("combobox", { name: "Соответствие для А" }).selectOption("3");
    await page.getByRole("combobox", { name: "Соответствие для Б" }).selectOption("1");
    await page.getByRole("combobox", { name: "Соответствие для В" }).selectOption("2");
    await page.getByRole("button", { name: "Проверить" }).click();
    await expect(page.getByRole("button", { name: "К результату" })).toBeVisible();
  });

  test("два касания увеличивают исходный график", async ({ page, context, browserName }) => {
    test.skip(browserName !== "chromium", "CDP нужен для синтеза двух независимых касаний");
    await openSession(page, ["11-1"]);
    await page.getByRole("button", { name: /На весь экран.*Графики функций/ }).click();
    const dialog = page.getByRole("dialog", { name: "Графики функций" });
    const stage = await dialog.getByRole("region").boundingBox();
    expect(stage).not.toBeNull();
    const middle = { x: stage!.x + stage!.width / 2, y: stage!.y + stage!.height / 2 };
    const cdp = await context.newCDPSession(page);
    const touchPoints = (radius: number) => [
      { x: middle.x - radius, y: middle.y, id: 1 },
      { x: middle.x + radius, y: middle.y, id: 2 },
    ];
    await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: touchPoints(30) });
    await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: touchPoints(100) });
    await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await expect(dialog.getByRole("button", { name: "Сбросить масштаб" })).not.toHaveText("100%");
  });

  test("материалы сюжета и ответы остаются при переходе между задачами", async ({ page }) => {
    await openSession(page, ["1-1", "2-1", "3-1", "4-1", "5-1"], "exam");
    const tableTab = page.getByRole("tab", { name: "Таблица" });
    await tableTab.click();
    await expect(page.getByRole("table", { name: "Допустимые размеры шин по ширине и диаметру диска" })).toBeVisible();
    await expect(page.getByRole("tab", { name: "График" })).toHaveCount(0);
    await capture(page, "03-tyres-table");
    const viewer = page.getByRole("button", { name: /На весь экран.*Таблица размеров шин/ });
    await viewer.click();
    await expect(page.getByRole("dialog").getByRole("table")).toBeVisible();
    await page.getByRole("button", { name: "Закрыть просмотр" }).click();
    await page.getByRole("textbox", { name: "Ответ" }).fill("195");
    await page.getByRole("button", { name: "Сохранить ответ" }).click();
    const taskTwo = page.getByRole("button", { name: "№2, без ответа", exact: true });
    await taskTwo.click();
    await expect(tableTab).toHaveAttribute("aria-selected", "true");
    await page.getByRole("button", { name: "№1, ответ сохранён", exact: true }).click();
    await expect(page.getByRole("textbox", { name: "Ответ" })).toHaveValue("195");
    await page.reload();
    await expect(tableTab).toHaveAttribute("aria-selected", "true");
  });

  test("план квартиры и таблица тарифов сохраняют исходные изображения", async ({ page }) => {
    await openSession(page, ["1-2", "1-3"], "exam");
    await page.getByRole("tab", { name: "План", exact: true }).click();
    await expect(page.getByRole("img", { name: "План квартиры из условия" })).toBeVisible();
    await capture(page, "04-flat-plan");
    await page.getByRole("tab", { name: "Схема", exact: true }).click();
    await expect(page.getByRole("img", { name: "План квартиры с обозначениями" })).toBeVisible();
    await page.getByRole("button", { name: "Следующее", exact: true }).click();
    await page.getByRole("tab", { name: "График", exact: true }).click();
    await expect(page.getByRole("img", { name: /Расход минут/ })).toBeVisible();
    await page.getByRole("tab", { name: "Тарифы", exact: true }).click();
    await expect(page.getByRole("img", { name: "Тарифы домашнего интернета" })).toBeVisible();
  });

  for (const width of [360, 390, 430, 1440]) {
    test(`геометрический чертёж и форма помещаются при ширине ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width > 500 ? 900 : 844 });
      await openSession(page, ["15-1"]);
      const open = page.getByRole("button", { name: /На весь экран.*Рисунок к заданию №15/ });
      await expect(open).toBeVisible();
      const bounds = await page.evaluate(() => [document.documentElement.clientWidth, document.documentElement.scrollWidth]);
      expect(bounds[1]).toBeLessThanOrEqual(bounds[0]);
      await capture(page, `02-geometry-${width}`);
      await open.click();
      const dialog = page.getByRole("dialog", { name: "Рисунок к заданию №15" });
      await dialog.getByRole("button", { name: "Увеличить", exact: true }).click();
      await expect(dialog.getByRole("button", { name: "Сбросить масштаб" })).toHaveText("150%");
      await dialog.press("Escape");
      await expect(open).toBeFocused();
    });
  }

  test("письменная самооценка подписана отдельно от кратких ответов", async ({ page }) => {
    await openSession(page, ["6-1", "21-1"], "exam");
    await capture(page, "exam-active-light-390");
    await page.getByRole("textbox", { name: "Ответ" }).fill("10,5");
    await page.getByRole("button", { name: "Сохранить ответ" }).click();
    await page.getByRole("button", { name: "Следующее", exact: true }).click();
    await capture(page, "06-written-work");
    await page.getByRole("textbox", { name: "Твоё решение" }).fill("Развёрнутое решение для самопроверки");
    await page.getByRole("button", { name: "Сохранить ответ" }).click();
    await page.getByRole("button", { name: "Сдать пробник" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Сдать пробник" }).click();
    await page.getByRole("button", { name: "2 балла" }).click();
    await expect(page.getByText("Баллы с самооценкой")).toBeVisible();
    await expect(page.getByText("Самооценка письменных решений")).toBeVisible();
    await expect(page.getByText("2 из 2 баллов · сверено 1 из 1")).toBeVisible();
    await expect(page.locator(".ln-result-score")).toHaveText("3 из 3");
    await capture(page, "07-exam-result");
  });
});

function liveBootstrap(session: ServerSolveSession): Bootstrap {
  return {
    catalog: { numbers: [], stories: [] },
    progress: { families: {}, history: [], errors: [] },
    arena: {
      day: "2026-12-06",
      xp: 0,
      streak: 0,
      daily_goal: { progress: 0, target: 5 },
      daily_challenges: [],
      weekly_challenges: [],
      daily_challenge: { played: false, correct: null },
      league: { opted_in: false, participants: 0, rank: null, xp: 0, ends_on: "2026-12-07", entries: [] },
      season: { id: "fixture-season", ends_on: "2026-12-07", progress: 0, target: 1 },
      territories: [],
    },
    active_session: session,
    awards: [],
    preferences: { alias: "", avatar: "avatar", motion: false, favorites: [] },
    capabilities: { written: true, exam_max: 19 },
  };
}
async function openLive(page: Page, bootstrap: Bootstrap, destination = "solve") {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    window.Telegram = { WebApp: { initData: "test-solver-session" } };
  });
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: bootstrap }));
  await page.goto("/next.html?mode=server#" + destination);
}

const launchOrigins = [
  { origin: "home", label: "главной", mode: "personal", start: "Начать тренировку" },
  { origin: "practice?view=training", label: "Практики", mode: "personal", start: "Начать" },
  { origin: "league", label: "Арены", mode: "challenge", start: "Принять вызов" },
  { origin: "home", label: "главной после возобновления пробника", mode: "exam", start: "Продолжить" },
];

const navigationItem: NonNullable<ServerSolveSession["item"]> = {
  id: "fixture-item",
  number: 6,
  family_id: "fixture-number",
  title: "Вычисления",
  prompt: "Вычислите 2 + 3.",
  instruction: "Введите число.",
  input: "numeric",
  materials: [],
  attempts: 0,
  hints_used: 0,
  outcome: "issued",
  draft: "",
};

test("оси трёх графиков №11 можно читать в превью на телефоне", async ({ page }) => {
  const url = "/api/mini-app/v1/sessions/fixture-session/items/fixture-item/materials/0";
  await page.route("**" + url, (route) => route.fulfill({
    path: join(process.cwd(), "../artifacts/oge11_release_examples/OGE11-F06.png"),
    contentType: "image/png",
  }));
  await openLive(page, liveBootstrap({
    id: "fixture-session", mode: "number", status: "active", position: 1, count: 1,
    item: { ...navigationItem, number: 11, family_id: "OGE11-F06", title: "Графики функций",
      materials: [{ kind: "image", id: "0", title: "Графики функций", url }] },
  }));
  const preview = page.locator(".ln-material-preview > img");
  await expect(preview).toBeVisible();
  for (const height of [844, 600]) {
    await page.setViewportSize({ width: 390, height });
    await expect.poll(() => preview.evaluate((image) => image.clientWidth)).toBeGreaterThan(300);
  }
});

test("проверка ждёт числовой ответ и отправляет ноль один раз", async ({ page }) => {
  const item = navigationItem;
  const session: ServerSolveSession = {
    id: "fixture-session", mode: "personal", status: "active", position: 1, count: 1, item,
  };
  let release!: () => void;
  const response = new Promise<void>((resolve) => { release = resolve; });
  let submissions = 0;
  await page.route("**/api/mini-app/v1/sessions/*/answer", async (route) => {
    submissions++;
    expect(route.request().postDataJSON()).toMatchObject({ answer: "0", attempt: 0 });
    await response;
    await route.fulfill({ json: { ...session, item: { ...item, outcome: "solved", attempts: 1 } } });
  });
  await page.route("**/api/mini-app/v1/sessions/*/draft", (route) =>
    route.fulfill({ json: { ...session, item: { ...item, draft: route.request().postDataJSON().answer } } }));
  await openLive(page, liveBootstrap(session));
  const check = page.getByRole("button", { name: "Проверить" });
  const field = page.getByRole("textbox", { name: "Ответ" });
  const form = page.locator("#next-server-answer");
  await expect(check).toBeDisabled({ timeout: 15_000 });
  await field.fill("−,");
  await expect(check).toBeDisabled();
  await form.dispatchEvent("submit");
  await field.fill("0");
  await expect(check).toBeEnabled();
  try {
    await form.evaluate((element) => {
      for (let attempt = 0; attempt < 2; attempt++)
        element.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
    await expect(page.getByRole("button", { name: "Подожди…" })).toBeDisabled();
    await expect.poll(() => submissions).toBe(1);
  } finally {
    release();
  }
  const next = page.getByRole("button", { name: "К результату" });
  await expect(next).toBeEnabled();
  await expect(next).toBeFocused();
  expect(submissions).toBe(1);
});

test("математический вариант сохраняет свой ключ при повторной попытке", async ({ page }) => {
  const item: NonNullable<ServerSolveSession["item"]> = {
    ...navigationItem,
    number: 13,
    number_title: "Неравенства",
    title: "Техническое название",
    prompt: "Условие и исходный список вариантов",
    display_prompt: "Решите неравенство.\n\\[x^2\\geq4\\]",
    answer_options: [
      { value: "1", text: "\\((−2;2)\\)" },
      { value: "2", text: "\\((−\\infty;−2]\\cup[2;+\\infty)\\)" },
    ],
    input: "choice",
  };
  const session: ServerSolveSession = {
    id: "fixture-session", mode: "personal", status: "active", position: 1, count: 1, item,
  };
  await page.route("**/api/mini-app/v1/sessions/*/answer", async (route) => {
    const body = route.request().postDataJSON() as { answer: string; attempt: number };
    expect(body.answer).toBe(String(body.attempt + 1));
    const correct = body.attempt === 1;
    await route.fulfill({ json: {
      ...session,
      item: {
        ...item, attempts: body.attempt + 1,
        outcome: correct ? "solved" : "issued",
        feedback: correct ? { correct, answer: "2" } : { correct },
      },
    } });
  });
  await page.route("**/api/mini-app/v1/sessions/*/draft", (route) =>
    route.fulfill({ json: { ...session, item: { ...item, draft: route.request().postDataJSON().answer } } }));
  await openLive(page, liveBootstrap(session), "home");
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Неравенства" })).toBeVisible();
  await expect(page.getByText("Условие и исходный список вариантов")).toHaveCount(0);
  await expect(page.locator(".ln-choice .katex")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Проверить" })).toBeDisabled();
  const options = page.locator(".ln-choice-label");
  await options.nth(0).click();
  await expect(page.getByRole("radio").nth(0)).toBeChecked();
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.getByText("Пока неверно. Осталась одна попытка.")).toBeVisible();
  await expect(page.locator(".ln-choice[data-missed]")).toHaveCount(1);
  await expect(page.locator(".ln-choice[data-correct]")).toHaveCount(0);
  await options.nth(1).click();
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.getByText("Верный вариант", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "К результату" })).toBeVisible();
});

test("запоздавший ответ сервера не подменяет свежий черновик", async ({ page }) => {
  const item = navigationItem;
  const session: ServerSolveSession = {
    id: "fixture-session", mode: "personal", status: "active", position: 1, count: 1, item,
  };
  let releaseOldResponse!: () => void;
  const oldResponse = new Promise<void>((resolve) => { releaseOldResponse = resolve; });
  await page.route("**/api/mini-app/v1/sessions/*/draft", async (route) => {
    const body = route.request().postDataJSON() as { answer: string; revision: number };
    if (body.answer === "7") await oldResponse;
    await route.fulfill({ json: { ...session, item: { ...item, draft: body.answer, draft_revision: body.revision } } });
  });
  await openLive(page, liveBootstrap(session), "home");
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  const answer = page.getByRole("textbox", { name: "Ответ", exact: true });
  const oldRequest = page.waitForRequest((request) => request.url().endsWith("/draft") && request.postDataJSON().answer === "7");
  await answer.fill("7");
  await oldRequest;
  try {
    await answer.fill("19");
    await page.getByRole("button", { name: "Выйти из занятия" }).click();
    await expect(page).toHaveURL(/#home$/);
  } finally {
    const response = page.waitForResponse((response) =>
      response.url().endsWith("/draft") && response.request().postDataJSON().answer === "7");
    releaseOldResponse();
    await (await response).finished();
  }
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  await expect(answer).toHaveValue("19");
});

for (const { origin, mode, start, label } of launchOrigins) {
  test(`итог занятия с ${label} открывает раздел, указанный на кнопке`, async ({ page }) => {
    const item = navigationItem;
    const session: ServerSolveSession = {
      id: "fixture-session", mode, status: "active", position: 1, count: 1, item,
    };
    const bootstrap = liveBootstrap(session);
    bootstrap.active_session = mode === "exam" ? session : null;
    await page.route("**/api/mini-app/v1/sessions", async (route) => {
      expect(route.request().postDataJSON().mode).toBe(mode);
      bootstrap.active_session = session;
      await route.fulfill({ json: session });
    });
    await page.route("**/api/mini-app/v1/sessions/*/skip", (route) =>
      route.fulfill({ json: { ...session, item: { ...item, outcome: "skipped" } } }));
    await page.route("**/api/mini-app/v1/sessions/*/next", async (route) => {
      bootstrap.active_session = null;
      await route.fulfill({
        json: { ...session, status: "completed", result: {
          correct: 0, total: 1, independent: 0, xp: 0, missed: 1,
          ...(mode === "exam" ? { exam_score: 0, exam_max: 1 } : {}),
        } },
      });
    });
    await openLive(page, bootstrap, origin);
    if (mode === "challenge") await page.getByRole("link", { name: "Вызов дня", exact: true }).click();
    await page.getByRole("button", { name: start, exact: true }).click();
    await expect(page).toHaveURL(/#solve$/);
    await page.getByRole("button", { name: "Пропустить" }).click();
    await page.getByRole("button", { name: "К результату" }).click();
    const exam = mode === "exam";
    await expect(page.locator(".ln-result-score")).toHaveText("0 из 1");
    await expect(page.getByText(/^Не решено/)).toHaveCount(0);
    if (exam) await expect(page.getByText("Получено XP")).toHaveCount(0);
    await page.getByRole("button", { name: exam ? "К пробникам" : "К практике" }).click();
    await expect(page).toHaveURL(exam ? /#exam$/ : /#practice$/);
    await expect(page.getByRole("heading", { name: exam ? "Пробники" : "Практика", exact: true })).toBeVisible();
  });
}

for (const allowPhoto of [false, true]) {
  test(`письменный черновик предлагает фото только при доступной загрузке: ${allowPhoto}`, async ({ page }) => {
    const session: ServerSolveSession = {
      id: "fixture-draft", mode: "written", status: "active", position: 1, count: 1,
      item: {
        ...navigationItem, number: 23, input: "written",
        written: { allow_text: false, allow_photo: allowPhoto, score: null, max_score: 2, status: null, revision: 1 },
      },
    };
    await openLive(page, liveBootstrap(session));
    await expect(page.getByRole("textbox", { name: "Твои записи" })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Текст остаётся в черновике.", { exact: !allowPhoto })).toBeVisible();
    await expect(page.getByText("Для оценки приложи фотографию.", { exact: false })).toHaveCount(allowPhoto ? 1 : 0);
    await expect(page.getByLabel("Выбрать фотографию", { exact: true })).toHaveCount(allowPhoto ? 1 : 0);
  });
}

test("серверная письменная работа показывает ноль баллов, фото и объяснение", async ({ page, browserName }) => {
  await page.addInitScript(() => {
    const original = window.fetch.bind(window);
    window.fetch = async (target, options) => {
      if (String(target).includes("/written-check") && options?.body instanceof Blob) {
        const bytes = new Uint8Array(await options.body.arrayBuffer());
        document.documentElement.dataset.writtenPhotoBytes = String(bytes.length);
      }
      return original(target, options);
    };
  });
  const condition = await readFile(new URL("../src/question-assets/23-1-condition.png", import.meta.url));
  const session: ServerSolveSession = {
    id: "fixture-session",
    mode: "written",
    status: "active",
    position: 1,
    count: 1,
    item: {
      id: "fixture-item",
      number: 23,
      family_id: "fixture-written-family",
      title: "Геометрическая задача",
      prompt: "Условие проверяемой письменной работы.",
      instruction: "Приложи фотографию решения.",
      input: "written",
      materials: [{ kind: "image", id: "0", title: "Чертёж к условию", url: "/api/mini-app/v1/sessions/fixture-session/items/fixture-item/materials/0" }],
      outcome: "issued",
      attempts: 0,
      hints_used: 0,
      has_hint: true,
      draft: "",
      draft_revision: 10,
      written: { allow_photo: true, score: null, max_score: 2, status: null, revision: 1 },
    },
  };
  const bootstrap = liveBootstrap(session);
  await page.route("**/api/mini-app/v1/sessions/*/items/*/materials/*", async (route) => {
    expect(route.request().headers().authorization).toBe("tma test-solver-session");
    await route.fulfill({ body: condition, contentType: "image/png" });
  });
  await page.route("**/api/mini-app/v1/sessions/*/written-check?*", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("item_id")).toBe("fixture-item");
    expect(url.searchParams.get("revision")).toBe("1");
    expect(route.request().headers()["content-type"]).toBe("image/png");
    const upload = route.request().postDataBuffer();
    if (upload === null) {
      // WebKit's interception reports no buffer for a File-backed request body.
      expect(browserName).toBe("webkit");
    } else {
      expect(upload).toEqual(condition);
    }
    await route.fulfill({
      json: {
        ...session,
        item: {
          ...session.item,
          written: { allow_photo: true, score: 0, max_score: 2, status: "graded", revision: 2 },
          feedback: { explanation: "В записи отсутствует обоснование." },
        },
      },
    });
  });
  await page.route("**/api/mini-app/v1/sessions/*/next", async (route) => {
    bootstrap.active_session = null;
    await route.fulfill({
      json: {
        ...session, status: "completed", result: { correct: 0, total: 1, independent: 0, xp: 0, written_score: 0, written_max: 2 },
      },
    });
  });
  await openLive(page, bootstrap);
  const title = page.getByRole("heading", { name: "Геометрическая задача" });
  await expect(title).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("img", { name: "Чертёж к условию" })).toHaveAttribute("src", /^blob:/);
  await expect(page.getByText("0 из 2 баллов")).toHaveCount(0);
  const submitPhoto = page.getByRole("button", { name: "Отправить на проверку" });
  await expect(submitPhoto).toBeDisabled();
  await page.getByRole("textbox", { name: "Твои записи" }).fill("Черновик решения");
  await expect(submitPhoto).toBeDisabled();
  await page.getByLabel("Выбрать фотографию", { exact: true }).setInputFiles({
    name: "empty.png", buffer: Buffer.alloc(0), mimeType: "image/png",
  });
  await expect(submitPhoto).toBeDisabled();
  await expect(page.getByText("Этот снимок пуст.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Удалить фотографию" }).click();
  await page.getByLabel("Выбрать фотографию", { exact: true }).setInputFiles({ name: "written.png", buffer: condition, mimeType: "image/png" });
  await expect(page.getByRole("img", { name: "Предпросмотр фотографии решения" })).toBeVisible();
  await page.getByRole("img", { name: "Предпросмотр фотографии решения" }).scrollIntoViewIfNeeded();
  await capture(page, "08-live-written-photo-fixture");
  await page.getByRole("button", { name: "Удалить фотографию" }).click();
  await expect(page.getByRole("img", { name: "Предпросмотр фотографии решения" })).toHaveCount(0);
  await page.getByLabel("Выбрать фотографию", { exact: true }).setInputFiles({ name: "written.png", buffer: condition, mimeType: "image/png" });
  await page.getByRole("button", { name: "Отправить на проверку" }).click();
  await expect(page.getByText("0 из 2 баллов")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-written-photo-bytes", String(condition.length));
  await expect(page.getByText("В записи отсутствует обоснование.")).toBeVisible();
  await page.getByRole("button", { name: "К результату" }).click();
  await expect(page.locator(".ln-result-score")).toHaveText("0 из 2");
  await expect(page.getByText("Верных ответов")).toHaveCount(0);
  await expect(page.getByText("Получено XP")).toHaveCount(0);
});


test("серверная практика показывает реакции и изменение освоения типа", async ({ page }) => {
  const item: NonNullable<ServerSolveSession["item"]> = {
    id: "number-item",
    number: 9,
    family_id: "fixture-equation",
    title: "Квадратное уравнение",
    prompt: "Найдите больший корень уравнения x² − 4x − 5 = 0.",
    instruction: "Введите число.",
    input: "numeric",
    allow_minus: true,
    allow_decimal: true,
    materials: [],
    outcome: "issued",
    attempts: 0,
    hints_used: 0,
    draft: "",
    draft_revision: 10,
  };
  const session: ServerSolveSession = {
    id: "test-number",
    mode: "number",
    status: "active",
    position: 1,
    count: 1,
    item,
  };
  const bootstrap = liveBootstrap(session);
  bootstrap.awards = [{ id: "runs-1", current: 0, target: 1, earned: false }];
  await page.route("**/api/mini-app/v1/sessions/*/draft", (route) => route.fulfill({ json: {} }));
  await page.route("**/api/mini-app/v1/sessions/*/answer", async (route) => {
    const body = route.request().postDataJSON() as { attempt: number; answer: string };
    if (body.attempt === 0) {
      expect(body.answer).toBe("4");
      await route.fulfill({ json: { ...session, item: { ...item, attempts: 1, feedback: { correct: false } } } });
    } else {
      expect(body.attempt).toBe(1);
      expect(body.answer).toBe("5");
      await route.fulfill({ json: { ...session, item: { ...item, attempts: 2, outcome: "solved", feedback: { correct: true } } } });
    }
  });
  await page.route("**/api/mini-app/v1/sessions/*/next", async (route) => {
    bootstrap.active_session = null;
    bootstrap.awards = [
      { id: "runs-1", current: 1, target: 1, earned: true },
      { id: "independent-1", current: 1, target: 1, earned: true },
      { id: "streak-2", current: 2, target: 2, earned: true },
      { id: "independent-5", current: 1, target: 5, earned: false },
      { id: "daily:2026-12-09:independent_three", current: 3, target: 3, earned: true },
    ];
    await route.fulfill({
      json: {
        ...session,
        status: "completed",
        result: {
          correct: 1, total: 1, independent: 0, xp: 0,
          award_ids: ["runs-1", "independent-1", "daily:2026-12-09:independent_three"],
          learning_details: [{
            family_id: item.family_id, title: item.title, target: 3,
            with_hint: 1, without_hint: 2, retried: 1,
            steps: [
              { before: { stage: "practice", practice: 2 }, after: { stage: "gap", practice: 0 } },
              { before: { stage: "gap", practice: 0 }, after: { stage: "practice", practice: 1 } },
              { before: { stage: "practice", practice: 1 }, after: { stage: "practice", practice: 2 } },
            ],
          }, {
            family_id: "fixture-retained", title: "Линейное уравнение", target: 3,
            with_hint: 0, without_hint: 1, retried: 0,
            steps: [{ before: { stage: "practice", practice: 1 }, after: { stage: "practice", practice: 2 } }],
          }, {
            family_id: "fixture-confirmed", title: "Дробное уравнение", target: 3,
            with_hint: 0, without_hint: 1, retried: 0,
            steps: [{
              before: { stage: "practice", practice: 2 }, after: { stage: "confirmed", practice: 3 },
              reason: "skill_confirmed",
            }],
          }],
        },
      },
    });
  });
  await page.route("**/api/mini-app/v1/awards/seen", (route) => route.fulfill({ json: { saved: true } }));
  await openLive(page, bootstrap);
  const field = page.getByRole("textbox", { name: "Ответ" });
  await expect(field).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Показать клавиши" }).click();
  await page.getByRole("group", { name: "Клавиатура" }).getByRole("button", { name: "4", exact: true }).click();
  await expect(field).toHaveValue("4");
  await capture(page, "award-keypad-fixture");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.getByText("Пока неверно. Осталась одна попытка.")).toBeVisible();
  await expect(page.locator('[data-bop-event="difficulty"]')).toBeVisible();
  await expect(field).toBeFocused();
  await expect(field).toHaveValue("");
  await field.fill("5");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(page.locator('[data-bop-event="repair"]')).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.getByRole("button", { name: "К результату" }).click();
  await expect(page.locator(".ln-server-result h1")).toBeInViewport({ ratio: 1 });
  const details = page.locator(".ln-server-result-details");
  const exit = page.getByRole("button", { name: "К практике" });
  await page.setViewportSize({ width: 346, height: 530 });
  await expect(exit).toBeInViewport({ ratio: 1 });
  await expect(page.getByText("+0", { exact: true })).toBeInViewport({ ratio: 1 });
  await expect(page.getByText("Закреплён 1 навык", { exact: true })).toBeInViewport({ ratio: 1 });
  await expect(page.getByText("Продвижение в 1 навыке", { exact: true })).toBeInViewport({ ratio: 1 });
  await expect(details).toHaveJSProperty("open", false);
  await expect(page.getByText(/Серия прервана и восстановлена/)).toBeHidden();
  await expect(page.getByRole("button", { name: /Открыта награда/ })).toHaveCount(1);
  await details.locator("summary").press("Enter");
  await expect(details).toHaveJSProperty("open", true);
  const repaired = details.getByRole("listitem").filter({ hasText: item.title });
  await expect(repaired.getByText("Серия 2 из 3", { exact: true })).toBeVisible();
  await expect(repaired.locator('[data-fill="previous"]')).toHaveCount(0);
  await expect(repaired.locator('[data-fill="current"]')).toHaveCount(2);
  await expect(repaired.getByText("В начале 2 → в конце 2", { exact: true })).toBeVisible();
  await expect(repaired.getByText(/Серия прервана и восстановлена.*2 из 3/)).toBeVisible();
  const retained = details.getByRole("listitem").filter({ hasText: "Линейное уравнение" });
  await expect(retained.locator('[data-fill="previous"]')).toHaveCount(1);
  await expect(retained.locator('[data-fill="current"]')).toHaveCount(1);
  await expect(retained.getByText("В начале 1 → в конце 2", { exact: true })).toBeVisible();
  await expect(page.getByText("Решено с подсказкой — 1")).toBeVisible();
  await capture(page, "09-live-learning-result-fixture");
  const resultAwards = page.getByRole("button", { name: /Открыта награда/ });
  await expect(resultAwards).toHaveCount(3);
  await expect(resultAwards.filter({ hasText: "Точный ход, уровень 1" })).toBeVisible();
  await expect(resultAwards.filter({ hasText: "Три точных решения" })).toBeVisible();
  await expect(details.getByText("2026-12-09", { exact: false })).toHaveCount(0);
  await resultAwards.first().click();
  const reveal = page.getByRole("dialog", { name: "Новая награда" });
  await expect(reveal).toBeVisible({ timeout: 15_000 });
  await expect(reveal).toContainText("За 1 тренировку хотя бы с одним верным ответом.");
  await expect(reveal.locator(".bop-beat")).toHaveCount(0);
  await capture(page, "award-reveal-fixture");
  await reveal.getByRole("button", { name: "Готово" }).click();
  await expect(reveal).toBeHidden();
  await expect(page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  await expect(resultAwards).toHaveCount(2);
});

test("итог обновляет запоздалый XP и сохраняет учебный результат", async ({ page }) => {
  const session: ServerSolveSession = {
    id: "6c8daeef-f2dc-4640-829e-8ef70a711dac", mode: "number", status: "completed",
    position: 1, count: 1,
  };
  const bootstrap = liveBootstrap(session);
  bootstrap.active_session = null;
  bootstrap.awards = [{ id: "streak-30", current: 30, target: 30, earned: true, origin: "restored" }];
  let credited = false;
  await page.route("**/api/mini-app/v1/sessions/" + session.id, (route) => route.fulfill({
    json: {
      ...session,
      result: { correct: 1, total: 1, independent: 1, xp: credited ? 10 : 0,
        xp_pending: !credited, game_pending: !credited, award_ids: [] },
    },
  }));
  await openLive(page, bootstrap, "result?session=" + session.id);
  await expect(page.getByText("XP начисляются")).toBeVisible();
  await expect(page.getByText("+0", { exact: true })).toHaveCount(0);
  await expect(page.locator(".ln-result-score")).toHaveText("1 из 1");
  credited = true;
  await expect(page.getByText("+10", { exact: true })).toBeVisible({ timeout: 12_000 });
  await expect(page.locator(".ln-result-score")).toHaveText("1 из 1");
  await expect(page.getByRole("button", { name: /Открыта награда/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Профиль", exact: true }).click();
  await expect(page.getByRole("button", { name: /Награды за прошлые занятия восстановлены/ })).toBeVisible();
});



test("в серверной тренировке Боп отличает исправление от подсказки и учитывает отключение движения", async ({ page }) => {
  const item: NonNullable<ServerSolveSession["item"]> = {
    id: "retry", number: 9, family_id: "fixture-equation", title: "Уравнение",
    prompt: "Решите уравнение x + 1 = 6.", instruction: "Введите число.",
    input: "numeric", allow_minus: true, allow_decimal: true, materials: [],
    outcome: "issued", attempts: 1, hints_used: 0, draft: "", draft_revision: 10,
  };
  const session: ServerSolveSession = {
    id: "retry-session", mode: "number", status: "active", position: 1, count: 1, item,
  };
  await page.route("**/api/mini-app/v1/sessions/*/draft", route => route.fulfill({ json: {} }));
  await page.route("**/api/mini-app/v1/sessions/*/answer", route => route.fulfill({
    json: { ...session, item: { ...item, attempts: 2, outcome: "solved", feedback: { correct: true } } },
  }));
  await openLive(page, liveBootstrap(session));
  const scene = page.locator(".bop-feedback");
  await expect(scene).toHaveAttribute("data-bop-event", "difficulty");
  await expect(scene.locator("canvas")).toBeHidden();
  await expect(scene.locator(".live-bop img")).toBeVisible();
  await page.getByRole("textbox", { name: "Ответ" }).fill("5");
  await page.getByRole("button", { name: "Проверить" }).click();
  await expect(scene).toHaveAttribute("data-bop-event", "repair");
  await expect(scene).toHaveAttribute("data-voice", /BOP-(14[678]|171)/);
});
