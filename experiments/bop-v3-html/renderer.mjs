import { chromium } from "playwright-core";

const timeout = 8_000;

/** One local browser, isolated pages and a bounded waiting room. */
export class PngRenderer {
  constructor({
    concurrency = 2, capacity = 8, executablePath = process.env.BOP_CHROMIUM,
    width = 1200, origin,
  } = {}) {
    if (!Number.isInteger(concurrency) || concurrency < 1 ||
        !Number.isInteger(capacity) || capacity < concurrency) {
      throw new RangeError("Capacity must cover at least one render slot");
    }
    this.concurrency = concurrency;
    this.capacity = capacity;
    if (![800, 1000, 1200].includes(width)) throw new RangeError("Invalid PNG width");
    this.executablePath = executablePath;
    this.width = width;
    this.origin = origin;
    this.pending = [];
    this.active = 0;
    this.closed = false;
  }

  start() {
    if (this.closed) throw new Error("Renderer closed");
    this.launching ??= this.launch().catch(error => {
      this.launching = undefined;
      throw error;
    });
    return this.launching;
  }

  async launch() {
    this.browser = await chromium.launch({
      executablePath: this.executablePath,
      channel: process.env.BOP_CHANNEL || undefined,
      headless: true,
      timeout: 15_000,
      args: ["--disable-background-networking", "--no-pings"],
    });
    this.browser.on("disconnected", () => {
      this.launching = undefined;
    });
    try {
      this.context = await this.browser.newContext({
        viewport: { width: 400, height: 900 }, deviceScaleFactor: this.width / 400,
        offline: !this.origin, javaScriptEnabled: false, serviceWorkers: "block", locale: "ru-RU",
      });
      if (!this.origin) await this.context.route("**/*", route => route.abort());
      this.context.setDefaultTimeout(timeout);
    } catch (error) {
      await this.browser.close();
      throw error;
    }
  }

  render(html) {
    if (this.closed) return Promise.reject(new Error("Renderer closed"));
    if (this.active + this.pending.length >= this.capacity) {
      return Promise.reject(new Error("PNG render queue is full"));
    }
    return new Promise((resolve, reject) => {
      this.pending.push({ html, resolve, reject });
      this.drain();
    });
  }

  drain() {
    while (!this.closed && this.pending.length && this.active < this.concurrency) {
      const { html, resolve, reject } = this.pending.shift();
      this.active++;
      this.capture(html).then(resolve, reject).finally(() => {
        this.active--;
        this.drain();
      });
    }
  }

  async capture(html) {
    await this.start();
    const page = await this.context.newPage();
    try {
      if (this.origin) {
        if (new URL(html).origin !== this.origin) throw new Error("Invalid card origin");
        await page.goto(html, { waitUntil: "domcontentloaded", timeout });
      } else {
        await page.setContent(html, { waitUntil: "domcontentloaded", timeout });
      }
      await page.waitForFunction(() => document.fonts.status === "loaded" &&
        [...document.images].every(image => image.complete), null, { timeout });
      const card = page.locator("article.card");
      const box = await card.boundingBox({ timeout });
      const layout = await card.evaluate(element => {
        const outer = element.getBoundingClientRect();
        return {
          failedAssets: [...document.images].some(image => !image.naturalWidth) ||
            [...document.fonts].some(font => font.status === "error") ||
            ![...document.fonts].some(font => font.status === "loaded"),
          overflow: element.scrollWidth > element.clientWidth + 1,
          clippedArt: [...element.querySelectorAll(".bop img, .bop blockquote")].some(child => {
            const r = child.getBoundingClientRect();
            return r.x < outer.x + 8 || r.y < outer.y + 8 ||
              r.right > outer.right - 8 || r.bottom > outer.bottom - 8;
          }),
          controls: element.querySelectorAll("button, a, input").length,
        };
      });
      if (!box || box.width !== 400 || box.height > 1600 || Object.values(layout).some(Boolean)) {
        throw new Error("Invalid card layout: " + JSON.stringify({ box, ...layout }));
      }
      return await card.screenshot({ animations: "disabled", caret: "hide", timeout });
    } finally {
      await page.close();
    }
  }

  async close() {
    this.closed = true;
    for (const { reject } of this.pending.splice(0)) reject(new Error("Renderer closed"));
    await this.launching?.catch(() => {});
    await this.browser?.close();
  }
}
