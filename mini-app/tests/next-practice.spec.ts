import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";

const captures = process.env.PRACTICE_CAPTURE_DIR;
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

test("route keeps its scroll, searches all territories and opens tasks without gates", async ({ page }) => {
  await page.goto("/next.html#catalog");
  await expect(page.getByRole("heading", { name: "Практика", exact: true })).toBeVisible();
  const map = page.locator(".pp-map");
  await expect(map.locator(".pp-territory")).toHaveCount(4);
  await expect(map.locator(".pp-node")).toHaveCount(27);
  await expect(map.locator(".pp-personal-node")).toHaveCount(1);
  await expect(map.locator("#practice-node-ROUTE .pp-node")).toHaveClass(/pp-unavailable/);

  if (captures) {
    await mkdir(captures, { recursive: true });
    await page.screenshot({ path: join(captures, "practice-mobile.png") });
  }
  await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
  await page.getByLabel("К номеру").selectOption("16");
  const target = map.locator("#practice-node-16");
  await expect(target).toBeInViewport();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(600);
  await page.waitForFunction(() => {
    const node = document.getElementById("practice-node-16");
    return Math.abs((node?.getBoundingClientRect().top ?? 0) - 132) < 3;
  });
  const position = await page.evaluate(() => window.scrollY);
  if (captures) await page.screenshot({ path: join(captures, "practice-geometry.png") });
  await page.getByRole("button", { name: "Тренировки", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Персональная тренировка" })).toBeVisible();
  if (captures) await page.screenshot({ path: join(captures, "practice-modes.png") });
  await page.getByRole("button", { name: "Маршрут", exact: true }).click();
  await expect.poll(() => page.evaluate((before) => Math.abs(window.scrollY - before), position)).toBeLessThan(5);

  await page.getByRole("searchbox", { name: "Номер, сюжет или тема" }).fill("многочлен и разложение");
  await page.getByRole("button", { name: "№20 Уравнения и неравенства" }).click();
  const details = page.getByRole("dialog");
  await details.getByRole("button", { name: /Настроить состав/ }).click();
  await expect(details.getByText("Многочлен и разложение", { exact: true })).toBeVisible();
  await expect(details.getByRole("checkbox").first()).toBeVisible();
});

test("the personal branch resumes a run and restores the map on exit", async ({ page }) => {
  await page.goto("/next.html#practice");
  await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
  await page.getByRole("button", { name: "Персональная тренировка", exact: true }).click();
  const personal = page.locator(".pp-personal-node");
  await expect(personal).toBeInViewport();
  await expect(personal).toBeFocused();
  await personal.click();
  await expect(page).toHaveURL(/#solve$/);
  await page.getByRole("button", { name: "Выйти из занятия" }).click();
  await expect(page).toHaveURL(/#practice$/);
  await expect(personal).toBeInViewport();
  await expect(personal).toHaveText("Продолжить персональную тренировку");
  await personal.click();
  await expect(page).toHaveURL(/#solve$/);
});

test("the route follows its stations at narrow widths, in both themes and with enlarged text", async ({ page }) => {
  for (const theme of ["light", "dark"]) {
    await page.goto(`/next.html?demo=1&theme=${theme}#practice`);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await expect(page.locator(".pp-node")).toHaveCount(27);
    await expect(page.locator(".pp-in-progress").first()).toBeVisible();
    await expect(page.locator(".pp-unavailable").first()).toBeVisible();
    await expect(page.locator(".pp-map-bop")).toHaveCount(0);

    for (const fontSize of ["100%", "125%"]) {
      await page.evaluate(async (size) => {
        document.documentElement.style.fontSize = size;
        await document.fonts.ready;
      }, fontSize);
      for (const width of [360, 390, 430]) {
        await page.setViewportSize({ width, height: 565 });
        await expect.poll(() => page.evaluate(() => {
          if (document.documentElement.scrollWidth > innerWidth + 1) return "page overflows";
          for (const map of document.querySelectorAll(".pp-path")) {
            const bounds = map.getBoundingClientRect();
            const path = map.querySelector(".pp-track-base")?.getAttribute("d") ?? "";
            const endpoints = path.split(" C ").slice(1).map((curve) =>
              curve.split(", ").at(-1)?.split(" ").map(Number) ?? []);
            const pins = [...map.querySelectorAll(".pp-pin, .pp-personal-node")];
            if (endpoints.length !== pins.length + 1) return "track points missing";
            let previousBottom = bounds.top;
            for (const row of map.querySelectorAll("li")) {
              const rowBounds = row.getBoundingClientRect();
              const copy = row.querySelector(".pp-node-copy") as HTMLElement;
              const box = copy.getBoundingClientRect();
              if (box.top < previousBottom - 1 || box.bottom > rowBounds.bottom + 1)
                return `label crosses its row: ${copy.textContent}`;
              if (box.left < bounds.left - 1 || box.right > bounds.right + 1)
                return `label crosses the map: ${copy.textContent}`;
              if (copy.scrollWidth > copy.clientWidth + 1)
                return `label overflows by ${copy.scrollWidth - copy.clientWidth}px: ${copy.textContent}`;
              previousBottom = rowBounds.bottom;
            }
            for (const [index, pin] of pins.entries()) {
              const box = pin.getBoundingClientRect();
              const [x, y] = endpoints[index];
              if (Math.abs(x + bounds.left - (box.left + box.width / 2)) > 1 ||
                Math.abs(y + bounds.top - (box.top + box.height / 2)) > 1)
                return "track detached from a station";
            }
          }
          return "aligned";
        }), { message: `${width}px, ${theme}, text ${fontSize}` }).toBe("aligned");
      }
    }

    await page.setViewportSize({ width: 346, height: 565 });
    await page.getByRole("button", { name: "Перейти к разделу или номеру" }).click();
    await page.getByLabel("К номеру").selectOption("21");
    await page.locator("#practice-node-21 .pp-node").click();
    const picker = page.getByRole("dialog");
    await expect(picker.getByRole("button", { name: "Начать", exact: true })).toBeInViewport();
    await picker.getByRole("button", { name: /Настроить состав/ }).click();
    await expect(picker.locator(".pp-family").first()).toBeInViewport();
    await expect(picker.getByRole("button", { name: "Начать", exact: true })).toBeInViewport();
    expect(await picker.evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(346);
  }
});

test("personal launch and custom type selection reach the shared solver", async ({ page }) => {
  await page.goto("/next.html#practice?view=training");
  await page.getByRole("button", { name: "Своя подборка" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Номер или сюжет").selectOption("6");
  const options = dialog.getByRole("checkbox", { disabled: false });
  await expect(options.first()).not.toBeChecked();
  const start = dialog.getByRole("button", { name: "Начать", exact: true });
  await expect(start).toBeDisabled();
  await dialog.locator(".pp-family").filter({ has: page.getByRole("checkbox", { disabled: false }) }).first().click();
  await expect(options.first()).toBeChecked();
  await dialog.getByRole("group", { name: "Количество заданий" }).getByRole("button", { name: "1", exact: true }).click();
  await expect(start).toBeEnabled();
  if (captures) await page.screenshot({ path: join(captures, "practice-selection.png") });
  await dialog.getByRole("button", { name: "Закрыть" }).click();
  await page.reload();
  await page.getByRole("button", { name: /Своя подборка/ }).click();
  await expect(dialog.getByLabel("Номер или сюжет")).toHaveValue("6");
  await expect(options.first()).toBeChecked();
  const count = dialog.getByRole("group", { name: "Количество заданий" });
  await expect(count.getByRole("button", { name: "1", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Начать", exact: true }).click();
  await expect(page).toHaveURL(/#solve$/);
});
