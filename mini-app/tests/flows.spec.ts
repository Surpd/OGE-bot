import { expect, test, type Page } from "@playwright/test";
import bank from "../src/question-bank.json" with { type: "json" };

const viewports = [
  { width: 360, height: 780 },
  { width: 390, height: 844 },
  { width: 430, height: 932 },
  { width: 1440, height: 1000 },
];
const mainScreens = [
  ["practice", "Тренировка"],
  ["mistakes", "Работа над ошибками"],
  ["exam", "Экзамен"],
  ["weekly", "Экзамен"],
  ["progress", "Прогресс"],
  ["daily", "Вызов дня"],
  ["league", "Лига"],
  ["season", "Сезон"],
  ["awards", "Коллекция"],
  ["profile", "Профиль"],
] as const;

async function checkOverflow(page: Page) {
  const layout = await page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    documentWidth: document.documentElement.scrollWidth,
    bodyWidth: document.body.scrollWidth,
  }));
  expect(
    Math.max(layout.documentWidth, layout.bodyWidth),
    `Horizontal overflow on ${page.url()}`,
  ).toBeLessThanOrEqual(layout.width + 1);
}

async function capture(page: Page, width: number, screen: string) {
  const missingImages = await page.evaluate(async () => {
    window.scrollTo(0, 0);
    const images = Array.from(document.images);
    await Promise.allSettled([
      document.fonts.ready,
      ...images.map((image) => image.decode()),
    ]);
    return images
      .filter((image) => image.naturalWidth === 0)
      .map((image) => image.currentSrc || image.src);
  });
  expect(missingImages, `Image loading on ${page.url()}`).toEqual([]);
  await checkOverflow(page);
  await page.screenshot({
    path: `screenshots/${width}-${screen}.png`,
    animations: "disabled",
    caret: "hide",
  });
}

for (const viewport of viewports) {
  test(`main screens and training result fit ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/#home");
    const homeCta = page
      .getByRole("button", { name: "Начать тренировку" })
      .or(page.getByRole("link", { name: "Начать тренировку" }));
    await expect(homeCta).toBeVisible();
    await capture(page, viewport.width, "home");
    for (const [hash, heading] of mainScreens) {
      await page.goto(`/#${hash}`);
      await expect(
        page.getByRole("heading", { level: 1, name: heading, exact: true }),
      ).toBeVisible();
      await capture(page, viewport.width, hash);
    }

    await page.evaluate(() => {
      const key = "bop-math.demo.v1";
      const state = JSON.parse(localStorage.getItem(key) ?? "{}");
      localStorage.setItem(
        key,
        JSON.stringify({ ...state, history: [], lastAwards: [] }),
      );
    });
    await page.reload();
    await page.goto("/#progress");
    await expect(
      page.getByRole("button", { name: /Числовые выражения/ }),
    ).toContainText("Нет попыток");
    await page.goto("/#practice");
    await page.getByRole("button", { name: /^№6\s/ }).click();
    const variants = bank.questions.filter((question) => question.no === 6);
    const first = variants[0];
    const group = variants.filter((question) => question.type === first.type);
    await page
      .getByRole("button", { name: "Действия с дробями", exact: true })
      .click();
    await page.getByRole("button", { name: "Начать", exact: true }).click();
    await expect(page).toHaveURL(/#session$/);
    const answer = page.getByRole("textbox", { name: "Ответ", exact: true });
    await expect(answer).toBeVisible();
    await capture(page, viewport.width, "session");
    for (const question of group) {
      await answer.fill(question.answer);
      await page
        .getByRole("button", { name: "Проверить", exact: true })
        .click();
      const next = page.getByRole("button", {
        name: /^(Следующее|Завершить|К результатам|Результаты|Готово)/,
      });
      if (!page.url().endsWith("#results")) await next.click();
    }
    await expect(page).toHaveURL(/#results$/);
    await expect(
      page.getByRole("heading", { name: "Результат тренировки" }),
    ).toBeVisible();
    await expect(
      page.getByText("Новая награда", { exact: true }),
    ).toBeVisible();
    await capture(page, viewport.width, "results");
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Результат тренировки" }),
    ).toBeVisible();
    await page.goto("/#progress");
    const topic = page.getByRole("button", { name: /Числовые выражения/ });
    await expect(topic).toContainText("33%");
    await topic.click();
    await expect(
      page.getByRole("heading", { name: "Типы заданий" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Освоение тем" }).click();
    await page.getByRole("button", { name: "История", exact: true }).click();
    await expect(
      page.getByRole("button", { name: /Действия с дробями/ }),
    ).toContainText("1/1");
  });
}

test("keyboard navigation, exam answers and progress persist after reload", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#home");
  const practice = page
    .getByRole("navigation", { name: "Мобильная навигация" })
    .getByRole("link", { name: "Практика" });
  await practice.focus();
  await expect(practice).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#practice$/);
  await page.goBack();
  await expect(page).toHaveURL(/#home$/);

  await page.goto("/#exam");
  await page.getByRole("button", { name: /^Первая часть/ }).click();
  await page.getByRole("button", { name: "Начать экзамен" }).click();
  await expect(page).toHaveURL(/#session$/);
  await page.getByRole("button", { name: "Задание №1", exact: true }).click();
  const answer = page.getByRole("textbox", { name: "Ответ", exact: true });
  const typeNames = [
    "Шины · чтение таблицы",
    "План квартиры · помещения",
    "Тариф · чтение графика",
  ];
  const typeName = await page.locator(".session-card h2").textContent();
  const firstQuestion = bank.questions.filter((question) => question.no === 1)[
    typeNames.indexOf(typeName ?? "")
  ];
  expect(
    firstQuestion,
    `Unknown exam question type: ${typeName}`,
  ).toBeDefined();
  await answer.focus();
  await page.setViewportSize({ width: 390, height: 440 });
  await expect(
    page.getByRole("navigation", { name: "Мобильная навигация" }),
  ).toBeHidden();
  await checkOverflow(page);
  await answer.fill(firstQuestion.answer);
  await page.setViewportSize({ width: 390, height: 844 });
  await page
    .getByRole("button", { name: "Сохранить ответ", exact: true })
    .click();
  await expect(
    page.getByText("Ответ сохранён.", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(page).toHaveURL(/#session$/);
  await page.getByRole("button", { name: "Задание №1", exact: true }).click();
  await expect(answer).toHaveValue(firstQuestion.answer);
  await expect(
    page.getByText("Ответ сохранён.", { exact: true }),
  ).toBeVisible();
  await capture(page, 390, "exam-session");
  const finish = page.getByRole("button", {
    name: "Сдать экзамен",
    exact: true,
  });
  await finish.click();
  await page
    .getByRole("button", { name: "Назад к заданиям", exact: true })
    .click();
  await expect(page).toHaveURL(/#session$/);
  await finish.click();
  await page.getByRole("button", { name: "Сдать", exact: true }).click();
  await expect(page).toHaveURL(/#results$/);
  await expect(page.getByText("1 из 19 верно", { exact: true })).toBeVisible();
  const clippedLabels = await page
    .locator(".result-stats small")
    .evaluateAll((labels) =>
      labels
        .filter((label) => label.scrollWidth > label.clientWidth + 1)
        .map((label) => label.textContent),
    );
  expect(clippedLabels).toEqual([]);
  await capture(page, 390, "exam-results");
  await page.goto("/#progress");
  await page.getByRole("button", { name: "История", exact: true }).click();
  const completedAttempts = page.getByRole("button", { name: /^Первая часть/ });
  await completedAttempts.first().click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Первая часть" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Задания", exact: true }),
  ).toBeVisible();
});

test("profile settings persist and community controls are interactive", async ({
  page,
}) => {
  await page.goto("/#profile");
  const dailyGoal = page.getByRole("combobox", { name: /Задач в день/ });
  await dailyGoal.selectOption("10");
  await page.getByRole("checkbox", { name: "Анимации" }).uncheck();
  await page.reload();
  await expect(dailyGoal).toHaveValue("10");
  await expect(
    page.getByRole("checkbox", { name: "Анимации" }),
  ).not.toBeChecked();
  await page.getByRole("button", { name: "Открыть коллекцию" }).click();
  await page.getByRole("button", { name: "Секретные" }).click();
  await expect(page.getByRole("button", { name: "Секретные" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.goto("/#season");
  await page.getByRole("button", { name: "Архив" }).click();
  await expect(
    page.getByRole("heading", { name: "Прошлые сезоны" }),
  ).toBeVisible();
  await page.goto("/#league");
  await page.getByRole("button", { name: "Открыть вызов дня" }).click();
  await page.getByRole("button", { name: "Начать вызов" }).click();
  await expect(page).toHaveURL(/#session$/);
});

test("home starts a session and canceling replacement preserves it", async ({
  page,
}) => {
  await page.goto("/#home");
  await page.getByRole("button", { name: "Начать тренировку" }).click();
  await expect(page).toHaveURL(/#session$/);
  await page.goBack();
  await expect(page).toHaveURL(/#home$/);
  await expect(
    page.getByRole("button", { name: "Продолжить", exact: true }),
  ).toBeVisible();
  await page.goto("/#exam");
  await page.getByRole("button", { name: "Начать экзамен" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page.goto("/#home");
  await page.getByRole("button", { name: "Продолжить", exact: true }).click();
  await expect(page).toHaveURL(/#session$/);
});

test("written exam preserves the solution and records self-assessment after submission", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/#exam");
  await page.getByRole("button", { name: /^Вторая часть/ }).click();
  await page.getByRole("button", { name: "Начать экзамен" }).click();
  await expect(page).toHaveURL(/#session$/);
  await page.getByRole("button", { name: "Задание №20", exact: true }).click();
  const solution = page.getByRole("textbox", {
    name: "Твоё решение",
    exact: true,
  });
  await solution.fill("Раскроем скобки и приведём подобные слагаемые.");
  await page
    .getByRole("button", { name: "Сохранить ответ", exact: true })
    .click();
  await page.getByRole("button", { name: "Задание №20", exact: true }).click();
  await expect(solution).toHaveValue(
    "Раскроем скобки и приведём подобные слагаемые.",
  );
  await capture(page, 1440, "exam-written-session");
  await page
    .getByRole("button", { name: "Сдать экзамен", exact: true })
    .click();
  await page.getByRole("button", { name: "Сдать", exact: true }).click();
  await expect(
    page.getByText("Раскроем скобки и приведём подобные слагаемые.", {
      exact: true,
    }),
  ).toBeVisible();
  await capture(page, 1440, "exam-written-self-assessment");
  await page.getByRole("button", { name: "1 балл", exact: true }).click();
  await expect(page).toHaveURL(/#results$/);
  const score = page.locator(".finish-gauge strong");
  await expect(score).toHaveText("1 из 12 баллов");
  await capture(page, 1440, "exam-written-results");
});

test("exam finishes when the deadline expires", async ({ page }) => {
  await page.clock.install();
  await page.goto("/#exam");
  await page.getByRole("button", { name: /^Первая часть/ }).click();
  await page.getByRole("button", { name: "Начать экзамен" }).click();
  await expect(
    page.getByRole("timer", { name: "Оставшееся время" }),
  ).toBeVisible();
  await page.clock.fastForward(235 * 60_000);
  await expect(page).toHaveURL(/#results$/);
  await expect(
    page.getByRole("heading", { name: "Результат пробника" }),
  ).toBeVisible();
});

test("custom set keeps types, shows a graph and saves assisted and skipped outcomes", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#practice");
  await page.getByRole("button", { name: /^№11\s/ }).click();
  await page
    .getByRole("button", { name: "Коэффициенты прямой", exact: true })
    .click();
  await page.getByRole("button", { name: "В подборку" }).click();
  await page.getByRole("button", { name: /^№6\s/ }).click();
  await page
    .getByRole("button", { name: "Действия с дробями", exact: true })
    .click();
  await page.getByRole("button", { name: "В подборку" }).click();
  await page.getByRole("button", { name: /Начать подборку \(2\)/ }).click();
  await page.getByRole("button", { name: /Увеличить/ }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Подсказка", exact: true }).click();
  await expect(page.locator(".session-note")).toBeVisible();
  await capture(page, 390, "graph-hint");
  await page.getByRole("button", { name: "Пропустить" }).click();
  const answer = page.getByRole("textbox", { name: "Ответ", exact: true });
  await answer.fill("9999");
  await page.getByRole("button", { name: "Проверить", exact: true }).click();
  await expect(page.getByText("Пока неверно. Попробуй ещё раз.")).toBeVisible();
  await page.getByRole("button", { name: "Подсказка", exact: true }).click();
  await answer.fill(bank.questions.find((q) => q.id === "6-1")!.answer);
  await page.getByRole("button", { name: "Проверить", exact: true }).click();
  await page.getByRole("button", { name: "К результатам" }).click();
  await expect(page.getByText("1 из 2 верно", { exact: true })).toBeVisible();
  await expect(
    page
      .locator(".result-stats > div")
      .filter({ hasText: "Самостоятельно" })
      .locator("b"),
  ).toHaveText("0");
  await page.reload();
  await expect(page.getByText("1 из 2 верно", { exact: true })).toBeVisible();
});

test("injected Telegram back button returns to the previous section", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const handlers = new Set<() => void>();
    function back() {
      for (const handler of [...handlers]) handler();
    }
    window.addEventListener("bop-test-back", back);
    window.Telegram = {
      WebApp: {
        ready() {
          document.documentElement.dataset.telegramReady = "yes";
        },
        BackButton: {
          show() {
            document.documentElement.dataset.telegramBack = "visible";
          },
          hide() {
            document.documentElement.dataset.telegramBack = "hidden";
          },
          onClick(fn) {
            handlers.add(fn);
          },
          offClick(fn) {
            handlers.delete(fn);
          },
        },
      },
    };
  });
  await page.goto("/#home");
  await expect(page.locator("html")).toHaveAttribute(
    "data-telegram-ready",
    "yes",
  );
  await page.locator('a[href="#practice"]:visible').first().click();
  await expect(page.locator("html")).toHaveAttribute(
    "data-telegram-back",
    "visible",
  );
  await page.evaluate(() => window.dispatchEvent(new Event("bop-test-back")));
  await expect(page).toHaveURL(/#home$/);
  await expect(page.locator("html")).toHaveAttribute(
    "data-telegram-back",
    "hidden",
  );
});
