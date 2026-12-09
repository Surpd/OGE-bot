import { chromium, webkit, expect } from '@playwright/test';
import { createServer } from 'node:http';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { extname, join, resolve, sep } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

const [build, fixturePath, outputPath, mode = 'after'] = process.argv.slice(2);
if (!build || !fixturePath || !outputPath || !['before', 'after'].includes(mode)) {
  throw Error('Usage: node scripts/visual-acceptance.mjs DIST GENERATED_DATA OUTPUT [before|after]');
}
const dist = resolve(build);
const { catalog, cases, assets } = JSON.parse(await readFile(join(fixturePath, 'cases.json'), 'utf8'));
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.woff2': 'font/woff2' };
const server = createServer(async (req, res) => {
  const path = resolve(dist, '.' + decodeURIComponent(new URL(req.url, 'http://localhost').pathname));
  if (!path.startsWith(dist + sep)) return res.writeHead(404).end();
  try {
    const bytes = await readFile(path);
    res.writeHead(200, { 'Content-Type': mime[extname(path)] ?? 'application/octet-stream' }).end(bytes);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((done) => server.listen(0, '127.0.0.1', done));
const base = `http://127.0.0.1:${server.address().port}/next.html?mode=server`;
const boot = {
  catalog,
  progress: { families: {}, skills: {}, history: [], errors: [] },
  arena: { day: '2026-12-09', xp: 0, streak: 0, daily_goal: { progress: 0, target: 5 },
    daily_challenges: [], weekly_challenges: [], territories: [],
    daily_challenge: { played: false, correct: null },
    league: { opted_in: false, participants: 0, rank: null, xp: 0, ends_on: '2026-12-12', entries: [] },
    season: { id: 'review', ends_on: '2026-12-12', progress: 0, target: 1 } },
  awards: [], preferences: { alias: '', avatar: 'avatar', motion: false, favorites: [] },
  capabilities: { written: true, exam_max: 19 },
};
const size = (width = 390, height = 780) => ({ width, height });
const failures = [];
const checks = {};
const engines = { chromium, webkit };

try {
  for (const [engine, browserType] of Object.entries(engines)) {
    if (process.env.BOP_VISUAL_ENGINE && process.env.BOP_VISUAL_ENGINE !== engine) continue;
    const browser = await browserType.launch({ executablePath: process.env[`PLAYWRIGHT_${engine.toUpperCase()}_EXECUTABLE_PATH`] });
    const folder = join(outputPath, mode, engine);
    await mkdir(folder, { recursive: true });
    let page;
    let issue, session, bootstrapDelay, captured;

    async function open(location, { data, theme = 'light', viewport = size(), slow = 0, state = 'initial' } = {}) {
      await page?.close();
      issue = data;
      session = issue?.[state] ?? null;
      bootstrapDelay = slow;
      captured = Date.now();
      page = await browser.newPage({ viewport, locale: 'ru-RU', reducedMotion: 'reduce', isMobile: true, hasTouch: true, deviceScaleFactor: 1 });
      page.setDefaultTimeout(7500);
      page.on('pageerror', (error) => failures.push(`${engine}/${location}: ${error.message}`));
      await page.addInitScript(({ theme, inset }) => {
        window.Telegram = { WebApp: { initData: 'visual-acceptance', ready() {}, expand() {}, contentSafeAreaInset: { top: 0, right: 0, bottom: inset, left: 0 } } };
        localStorage.setItem('bop.club.device.v1', JSON.stringify({ theme }));
        window.addEventListener('DOMContentLoaded', () => document.documentElement.style.setProperty('--tg-content-safe-area-inset-bottom', `${inset}px`));
      }, { theme, inset: engine === 'webkit' ? 34 : 24 });
      await page.route('**/api/mini-app/v1/**', async (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path.endsWith('/bootstrap')) {
          if (bootstrapDelay) await delay(bootstrapDelay);
          return route.fulfill({ json: { ...boot, active_session: session } });
        }
        if (assets[path]) return route.fulfill({ path: join(fixturePath, assets[path]), contentType: 'image/png' });
        if (path.endsWith('/draft')) {
          const { draft, revision } = route.request().postDataJSON();
          session = { ...session, item: { ...session.item, draft, draft_revision: revision } };
          return route.fulfill({ json: session });
        }
        if (issue && path === '/api/mini-app/v1/sessions/' + session.id) return route.fulfill({ json: session });
        if (issue) {
          const action = path.split('/').at(-1);
          if (action === 'answer') {
            session = String(route.request().postDataJSON().answer).replace(',', '.') === issue.answer.replace(',', '.') ? issue.correct : issue.wrong;
          } else if (action === 'next') session = issue.result;
          else if (issue[action]) session = issue[action];
          if (session) return route.fulfill({ json: session });
        }
        failures.push(`${engine}/${location}: Unexpected API request ${path}`);
        return route.fulfill({ status: 404, json: { detail: 'capture_route_not_found' } });
      });
      await page.goto(base + `&theme=${theme}#${location}`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    }

    async function shot(name, target = page.locator('main h1').first()) {
      await expect(target).toBeVisible();
      await expect(page.getByText('Загружаем материал…', { exact: true })).toHaveCount(0);
      await page.evaluate(async () => {
        await document.fonts.ready;
        await Promise.all([...document.images].filter((img) => img.getBoundingClientRect().width).map((img) => img.decode().catch(() => undefined)));
      });
      const metrics = await page.evaluate(() => ({
        footerClearance: (() => {
          const button = document.querySelector('.ln-solve-dock button');
          if (!button) return null;
          if (getComputedStyle(button.parentElement).position === 'static' && button.getBoundingClientRect().bottom > innerHeight) return null;
          return Math.round(innerHeight - button.getBoundingClientRect().bottom);
        })(),
        elapsed: performance.now(),
        overflow: Math.max(document.documentElement.scrollWidth - innerWidth, 0),
        mathErrors: document.querySelectorAll('.katex-error').length,
        unavailableMaterials: [...document.querySelectorAll('.ln-material-status')].map((node) => node.textContent).filter((value) => value.includes('Не удалось')),
        broken: [...document.images].filter((img) => img.loading !== 'lazy' && img.complete && !img.naturalWidth && img.getBoundingClientRect().width).map((img) => img.alt),
      }));
      if (mode === 'after' && metrics.footerClearance !== null && metrics.footerClearance < (engine === 'webkit' ? 34 : 24) - 1) failures.push('Footer clearance: ' + engine + '/' + name + ' ' + metrics.footerClearance);
      if (metrics.overflow > 1 || metrics.mathErrors || metrics.broken.length || metrics.unavailableMaterials.length) failures.push(`${engine}/${name}: ${JSON.stringify(metrics)}`);
      checks[`${engine}/${name}`] = { ...metrics, elapsed: Math.round(metrics.elapsed), width: page.viewportSize().width, height: page.viewportSize().height };
      await page.screenshot({ path: join(folder, name + '.png'), animations: 'disabled', timeout: 15000 });
      console.log(`${mode}/${engine}/${name}`);
    }

    async function picker(number, options) {
      await open(`practice?node=${number}`, options);
      const dialog = page.getByRole('dialog');
      await expect(dialog.getByRole('button', { name: 'Начать', exact: true })).toBeVisible();
      await expect(dialog.getByRole('button', { name: 'Начать', exact: true })).toBeInViewport();
      return dialog;
    }

    async function solve(key, options) {
      await open('solve', { data: cases[key], ...options });
      const heading = page.locator('.ln-solve h1').first();
      await expect(heading).toBeVisible();
      return heading;
    }

    async function graphShots() {
      for (const [name, theme, viewport] of [
        ['options', 'light', size()],
        ['dark', 'dark', size()],
        ['narrow-light', 'light', size(346, 650)],
        ['narrow-dark', 'dark', size(346, 650)],
      ]) {
        const heading = await solve('13-graph-options', { theme, viewport });
        const rows = page.locator('.ln-server-options[data-graphs] .ln-choice');
        await expect(rows).toHaveCount(4);
        await shot('solve-13-graph-' + name, heading);
        const last = rows.last();
        const dock = page.locator('.ln-solve-dock');
        await expect(last).toBeInViewport({ ratio: 1 });
        const [initialLastBox, initialDockBox] = await Promise.all([last.boundingBox(), dock.boundingBox()]);
        const initialFooterGap = initialDockBox.y - initialLastBox.y - initialLastBox.height;
        expect(initialFooterGap).toBeGreaterThanOrEqual(0);
        Object.assign(checks[engine + '/solve-13-graph-' + name], {
          initialFooterGap: Math.round(initialFooterGap * 10) / 10,
          initialLastCardBottom: Math.round((initialLastBox.y + initialLastBox.height) * 10) / 10,
        });
        const firstImage = rows.first().locator('img');
        const firstGraph = await firstImage.boundingBox();
        expect(firstGraph.width).toBeGreaterThanOrEqual(viewport.width - 80);
        const scale = firstGraph.width / await firstImage.evaluate((image) => image.naturalWidth);
        Object.assign(checks[engine + '/solve-13-graph-' + name], {
          graphOptions: await rows.count(),
          graphWidth: Math.round(firstGraph.width),
          endpointMarkerCssDiameter: Math.round(41 * scale * 10) / 10,
          endpointLabelCssEm: Math.round(58 * scale * 10) / 10,
        });
        const check = page.getByRole('button', { name: 'Проверить', exact: true });
        await page.getByRole('button', { name: /Увеличить графики/ }).click();
        const dialog = page.getByRole('dialog');
        await expect(dialog.getByRole('img')).toBeVisible();
        await dialog.getByRole('button', { name: 'Увеличить', exact: true }).click();
        await expect(dialog.getByRole('button', { name: 'Сбросить масштаб' })).toHaveText('150%');
        if (name === 'narrow-dark') await shot('detail-13-graph-narrow-dark', dialog);
        await dialog.getByRole('button', { name: 'Закрыть просмотр' }).click();
        await expect(dialog).toHaveCount(0);
        await last.evaluate((element) => element.scrollIntoView({ block: 'center' }));
        await expect(last).toBeInViewport({ ratio: 1 });
        await last.locator('label').click();
        await expect(last.getByRole('radio')).toBeChecked();
        await check.scrollIntoViewIfNeeded();
        await expect(check).toBeInViewport({ ratio: 1 });
        const [lastBox, checkBox] = await Promise.all([last.boundingBox(), check.boundingBox()]);
        expect(lastBox.y + lastBox.height).toBeLessThan(checkBox.y);
      }
    }

    try {
      if (mode === 'after' && process.env.BOP_VISUAL_GRAPHS_ONLY === '1') {
        await graphShots();
        continue;
      }
      let dialog = await picker(13);
      await shot('picker-13-closed', dialog);
      await dialog.getByRole('button', { name: /Квадратные неравенства/ }).click();
      await shot('picker-13-quadratic', dialog);
      if (mode === 'after') await dialog.getByRole('button', { name: /Настроить состав/ }).click();
      if (mode === 'after') await shot('picker-13-detail', dialog);
      await shot('picker-06-many-topics', await picker(6, { viewport: size(430, 830) }));
      await shot('picker-08-single-topic', await picker(8, { viewport: size(346, 650), theme: 'dark' }));
      if (mode === 'after') {
        const dark = await picker(13, { viewport: size(346, 650), theme: 'dark' });
        await shot('picker-13-overview-dark', dark);
        await dark.getByRole('button', { name: /Настроить состав/ }).click();
        await shot('picker-13-narrow-dark', dark);
        await dark.getByRole('checkbox').last().scrollIntoViewIfNeeded();
        await expect(dark.getByRole('button', { name: 'Начать', exact: true })).toBeInViewport();
      }
      const subset = ['06-fractions', '08-powers', '08-roots', '13-text-options', '13-graph-options', '20-written', '01-05-story'];
      for (const key of mode === 'before' ? subset : Object.keys(cases)) {
        if (mode === 'after' && key === '13-graph-options') continue;
        const heading = await solve(key);
        if (key === '01-05-story') await page.getByRole('tab', { name: /Таблица размеров/ }).click();
        await shot(`solve-${key}`, heading);
        if (mode === 'after' && ['07-number-line', '10-probability', '11-matching'].includes(key)) {
          await page.getByRole('button', { name: /На весь экран/ }).first().click();
          const stage = page.locator('.ln-viewer-stage');
          const frame = await stage.boundingBox();
          const image = await stage.locator('img').boundingBox();
          expect(image.x).toBeGreaterThanOrEqual(frame.x - 1);
          expect(image.x + image.width).toBeLessThanOrEqual(frame.x + frame.width + 1);
          await shot(`detail-${key}`, page.getByRole('dialog'));
        }
      }
      if (mode === 'before') continue;

      await open('practice', { slow: 2600 });
      await shot('state-loading', page.getByText('Загружаем твою практику…', { exact: true }));
      await expect(page.getByRole('heading', { name: 'Практика', exact: true })).toBeVisible();
      checks[`${engine}/delayed-bootstrap`] = { duration: Date.now() - captured, injectedNetworkDelay: 2600 };

      await solve('13-text-options', { theme: 'dark', viewport: size(430, 830) });
      await page.locator('.ln-options').getByRole('radio').first().click();
      await shot('state-selected-dark', page.locator('.ln-solve h1').first());
      await graphShots();

      await solve('06-fractions');
      const field = page.getByRole('textbox', { name: 'Ответ', exact: true });
      const check = page.getByRole('button', { name: 'Проверить', exact: true });
      await field.fill( String(cases['06-fractions'].answer === '999' ? 998 : 999));
      await check.click();
      await shot('state-wrong', page.getByText('Пока неверно. Осталась одна попытка.'));
      await field.fill(cases['06-fractions'].answer.replace('.', ','));
      await shot('state-retry', field);
      await check.click();
      const finish = page.getByRole('button', { name: 'К результату', exact: true });
      await shot('state-correct', finish);
      await finish.click();
      await shot('state-result', page.getByRole('heading', { name: 'Тренировка завершена', exact: true }));

      await solve('06-fractions');
      await page.getByRole('button', { name: 'Подсказка', exact: true }).click();
      await shot('state-hint', page.locator('.ln-hint'));
      await page.getByRole('button', { name: 'Разбор', exact: true }).click();
      await page.getByRole('button', { name: /Показать|Открыть/ }).last().click();
      await shot('state-solution', page.getByText('Разбор', { exact: true }).last());

      await solve('15-geometry', { theme: 'dark', viewport: size(346, 530) });
      await page.getByRole('button', { name: 'Показать клавиши' }).click();
      const keypad = page.getByRole('group', { name: 'Клавиатура' });
      await expect(keypad.getByRole('button', { name: '5', exact: true })).toBeVisible();
      await keypad.getByRole('button', { name: '5', exact: true }).click();
      await expect(page.getByRole('button', { name: 'Проверить', exact: true })).toBeInViewport();
      await shot('solve-15-keyboard-short-dark', keypad);
      await solve('19-statements', { theme: 'dark', viewport: size(430, 830) });
      await shot('solve-19-dark', page.locator('.ln-solve h1').first());
    } catch (error) {
      failures.push(`${engine}: ${error.message}`);
      await page?.screenshot({ path: join(folder, 'debug.png') }).catch(() => undefined);
    } finally {
      await browser.close();
    }
  }
} finally {
  await new Promise((done) => server.close(done));
}
await writeFile(join(outputPath, mode, 'checks.json'), JSON.stringify({ checks, failures }, null, 2));
if (failures.length) throw Error(failures.join('\n'));
