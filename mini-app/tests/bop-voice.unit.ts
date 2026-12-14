import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { choose, lines, outcome, select, summary } from "../src/next/bop-live/voice";

test("только согласованные реплики из банка Бопа", () => {
  const bank = JSON.parse(readFileSync("../docs/design/bop-character/voice/bop_mvp_v0.2.json", "utf8"));
  for (const [id, text] of Object.entries(lines)) {
    expect(bank.entries).toContainEqual(expect.objectContaining({
      id: "BOP-" + id.padStart(3, "0"), text, copy_status: "wording_approved",
    }));
  }
});

test("статус ответа, помощь и итоги не подменяют друг друга", () => {
  expect(outcome(true, 1, false)).toBe("correct");
  expect(outcome(true, 2, false)).toBe("repair");
  expect(outcome(true, 2, true)).toBe("assisted");
  expect(outcome(false, 2, true)).toBe("review");
  expect(choose("assisted", [])).toBeUndefined();
  expect(summary(0, 0, 0)).toBe("finish");
  expect(summary(5, 0, 0, true)).toBe("finish");
  expect(summary(5, 3, 4)).toBe("mixed");
  expect(summary(5, 4, 5)).toBe("allCorrect");
  expect(summary(3, 3, 3)).toBe("strong");
  expect(choose("strong", [6, 7, 8])).toBeUndefined();
  expect(summary(4, 4, 4)).toBe("strongLong");
  expect(choose(summary(5, 5, 5), [])).toBe(1);
});

test("учитываются только показанные фразы, повторный монтаж не расходует жест", () => {
  select("welcome", "hidden");
  const first = select("welcome", "visible");
  expect(first.id).toBe(120);
  first.record();
  first.record();
  expect(select("welcome", "visible").repeated).toBe(true);
  expect(select("welcome", "another").id).toBeUndefined();
  const ids = new Set<number>();
  for (let i = 0; i < 5; i++) {
    const next = select("strongLong", String(i));
    expect(next.id).toBeDefined();
    expect(next.variant).toBe(i % 3);
    ids.add(next.id!);
    next.record();
  }
  expect(ids.size).toBe(5);
  expect(select("welcome", "later").id).toBe(120);
  expect(choose("correct", [126, 127])).toBeUndefined();
});



test("жест выбирается при показе и не повторяется до исчерпания вариантов", () => {
  const gestures = new Set<string>();
  for (let i = 0; i < 4; i++) {
    const reaction = select("correct", "task-" + i);
    reaction.record();
    gestures.add(reaction.pose);
    expect(select("correct", "task-" + i).pose).toBe(reaction.pose);
  }
  expect(gestures).toEqual(new Set(["approve", "mastery", "wait", "lean"]));
  const geometry = select("correct", "geometry", true);
  expect(geometry.pose).toBe("drawing");
  geometry.record();
  expect(select("correct", "geometry-2", true).pose).not.toBe("drawing");
});
