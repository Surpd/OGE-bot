import { mkdir, readFile, rename } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const base = process.env.NEXT_URL ?? "http://127.0.0.1:4188/next.html";
const output = new URL("../next-docs/home-final/", import.meta.url);
const outputPath = (name) => fileURLToPath(new URL(name, output));
const standard = { width: 390, height: 680 };
const short = { width: 360, height: 640 };
const wide = { width: 430, height: 715 };
const states = [
  ["new", short], ["streak", standard], ["resume", short], ["goal", wide],
  ["award", standard], ["long", short], ["partial", wide],
];
const components = [
  { name: "training", before: ".sport-start", after: ".hybrid-training" },
  { name: "goal", before: ".home-art-goal", after: ".hybrid-goal" },
  { name: "study", before: ".home-art-progress", after: ".hybrid-progress" },
  { name: "events", before: ".home-art-events", after: ".hybrid-events" },
];

await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});

async function settled(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images]
      .filter((image) => image.loading !== "lazy")
      .map((image) => image.decode()));
  });
}

async function open(page, state, theme = "light") {
  await page.goto(`${base}?home=final&scene=${state}&theme=${theme}#home`);
  const home = page.locator(".hybrid-home");
  await expect(home).toBeVisible({ timeout: 15000 });
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  await settled(page);
}

async function capture(target, file) {
  await target.screenshot({ path: outputPath(file), animations: "disabled", quality: 92 });
}

async function captureComponents(page, version) {
  const nav = await page.addStyleTag({ content: ".nx-tabbar { visibility: hidden; }" });
  try {
    for (const component of components) {
      await capture(page.locator(component[version]), `component-${component.name}-${version}.jpg`);
    }
  } finally {
    await nav.evaluate((style) => style.remove());
  }
}

async function compare(beforeName, afterName, file, beforeLabel, afterLabel) {
  const page = await browser.newPage({ viewport: { width: 850, height: 760 } });
  const images = await Promise.all([beforeName, afterName].map(async (name) =>
    (await readFile(outputPath(name))).toString("base64"),
  ));
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    body { margin: 0; background: #e8e4df; color: #242222; font: 600 18px system-ui; }
    main { display: flex; gap: 16px; padding: 18px 22px; width: max-content; }
    figure { margin: 0; }
    figcaption { margin: 0 0 10px; }
    img { display: block; width: 390px; border-radius: 12px; }
    </style><main>
      <figure><figcaption>${beforeLabel}</figcaption><img src="data:image/jpeg;base64,${images[0]}" alt=""></figure>
      <figure><figcaption>${afterLabel}</figcaption><img src="data:image/jpeg;base64,${images[1]}" alt=""></figure>
    </main>`);
  await capture(page.locator("main"), file);
  await page.close();
}

try {
  const page = await browser.newPage({
    viewport: standard,
    locale: "ru-RU",
    reducedMotion: "reduce",
    colorScheme: "light",
  });
  await page.goto(`${base}#home`);
  await expect(page.locator("main.nx-screen-home")).toBeVisible();
  await settled(page);
  await capture(page, "before-new-390.jpg");
  await open(page, "new");
  await capture(page, "after-new-390.jpg");

  await page.goto(`${base}?art=sport&scene=streak&theme=light#home`);
  await expect(page.locator('.home-art[data-direction="sport"]')).toBeVisible();
  await settled(page);
  await capture(page, "before-streak-390.jpg");
  await captureComponents(page, "before");

  await open(page, "streak");
  await captureComponents(page, "after");

  for (const [state, viewport] of states) {
    await page.setViewportSize(viewport);
    for (const theme of ["light", "dark"]) {
      await open(page, state, theme);
      await capture(page, `${state}-${theme}-${viewport.width}.jpg`);
    }
  }

  await page.setViewportSize(short);
  await open(page, "resume", "dark");
  await page.addStyleTag({ content: "html { font-size: 125% !important; }" });
  await capture(page, "resume-dark-large-text-360.jpg");

  await page.setViewportSize(standard);
  await open(page, "resume");
  await page.getByRole("button", { name: "Состав тренировки" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await capture(page, "training-plan-390.jpg");

  await page.goto(`${base}#home-final-studio`);
  await expect(page.getByRole("heading", { name: "Компоненты главной" })).toBeVisible();
  await settled(page);
  await capture(page, "studio-390.jpg");
  await page.close();

  await compare("before-new-390.jpg", "after-new-390.jpg", "comparison-new.jpg", "Текущая главная", "Финальная главная");
  await compare("before-streak-390.jpg", "streak-light-390.jpg", "comparison-streak.jpg", "Sport · предыдущий вариант", "Финальная главная");

  const context = await browser.newContext({
    viewport: standard,
    locale: "ru-RU",
    recordVideo: { dir: outputPath(""), size: standard },
  });
  const videoPage = await context.newPage();
  const video = videoPage.video();
  await open(videoPage, "resume");
  await videoPage.waitForTimeout(500);
  await videoPage.getByRole("button", { name: "Состав тренировки" }).click();
  const dialog = videoPage.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await videoPage.waitForTimeout(1200);
  await dialog.getByRole("button", { name: "Продолжить" }).click();
  await expect(videoPage).toHaveURL(/#solve$/);
  await expect(videoPage.getByRole("textbox", { name: "Ответ", exact: true })).toBeVisible();
  await videoPage.waitForTimeout(1000);
  await context.close();
  await rename(await video.path(), outputPath("resume-interaction.webm"));
} finally {
  await browser.close();
}
