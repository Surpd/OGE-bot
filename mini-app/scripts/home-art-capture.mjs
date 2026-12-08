import { mkdir, readFile, rename } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const base = process.env.NEXT_URL ?? "http://127.0.0.1:4188/next.html";
const output = new URL("../next-docs/home-art/", import.meta.url);
const outputPath = (name) => fileURLToPath(new URL(name, output));
const directions = ["sport", "adventure", "club"];
const scenes = ["new", "streak", "resume", "goal", "award"];
const standard = { width: 390, height: 680 };
const viewportByScene = [
  standard,
  { width: 430, height: 715 },
  { width: 360, height: 640 },
  standard,
  standard,
];
const labels = ["Sport", "Adventure", "Club"];

await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
});

async function open(page, direction, scene, theme) {
  const query = direction ? `?art=${direction}&scene=${scene}&theme=${theme}` : "";
  await page.goto(`${base}${query}#home`);
  const root = page.locator(direction ? `.home-art[data-direction="${direction}"]` : "main.nx-screen-home");
  await expect(root).toBeVisible();
  if (direction) {
    await expect(root.locator(".composition-stage")).toHaveCSS("display", "grid");
  }
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].filter((img) => img.loading !== "lazy").map((img) => img.decode()));
  });
}

async function screenshot(target, name) {
  await target.screenshot({ path: outputPath(name), animations: "disabled", quality: 91 });
}

async function compare(rows, name) {
  const page = await browser.newPage({ viewport: { width: 1652, height: 775 } });
  const cards = await Promise.all(rows.map(async ({ file, label }) => {
    const image = (await readFile(outputPath(file))).toString("base64");
    return `<figure><figcaption>${label}</figcaption><img src="data:image/jpeg;base64,${image}" alt=""></figure>`;
  }));
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    body { margin: 0; background: #e8e4df; color: #242222; font: 600 18px system-ui; }
    main { display: flex; gap: 16px; padding: 18px 22px; width: max-content; }
    figure { margin: 0; }
    figcaption { margin: 0 0 10px; }
    img { display: block; width: 390px; border-radius: 12px; }
    </style><main>${cards.join("")}</main>`);
  await screenshot(page.locator("main"), name);
  await page.close();
}

try {
  const page = await browser.newPage({ viewport: standard, colorScheme: "light", locale: "ru-RU", reducedMotion: "reduce" });
  await open(page);
  await screenshot(page, "original-new-390.jpg");

  for (const direction of directions) {
    for (const [index, scene] of scenes.entries()) {
      const viewport = viewportByScene[index];
      await page.setViewportSize(viewport);
      await open(page, direction, scene, "light");
      await screenshot(page, `${direction}-${scene}-${viewport.width}.jpg`);
    }

    await page.setViewportSize(standard);
    await open(page, direction, "streak", "light");
    await screenshot(page, `${direction}-streak-390.jpg`);
    const nav = page.getByRole("navigation", { name: "Основная навигация" });
    await screenshot(nav, `${direction}-nav-light.jpg`);
    await open(page, direction, "streak", "dark");
    await screenshot(page, `${direction}-streak-dark-390.jpg`);
    await screenshot(nav, `${direction}-nav-dark.jpg`);
    await open(page, direction, "new", "dark");
    await screenshot(page, `${direction}-new-dark-390.jpg`);
    await page.setViewportSize({ width: 360, height: 640 });
    await open(page, direction, "resume", "dark");
    await page.addStyleTag({ content: "html { font-size: 125% !important; }" });
    await screenshot(page, `${direction}-large-text-360.jpg`);
  }
  await page.close();

  await compare(directions.map((direction, index) => ({
    file: `${direction}-streak-390.jpg`,
    label: labels[index],
  })), "comparison-light.jpg");
  for (const theme of ["light", "dark"]) {
    await compare(directions.map((direction, index) => ({
      file: `${direction}-nav-${theme}.jpg`,
      label: labels[index],
    })), `navigation-${theme}.jpg`);
  }
  await compare(directions.map((direction, index) => ({
    file: `${direction}-streak-dark-390.jpg`,
    label: labels[index],
  })), "comparison-dark.jpg");

  for (const direction of directions) {
    const context = await browser.newContext({
      viewport: standard,
      locale: "ru-RU",
      recordVideo: { dir: outputPath(""), size: standard },
    });
    const videoPage = await context.newPage();
    const video = videoPage.video();
    await open(videoPage, direction, "resume", "light");
    await videoPage.waitForTimeout(500);
    await videoPage.locator(".home-art-plan").click();
    await expect(videoPage.getByRole("dialog")).toBeVisible();
    await videoPage.waitForTimeout(1050);
    await videoPage.keyboard.press("Escape");
    await expect(videoPage.getByRole("dialog")).toHaveCount(0);
    await videoPage.waitForTimeout(400);
    await videoPage.locator(".home-art-progress").click();
    await expect(videoPage).toHaveURL(/#progress$/);
    await videoPage.waitForTimeout(850);
    await context.close();
    await rename(await video.path(), outputPath(`${direction}-interaction.webm`));
  }
} finally {
  await browser.close();
}
