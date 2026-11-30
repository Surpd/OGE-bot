import { readdir, readFile, stat } from 'node:fs/promises';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { performance } from 'node:perf_hooks';
import path from 'node:path';
import { PngRenderer } from './renderer.mjs';

const execFileAsync = promisify(execFile);
const root = path.resolve(import.meta.dirname, '../..');
const fixtureDir = path.join(root, '.tmp/bop-v3-html');
const output = path.join(root, 'reports/bop-v3-html/benchmark.json');
const fixtures = [
  ['N1', 'catalogue.html'],
  ['P1', 'progress.html'],
  ['H1', 'result-hard.html'],
];
const repeats = Number(process.env.BOP_BENCH_REPEATS ?? 15);
const concurrency = Number(process.env.BOP_BENCH_CONCURRENCY ?? 2);

function stats(samples) {
  const sorted = [...samples].sort((a, b) => a - b);
  return {
    samples: samples.length,
    p50_ms: +sorted[Math.floor((sorted.length - 1) * 0.5)].toFixed(2),
    max_ms: +Math.max(...samples).toFixed(2),
  };
}

async function diskBytes(directory) {
  let total = 0;
  for (const entry of await readdir(directory, { withFileTypes: true }).catch(() => [])) {
    const target = path.join(directory, entry.name);
    if (entry.isDirectory()) total += await diskBytes(target);
    else total += (await stat(target)).size;
  }
  return total;
}

async function sampleWindowsRss(executablePath, state) {
  if (process.platform !== 'win32' || !executablePath) return;
  try {
    const escaped = executablePath.replaceAll('/', '\\').replaceAll("'", "''");
    const { stdout } = await execFileAsync('powershell.exe', ['-NoProfile', '-Command',
      `$p=Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq '${escaped}' }; ` +
      `if ($p) { [int64](($p | Measure-Object WorkingSetSize -Sum).Sum) } else { 0 }`],
    { windowsHide: true, timeout: 5000 });
    state.peakBytes = Math.max(state.peakBytes, Number(stdout.trim()) || 0);
  } catch { /* RSS is an optional OS measurement; record collection limitations below. */ }
}

const inputs = await Promise.all(fixtures.map(async ([id, filename]) => ({
  id, html: await readFile(path.join(fixtureDir, filename), 'utf8'), filename,
})));
const report = {
  benchmark: 'BOP V3 HTML renderer vs existing PNG cache',
  generated_at: new Date().toISOString(),
  fixtures: inputs.map(({ id, filename, html }) => ({ id, filename, html_bytes: Buffer.byteLength(html) })),
  settings: { repeats, concurrency },
};
const renderer = new PngRenderer({ concurrency, capacity: 8 });
const rss = { peakBytes: 0, sampled: 0, running: false };
let rssTimer;
try {
  let started = performance.now();
  await renderer.start();
  report.renderer = { cold_start_ms: +(performance.now() - started).toFixed(2) };
  const browser = renderer.browser;
  report.renderer.browser_version = browser ? await browser.version() : null;
  const executablePath = process.env.BOP_CHROMIUM ?? process.env.BOP_CHROMIUM_PATH;
  await sampleWindowsRss(executablePath, rss);
  report.renderer.idle_browser_working_set_bytes = rss.peakBytes || null;
  const firstSamples = [];
  for (const input of inputs) {
    started = performance.now();
    const png = await renderer.render(input.html);
    firstSamples.push(performance.now() - started);
    input.firstPngBytes = png.length;
  }
  report.renderer.first_render = stats(firstSamples);
  report.renderer.first_render.by_fixture_ms = Object.fromEntries(
    inputs.map(({ id }, index) => [id, +firstSamples[index].toFixed(2)]));
  const warmSamples = [];
  for (let i = 0; i < repeats; i++) {
    const input = inputs[i % inputs.length];
    started = performance.now();
    await renderer.render(input.html);
    warmSamples.push(performance.now() - started);
  }
  report.renderer.warm_sequential = stats(warmSamples);
  const concurrentSamples = [];
  for (let batch = 0; batch < repeats; batch++) {
    const group = Array.from({ length: concurrency }, (_, offset) => inputs[(batch + offset) % inputs.length]);
    started = performance.now();
    await Promise.all(group.map(({ html }) => renderer.render(html)));
    concurrentSamples.push(performance.now() - started);
  }
  report.renderer.concurrent_batch = stats(concurrentSamples);
  report.renderer.png_bytes = Object.fromEntries(inputs.map(({ id, firstPngBytes }) => [id, firstPngBytes]));
  // Sample memory during a separate load pass so OS polling does not time the renderer.
  rssTimer = setInterval(async () => {
    if (rss.running) return;
    rss.running = true;
    try {
      await sampleWindowsRss(executablePath, rss);
      rss.sampled++;
    } finally {
      rss.running = false;
    }
  }, 250);
  for (let batch = 0; batch < 6; batch++) {
    await Promise.all(Array.from({ length: concurrency }, (_, index) =>
      renderer.render(inputs[(batch + index) % inputs.length].html)));
  }
  clearInterval(rssTimer);
  await sampleWindowsRss(executablePath, rss);
  report.renderer.peak_aggregate_browser_tree_rss_bytes = rss.peakBytes || null;
  report.renderer.rss_load_samples = rss.sampled;
  report.renderer.node_rss_bytes_after_load = process.memoryUsage().rss;
  report.renderer.rss_method = process.platform === 'win32'
    ? '250ms PowerShell Win32_Process WorkingSetSize sum for processes matching the configured Chromium executable path; short-lived peaks may be missed.'
    : 'Not collected; this benchmark currently measures the Windows process tree.';
} finally {
  clearInterval(rssTimer);
  await renderer.close();
}
const chromiumPath = process.env.BOP_CHROMIUM ?? process.env.BOP_CHROMIUM_PATH;
report.disk = {
  chromium_executable_bytes: chromiumPath ? (await stat(chromiumPath).catch(() => null))?.size ?? null : null,
  chromium_distribution_bytes: chromiumPath ? await diskBytes(path.dirname(chromiumPath)) : null,
  playwright_package_bytes: await diskBytes(path.join(import.meta.dirname, 'node_modules/playwright')).catch(() => null),
  playwright_core_package_bytes: await diskBytes(path.join(import.meta.dirname, 'node_modules/playwright-core')).catch(() => null),
  browser_cache_bytes: await diskBytes(path.join(process.env.LOCALAPPDATA ?? '', 'ms-playwright')).catch(() => null),
};
report.limitations = [
  'Local single-run timings; they are not Telegram delivery or device-visible latency.',
  'Browser-tree RSS uses periodic Windows process working-set samples and may miss brief peaks.',
  'Disk totals describe installed local dependencies and browser cache, not download transfer size.',
];
await (await import('node:fs/promises')).mkdir(path.dirname(output), { recursive: true });
await (await import('node:fs/promises')).writeFile(output, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify(report, null, 2));
