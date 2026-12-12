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
const needsDivision: ExamType = { ...paired, stage: "practice", missing: ["Деление"] };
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
  await page.screenshot({ path: join(dir, `${info.project.name}-${name}.png`), animations: "disabled" });
}

test("the home and profile count confirmed OGE numbers, then open the same dashboard", async ({ page }, info) => {
  await page.goto("/next.html?mode=server#home");
  const tile = page.getByRole("button", { name: /Учебный прогресс.*Номеров ОГЭ закреплено/ });
  await expect(tile).toContainText(/2\s*\/\s*19/, { timeout: 25_000 });
  await tile.scrollIntoViewIfNeeded();
  await capture(page, info, "01-home");
  await tile.click();
  const summary = page.getByRole("progressbar", { name: "Освоение номеров ОГЭ" });
  await expect(summary).toHaveAttribute("value", "2");
  await expect(summary).toHaveAttribute("max", "19");
  await expect(page.getByRole("heading", { name: "Номера ОГЭ" })).toBeVisible();
  await capture(page, info, "02-overview");
  await page.getByRole("button", { name: "Профиль", exact: true }).click();
  const link = page.getByRole("link", { name: /Учебный прогресс.*Закреплено 2 из 19 номеров ОГЭ/ });
  await expect(link).toBeVisible();
  await capture(page, info, "03-profile");
  await link.click();
  await expect(summary).toBeVisible();
  await page.goto("/next.html?mode=server&home=legacy#home");
  await expect(page.getByRole("link", { name: /Закреплено 2 из 19 номеров ОГЭ/ })).toBeVisible({ timeout: 25_000 });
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
  await expect(picker.getByText(/Цель — 4 из последних 5/)).toHaveCount(2);
  await expect(picker.getByText("Следующая постановка для тренировки — Деление.")).toBeVisible();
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
  await expect(page.locator(".lp-exam-types").getByText("Сумма и разность дробей")).toBeVisible();
  await expect(page.getByText("Действия с дробями", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Не удалось связаться с сервером.")).toHaveCount(0);
  await page.setViewportSize({ width: 346, height: 844 });
  await capture(page, info, "07-number-dark");
  await page.goto("/next.html?mode=server#progress?node=1");
  await expect(page.getByRole("link", { name: "Чтение таблицы размеров шин" })).toHaveAttribute("href", "#practice?node=TYRES", { timeout: 25_000 });
  await page.goto("/next.html?mode=server#progress?node=7");
  await expect(page.getByText("Квадратные корни в промежутках")).toBeVisible({ timeout: 25_000 });
  await page.goto("/next.html?mode=server#progress?node=19");
  await expect(page.getByText("Закреплено · 5 из 5 типов").first()).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("Смешанная проверка")).toBeVisible();
  await expect(page.getByText(/Цель — 5 из последних 6/)).toHaveCount(5);
});

test("results present exam type changes and preserve score, XP and the legacy fallback", async ({ page }, info) => {
  const id = "f73eae3a-3123-4444-a765-000000000001";
  const archived: ServerSolveSession = {
    id, mode: "number", status: "completed", position: 3, count: 3,
    result: { correct: 3, total: 3, independent: 3, xp: 30,
      learning_changes: [{ family_id: "oge06_fraction_operations", title: "Действия с дробями", before: "practice", after: "confirmed", practice: 3 }],
      exam_changes: [
        { number: 6, title: "Сумма и разность дробей", before: { ...paired, stage: "practice", practice: 3 }, after: paired },
        { number: 6, title: "Произведение и частное дробей", before: { ...needsDivision, practice: 3 }, after: needsDivision },
      ],
    },
  };
  let mode: "withChanges" | "empty" | "legacy" = "withChanges";
  await page.route(`**/api/mini-app/v1/sessions/${id}`, (route) => route.fulfill({ json: {
    ...archived, result: { ...archived.result, exam_changes: mode === "withChanges" ? archived.result?.exam_changes
      : mode === "empty" ? [] : undefined },
  } }));
  const url = `/next.html?mode=server#result?session=${id}`;
  await page.goto(url);
  await expect(page.getByText("Верных ответов")).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("+30", { exact: true })).toBeVisible();
  await expect(page.getByText("Закреплено типов — 1")).toBeVisible();
  const details = page.getByText("Подробности тренировки", { exact: true });
  await details.click();
  const changes = page.getByRole("list", { name: "Изменения по типам ОГЭ" });
  await expect(changes).toContainText("№6 · Сумма и разность дробей");
  await expect(changes).toContainText("Следующая постановка для тренировки — Деление.");
  await expect(changes).toContainText("Цель — 4 из последних 5");
  await expect(page.getByText("Действия с дробями", { exact: true })).toHaveCount(0);
  await capture(page, info, "08-result");
  mode = "empty";
  await page.reload();
  await expect(page.getByText("Без изменений в освоении типов")).toBeVisible({ timeout: 25_000 });
  await expect(details).toHaveCount(0);
  mode = "legacy";
  await page.reload();
  await expect(page.getByText("Закреплён 1 навык")).toBeVisible({ timeout: 25_000 });
});
