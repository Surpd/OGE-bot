import { expect, test, type APIRequestContext, type Locator, type Page, type TestInfo } from "@playwright/test";
import { execFile } from "node:child_process";
import { createHmac, randomInt, randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { promisify } from "node:util";
import type { Bootstrap } from "../src/next/api";
import type { ServerSolveSession } from "../src/next/server-solve";

const origin = process.env.EXAM_JOURNEY_LIVE_URL;
const base = origin + "/api/mini-app/v1";
const captureDir = process.env.EXAM_JOURNEY_CAPTURE_DIR;
const run = promisify(execFile);
const fraction = "Обратная величина суммы или разности дробей";
const product = "Произведение и частное дробей";
const legs = "Длины в треугольнике на диаметре";

test.skip(!origin, "Требуется loopback-стенд с полной базой задач и включённой методикой");
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, actionTimeout: 10000 });

type Case = Awaited<ReturnType<typeof learner>>;
type Answer = { answer: string; fingerprint: string };

async function learner(page: Page, request: APIRequestContext) {
  if (!origin || !["127.0.0.1", "localhost"].includes(new URL(origin).hostname)) {
    throw new Error("Требуется локальный стенд");
  }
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
    async open(hash: string) { await page.goto(origin + "/next.html?mode=server#" + hash); },
    async get<T>(path: string): Promise<T> {
      const response = await request.get(base + path, { headers });
      expect(response.status(), path).toBe(200);
      return response.json();
    },
    async post(path: string, data: object): Promise<ServerSolveSession> {
      const response = await request.post(base + path, {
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

async function capture(page: Page, info: TestInfo, name: string) {
  await expect(page.locator("main")).toHaveAttribute("aria-busy", "false");
  await expect(page.locator(".training-status:visible")).toHaveCount(0);
  if (!captureDir) return;
  await mkdir(captureDir, { recursive: true });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(captureDir, info.project.name + "-" + name + ".png"), animations: "disabled" });
}

async function clickSession(page: Page, button: Locator, path: string) {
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

async function startSelectedType(page: Page, title: string, size: number) {
  const picker = page.getByRole("dialog");
  await picker.getByRole("button", { name: /Настроить состав/ }).click();
  await picker.getByRole("button", { name: "Снять выбор" }).click();
  await picker.locator(".pp-family").filter({ hasText: title }).click();
  await expect(picker.getByRole("checkbox", { checked: true })).toHaveCount(1);
  await picker.getByRole("group", { name: "Количество заданий" })
    .getByRole("button", { name: String(size), exact: true }).click();
  return clickSession(page, picker.getByRole("button", { name: "Начать", exact: true }), "/sessions");
}

async function submit(page: Page, answer: string) {
  await page.getByRole("textbox", { name: "Ответ", exact: true }).fill(answer);
  return (await clickSession(page, page.getByRole("button", { name: "Проверить", exact: true }), "/answer")).session;
}

async function advance(page: Page) {
  const { session } = await clickSession(
    page, page.getByRole("button", { name: /^(Следующее задание|К результату)$/ }), "/next",
  );
  return session;
}

async function seedSingle(qa: Case, family: string, wrongFirst = false) {
  const number = Number(family.slice(3, 5));
  const started = await qa.post("/sessions", { mode: "custom", number, family_ids: [family], count: 1 });
  const item = started.item!;
  const value = await qa.answerFor(started);
  const path = "/sessions/" + started.id;
  if (wrongFirst) {
    const wrong = value.answer === "0" ? "1" : "0";
    await qa.post(path + "/answer", { item_id: item.id, answer: wrong, attempt: 0 });
  }
  await qa.post(path + "/answer", { item_id: item.id, answer: value.answer, attempt: Number(wrongFirst) });
  await qa.post("/sessions/" + started.id + "/next", { item_id: item.id });
  return value.fingerprint;
}

test("новичок проходит выбранный тип и видит вклад каждого исхода и старый итог", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const initial = await qa.get<Bootstrap>("/bootstrap");
  expect(Object.keys(initial.progress.exam!.numbers)).toHaveLength(19);
  expect(initial.progress.exam!.numbers["16"].total).toBe(21);
  expect(initial.catalog.stories.length).toBeGreaterThan(5);
  expect(initial.progress.history).toEqual([]);

  await qa.open("home");
  await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible();
  await capture(page, info, "01-new-home");
  await page.getByRole("button", { name: "Практика", exact: true }).click();
  const node = page.locator("#practice-node-6 .pp-node");
  await node.scrollIntoViewIfNeeded();
  await node.click();
  const started = await startSelectedType(page, fraction, 5);
  expect(started.input).toMatchObject({ number: 6, count: 5, type_ids: ["oge06_type_reciprocal"] });
  await expect(page.getByRole("heading", { name: fraction, exact: true })).toBeVisible();
  const first = started.session;
  const fingerprints = new Set<string>();
  const firstValue = await qa.answerFor(first);
  fingerprints.add(firstValue.fingerprint);
  await capture(page, info, "02-chosen-type");
  expect((await submit(page, firstValue.answer)).item?.outcome).toBe("solved");

  const second = await advance(page);
  const secondValue = await qa.answerFor(second);
  fingerprints.add(secondValue.fingerprint);
  const wrong = secondValue.answer === "0" ? "1" : "0";
  const failedTry = await submit(page, wrong);
  expect(failedTry.item).toMatchObject({ outcome: "issued", attempts: 1 });
  await expect(page.locator(".ln-feedback")).toHaveText("Пока неверно. Осталась одна попытка.");
  await capture(page, info, "03-first-error");

  await page.evaluate(() => window.dispatchEvent(new Event("test-telegram-back")));
  const returnedPicker = page.getByRole("dialog", { name: /^№6/ });
  await expect(returnedPicker).toBeVisible();
  await returnedPicker.getByRole("button", { name: "Закрыть", exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Основная навигация" })).toBeVisible();
  const saved = await qa.get<Bootstrap>("/bootstrap");
  expect(saved.active_session?.item).toMatchObject({ id: second.item!.id, attempts: 1 });
  await page.getByRole("button", { name: "Главная", exact: true }).click();
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  expect((await submit(page, secondValue.answer)).item).toMatchObject({ outcome: "solved", attempts: 2 });

  const third = await advance(page);
  const thirdValue = await qa.answerFor(third);
  fingerprints.add(thirdValue.fingerprint);
  const hint = await clickSession(page, page.getByRole("button", { name: "Подсказка", exact: true }), "/hint");
  expect(hint.session.item).toMatchObject({ attempts: 0, hints_used: 1 });
  await expect(page.locator(".ln-hint")).toBeVisible();
  await capture(page, info, "04-hint");
  expect((await submit(page, thirdValue.answer)).item?.outcome).toBe("solved");

  const fourth = await advance(page);
  fingerprints.add((await qa.answerFor(fourth)).fingerprint);
  await page.getByRole("button", { name: "Разбор", exact: true }).click();
  expect((await clickSession(page, page.getByRole("button", { name: "Открыть разбор" }), "/solution")).session.item?.outcome)
    .toBe("solution_viewed");

  const fifth = await advance(page);
  fingerprints.add((await qa.answerFor(fifth)).fingerprint);
  expect(fingerprints.size).toBe(5);
  expect((await clickSession(page, page.getByRole("button", { name: "Пропустить" }), "/skip")).session.item?.outcome)
    .toBe("skipped");

  const finished = await advance(page);
  expect(finished.result).toMatchObject({
    correct: 3, total: 5, independent: 1,
    exam_outcomes: [
      { reason: "correct", solved: true, credited: true },
      { reason: "corrected", solved: true, credited: false },
      { reason: "helped", solved: true, credited: false },
      { reason: "solution", solved: false, credited: false },
      { reason: "skipped", solved: false, credited: false },
    ].map((entry) => expect.objectContaining(entry)),
  });
  await expect(page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  const credit = page.getByRole("heading", { name: "Как засчиталась работа" });
  await expect(credit).toBeVisible();
  await capture(page, info, "05-result");
  const progress = page.getByRole("link", { name: "Прогресс по №6" });
  await progress.click();
  await expect(page.getByRole("heading", { name: /^№6/ })).toBeVisible();
  const startedType = page.getByRole("listitem").filter({ hasText: fraction });
  await expect(startedType).toContainText("Зачтено 1 · цель 3 из последних 4");
  await startedType.evaluate((row) => row.scrollIntoView({ block: "center" }));
  await capture(page, info, "05a-partial-progress");
  await page.goBack();
  await expect(credit).toBeVisible();
  const journal = page.getByRole("link", { name: "История заданий" });
  await journal.click();
  await expect(page.getByRole("heading", { name: "Журнал заданий" })).toBeVisible();
  const corrected = page.getByRole("listitem").filter({ hasText: /со второй попытки/i })
    .getByRole("button", { name: /^Открыть №6/ });
  await corrected.click();
  const detail = page.getByRole("dialog");
  await expect(detail.getByText("Ошибка исправлена", { exact: true })).toBeVisible();
  await capture(page, info, "06-journal-correction");
  const attempts = detail.getByRole("heading", { name: "Твои ответы" });
  await attempts.evaluate((heading) => heading.scrollIntoView({ block: "center" }));
  await expect(attempts).toBeInViewport({ ratio: 1 });
  await expect(detail.getByText(wrong + " · неверно", { exact: true })).toBeVisible();
  const archive = detail.getByRole("link", { name: "Итог тренировки" });
  await archive.evaluate((link) => link.scrollIntoView({ block: "center" }));
  await archive.click();
  await expect(page).toHaveURL(new RegExp("session=" + finished.id));
  await expect(page.getByText("Как засчиталась работа", { exact: true })).toBeVisible();

  await journal.click();
  await corrected.click();
  const replay = detail.getByRole("button", { name: "Повторить это условие" });
  await expect(replay).toBeInViewport({ ratio: 1 });
  const repeated = await clickSession(page, replay, "/sessions");
  expect(repeated.input).toMatchObject({ mode: "mistakes" });
  const copy = await qa.answerFor(repeated.session);
  expect(copy.fingerprint).toBe(secondValue.fingerprint);
  await submit(page, copy.answer);
  expect((await advance(page)).result).toMatchObject({
    correct: 1, total: 1, xp: 0,
    exam_outcomes: [expect.objectContaining({ reason: "repeat", solved: true, credited: false })],
  });
  await expect(page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  await capture(page, info, "07-repeat");
  const after = await qa.get<Bootstrap>("/bootstrap");
  expect(after.progress.exam?.types.oge06_type_reciprocal.practice).toBe(1);
  expect(after.progress.history_total).toBe(6);
  await page.getByRole("button", { name: "Главная", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible();
  await capture(page, info, "08-home-after");
  await page.setViewportSize({ width: 346, height: 750 });
  const study = page.getByRole("button", { name: /Учебный прогресс/ });
  await expect(study).toContainText(fraction);
  expect(await page.locator("main").evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(346);
  await capture(page, info, "08b-home-small");
  await page.setViewportSize({ width: 390, height: 844 });

  await page.getByRole("button", { name: "Состав тренировки", exact: true }).click();
  const composition = page.getByRole("dialog");
  const planned = after.personal_plan!.map(({ family_id }) => family_id);
  await expect(composition.getByRole("listitem").first()).toContainText(/самостоятельно|ошибки/iu);
  await capture(page, info, "08a-personal-preview");
  const startedPersonal = await clickSession(page, composition.getByRole("button", { name: /Начать тренировку/ }), "/sessions");
  expect(startedPersonal.input).toMatchObject({ mode: "personal" });
  let personal = startedPersonal.session;
  const used = new Set<string>();
  for (const [index, family] of planned.slice(0, personal.count).entries()) {
    expect(personal.item?.family_id).toBe(family);
    const value = await qa.answerFor(personal);
    expect(used.has(value.fingerprint) || fingerprints.has(value.fingerprint)).toBe(false);
    used.add(value.fingerprint);
    if (index === 0) {
      await submit(page, value.answer);
    } else {
      await clickSession(page, page.getByRole("button", { name: "Пропустить" }), "/skip");
    }
    personal = await advance(page);
  }
  expect(personal.result?.correct).toBe(1);
});

test("старый итог сохраняет результат занятия, а следующий шаг учитывает новые решения", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const family = "OGE06-F003-UNIT-SUM";
  const key = "oge06_type_reciprocal";
  const first = await qa.post("/sessions", { mode: "custom", number: 6, family_ids: [family], count: 1 });
  const value = await qa.answerFor(first);
  const path = "/sessions/" + first.id;
  await qa.post(path + "/answer", { item_id: first.item!.id, answer: value.answer, attempt: 0 });
  const completed = await qa.post(path + "/next", { item_id: first.item!.id });
  expect(completed.result?.exam_changes?.[0]?.after).toMatchObject({ stage: "practice", practice: 1 });

  const second = await seedSingle(qa, family);
  expect(second).not.toBe(value.fingerprint);
  expect((await qa.get<Bootstrap>("/bootstrap")).progress.exam?.types[key])
    .toMatchObject({ stage: "practice", practice: 2 });

  await qa.open("result?session=" + completed.id);
  await expect(page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  const recommendation = page.locator(".ln-exam-next");
  await expect(recommendation).toContainText("Зачтено 2 · цель 3 из последних 4");
  await page.getByText("Изменения по типам", { exact: true }).click();
  const historic = page.getByRole("list", { name: "Изменения по типам ОГЭ" });
  await expect(historic).toContainText("Зачтено 1 · цель 3 из последних 4");
  await capture(page, info, "16-archive-current-next");

  const third = await seedSingle(qa, family);
  expect(new Set([value.fingerprint, second, third]).size).toBe(3);
  expect((await qa.get<Bootstrap>("/bootstrap")).progress.exam?.types[key])
    .toMatchObject({ stage: "confirmed", practice: 3 });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Следующая задача" })).toHaveCount(0);
  await page.getByText("Изменения по типам", { exact: true }).click();
  await expect(historic).toContainText("Зачтено 1 · цель 3 из последних 4");
  expect((await qa.get<ServerSolveSession>(path)).result).toEqual(completed.result);
});

test("достигнут порог умножения, подсказанное действие закрывает деление", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const fingerprints = new Set<string>();
  fingerprints.add(await seedSingle(qa, "OGE06-F002-MUL"));
  expect((await qa.get<Bootstrap>("/bootstrap")).progress.exam?.types.oge06_type_multiply_divide)
    .toMatchObject({ practice: 1, missing: ["Деление"] });
  for (let n = 0; n < 3; n += 1) fingerprints.add(await seedSingle(qa, "OGE06-F002-MUL"));
  expect(fingerprints.size).toBe(4);
  const before = await qa.get<Bootstrap>("/bootstrap");
  expect(before.progress.exam?.types.oge06_type_multiply_divide).toMatchObject({
    stage: "practice", practice: 4, target: 4, missing: ["Деление"],
  });
  expect(before.personal_plan?.[0]?.family_id).toBe("OGE06-F002-DIV");

  await qa.open("progress?node=6");
  const row = page.getByRole("listitem").filter({ hasText: product });
  await expect(row.getByText(/делени/iu)).toBeVisible();
  const launch = row.getByRole("button", { name: /Тренировать тип/ });
  await launch.evaluate((button) => button.scrollIntoView({ block: "center" }));
  await capture(page, info, "09-missing-division");
  const { session: division, input } = await clickSession(page, launch, "/sessions");
  expect(input).toMatchObject({ number: 6, family_ids: ["OGE06-F002-DIV"] });
  expect(division.item?.family_id).toBe("OGE06-F002-DIV");
  expect((await submit(page, (await qa.answerFor(division)).answer)).item?.outcome).toBe("solved");
  const result = await advance(page);
  expect(result.result?.exam_changes?.[0]?.after.stage).toBe("confirmed");
  await expect(page.getByText(/закреплено типов — 1/iu)).toBeVisible();
  await expect(page.getByRole("region", { name: "Как засчиталась работа" })).toContainText(product);
  await capture(page, info, "10-division-result");
  const after = await qa.get<Bootstrap>("/bootstrap");
  expect(after.progress.exam?.types.oge06_type_multiply_divide).toMatchObject({
    stage: "confirmed", practice: 4, missing: [],
  });
  expect(after.progress.exam?.numbers["6"]).toMatchObject({ confirmed: 1, stage: "practice" });
  expect(after.arena.xp).toBeGreaterThanOrEqual(before.arena.xp);
  await page.getByRole("button", { name: "Главная", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Учебный прогресс.*№6/ })).toBeVisible();
  await capture(page, info, "10a-first-confirmed-type");
  await page.getByRole("button", { name: "Практика", exact: true }).click();
  const node = page.locator("#practice-node-6 .pp-node");
  await expect(node.getByRole("img", { name: "1 из 8 типов" })).toBeVisible();
  await node.click();
  await page.getByRole("dialog").getByRole("button", { name: "Прогресс" }).click();
  await page.getByRole("link", { name: "История заданий" }).click();
  await expect(page.getByText("Показано 5 из 5")).toBeVisible();
  await qa.open("result?session=" + result.id);
  const next = await clickSession(page, page.getByRole("button", { name: "Следующая задача" }), "/sessions");
  expect(next.input).toMatchObject({ number: 6, family_ids: result.result?.exam_next?.focus });
  expect(next.session.item?.family_id).not.toBe("OGE06-F002-DIV");
});

test("длинный №16 сохраняет выбор, показывает частичный успех и предлагает повтор через перерыв", async ({ page, request }, info) => {
  await page.setViewportSize({ width: 346, height: 750 });
  const qa = await learner(page, request);
  await qa.open("practice?node=16");
  const started = await startSelectedType(page, legs, 3);
  expect(started.input).toMatchObject({ number: 16, count: 3, type_ids: ["oge16_type_legs"] });
  let active = started.session;
  const questions = new Set<string>();
  for (let position = 1; position <= 3; position += 1) {
    expect(active.item?.family_id).toBe("OGE16-A06");
    const value = await qa.answerFor(active);
    questions.add(value.fingerprint);
    if (position === 2) {
      await page.reload();
      expect((await qa.get<Bootstrap>("/bootstrap")).active_session?.item?.id).toBe(active.item!.id);
    }
    await submit(page, value.answer);
    active = await advance(page);
  }
  expect(questions.size).toBe(3);
  expect(active.result).toMatchObject({ correct: 3, independent: 3, total: 3 });
  const fresh = await qa.get<Bootstrap>("/bootstrap");
  expect(fresh.progress.exam?.numbers["16"]).toMatchObject({ stage: "practice", total: 21, confirmed: 1 });
  expect(fresh.progress.exam?.types.oge16_type_legs).toMatchObject({ stage: "confirmed", review_due: false });

  await page.getByRole("button", { name: "К практике", exact: true }).click();
  const selectedNode = page.locator("#practice-node-16 .pp-node");
  await selectedNode.scrollIntoViewIfNeeded();
  await selectedNode.click();
  const savedPicker = page.getByRole("dialog", { name: /^№16/ });
  await savedPicker.getByRole("button", { name: /Настроить состав/ }).click();
  await expect(savedPicker.getByRole("checkbox", { checked: true })).toHaveCount(1);
  await expect(savedPicker.getByRole("checkbox", { name: new RegExp(legs) })).toBeChecked();
  await expect(savedPicker.getByRole("group", { name: "Количество заданий" })
    .getByRole("button", { name: "3", exact: true })).toHaveAttribute("aria-pressed", "true");
  await savedPicker.getByRole("button", { name: "Прогресс", exact: true }).click();
  await expect(page.locator("#lp-types-title")).toHaveText(/^№16/);
  await expect(page.locator(".lp-exam-types > li")).toHaveCount(21);
  await capture(page, info, "11-circle-overview-small");
  const long = page.getByText("Окружность около равностороннего треугольника", { exact: true });
  await long.locator("xpath=ancestor::details[1]").locator(":scope > summary").click();
  await long.evaluate((title) => title.scrollIntoView({ block: "center" }));
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(346);
  await capture(page, info, "12-circle-scroll-small");

  await qa.ageHistory();
  await page.reload();
  const returning = await qa.get<Bootstrap>("/bootstrap");
  expect(returning.progress.exam?.types.oge16_type_legs).toMatchObject({ stage: "confirmed", review_due: true });
  expect(returning.progress.exam?.numbers["16"].confirmed).toBe(1);
  const confirmedType = page.getByRole("listitem").filter({ hasText: legs });
  await expect(confirmedType.getByText("Повтори после перерыва", { exact: true })).toBeVisible();
  const review = confirmedType.getByRole("button", { name: /Повторить тип/ });
  await review.evaluate((button) => button.scrollIntoView({ block: "center" }));
  await capture(page, info, "13-review-after-break-small");
  const round = await clickSession(page, review, "/sessions");
  expect(round.input).toMatchObject({ number: 16, family_ids: ["OGE16-A06"] });
  const value = await qa.answerFor(round.session);
  expect(questions.has(value.fingerprint)).toBe(false);
  await submit(page, value.answer);
  expect((await advance(page)).result).toMatchObject({
    exam_outcomes: [expect.objectContaining({ reason: "review", solved: true, credited: true })],
  });
  await expect(page.getByText("Повторено самостоятельно — 1", { exact: true })).toBeVisible();
  await capture(page, info, "14-review-result-small");
  expect((await qa.get<Bootstrap>("/bootstrap")).progress.exam?.types.oge16_type_legs)
    .toMatchObject({ stage: "confirmed", review_due: false });

  await seedSingle(qa, "OGE16-B03");
  await seedSingle(qa, "OGE16-C03", true);
  const mixed = await qa.get<Bootstrap>("/bootstrap");
  expect(mixed.progress.exam?.numbers["16"]).toMatchObject({ total: 21, confirmed: 1 });
  expect(mixed.progress.exam?.types.oge16_type_chord).toMatchObject({ stage: "practice", practice: 1 });
  expect(mixed.progress.exam?.types.oge16_type_inarea).toMatchObject({ stage: "check", practice: 0 });
  await qa.open("home");
  await expect(page.getByRole("button", { name: /Учебный прогресс.*№16/ })).toContainText(/1\s*\/\s*21/);
  await page.getByRole("button", { name: "Практика", exact: true }).click();
  const node = page.locator("#practice-node-16 .pp-node");
  await expect(node.getByRole("img", { name: "1 из 21 типа" })).toBeVisible();
  await node.click();
  await page.getByRole("dialog").getByRole("button", { name: "Прогресс" }).click();
  await page.getByRole("link", { name: "История заданий" }).click();
  await expect(page.getByText("Показано 6 из 6")).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: /со второй попытки/iu })).toContainText("Площадь по радиусу и полупериметру");
});

test("задачу №3 и результаты письменной части и пробников можно найти из прогресса", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const bootstrap = await qa.get<Bootstrap>("/bootstrap");
  const stove = bootstrap.catalog.stories.find(({ id }) => id === "STOVE");
  const floor = stove!.families.find(({ id }) => id === "STOVE-F04-FLOOR-AREA")!;
  await qa.open("progress?node=3");
  await expect(page.getByRole("heading", { name: /^№3/ })).toBeVisible();
  const start = page.getByRole("button", { name: `Тренировать тип «${floor.title}»` });
  const { session, input } = await clickSession(page, start, "/sessions");
  expect(input).toMatchObject({ number: 3, family_ids: [floor.id], scenario_id: "STOVE" });
  const value = await qa.answerFor(session);
  expect((await submit(page, value.answer)).item?.outcome).toBe("solved");
  const result = await advance(page);
  expect(result.result?.exam_outcomes).toMatchObject([{ number: 3, credited: true }]);

  await page.getByRole("link", { name: "Прогресс по №3" }).click();
  await page.getByRole("link", { name: "История заданий" }).click();
  await expect(page.getByText("Показано 1 из 1")).toBeVisible();
  await expect(page.getByRole("button", { name: /^Открыть №3/ })).toBeVisible();
  await page.getByRole("button", { name: "Письменная", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Письменная часть · №20–25" })).toBeVisible();
  await page.getByRole("button", { name: "Пробники", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Пробники", exact: true })).toBeVisible();
  await expect(page.getByText("Завершённых пробников пока нет.")).toBeVisible();
  await expect(page.getByRole("link", { name: "К пробникам" })).toHaveAttribute("href", "#exam");

  let exam = await qa.post("/sessions", { mode: "exam", scenario_id: "STOVE" });
  expect(exam.count).toBe(19);
  const first = await qa.answerFor(exam);
  const path = "/sessions/" + exam.id;
  await qa.post(path + "/answer", { item_id: exam.item!.id, answer: first.answer, attempt: 0 });
  exam = await qa.post(path + "/next", { item_id: exam.item!.id });
  while (exam.status === "active") {
    await qa.post(path + "/skip", { item_id: exam.item!.id });
    exam = await qa.post(path + "/next", { item_id: exam.item!.id });
  }
  expect(exam.result).toMatchObject({ exam_score: 1, exam_max: 19 });
  await page.reload();
  await expect(page.getByText("1/19 баллов")).toBeVisible();
  await capture(page, info, "15-exam-archive");
  await page.getByRole("link", { name: "Итог пробника" }).click();
  await expect(page.getByRole("heading", { name: "Пробник завершён" })).toBeVisible();
});
