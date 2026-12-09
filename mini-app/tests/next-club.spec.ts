import { test, expect } from "@playwright/test";
test("пустая история, четыре раздела и выбор оформления", async ({ page }) => {
  await page.goto("/next.html#home");
  const nav = page.getByRole("navigation", { name: "Основная навигация" });
  await expect(nav.getByRole("button")).toHaveCount(4);
  await nav.getByRole("button", { name: "Профиль" }).click();
  await expect(page.getByText("0 XP", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Настройки профиля" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Тёмное" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await dialog.getByRole("button", { name: "Закрыть" }).click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Профиль", exact: true }),
  ).toBeVisible({ timeout: 15000 });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("main")).not.toContainText("Дизайн-система");
  await nav.getByRole("button", { name: "Арена" }).click();
  await expect(
    page.getByRole("heading", { name: "Лиги bop Math" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Испытания", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Решить самостоятельно" })).toBeVisible();
});
test("коллекционные ступени, навигационные размеры и позы Бопа", async ({
  page,
}) => {
  await page.goto("/next.html#studio");
  const gallery = page.locator("#club-gallery");
  await expect(gallery.locator(".club-poses img")).toHaveCount(15);
  await gallery.getByRole("button", { name: "64", exact: true }).click();
  await expect(gallery.locator(".club-icon").first()).toHaveAttribute(
    "width",
    "64",
  );
  await gallery.getByRole("button", { name: "Активное состояние" }).click();
  await expect(gallery.locator(".club-icon").first()).toHaveAttribute(
    "data-active",
    "false",
  );
  await gallery.getByRole("button", { name: "5", exact: true }).click();
  await expect(gallery.locator(".club-medal[data-master=true]")).toHaveCount(8);
});
test("ошибка авторизации не открывает локальную историю", async ({ page }) => {
  await page.route("**/api/mini-app/v1/bootstrap", (route) =>
    route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "invalid_telegram_session" }),
    }),
  );
  await page.goto("/next.html?mode=server#home");
  await expect(page.getByRole("alert")).toContainText("Telegram");
  await expect(page.getByRole("button", { name: "Повторить", exact: true })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Начать тренировку" }),
  ).toHaveCount(0);
});

test("практика восстанавливает меню после посещения профиля", async ({
  page,
}) => {
  await page.goto("/next.html#practice");
  await page.getByRole("button", { name: "Тренировки", exact: true }).click();
  const nav = page.getByRole("navigation", { name: "Основная навигация" });
  await nav.getByRole("button", { name: "Профиль" }).click();
  await nav.getByRole("button", { name: "Практика" }).click();
  await expect(
    page.getByRole("heading", { name: "Персональная тренировка" }),
  ).toBeVisible();
});
