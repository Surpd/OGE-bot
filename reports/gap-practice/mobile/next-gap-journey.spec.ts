
import { expect, test, type TestInfo, type Page } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { makeLearner as learner, capture, clickSession, submit, advance } from "./gap-journey-fixture";
import type { Bootstrap } from "../src/next/api";
import type { ServerSolveSession } from "../src/next/server-solve";

const origin = process.env.EXAM_JOURNEY_LIVE_URL;
const captureDir = process.env.EXAM_JOURNEY_CAPTURE_DIR;
const quadratic = "Нулевое произведение и общий множитель";
const rhombus = "Углы ромба и их биссектрисы";
const trapezoid = "Основания и высота при угле 45°";
type QA = Awaited<ReturnType<typeof learner>>;

test.skip(!origin, "Требуется loopback-стенд с тестовыми генераторами.");
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, actionTimeout: 10000 });
test.setTimeout(110000);

async function finishReport(info: TestInfo, name: string, value: unknown) {
  if (!captureDir) return;
  await mkdir(captureDir, { recursive: true });
  await writeFile(join(captureDir, info.project.name + "-" + name + ".json"),
    JSON.stringify(value, null, 2) + "\n", "utf-8");
}

async function startFromPractice(page: Page, number: number, titles: string[] | null, size: number) {
  await page.getByRole("button", { name: "Практика", exact: true }).click();
  const node = page.locator("#practice-node-" + number + " .pp-node");
  await node.scrollIntoViewIfNeeded();
  await node.click();
  const picker = page.getByRole("dialog");
  if (titles) {
    await picker.getByRole("button", { name: /Настроить состав/ }).click();
    await picker.getByRole("button", { name: "Снять выбор" }).click();
    for (const title of titles) {
      await picker.locator(".pp-family").filter({ hasText: title }).click();
    }
    await expect(picker.getByRole("checkbox", { checked: true })).toHaveCount(titles.length);
  } else {
    await picker.getByRole("button", { name: /Весь номер/ }).click();
  }
  await picker.getByRole("group", { name: "Количество заданий" })
    .getByRole("button", { name: String(size), exact: true }).click();
  return clickSession(page, picker.getByRole("button", { name: "Начать", exact: true }), "/sessions");
}

async function checkImage(page: Page) {
  const img = page.locator(".ln-material-preview img").first();
  await expect(img).toBeVisible();
  expect(await img.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth > 200)).toBe(true);
  await img.evaluate((element) => element.scrollIntoView({ block: "center" }));
  expect(await page.locator("main").evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
}

async function submitForItem(page: Page, item: NonNullable<ServerSolveSession["item"]>, answer: string) {
  // Multi-select №19 stores a code but presents numbered checkboxes.
  if (item.input === "choice" || (item.multiple && item.answer_options)) {
    const choices = page.locator("label.ln-choice-label");
    for (const digit of answer) {
      await choices.filter({ has: page.locator('input[value="' + digit + '"]') }).click();
    }
  } else if (item.input === "matching") {
    for (const [index, digit] of Array.from(answer).entries()) {
      await page.getByRole("combobox").nth(index).selectOption(digit);
    }
  } else {
    return submit(page, answer);
  }
  return (await clickSession(
    page, page.getByRole("button", { name: "Проверить", exact: true }), "/answer",
  )).session;
}

async function takePractice(qa: QA, session: ServerSolveSession, info: TestInfo, label: string,
    opts: { demonstrate?: boolean; images?: boolean; seenBefore?: Set<string> } = {}) {
  const rows: { family: string; number: number; prompt: string; answer: string }[] = [];
  const fingerprints = new Set<string>();
  const captured = new Set<string>();
  for (let index = 0; index < session.count; index++) {
    const item = session.item!;
    expect(item.id).toBeTruthy();
    await expect(qa.page.locator(".ln-problem h1")).toHaveText(item.title);
    const value = await qa.answerFor(session);
    expect(fingerprints.has(value.fingerprint)).toBe(false);
    expect(opts.seenBefore?.has(value.fingerprint) ?? false).toBe(false);
    fingerprints.add(value.fingerprint);
    rows.push({ family: item.family_id, number: item.number, prompt: item.prompt, answer: value.answer });

    const diagramKey = item.family_id === "OGE17-T03"
      ? item.family_id + (item.prompt.includes("BAD") ? "-base" : "-diagonal") : item.family_id;
    if (opts.images && item.materials.length && !item.context && item.input !== "choice" && !captured.has(diagramKey)) {
      await checkImage(qa.page);
      await capture(qa.page, info, label + "-" + diagramKey);
      captured.add(diagramKey);
    }
    if (item.family_id === "OGE09-K1" && !captured.has("K1")) {
      await capture(qa.page, info, label + "-K1");
      captured.add("K1");
    }

    if (opts.demonstrate && index === 1) {
      const wrong = value.answer === "0" ? "1" : "0";
      const attempt = await submitForItem(qa.page, item, wrong);
      expect(attempt.item).toMatchObject({ outcome: "issued", attempts: 1 });
      await expect(qa.page.locator(".ln-feedback")).toHaveText("Пока неверно. Осталась одна попытка.");
      await capture(qa.page, info, label + "-error");
    }
    if (opts.demonstrate && index === 2) {
      const { session: hinted } = await clickSession(
        qa.page, qa.page.getByRole("button", { name: "Подсказка", exact: true }), "/hint",
      );
      expect(hinted.item).toMatchObject({ attempts: 0, hints_used: 1 });
      await expect(qa.page.locator(".ln-hint")).toBeVisible();
      await capture(qa.page, info, label + "-hint");
    }
    const answered = await submitForItem(qa.page, item, value.answer);
    expect(answered.item?.outcome).toBe("solved");
    session = await advance(qa.page);
  }
  expect(session.status).toBe("completed");
  expect(session.result).toMatchObject({ correct: rows.length, total: rows.length });
  expect(session.result?.exam_outcomes?.map((row) => row.number)).toEqual(rows.map((r) => r.number));
  await expect(qa.page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  await expect(qa.page.getByRole("heading", { name: "Как засчиталась работа" })).toBeVisible();
  await capture(qa.page, info, label + "-result");
  return { session, rows, fingerprints };
}

function summarize(session: ServerSolveSession) {
  return {
    result: session.result && {
      correct: session.result.correct, total: session.result.total,
      independent: session.result.independent, xp: session.result.xp,
      award_ids: session.result.award_ids, next: session.result.exam_next,
      outcomes: session.result.exam_outcomes?.map(({ number, title, credited, reason }) =>
        ({ number, title, credited, reason })),
    },
  };
}

test("№9 один тип, ошибка, подсказка, журнал и следующий шаг", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const initial = await qa.get<Bootstrap>("/bootstrap");
  expect(initial.progress.history).toEqual([]);
  await qa.open("home");
  await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible();
  await capture(page, info, "01-home");
  const started = await startFromPractice(page, 9, [quadratic], 5);
  expect(started.input).toMatchObject({
    number: 9, count: 5, type_ids: ["oge09_type_quadratic_product"],
  });
  const practice = await takePractice(qa, started.session, info, "01-equations", { demonstrate: true });
  expect(new Set(practice.rows.map(({ family }) => family))).toEqual(new Set(["OGE09-K1", "OGE09-K5"]));
  expect(practice.session.result?.exam_outcomes?.map(({ reason }) => reason))
    .toEqual(["correct", "corrected", "helped", "correct", "correct"]);
  const after = await qa.get<Bootstrap>("/bootstrap");
  expect(after.progress.history_total).toBe(5);
  const target = practice.session.result?.exam_next;
  expect(target?.number).toBe(9);

  await page.getByRole("link", { name: "Прогресс по №9" }).click();
  await expect(page.getByRole("heading", { name: /^№9/ })).toBeVisible();
  const type = page.getByRole("listitem").filter({ hasText: quadratic });
  await expect(type).toBeVisible();
  await type.evaluate((row) => row.scrollIntoView({ block: "center" }));
  await capture(page, info, "01-progress");
  await page.goBack();

  const journal = page.getByRole("link", { name: "История заданий" });
  await journal.click();
  const corrected = page.getByRole("listitem").filter({ hasText: /со второй попытки/i })
    .getByRole("button", { name: /^Открыть №9/ });
  await corrected.click();
  const detail = page.getByRole("dialog");
  await expect(detail.getByText("Ошибка исправлена", { exact: true })).toBeVisible();
  await capture(page, info, "01-journal");
  const archive = detail.getByRole("link", { name: "Итог тренировки" });
  await archive.click();
  await expect(page).toHaveURL(new RegExp("session=" + practice.session.id));
  const next = await clickSession(page, page.getByRole("button", { name: "Следующая задача", exact: true }), "/sessions");
  expect(next.session.item?.number).toBe(9);
  expect(target?.focus).toContain(next.session.item?.family_id);
  expect(practice.fingerprints.has((await qa.answerFor(next.session)).fingerprint)).toBe(false);
  await capture(page, info, "01-next");
  await finishReport(info, "01-equations", {
    ...summarize(practice.session), rows: practice.rows,
    type_before: initial.progress.exam!.types.oge09_type_quadratic_product,
    type_after: after.progress.exam!.types.oge09_type_quadratic_product,
    history: after.progress.history_total, xp: after.arena.xp,
    next_family: next.session.item?.family_id,
  });
});

test("№17 два типа, диаграммы и персональная выдача", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  await qa.open("home");
  await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible();
  await page.setViewportSize({ width: 346, height: 750 });
  const started = await startFromPractice(page, 17, [rhombus, trapezoid], 10);
  expect(started.input).toMatchObject({ number: 17, count: 10 });
  expect(new Set(started.input.type_ids)).toEqual(new Set([
    "oge17_type_rhombus_angles", "oge17_type_trapezoid_45",
  ]));
  const practice = await takePractice(qa, started.session, info, "02-pair", { images: true });
  const familyCounts: Record<string, number> = {};
  for (const { family } of practice.rows) familyCounts[family] = (familyCounts[family] ?? 0) + 1;
  expect(familyCounts["OGE17-T03"]).toBe(5);
  expect((familyCounts["OGE17-R05"] ?? 0) + (familyCounts["OGE17-R06"] ?? 0)).toBeGreaterThan(0);

  const after = await qa.get<Bootstrap>("/bootstrap");
  expect(after.progress.history_total).toBe(10);
  // Prepare one recognizable mistake in a third geometry family for personal practice.
  const geometry = await qa.post("/sessions", { mode: "custom", number: 17, family_ids: ["OGE17-P04"], count: 1 });
  const expected = await qa.answerFor(geometry);
  const geometryPath = "/sessions/" + geometry.id;
  const item_id = geometry.item!.id;
  await qa.post(geometryPath + "/answer", {
    item_id, answer: expected.answer === "0" ? "1" : "0", attempt: 0,
  });
  await qa.post(geometryPath + "/answer", { item_id, answer: expected.answer, attempt: 1 });
  await qa.post(geometryPath + "/next", { item_id });
  const personalBootstrap = await qa.get<Bootstrap>("/bootstrap");
  expect(personalBootstrap.personal_plan?.[0]).toMatchObject({ number: 17, family_id: "OGE17-P04" });
  await qa.open("home");
  await page.reload();
  await page.getByRole("button", { name: "Состав тренировки", exact: true }).click();
  const composition = page.getByRole("dialog");
  await expect(composition.getByRole("listitem").first()).toBeVisible();
  await capture(page, info, "02-personal-preview");
  const plan = personalBootstrap.personal_plan!;
  const startedPersonal = await clickSession(
    page, composition.getByRole("button", { name: /Начать тренировку/ }), "/sessions",
  );
  expect(startedPersonal.input).toMatchObject({ mode: "personal" });
  const personal = await takePractice(qa, startedPersonal.session, info, "02-personal", {
    seenBefore: new Set([...practice.fingerprints, expected.fingerprint]), images: true,
  });
  expect(personal.rows.map((r) => [r.number,r.family]))
    .toEqual(plan.slice(0,personal.rows.length).map((r) => [r.number,r.family_id]));
  await finishReport(info, "02-geometry", {
    ...summarize(practice.session), rows: practice.rows, family_counts: familyCounts,
    history: after.progress.history_total, xp: after.arena.xp,
    personal: { ...summarize(personal.session), rows: personal.rows },
  });
});

for (const number of [9, 17]) {
  test("весь №" + number + ", разные типы", async ({ page, request }, info) => {
    const qa = await learner(page, request);
    const before = await qa.get<Bootstrap>("/bootstrap");
    await qa.open("home");
    await expect(page.getByRole("heading", { name: "Сегодня" })).toBeVisible();
    const started = await startFromPractice(page, number, null, 10);
    expect(started.input).toMatchObject({ number, count: 10 });
    expect(started.input.type_ids ?? []).toHaveLength(before.progress.exam!.numbers[String(number)].total);
    const practice = await takePractice(qa, started.session, info, "03-all-" + number, { images: number === 17 });
    expect(practice.rows.every((r) => r.number === number)).toBe(true);
    const types = practice.session.result?.exam_outcomes?.map((r) => r.title) ?? [];
    expect(new Set(types).size).toBe(before.progress.exam!.numbers[String(number)].total < 10
      ? before.progress.exam!.numbers[String(number)].total : 10);
    const after = await qa.get<Bootstrap>("/bootstrap");
    expect(after.progress.history_total).toBe(10);
    await finishReport(info, "03-all-" + number, {
      ...summarize(practice.session), rows: practice.rows, types, history: after.progress.history_total, xp: after.arena.xp,
    });
  });
}

test("№1 и №3 по тарифному графику в двух самостоятельных тренировках", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const initial = await qa.get<Bootstrap>("/bootstrap");
  const tariff = initial.catalog.stories.find(({ id }) => id === "TARIFF")!;
  const reports = [];
  for (const [number, id] of [[1, "TARIFF-F02-MONTHS-GB"], [3, "TARIFF-F06-COUNT-ONE-LIMIT"]] as const) {
    const family = tariff.families.find((row) => row.id === id)!;
    expect(family).toBeTruthy();
    await qa.open("practice?node=TARIFF");
    const picker = page.getByRole("dialog", { name: /Тарифы/ });
    await picker.getByRole("button", { name: /Настроить состав/ }).click();
    const checked = picker.locator(".pp-family").filter({ has: page.getByRole("checkbox", { checked: true }) });
    while (await checked.count()) await checked.first().click();
    await picker.locator(".pp-family").filter({ hasText: family.title }).click();
    await picker.getByRole("group", { name: "Количество заданий" })
      .getByRole("button", { name: "1", exact: true }).click();
    const { session, input } = await clickSession(
      page, picker.getByRole("button", { name: "Начать", exact: true }), "/sessions",
    );
    expect(input).toMatchObject({ scenario_id: "TARIFF", family_ids: [family.id] });
    expect(session.item).toMatchObject({ number, family_id: family.id });
    await expect(page.getByText(/В отдельной приложенной таблице/)).toHaveCount(0);
    const tab = page.getByRole("tab", { name: /график/i });
    await tab.click();
    await checkImage(page);
    await capture(page, info, "04-tariff-" + number + "-chart");
    if (number === 1) {
      await page.getByRole("button", { name: /На весь экран.*График расходов/ }).click();
      const magnifier = page.getByRole("dialog", { name: "График расходов" });
      await expect(magnifier.getByRole("img", { name: "График расходов" })).toBeVisible();
      await magnifier.getByRole("button", { name: "Увеличить", exact: true }).click();
      await capture(page, info, "04-tariff-1-zoom");
      await magnifier.getByRole("button", { name: "Закрыть просмотр" }).click();
    }
    const result = await takePractice(qa, session, info, "04-tariff-" + number);
    expect(result.session.result?.exam_outcomes).toMatchObject([{ number, credited: true }]);
    reports.push({ ...summarize(result.session), rows: result.rows });
  }
  const after = await qa.get<Bootstrap>("/bootstrap");
  expect(after.progress.history_total).toBe(2);
  expect(after.progress.history.map(({ number }) => number).sort()).toEqual([1, 3]);
  await page.getByRole("link", { name: "История заданий" }).click();
  await expect(page.getByRole("heading", { name: "Журнал заданий" })).toBeVisible();
  await capture(page, info, "04-journal");
  await finishReport(info, "04-tariff", { results: reports, xp: after.arena.xp, history: after.progress.history_total });
});


test("две дробные постановки №9 открываются на телефоне с формулами и принимают ответ", async ({ page, request }, info) => {
  const qa = await learner(page, request);
  const reports = [];
  for (const family of ["OGE09-L5", "OGE09-L6"]) {
    const issued = await qa.post("/sessions", { mode: "custom", number: 9, family_ids: [family], count: 1 });
    expect(issued.item).toMatchObject({ number: 9, family_id: family });
    expect(issued.item?.display_prompt?.match(/\\frac/g)).toHaveLength(2);
    await qa.open("home");
    await page.reload();
    await page.getByRole("button", { name: "Продолжить", exact: true }).click();
    await expect(page.locator(".ln-prompt .katex .mfrac")).toHaveCount(2);
    await capture(page, info, "05-" + family);
    const practice = await takePractice(qa, issued, info, "05-" + family);
    expect(practice.session.result?.exam_outcomes).toMatchObject([{ number: 9, credited: true }]);
    reports.push({ ...summarize(practice.session), rows: practice.rows });
  }
  await finishReport(info, "05-fractions", reports);
});


for (const archivedWins of [2, 3]) {
  test("одна история до и после подключения, прежних самостоятельных " + archivedWins,
    async ({ page, request }, info) => {
      const baseline = process.env.GAP_BASELINE_URL;
      test.skip(!baseline, "Требуется исходный loopback-сервер на той же БД.");
      const qa = await learner(page, request);
      const oldSessions: ServerSolveSession[] = [];
      const key = "oge09_type_quadratic_product";
      for (let index = 0; index < archivedWins; index++) {
        const run = await qa.post("/sessions", { mode: "custom", number: 9, family_ids: ["OGE09-K5"], count: 1 }, baseline);
        const value = await qa.answerFor(run);
        const path = "/sessions/" + run.id;
        const submitted = await qa.post(path + "/answer", {
          item_id: run.item!.id, answer: value.answer, attempt: 0,
        }, baseline);
        expect(submitted.item).toMatchObject({ outcome: "solved" });
        oldSessions.push(await qa.post(path + "/next", { item_id: run.item!.id }, baseline));
      }

      const before = await qa.get<Bootstrap>("/bootstrap", baseline);
      const data = (boot: Bootstrap) => ({
        history: boot.progress.history.map(({ record_id, number, outcome }) => [record_id, number, outcome]),
        history_total: boot.progress.history_total,
        xp: boot.arena.xp,
        level: boot.arena.level,
        earnedAwards: boot.awards.filter((award) => award.earned).map((award) => award.id).sort(),
      });
      const stage = archivedWins === 3 ? "confirmed" : "practice";
      expect(before.progress.exam!.types[key]).toMatchObject({
        stage, practice: archivedWins, target: 3, window: 4, missing: [],
      });
      await qa.open("progress?node=9", baseline);
      const oldType = page.getByRole("listitem").filter({ hasText: "Уравнение в виде произведения" });
      await expect(oldType).toBeVisible();
      await oldType.evaluate((row) => row.scrollIntoView({ block: "center" }));
      await capture(page, info, "06-" + archivedWins + "-before");

      const after = await qa.get<Bootstrap>("/bootstrap");
      expect(data(after)).toEqual(data(before));
      expect(after.personal_plan?.[0]).toMatchObject({ number: 9, family_id: "OGE09-K1" });
      expect(after.progress.exam!.types[key]).toMatchObject({
        stage: "practice", practice: archivedWins, target: 4, window: 5,
        missing: ["Вынести x за скобки"], focus: ["OGE09-K1"],
      });
      expect(after.progress.exam!.numbers["9"].total).toBe(before.progress.exam!.numbers["9"].total);
      for (const old of oldSessions) {
        const saved = await qa.get<ServerSolveSession>("/sessions/" + old.id);
        expect(saved.status).toBe("completed");
        expect(saved.result).toMatchObject({
          correct: old.result!.correct, total: old.result!.total,
          independent: old.result!.independent, xp: old.result!.xp, award_ids: old.result!.award_ids,
        });
      }
      await qa.open("progress?node=9");
      const expanded = page.getByRole("listitem").filter({ hasText: quadratic });
      await expect(expanded).toContainText("Вынести x за скобки");
      await expanded.evaluate((row) => row.scrollIntoView({ block: "center" }));
      await capture(page, info, "06-" + archivedWins + "-after");
      const start = expanded.getByRole("button", { name: /Тренировать тип/ });
      const next = await clickSession(page, start, "/sessions");
      expect(next.session.item).toMatchObject({ family_id: "OGE09-K1", number: 9 });
      const result = await takePractice(qa, next.session, info, "06-" + archivedWins + "-check");
      const checked = await qa.get<Bootstrap>("/bootstrap");
      expect(checked.progress.exam!.types[key]).toMatchObject({
        stage, practice: archivedWins + 1, missing: [],
      });

      await finishReport(info, "06-" + archivedWins + "-history", {
        before: before.progress.exam!.types[key], after: after.progress.exam!.types[key],
        connected: checked.progress.exam!.types[key],
        old_confirmed_types: before.progress.exam!.numbers["9"].confirmed,
        new_confirmed_types: after.progress.exam!.numbers["9"].confirmed,
        unchanged: {
          old_sessions: oldSessions.length, history: after.progress.history_total,
          xp: after.arena.xp, earned_awards: data(after).earnedAwards,
        },
        check: { ...summarize(result.session), rows: result.rows },
      });
    });
}
