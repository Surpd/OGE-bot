import { expect, test, type Page, type TestInfo } from "@playwright/test";
import { join } from "node:path";
import type { Bootstrap } from "../src/next/api";
import type { ExamGroup, ExamType } from "../src/next/exam-progress";
import type { ServerSolveSession } from "../src/next/server-solve";

const fractions = "oge06_type_add_subtract";
const products = "oge06_type_multiply_divide";
const reciprocal = "oge06_type_reciprocal";
const topic = "oge06_topic_fractions";
const scenarioType = "TYRES-TABLE-EXTREME";
const unchecked: ExamType = { stage: "unchecked", practice: 0, target: 3, window: 4, missing: [], review_due: false };
const paired: ExamType = { ...unchecked, stage: "confirmed", practice: 4, target: 4, window: 5 };
const gap: ExamType = { ...unchecked, stage: "gap", practice: 1 };
const needsDivision: ExamType = {
  ...paired, stage: "practice", missing: ["Деление"], focus: ["OGE06-F002-DIV"], next: "Осталось проверить · Деление",
};
const mixedProgress: ExamGroup = { stage: "gap", confirmed: 1, total: 3 };
const statements = [
  ["all", "Все темы", "MIXED"], ["triangles", "Треугольники", "TRIANGLES"],
  ["quadrilaterals", "Четырёхугольники", "QUADRILATERALS"], ["circles", "Окружности", "CIRCLES"],
  ["lines", "Прямые и углы", "LINES-ANGLES"], ["areas", "Площади и метрические свойства", "AREAS-METRICS"],
].map(([key, title, family]) => ({ id: `oge19_type_${key}`, title, family_ids: [`OGE19-${family}`] }));
const numberGroups: Record<string, ExamGroup> = Object.fromEntries(Array.from({ length: 19 }, (_, index) => [
  String(index + 1), { stage: "unchecked", confirmed: 0, total: 1 },
]));
const fixture: Bootstrap = {
  personal_plan: [{ family_id: "OGE06-F002-DIV", number: 6, title: "Произведение и частное дробей", reason: "Осталось проверить · Деление" }],
  awards: [], preferences: { alias: "", avatar: "avatar", motion: false, favorites: [] },
  catalog: {
    stories: [{ id: "TYRES", title: "Шины", families: [{ id: scenarioType, title: "Чтение таблицы размеров шин", number: 1, available: true }] }],
    numbers: [
      { number: 6, title: "Вычисления", families: [], topics: [{
        id: topic, title: "Обыкновенные дроби",
        skills: [{ id: "oge06_fraction_operations", title: "Действия с дробями", family_ids: ["OGE06-F003-UNIT-SUM"] }],
        types: [
          { id: fractions, title: "Сумма и разность дробей", family_ids: ["OGE06-F001-ADD", "OGE06-F001-SUB"] },
          { id: products, title: "Произведение и частное дробей", family_ids: ["OGE06-F002-MUL", "OGE06-F002-DIV"] },
          { id: reciprocal, title: "Обратная величина суммы или разности дробей", family_ids: ["OGE06-F003-UNIT-SUM"] },
        ],
      }] },
      { number: 7, title: "Числа и координатная прямая", families: [], topics: [{
        id: "oge07_topic_roots", title: "Квадратные корни", skills: [],
        types: [{ id: "oge07_type_root_bounds", title: "Квадратные корни в промежутках", family_ids: ["OGE07-C02", "OGE07-C03"] }],
      }] },
      { number: 19, title: "Геометрические утверждения", families: [], topics: [{
        id: "oge19_geometry_statements", title: "Геометрические утверждения", skills: [], types: statements,
      }] },
    ],
  },
  progress: {
    families: {}, history: [], errors: [],
    skills: { oge06_fraction_operations: { stage: "confirmed", attempts: 9, practice: 3, target: 3 } },
    exam: {
      numbers: { ...numberGroups, 1: { stage: "practice", confirmed: 0, total: 1 }, 6: mixedProgress,
        7: { stage: "confirmed", confirmed: 1, total: 1 }, 19: { stage: "confirmed", confirmed: 5, total: 5 } },
      topics: { [topic]: mixedProgress, oge07_topic_roots: { stage: "confirmed", confirmed: 1, total: 1 },
        oge19_geometry_statements: { stage: "confirmed", confirmed: 5, total: 5 } },
      types: { [fractions]: paired, [products]: needsDivision, [reciprocal]: gap, oge07_type_root_bounds: paired,
        [scenarioType]: { ...unchecked, stage: "practice", practice: 1 },
        ...Object.fromEntries(statements.slice(1).map(({ id }) => [id, { ...paired, practice: 5, target: 5, window: 6 }])),
      },
    },
  },
  arena: {
    day: "2026-12-01", xp: 190, streak: 3,
    daily_goal: { progress: 0, target: 3 }, daily_challenges: [], weekly_challenges: [],
    daily_challenge: { played: false, correct: null },
    league: { opted_in: false, participants: 0, rank: null, xp: 0, ends_on: "2026-12-06", entries: [] },
    season: { id: "2026-Q4", progress: 0, target: 500, ends_on: "2027-01-01" },
    territories: [{ id: "algebra", confirmed: 15, target: 30, earned: false }],
  },
  active_session: null,
  capabilities: { written: false, exam_max: 19 },
};

test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: fixture }));
});

async function capture(page: Page, info: TestInfo, name: string) {
  const dir = process.env.EXAM_PROGRESS_CAPTURE_DIR;
  if (!dir) return;
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(dir, `${info.project.name}-${name}.png`), animations: "disabled",
    fullPage: name === "13-expanded-type-dark-large-text" });
}

test("the home shows a near goal while the profile shows all OGE numbers", async ({ page }, info) => {
  await page.goto("/next.html?mode=server#home");
  const tile = page.getByRole("button", { name: /Учебный прогресс.*№6 · типов закреплено/ });
  await expect(tile).toContainText(/1\s*\/\s*3/, { timeout: 25_000 });
  await expect(tile).toContainText("Произведение и частное дробей · Зачтено 4 · цель 4 из 5");
  await expect(page.getByText("· задания с ответом", { exact: true })).toBeVisible();
  await tile.scrollIntoViewIfNeeded();
  await capture(page, info, "01-home");
  await tile.click();
  await expect(page).toHaveURL(/#progress\?node=6$/);
  await page.getByRole("button", { name: "Все номера" }).click();
  const summary = page.getByRole("progressbar", { name: "Закреплено номеров ОГЭ" });
  await expect(summary).toHaveAttribute("value", "2");
  await expect(summary).toHaveAttribute("max", "19");
  await expect(page.getByRole("heading", { name: "Первая часть · №1–19" })).toBeVisible();
  await expect(page.getByText("Закреплено типов", { exact: true })).toBeVisible();
  await expect(page.getByText("Как засчитываются задачи")).toBeVisible();
  await page.getByText("Как засчитываются задачи").click();
  await expect(page.getByText(/После полного круга и перерыва не меньше 24 часов.*без XP/)).toBeVisible();
  await page.getByText("Как засчитываются задачи").click();
  await page.getByRole("button", { name: "Письменная" }).click();
  await expect(page.getByRole("heading", { name: "Письменная часть · №20–25" })).toBeVisible();
  await page.getByRole("button", { name: "Пробники", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Пробники", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Номера", exact: true }).click();
  await capture(page, info, "02-overview");
  await page.getByRole("button", { name: "Профиль", exact: true }).click();
  const link = page.getByRole("link", { name: /Учебный прогресс.*Закреплено 2 из 19 номеров ОГЭ/ });
  await expect(link).toBeVisible();
  await capture(page, info, "03-profile");
  await link.click();
  await expect(summary).toBeVisible();
  await page.goto("/next.html?mode=server&home=legacy#home");
  await expect(page.getByRole("link", { name: /№6 · закреплено 1 из 3 типов/ })).toBeVisible({ timeout: 25_000 });
});

test("new types stay concise while their conditions are available before practice", async ({ page }, info) => {
  const exam = fixture.progress.exam!;
  const freshProducts = { ...needsDivision, stage: "unchecked", practice: 0,
    missing: ["Умножение", "Деление"], next: "Попробуй новую задачу самостоятельно" };
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...fixture, progress: { ...fixture.progress, exam: {
      ...exam, numbers: { ...exam.numbers, 6: { stage: "unchecked", confirmed: 0, total: 3 } },
      topics: { ...exam.topics, [topic]: { stage: "unchecked", confirmed: 0, total: 3 } },
      types: { ...exam.types, [fractions]: { ...paired, stage: "unchecked", practice: 0 },
        [products]: freshProducts, [reciprocal]: unchecked },
    } },
  } }));
  await page.setViewportSize({ width: 346, height: 750 });
  await page.goto("/next.html?mode=server#progress?node=6");
  const product = page.locator(".lp-exam-types > li").filter({ hasText: "Произведение и частное дробей" });
  await expect(product.getByText("Ещё не проверено", { exact: true })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText(/^Зачтено 0/)).toHaveCount(0);
  const condition = "Верно с первой попытки без подсказки: 4 из последних 5 новых задач.";
  await expect(product.getByText(condition, { exact: true })).toBeHidden();
  await product.getByText("Как закрепить", { exact: true }).click();
  await expect(product.getByText(condition, { exact: true })).toBeVisible();
  await expect(product.getByText("Проверь разные действия: Умножение, Деление.")).toBeVisible();
  await expect(product.getByRole("button", { name: /Тренировать тип/ })).toBeVisible();
  await capture(page, info, "09-new-type-conditions");
  await page.goto("/next.html?mode=server#practice?node=6");
  const picker = page.getByRole("dialog");
  await picker.getByRole("button", { name: /Настроить состав/ }).click();
  await picker.getByRole("button", { name: "Снять выбор", exact: true }).click();
  await picker.locator(".pp-family").filter({ hasText: "Произведение и частное дробей" }).click();
  await expect(picker.getByText(condition, { exact: true })).toBeVisible();
  await expect(picker.getByText("Проверь разные действия: Умножение, Деление.")).toBeVisible();
  await expect(picker.getByRole("button", { name: "Начать", exact: true })).toBeEnabled();
});

test("route, category, explicit type and number details use the same exam progress", async ({ page }, info) => {
  await page.setViewportSize({ width: 346, height: 750 });
  await page.goto("/next.html?mode=server&theme=dark#practice");
  const node = page.locator("#practice-node-6 .pp-node");
  await expect(node).toContainText("Нужно потренировать", { timeout: 25_000 });
  await expect(page.getByText("Закреплено типов", { exact: true })).toBeVisible();
  await node.scrollIntoViewIfNeeded();
  await capture(page, info, "04-route-dark");
  await node.click();
  const picker = page.getByRole("dialog");
  const category = picker.getByRole("button", { name: /Обыкновенные дроби/ });
  await expect(category).toContainText("Нужно потренировать");
  await expect(category).toContainText("1/3");
  await capture(page, info, "05-category-dark");
  await category.click();
  await picker.getByRole("button", { name: /Настроить состав/ }).click();
  const product = picker.getByRole("checkbox", { name: /Произведение и частное дробей/ });
  await expect(product).toBeChecked();
  await expect(picker.getByText(/цель 4 из последних 5/)).toHaveCount(1);
  await expect(picker.getByText("Осталось проверить · Деление")).toBeVisible();
  await expect(picker.getByText("Разбери ошибку и попробуй новый вариант.")).toBeVisible();
  expect(await picker.evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(346);
  await capture(page, info, "06-types-dark");
  await picker.locator(".pp-family").filter({ hasText: "Произведение и частное дробей" }).click();
  await picker.locator(".pp-family").filter({ hasText: "Обратная величина суммы или разности дробей" }).click();
  await expect(product).not.toBeChecked();
  await page.route("**/api/mini-app/v1/sessions", (route) => route.fulfill({ status: 422, json: { detail: "fixture" } }));
  const launch = page.waitForRequest("**/api/mini-app/v1/sessions");
  await picker.getByRole("button", { name: "Начать", exact: true }).click();
  expect((await launch).postDataJSON()).toMatchObject({ mode: "number", number: 6, type_ids: [fractions] });
  await picker.getByRole("button", { name: "Прогресс" }).click();
  await expect(page).toHaveURL(/#progress\?node=6$/);
  await page.reload();
  await expect(page.getByRole("heading", { name: /^№6/ })).toBeVisible({ timeout: 25_000 });
  const tabs = page.getByRole("group", { name: "Раздел учебного прогресса" });
  expect(await tabs.evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(314);
  await expect(page.locator(".lp-exam-types").getByText("Сумма и разность дробей", { exact: true })).toBeVisible();
  await expect(page.getByText("Действия с дробями", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Не удалось связаться с сервером.")).toHaveCount(0);
  await page.setViewportSize({ width: 346, height: 844 });
  await capture(page, info, "07-number-dark");
  const direct = page.waitForRequest("**/api/mini-app/v1/sessions");
  await page.getByRole("button", { name: /Тренировать тип «Произведение и частное дробей»/ }).click();
  expect((await direct).postDataJSON()).toMatchObject({ mode: "custom", number: 6, count: 1, family_ids: ["OGE06-F002-DIV"] });
  await page.goto("/next.html?mode=server#progress?node=1");
  await expect(page.getByRole("button", { name: /Тренировать тип «Чтение таблицы размеров шин»/ })).toBeVisible({ timeout: 25_000 });
  await page.goto("/next.html?mode=server#progress?node=7");
  await expect(page.getByText("Квадратные корни в промежутках")).toBeVisible({ timeout: 25_000 });
  await page.goto("/next.html?mode=server#progress?node=19");
  await expect(page.getByText("Закреплено · 5 из 5 типов").first()).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("Смешанная проверка")).toBeVisible();
  await expect(page.getByText("Закреплено", { exact: true })).toHaveCount(5);
});

test("an expanded type shows its saved evidence and the action to check", async ({ page }, info) => {
  const title = "Нулевое произведение и общий множитель";
  const type = "oge09_type_quadratic_product";
  const category = "oge09_topic_quadratic_equations";
  const exam = fixture.progress.exam!;
  const state: ExamType = {
    ...paired, stage: "practice", expanded: true, missing: ["Вынести x за скобки"], focus: ["OGE09-K1"],
    next: "Осталось проверить · Вынести x за скобки",
  };
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...fixture,
    catalog: { ...fixture.catalog, numbers: [...fixture.catalog.numbers, {
      number: 9, title: "Уравнения", families: [], topics: [{
        id: category, title: "Квадратные уравнения", skills: [],
        types: [{ id: type, title, family_ids: ["OGE09-K5", "OGE09-K1"] }],
      }],
    }] },
    progress: { ...fixture.progress, exam: { ...exam, types: { ...exam.types, [type]: state },
      numbers: { ...exam.numbers, 9: { stage: "practice", confirmed: 0, total: 1 } },
      topics: { ...exam.topics, [category]: { stage: "practice", confirmed: 0, total: 1 } } } },
  } }));
  await page.route("**/api/mini-app/v1/sessions", (route) => route.fulfill({ status: 422, json: { detail: "fixture" } }));
  await page.setViewportSize({ width: 320, height: 690 });
  await page.goto("/next.html?mode=server&theme=dark#progress?node=9");
  await page.evaluate(() => { document.documentElement.style.fontSize = "150%"; });
  const row = page.locator(".lp-exam-types > li").filter({ hasText: title });
  await expect(row.getByText("В этот тип добавили новое действие. Прежние решения сохранены.")).toBeVisible({ timeout: 25_000 });
  await expect(row.getByText(state.next!)).toBeVisible();
  const evidence = row.getByRole("progressbar", { name: `Самостоятельные решения: ${title}` });
  await expect(evidence).toHaveAttribute("value", "4");
  await expect(evidence).toHaveAttribute("max", "4");
  expect(await page.locator(".lp-segment-main").evaluate((tabs) =>
    getComputedStyle(tabs).gridTemplateColumns.split(" ").length)).toBe(2);
  for (const tab of await page.locator(".lp-segment-main button").all()) {
    await expect(tab).toHaveCSS("white-space", "nowrap");
  }
  expect(await page.locator("main").evaluate((root) => root.scrollWidth)).toBeLessThanOrEqual(320);
  await row.scrollIntoViewIfNeeded();
  await capture(page, info, "13-expanded-type-dark-large-text");
  const targeted = page.waitForRequest("**/api/mini-app/v1/sessions");
  await row.getByRole("button", { name: /Тренировать тип/ }).tap();
  expect((await targeted).postDataJSON()).toMatchObject({
    mode: "custom", number: 9, family_ids: ["OGE09-K1"], count: 1,
  });
});

test("one tariff type includes minutes and internet in selection, practice, and history", async ({ page }, info) => {
  const title = "Месяцы по расходу минут или интернета";
  const minutes = "TARIFF-F01-MONTHS-MINUTES";
  const internet = "TARIFF-F02-MONTHS-GB";
  const families = [
    { id: minutes, type_title: title, number: 1, title: "Месяцы по расходу минут", available: true },
    { id: internet, type_id: minutes, type_title: title, number: 1, title: "Месяцы по расходу интернета", available: true },
  ];
  const exam = fixture.progress.exam!;
  const state: ExamType = { ...unchecked, stage: "practice", practice: 1, focus: [minutes, internet] };
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...fixture,
    catalog: { ...fixture.catalog, stories: [...fixture.catalog.stories, { id: "TARIFF", title: "Тарифы", families }],
      numbers: [{ number: 1, title: "Практические задачи", families }, ...fixture.catalog.numbers] },
    progress: { ...fixture.progress, exam: { ...exam, types: { ...exam.types, [minutes]: state },
      numbers: { ...exam.numbers, 1: { stage: "practice", confirmed: 0, total: 2 } } } },
  } }));
  await page.route("**/api/mini-app/v1/sessions", (route) => route.fulfill({ status: 422, json: { detail: "fixture" } }));
  await page.route("**/api/mini-app/v1/journal?*", (route) => route.fulfill({ json: { entries: [], total: 0, next: null } }));
  await page.addInitScript((oldSelection) => {
    localStorage.setItem("bop.practice.picker.v1.public", JSON.stringify({
      drafts: { TARIFF: { selected: [oldSelection], count: 3 } }, customNode: "",
    }));
  }, internet);
  await page.goto("/next.html?mode=server#progress?node=1");
  const row = page.locator(".lp-exam-types > li").filter({ hasText: title });
  await expect(row).toHaveCount(1, { timeout: 25_000 });
  await expect(row.getByRole("progressbar")).toHaveAttribute("value", "1");
  const direct = page.waitForRequest("**/api/mini-app/v1/sessions");
  await row.getByRole("button", { name: /Тренировать тип/ }).tap();
  expect((await direct).postDataJSON()).toMatchObject({
    mode: "custom", number: 1, scenario_id: "TARIFF", family_ids: [minutes, internet], count: 1,
  });

  await page.goto("/next.html?mode=server#practice?node=TARIFF");
  const picker = page.getByRole("dialog");
  await picker.getByRole("button", { name: /Настроить состав/ }).click();
  const choice = picker.getByRole("checkbox", { name: new RegExp(title) });
  await expect(choice).toHaveCount(1);
  await expect(choice).toBeChecked();
  await capture(page, info, "14-tariff-type");
  const both = page.waitForRequest("**/api/mini-app/v1/sessions");
  await picker.getByRole("button", { name: "Начать", exact: true }).click();
  expect((await both).postDataJSON()).toMatchObject({
    mode: "custom", scenario_id: "TARIFF", family_ids: [minutes, internet], count: 3,
  });
  await page.goto("/next.html?mode=server#progress?node=TARIFF&view=journal");
  const filter = page.getByRole("combobox", { name: "Тип", exact: true });
  await expect(filter.getByRole("option", { name: title, exact: true })).toHaveCount(1);
  const matching = page.waitForRequest((request) => new URL(request.url()).searchParams.getAll("family").includes(internet));
  await filter.selectOption({ label: title });
  expect(new URL((await matching).url()).searchParams.getAll("family")).toEqual([minutes, internet]);
});

test("results present exam type changes and preserve score, XP and the legacy fallback", async ({ page }, info) => {
  const id = "f73eae3a-3123-4444-a765-000000000001";
  const archived: ServerSolveSession = {
    id, mode: "number", status: "completed", position: 3, count: 3,
    result: { correct: 3, total: 3, independent: 2, xp: 25,
      exam_outcomes: [
        { number: 6, title: "Сумма и разность дробей", type_id: fractions, reason: "correct",
          credited: true, solved: true, text: "Зачтено для закрепления с первой попытки без подсказки." },
        { number: 6, title: "Произведение и частное дробей", type_id: products, reason: "corrected",
          credited: false, solved: true, text: "Верно со второй попытки. В зачёте осталось 1 из 4." },
        { number: 6, title: "Произведение и частное дробей", type_id: products, reason: "review",
          credited: true, solved: true, text: "Верно с первой попытки. Закреплённый тип повторён." },
      ],
      exam_next: { number: 6, title: "Произведение и частное дробей", focus: ["OGE06-F002-DIV"],
        next: "Осталось проверить · Деление", type_id: products },
      learning_changes: [{ family_id: "oge06_fraction_operations", title: "Действия с дробями", before: "practice", after: "confirmed", practice: 3 }],
      exam_changes: [
        { number: 6, title: "Сумма и разность дробей", type_id: fractions, before: { ...paired, stage: "practice", practice: 3 }, after: paired },
        { number: 6, title: "Произведение и частное дробей", type_id: products, before: { ...needsDivision, practice: 3 }, after: needsDivision },
      ],
    },
  };
  let mode: "withChanges" | "long" | "empty" | "legacy" = "withChanges";
  const sampleOutcomes = archived.result?.exam_outcomes ?? [];
  const longOutcomes = Array.from({ length: 19 }, (_, i) => ({
    ...sampleOutcomes[i % sampleOutcomes.length], task: String(i + 1),
    ...(i === 0 && { reason: "recheck" as const, text: "Знакомое условие зачтено для повторной проверки." }),
  }));
  await page.route(`**/api/mini-app/v1/sessions/${id}`, (route) => route.fulfill({ json: {
    ...archived, result: {
      ...archived.result,
      exam_changes: mode === "withChanges" || mode === "long" ? archived.result?.exam_changes
        : mode === "empty" ? [] : undefined,
      exam_outcomes: mode === "long" ? longOutcomes : mode === "withChanges" ? sampleOutcomes : undefined,
      ...(mode === "long" && { total: 19, independent: 13, correct: 19 }),
    },
  } }));
  const url = `/next.html?mode=server#result?session=${id}`;
  await page.setViewportSize({ width: 346, height: 844 });
  await page.goto(url);
  await expect(page.getByText("Верных ответов")).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("+25", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Как засчиталась работа" })).toBeVisible();
  expect(await page.locator("main").evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(346);
  await expect(page.getByText(/закреплено типов — 1/)).toBeVisible();
  await expect(page.getByText(/Ошибка исправлена — 1/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Как засчиталась работа" }))
    .not.toContainText("В зачёте осталось 1 из 4.");
  await page.getByText("Задания и зачёт", { exact: true }).click();
  await expect(page.locator(".ln-exam-outcomes")).toContainText("В зачёте осталось 1 из 4.");
  await page.getByText("Задания и зачёт", { exact: true }).click();
  await expect(page.getByText("Сейчас · Зачтено 4 · цель 4 из последних 5", { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Прогресс по №6" })).toHaveAttribute("href", "#progress?node=6");
  await expect(page.getByRole("link", { name: "История заданий" })).toHaveAttribute("href", "#progress?view=journal");
  await page.route("**/api/mini-app/v1/sessions", (route) => route.fulfill({ status: 422, json: { detail: "fixture" } }));
  const continuation = page.waitForRequest("**/api/mini-app/v1/sessions");
  await page.getByRole("button", { name: "Следующая задача" }).click();
  expect((await continuation).postDataJSON()).toMatchObject({
    mode: "custom", number: 6, count: 1, family_ids: ["OGE06-F002-DIV"],
  });
  const details = page.getByText("Изменения по типам", { exact: true });
  await details.click();
  const changes = page.getByRole("list", { name: "Изменения по типам ОГЭ" });
  await expect(changes).toContainText("№6 · Сумма и разность дробей");
  await expect(changes).toContainText("Осталось проверить · Деление");
  await expect(changes).toContainText("цель 4 из последних 5");
  await expect(page.getByText("Действия с дробями", { exact: true })).toHaveCount(0);
  await page.evaluate(() => window.scrollTo(0, 0));
  await capture(page, info, "08-result");
  mode = "long";
  await page.reload();
  await expect(page.getByRole("heading", { name: "Как засчиталась работа" })).toBeVisible({ timeout: 25_000 });
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(page.getByRole("button", { name: "Следующая задача" })).toBeInViewport();
  const issued = page.locator(".ln-exam-outcomes li");
  await expect(issued.first()).toBeHidden();
  await expect(page.getByText(/Проверено повторно — 1/)).toBeVisible();
  await page.getByText("Задания и зачёт", { exact: true }).click();
  await expect(issued).toHaveCount(19);
  await expect(issued.last()).toBeVisible();
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...fixture, progress: { ...fixture.progress, exam: {
      ...fixture.progress.exam!, types: { ...fixture.progress.exam!.types, [products]: paired },
    } },
  } }));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Как засчиталась работа" })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByRole("button", { name: "Следующая задача" })).toHaveCount(0);
  mode = "empty";
  await page.reload();
  await expect(page.getByText("Без изменений в освоении типов")).toBeVisible({ timeout: 25_000 });
  await expect(details).toHaveCount(0);
  mode = "legacy";
  await page.reload();
  await expect(page.getByText("Закреплён 1 навык")).toBeVisible({ timeout: 25_000 });
  const previousRules = page.getByText("Закрепление в этом итоге показано по прежним правилам.", { exact: true });
  const currentProgress = page.getByRole("link", { name: "Текущий учебный прогресс" });
  await expect(previousRules).toBeVisible();
  await expect(currentProgress).toHaveAttribute("href", "#progress");
  await expect(page.getByText("+25", { exact: true })).toBeVisible();
  await capture(page, info, "10-legacy-result");
  await currentProgress.click();
  await expect(page).toHaveURL(/#progress$/);
  await expect(page.getByRole("heading", { name: "Первая часть · №1–19" })).toBeVisible();

  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: {
    ...fixture, progress: { ...fixture.progress, exam: undefined },
  } }));
  await page.goto(url);
  await page.reload();
  await expect(page.getByText("Закреплён 1 навык")).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("+25", { exact: true })).toBeVisible();
  await expect(previousRules).toHaveCount(0);
  await expect(currentProgress).toHaveCount(0);
});

test("a completed result keeps its saved progress while bootstrap is delayed or fails", async ({ page }, info) => {
  const id = "f73eae3a-3123-4444-a765-000000000003";
  const title = "Обратная величина суммы или разности дробей";
  const focus = ["OGE06-F003-UNIT-SUM"];
  const before: ExamType = { ...unchecked, focus, next: "Попробуй новую задачу самостоятельно" };
  const after: ExamType = { ...before, stage: "practice", practice: 1,
    next: "Реши новый вариант с первой попытки без подсказки." };
  const active: ServerSolveSession = {
    id, mode: "number", status: "active", position: 1, count: 1,
    item: { id: "last-task", number: 6, family_id: focus[0], title,
      prompt: "Найди число, обратное сумме 1/2 и 1/4.", instruction: "Дай ответ", materials: [],
      input: "numeric", attempts: 1, hints_used: 0, outcome: "solved", draft: "4/3" },
  };
  const completed: ServerSolveSession = {
    id, mode: "number", status: "completed", position: 1, count: 1,
    result: { correct: 1, total: 1, independent: 1, xp: 10,
      exam_outcomes: [{ number: 6, title, type_id: reciprocal, reason: "correct", credited: true,
        solved: true, text: "Зачтено для закрепления с первой попытки без подсказки." }],
      exam_changes: [{ number: 6, title, type_id: reciprocal, before, after }],
      exam_next: { number: 6, title, type_id: reciprocal, focus, next: after.next! },
    },
  };
  let finished = false;
  let recovered = false;
  let releaseRefresh!: () => void;
  let markRefreshRequested!: () => void;
  const refreshGate = new Promise<void>((resolve) => { releaseRefresh = resolve; });
  const refreshRequested = new Promise<void>((resolve) => { markRefreshRequested = resolve; });
  await page.route("**/api/mini-app/v1/bootstrap", async (route) => {
    if (finished && !recovered) {
      markRefreshRequested();
      await refreshGate;
      await route.fulfill({ status: 503, json: { detail: "temporarily_unavailable" } });
      return;
    }
    await route.fulfill({ json: {
      ...fixture, active_session: finished ? null : active,
      progress: { ...fixture.progress, exam: { ...fixture.progress.exam!, types: {
        ...fixture.progress.exam!.types, [reciprocal]: recovered ? { ...after, practice: 2 } : before,
      } } },
    } });
  });
  await page.route(`**/api/mini-app/v1/sessions/${id}/next`, async (route) => {
    finished = true;
    await route.fulfill({ json: completed });
  });
  await page.route(`**/api/mini-app/v1/sessions/${id}`, (route) => route.fulfill({ json: completed }));
  await page.goto("/next.html?mode=server#solve");
  await page.getByRole("button", { name: "К результату", exact: true }).click({ timeout: 25_000 });
  await refreshRequested;
  try {
    const recommendation = page.locator(".ln-exam-next");
    await expect(recommendation).toContainText("Сейчас · Зачтено 1 · цель 3 из последних 4");
    await expect(recommendation).toContainText(after.next!);
    await expect(recommendation).not.toContainText(before.next!);
    await expect(page.getByRole("button", { name: "Следующая задача" })).toBeEnabled();
    await capture(page, info, "11-result-refresh-pending");
    releaseRefresh();
    await expect(page.getByRole("button", { name: "Обновить", exact: true })).toBeVisible();
    await expect(recommendation).toContainText("Сейчас · Зачтено 1 · цель 3 из последних 4");
    await expect(page.getByText("+10", { exact: true })).toBeVisible();
    recovered = true;
    await page.getByRole("button", { name: "Обновить", exact: true }).click();
    await expect(recommendation).toContainText("Сейчас · Зачтено 2 · цель 3 из последних 4");
    const work = page.getByRole("region", { name: "Как засчиталась работа" });
    await expect(work).toContainText("В зачёт — 1");
    await expect(work).toContainText("После занятия · Зачтено 1 · цель 3 из последних 4");
    await expect(page.getByRole("button", { name: "Обновить", exact: true })).toHaveCount(0);
  } finally {
    releaseRefresh();
  }
});

test("history opens a saved result without replacing the active practice", async ({ page }, info) => {
  const id = "f73eae3a-3123-4444-a765-000000000001";
  const active: ServerSolveSession = {
    id: "f73eae3a-3123-4444-a765-000000000002", mode: "number", status: "active", position: 2, count: 3,
    item: { id: "task-2", number: 6, family_id: "OGE06-F002-DIV", title: "Произведение и частное дробей",
      prompt: "1/2 : 1/4", instruction: "Дай ответ", materials: [], input: "numeric", attempts: 0,
      hints_used: 0, outcome: "issued", draft: "" },
  };
  const entry = { record_id: "record-1", number: 6, family_name: "Произведение и частное дробей",
    outcome: "solved", has_error: true };
  await page.route("**/api/mini-app/v1/bootstrap", (route) => route.fulfill({ json: { ...fixture, active_session: active } }));
  await page.route("**/api/mini-app/v1/journal?*", (route) => route.fulfill({ json: { entries: [entry], total: 1, next: null } }));
  await page.route("**/api/mini-app/v1/journal/record-1", (route) => route.fulfill({ json: {
    ...entry, session_id: id, display_prompt: "1/2 + 1/4", materials: [], attempts: [], solution: [],
    exam_outcome: { number: 6, title: entry.family_name, type_id: products, reason: "corrected",
      text: "Верно со второй попытки.", credited: false, solved: true },
  } }));
  await page.route(`**/api/mini-app/v1/sessions/${id}`, (route) => route.fulfill({ json: {
    id, mode: "number", status: "completed", position: 1, count: 1,
    result: { correct: 1, total: 1, independent: 1, xp: 10 },
  } }));
  await page.goto("/next.html?mode=server#progress?view=journal");
  await page.getByRole("button", { name: /Открыть №6/ }).click({ timeout: 25_000 });
  await expect(page.getByRole("button", { name: "Решить похожую" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Повторить это условие" })).toBeVisible();
  await capture(page, info, "12-journal-detail");
  await page.getByRole("link", { name: "Итог тренировки" }).click();
  await expect(page.getByRole("heading", { name: "Тренировка завершена" })).toBeVisible();
  await page.getByRole("link", { name: "Главная" }).click();
  await page.getByRole("button", { name: /Продолжить/ }).click();
  await expect(page.getByRole("heading", { name: "Произведение и частное дробей" })).toBeVisible();
});
