import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import { join } from "node:path";
import { PngRenderer } from "./renderer.mjs";

const documents = new Map();
const assets = { css: 0, fonts: 0, art: 0 };
const server = createServer(async (req, res) => {
  const path = req.url;
  if (documents.has(path)) {
    res.writeHead(200, {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'none'; img-src 'self'; font-src 'self'; style-src 'self' 'unsafe-inline'",
    }).end(documents.get(path));
    return;
  }
  if (/^\/(?:fonts\/[A-Za-z]+\.ttf|art\/[a-z-]+\.png|cards\.css)$/.test(path)) {
    try {
      const css = path === "/cards.css";
      const data = await readFile(join("/opt/bop/assets", path));
      const isArt = path.endsWith(".png");
      assets[css ? "css" : isArt ? "art" : "fonts"]++;
      const type = css ? "text/css" : isArt ? "image/png" : "font/ttf";
      res.writeHead(200, {
        "Content-Type": type,
        "Cache-Control": "public, max-age=31536000, immutable",
      }).end(data);
      return;
    } catch (error) {
      if (error.code !== "ENOENT") console.error(error);
    }
  }
  res.writeHead(404).end();
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
const renderer = new PngRenderer({
  concurrency: Number(process.env.BOP_SLOTS ?? 1),
  capacity: Number(process.env.BOP_SLOTS ?? 1),
  width: Number(process.env.BOP_WIDTH ?? 1200),
  origin,
});
const send = result => process.stdout.write(JSON.stringify(result) + "\n");
const jobs = new Set();

async function handle({ id, action, html }) {
  const start = performance.now();
  const url = `/card/${id}`;
  try {
    let png;
    if (action === "start") await renderer.start();
    if (action === "stall") {
      await renderer.start();
      return;
    }
    if (action === "disconnect") {
      await renderer.start();
      const cdp = await renderer.browser.newBrowserCDPSession();
      // This closes the actual browser from its own protocol and disconnects Playwright.
      await cdp.send("Browser.close").catch(() => {});
    }
    if (action === "render") {
      documents.set(url, html);
      png = await renderer.render(origin + url);
    }
    send({ id, ms: performance.now() - start, assets, png: png?.toString("base64") });
  } catch (error) {
    console.error(error.message);
    send({ id, error: error.name, ms: performance.now() - start });
  } finally {
    documents.delete(url);
  }
}

for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity })) {
  const job = handle(JSON.parse(line));
  jobs.add(job);
  job.finally(() => jobs.delete(job));
}
await Promise.allSettled(jobs);
await renderer.close();
server.close();
