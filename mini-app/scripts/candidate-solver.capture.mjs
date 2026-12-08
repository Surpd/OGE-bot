import { chromium, expect } from "@playwright/test";
import { mkdir, mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
const dir = resolve("next-docs/candidate/solver");
await mkdir(dir, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH });
const base = process.env.MINI_APP_TEST_URL ?? "http://127.0.0.1:4215";
const record = async (name, fn, viewport = { width: 390, height: 780 }) => {
  const context = await browser.newContext({
    viewport, isMobile: true, hasTouch: true,
    recordVideo: { dir: await mkdtemp(join(tmpdir(), "bop-candidate-")), size: viewport },
    reducedMotion: "no-preference",
  });
  const page = await context.newPage();
  page.setDefaultTimeout(25000);
  const video = page.video();
  try {
    await fn(page);
    await context.close();
    await video.saveAs(join(dir, name + ".webm"));
  } finally { await context.close(); }
};
const pause = (page, ms = 750) => page.waitForTimeout(ms);
const capture = async (page, name) => {
  await page.evaluate(async () => { await Promise.allSettled([document.fonts.ready, ...Array.from(document.images, image => image.decode())]); });
  await page.screenshot({path:join(dir,name + ".png"), animations:"disabled"});
};
try {
  await record("solving-with-image", async page => {
    await page.addInitScript(() => {
      const now = Date.now();
      localStorage.setItem("bop.next.training.v1", JSON.stringify({
        version:1,prefs:{avatar:"avatar",title:"Новичок",goal:5,motion:true},
        xp:0,weekXp:0,streak:0,todaySolved:0,history:[],mastery:[],lastAwards:[],
        active:{mode:"practice",ids:["15-1"],index:0,title:"Треугольники",entries:{},startedAt:now,deadline:null},
      }));
      localStorage.setItem("bop.club.device.v1",JSON.stringify({theme:"light", count:3}));
    });
    await page.goto(base + "/next.html?demo=1#solve");
    const open = page.getByRole("button",{name:/На весь экран.*Рисунок к заданию №15/});
    await expect(open).toBeVisible({ timeout: 25000 });
    await capture(page,"geometry-light-390");
    await pause(page);
    await open.tap();
    const dialog = page.getByRole("dialog",{name:"Рисунок к заданию №15"});
    await dialog.getByRole("button",{name:"Увеличить",exact:true}).tap();
    await dialog.getByRole("button",{name:"Увеличить",exact:true}).tap();
    await pause(page);
    await capture(page,"geometry-zoom-390");
    await dialog.getByRole("button",{name:"Закрыть просмотр"}).tap();
    await page.getByRole("textbox",{name:"Ответ",exact:true}).tap();
    const keypad = page.getByRole("group",{name:"Клавиатура"});
    await keypad.getByRole("button",{name:"0",exact:true}).tap();
    await keypad.getByRole("button",{name:"Запятая"}).tap();
    await keypad.getByRole("button",{name:"5",exact:true}).tap();
    await capture(page,"geometry-keypad-390");
    await pause(page);
    await page.getByRole("button",{name:"Проверить",exact:true}).tap();
    await expect(page.getByText(/Верно! Ответ/)).toBeVisible();
    await pause(page,1100);
  });
  if (!process.argv.includes("--image-only")) await record("training-and-earned-award",async page=>{
    await page.addInitScript(() => {
      localStorage.setItem("bop.club.device.v1",JSON.stringify({theme:"light",count:3}));
      localStorage.removeItem("bop.next.training.v1");
    });
    await page.goto(base + "/next.html#home");
    await page.getByRole("navigation",{name:"Основная навигация"}).getByRole("button",{name:"Практика",exact:true}).tap();
    await page.getByRole("button",{name:"Тренировки",exact:true}).tap();
    await page.getByRole("button",{name:"Начать",exact:true}).tap();
    const input=page.getByRole("textbox",{name:"Ответ",exact:true});
    for (const [index,answer] of ["10,5","18,87","3"].entries()){
      if(index) await page.getByRole("button",{name:"Следующее задание"}).tap();
      await input.fill(answer);
      await page.getByRole("button",{name:"Проверить",exact:true}).tap();
      await expect(page.getByText(/Верно! Ответ/)).toBeVisible();
      await pause(page,600);
    }
    await page.getByRole("button",{name:"К результату"}).tap();
    const award = page.getByRole("button",{name:/Открыта награда/});
    await expect(award).toBeVisible({ timeout: 25000 });
    await capture(page,"training-result-light-390");
    const changes = page.getByRole("heading", { name: "Типы на маршруте" });
    await changes.scrollIntoViewIfNeeded();
    await capture(page,"training-result-details-390");
    await pause(page);
    await award.tap();
    await expect(page.getByRole("dialog")).toBeVisible();
    await pause(page,1300);
    await capture(page,"earned-award-light-390");
    const collect = page.getByRole("button",{name:"Забрать",exact:true});
    for (let count = 0; count < 12 && await collect.isVisible(); count++) {
      await collect.tap();
      await pause(page,360);
    }
    await expect(collect).toBeHidden();
    await page.getByRole("navigation",{name:"Основная навигация"}).getByRole("button",{name:"Практика",exact:true}).tap();
    const route = page.getByRole("button",{name:"Маршрут",exact:true});
    if (await route.isVisible()) await route.tap();
    const node=page.locator("#practice-node-6 button");
    await node.scrollIntoViewIfNeeded();
    await expect(node).toHaveClass(/pp-in-progress|pp-mastered/);
    await capture(page,"route-after-training-390");
    await pause(page,1300);
  });
} finally { await browser.close(); }
