import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const base = process.env.NEXT_URL || "http://127.0.0.1:5173/next.html";
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;

const specUrl = new URL(
  "../../docs/design/bop-character/voice/bop_mvp_v0.2.json",
  import.meta.url,
);
const spec = JSON.parse(await readFile(specUrl, "utf8"));
const source = await readFile(
  new URL("../src/next/BopBeat.tsx", import.meta.url),
  "utf8",
);
const approved = new Map(
  spec.entries
    .filter((entry) => entry.copy_status === "wording_approved")
    .map((entry) => [entry.id, entry]),
);

// Every BopBeat line must remain an exact, approved phrase with its source condition.
const beats = [...source.matchAll(/^\s*(\w+):\s*\{([^}]*)\}/gm)];
const mappedPhrases = beats.flatMap(([, event, body]) => {
  const lineMatch = body.match(/\bline:\s*("(?:[^"\\]|\\.)*")/);
  if (!lineMatch) return [];
  const id = body.match(/\bid:\s*"([^"]+)"/)?.[1];
  assert.ok(id, `${event}: line has no BOP id`);
  const line = JSON.parse(lineMatch[1]);
  const entry = approved.get(id);
  assert.ok(entry, `${event}: ${id} is not wording_approved in the voice spec`);
  assert.equal(line, entry.text, `${event}: phrase differs from ${id}`);
  assert.ok(entry.condition?.trim(), `${id}: missing approved-use condition`);
  return [{ event, id, line, condition: entry.condition }];
});
assert.ok(mappedPhrases.length, "No BopBeat phrases found to verify.");
if (process.argv.includes("--static-only")) {
  console.log(
    `BopBeat source: ${mappedPhrases.length} approved phrase/condition mappings verified.`,
  );
  process.exit(0);
}

const browser = await chromium.launch({ executablePath });
const failures = [];
const pageErrors = [];
const successes = [];
const fixedNow = Date.parse("2026-01-15T12:00:00+03:00");
const runItem = (id, no, overrides = {}) => ({
  id,
  no,
  correct: true,
  hinted: false,
  attempts: 1,
  ...overrides,
});
function stateSeed({
  history = [],
  active = null,
  motion = true,
  lastAwards = [],
} = {}) {
  return {
    version: 1,
    prefs: { avatar: "avatar", title: "Новичок", goal: 5, motion },
    xp: 0,
    streak: 0,
    todaySolved: 0,
    weekXp: 0,
    history,
    mastery: [],
    active,
    lastAwards,
  };
}
function run(id, day, xp = 0, items = [runItem("6-1", 6)]) {
  return {
    id,
    day,
    mode: "practice",
    title: "Тренировка",
    correct: items.filter((item) => item.correct).length,
    independent: items.filter(
      (item) => item.correct && !item.hinted && item.attempts === 1,
    ).length,
    attempts: items.reduce((sum, item) => sum + item.attempts, 0),
    total: items.length,
    xp,
    score: 0,
    items,
  };
}

async function openContext({
  width = 390,
  height = 844,
  reducedMotion = "no-preference",
  seed = stateSeed(),
  lastVisit,
  fixedTime,
  route = "home",
} = {}) {
  const context = await browser.newContext({
    viewport: { width, height },
    isMobile: true,
    hasTouch: true,
    locale: "ru-RU",
    timezoneId: "Europe/Moscow",
    reducedMotion,
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.addInitScript(
    ({ initialState, lastVisitValue }) => {
      localStorage.setItem(
        "bop.next.training.v1",
        JSON.stringify(initialState),
      );
      if (lastVisitValue !== undefined)
        localStorage.setItem("bop.next.lastVisit", String(lastVisitValue));
    },
    { initialState: seed, lastVisitValue: lastVisit },
  );
  if (fixedTime) await page.clock.install({ time: new Date(fixedTime) });
  await page.goto(`${base}#${route}`);
  await page.locator(".nx-main").waitFor({ state: "visible" });
  return { context, page };
}
async function check(name, fn) {
  try {
    console.log(`Checking ${name}...`);
    await fn();
    successes.push(name);
  } catch (error) {
    failures.push(`${name}: ${error.stack || error.message}`);
  }
}
async function closeContext(context) {
  await context.close();
}

try {
  await check("return after 24 hours and early-return guard", async () => {
    const now = Date.now();
    const late = await openContext({ lastVisit: now - 25 * 60 * 60 * 1000 });
    assert.equal(
      await late.page.locator(".bop-beat").getAttribute("data-bop-event"),
      "return",
    );
    assert.equal(
      await late.page.locator(".bop-beat").getAttribute("data-voice"),
      "BOP-106",
    );
    assert.equal(
      (await late.page.locator(".bop-line").innerText()).trim(),
      approved.get("BOP-106").text,
    );
    await closeContext(late.context);

    const early = await openContext({ lastVisit: now - 23 * 60 * 60 * 1000 });
    assert.equal(
      await early.page.locator(".bop-beat").getAttribute("data-bop-event"),
      "welcome",
    );
    assert.equal(
      await early.page.locator(".bop-beat").getAttribute("data-voice"),
      "BOP-120",
    );
    await closeContext(early.context);
  });

  await check("unfinished training takes precedence on return", async () => {
    const active = {
      mode: "practice",
      title: "Продолжить",
      ids: ["6-1"],
      entries: {},
      index: 0,
      startedAt: fixedNow,
      deadline: null,
    };
    const { context, page } = await openContext({
      seed: stateSeed({ active }),
      lastVisit: Date.now() - 3 * 86_400_000,
    });
    assert.equal(
      await page.locator(".bop-beat").getAttribute("data-bop-event"),
      "resume",
    );
    assert.equal(
      await page.locator(".bop-beat").getAttribute("data-voice"),
      "BOP-116",
    );
    await page.getByRole("button", { name: "Продолжить" }).first().click();
    await page.waitForURL(/#solve$/);
    await page.locator("#next-answer").waitFor();
    await closeContext(context);
  });

  await check(
    "league promotion appears only after the weekly boundary",
    async () => {
      const fixture = [run("promotion-fixture", "2026-11-29", 1000)];
      const before = await openContext({
        seed: stateSeed({ history: fixture }),
        route: "league",
        fixedTime: "2026-11-29T12:00:00+03:00",
      });
      await before.page.locator(".arena-duel").waitFor();
      assert.equal(
        await before.page.locator("#arena-league-title").innerText(),
        "Бронзовая лига",
      );
      assert.equal(
        await before.page.locator(".arena-promoted").count(),
        0,
        "current-week XP must not promote early",
      );
      await closeContext(before.context);

      const after = await openContext({
        seed: stateSeed({ history: fixture }),
        route: "league",
        fixedTime: "2026-11-30T12:00:00+03:00",
      });
      await after.page.locator(".arena-duel").waitFor();
      assert.equal(
        await after.page.locator("#arena-league-title").innerText(),
        "Серебряная лига",
      );
      assert.equal(
        await after.page
          .locator(".arena-promoted .bop-beat")
          .getAttribute("data-bop-event"),
        "promotion",
      );
      await closeContext(after.context);
    },
  );

  await check(
    "mastery trophy opens on a real three-day result signal",
    async () => {
      const history = [
        run("prior-2", "2026-01-14", 12, [
          runItem("6-2", 6),
          runItem("7-1", 7, { correct: false }),
        ]),
        run("prior-1", "2026-01-13", 12, [
          runItem("6-1", 6),
          runItem("7-2", 7, { correct: false }),
        ]),
      ];
      const active = {
        mode: "practice",
        title: "Третий вариант типа",
        ids: ["6-3"],
        entries: {},
        index: 0,
        startedAt: fixedNow,
        deadline: null,
      };
      const { context, page } = await openContext({
        seed: stateSeed({ history, active }),
        route: "solve",
        fixedTime: fixedNow,
      });
      await page.locator("#next-answer").fill("3");
      await page
        .getByRole("button", { name: "Проверить", exact: true })
        .click();
      await page.locator(".ln-correct").waitFor();
      await page.locator(".ln-next").click();
      await page.waitForURL(/#result$/);
      await page.locator(".ln-result-evidence").waitFor();
      assert.match(
        await page.locator(".ln-result-evidence").innerText(),
        /Было\s+2\s+Стало\s+3/,
      );
      assert.equal(
        await page
          .locator(".ln-result-hero .bop-beat")
          .getAttribute("data-bop-event"),
        "strong",
      );
      await page.locator(".nx-award-alert").click();
      await page.getByRole("dialog").waitFor();
      for (let index = 0; index < 5; index++) {
        if (
          (await page
            .getByRole("dialog")
            .locator("#nx-aw-reveal-title")
            .innerText()) === "№6 · Мастер"
        )
          break;
        await page.getByRole("button", { name: "Забрать" }).click();
      }
      assert.equal(
        await page
          .getByRole("dialog")
          .locator("#nx-aw-reveal-title")
          .innerText(),
        "№6 · Мастер",
      );
      assert.equal(
        await page
          .locator(".nx-aw-reveal .nx-aw-bop .bop-beat")
          .getAttribute("data-bop-event"),
        "mastery",
      );
      await page.getByRole("button", { name: "Забрать" }).click();
      await closeContext(context);
    },
  );

  await check(
    "system and profile reduced-motion settings suppress pose cuts",
    async () => {
      const system = await openContext({
        reducedMotion: "reduce",
        route: "studio",
      });
      await system.page.locator("#studio-bop").scrollIntoViewIfNeeded();
      await system.page
        .getByRole("button", { name: "Сильный результат" })
        .click();
      const beat = system.page.locator("#studio-bop .bop-beat");
      assert.equal(await beat.getAttribute("data-bop-final"), "true");
      assert.equal(await beat.locator(".bop-lead").count(), 0);
      await closeContext(system.context);

      const profile = await openContext({ route: "profile" });
      await profile.page
        .getByRole("button", { name: "Настройки профиля" })
        .click();
      await profile.page.getByRole("switch").click();
      await profile.page.keyboard.press("Escape");
      await profile.page.goto(`${base}#home`);
      await profile.page.locator(".nx-today").waitFor();
      assert.equal(
        await profile.page.locator(".nx").getAttribute("data-motion"),
        "off",
      );
      assert.equal(
        await profile.page
          .locator(".nx-today .bop-beat")
          .getAttribute("data-bop-final"),
        "true",
      );
      assert.equal(
        await profile.page.locator(".nx-today .bop-lead").count(),
        0,
      );
      await closeContext(profile.context);
    },
  );

  await check("320px layouts do not overflow", async () => {
    for (const route of ["home", "profile", "league", "studio"]) {
      const { context, page } = await openContext({ width: 320, route });
      await page.evaluate(() => document.fonts.ready);
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
        `${route} overflows at 320px`,
      );
      await closeContext(context);
    }
  });

  assert.deepEqual(pageErrors, [], "uncaught browser errors");
  console.log(
    `BopBeat source: ${mappedPhrases.length} approved phrase/condition mappings verified.`,
  );
  console.log(
    `Browser: ${successes.length} scenarios passed (${successes.join("; ")}).`,
  );
} finally {
  await browser.close();
}
if (failures.length) {
  console.error(failures.join("\n\n"));
  process.exitCode = 1;
}
