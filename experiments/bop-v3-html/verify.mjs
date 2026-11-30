import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { PngRenderer } from "./renderer.mjs";

const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error("Usage: node verify.mjs INPUT_HTML_DIR REPORT_DIR");
const renderer = new PngRenderer();
const read = (root, name) => readFile(join(root, name), "utf-8");
try {
  const hard = await read(input, "result-hard.html");
  const baseline = await renderer.render(hard);
  assert.deepEqual(await renderer.render(hard), baseline);
  assert.deepEqual(await readFile(join(output, "result-hard.png")), baseline);
  const probes = Array.from({ length: 10 }, () => renderer.render(hard));
  const settled = await Promise.allSettled(probes);
  assert.equal(settled.filter(e => e.status === "fulfilled").length, 8);
  for (const item of settled.filter(e => e.status === "rejected")) {
    assert.match(item.reason.message, /queue is full/);
  }
  const page = await renderer.context.newPage();
  for (const [name, expected] of [
    ["result-hard", ["self", "other", "unsolved", "unsolved", "skip"]],
    ["result-perfect", Array(5).fill("self")],
    ["result-mixed", ["self", "self", "other", "unsolved", "skip"]],
    ["result-zero", Array(5).fill("skip")],
    ["result-empty", []],
  ]) {
    await page.setContent(await read(input, name + ".html"));
    const actual = await page.locator(".result-marks i").evaluateAll(items =>
      items.map(item => item.className));
    assert.deepEqual(actual, expected);
    if (name === "result-perfect") {
      assert.equal(await page.locator(".topic-meter .marks i").count(), 6);
      assert.equal(await page.locator(".topic-meter .marks i.self").count(), 3);
    }
  }
  await page.setContent(await read(input, "progress.html"));
  assert.equal(await page.locator(".arc .filled").getAttribute("stroke-dasharray"), "60 100");
  const strips = page.locator(".proportion .bands");
  assert.deepEqual(await strips.evaluateAll(items =>
    items.map(item => [...item.children].map(child => Number(child.style.flexGrow)))),
  [[7, 2], [6, 3]]);
  assert.equal(await page.locator(".bop blockquote").count(), 0);
  await page.setContent(await read(input, "progress-empty.html"));
  assert.equal(await page.locator(".arc, .proportion").count(), 0);
  await page.setContent(await read(input, "progress-dense.html"));
  assert.deepEqual(await page.locator(".gauge .bands i").evaluateAll(items =>
    items.map(item => Number(item.style.flexGrow))), [130, 88]);
  await page.setContent(await read(input, "catalogue.html"));
  assert.equal(await page.locator(".topics li").count(), 14);
  assert.equal(await page.locator(".practical").textContent(),
               "Практические задания№1–5 · Общий сюжет");
  await page.close();

  const context = await renderer.browser.newContext({ deviceScaleFactor: 1, offline: true });
  const preview = await context.newPage();
  const gallery = await read(output, "index.html");
  const profiles = [];
  for (const [width, height] of [[360, 800], [390, 844], [430, 932], [1366, 768]]) {
    await preview.setViewportSize({ width, height });
    await preview.setContent(gallery);
    const sizes = await preview.locator(".models figure").evaluateAll(async models => {
      await Promise.all(models.map(model => model.querySelector("img").decode()));
      return models.map(model => {
        const image = model.querySelector("img").getBoundingClientRect();
        const keyboard = model.querySelector(".keyboard").getBoundingClientRect();
        return {
          width: image.width, outside: keyboard.top >= image.bottom,
          insideViewport: keyboard.right <= innerWidth && keyboard.left >= 0,
        };
      });
    });
    assert.ok(sizes.every(size => size.outside && size.insideViewport));
    assert.deepEqual([...new Set(sizes.map(size => size.width))], [Math.min(width - 24, 346)]);
    profiles.push({ width, height, mediaWidth: sizes[0].width, scenes: sizes.length,
                    keyboardsOutside: true });
    if (width === 390 || width === 1366) {
      await preview.evaluate(() => {
        const scene = document.querySelector('[data-scene="result-hard"]').cloneNode(true);
        const main = document.querySelector("main");
        const label = document.createElement("p");
        label.textContent = "Модель чата · предпросмотр PNG";
        label.style.textAlign = "center";
        main.replaceChildren(label, scene);
      });
      await preview.screenshot({ path: join(output, "preview-" + width + ".png") });
    }
  }
  await context.close();
  await writeFile(join(output, "verification.json"), JSON.stringify({
    renderer: await renderer.browser.version(), deterministicPng: true, queueAccepted: 8,
    queueRejected: 2, fiveOutcomeMarks: true, progressRatio: [9, 15],
    attemptWidths: [7, 2], helpWidths: [6, 3], catalogueTopics: 19, profiles,
  }, null, 2) + "\n");
  console.log("Verified raster, data, queue and " + profiles.length + " preview widths");
} finally {
  await renderer.close();
}
