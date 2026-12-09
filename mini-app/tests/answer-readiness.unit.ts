import { describe, expect, it } from "vitest";
import { answerReady } from "../src/next/answer-input";

describe("server answer readiness", () => {
  const numeric = { instruction: "" };

  it.each(["0", "−3", "0,5", "0.5", ",5", "+0"])("accepts a complete number %s", (value) => {
    expect(answerReady("numeric", value, numeric)).toBe(true);
  });

  it.each(["", " ", "-", "−,", "0,", "1/2", "2e1", "2.3.4"])("rejects malformed or partial numeric input %s", (value) => {
    expect(answerReady("numeric", value, numeric)).toBe(false);
  });

  it("requires an integer when the task requests a numerator", () => {
    const integer = { ...numeric, decimal: false };
    expect(answerReady("numeric", "0", integer)).toBe(true);
    expect(answerReady("numeric", "1.5", integer)).toBe(false);
  });

  it("uses the supplied choices and permits a nonempty distinct subset", () => {
    const choices = { choices: ["1", "2", "3"] };
    expect(answerReady("choice", "13", numeric, choices)).toBe(false);
    expect(answerReady("choice", "3", numeric, choices)).toBe(true);
    expect(answerReady("code", "13", numeric, { ...choices, multiple: true })).toBe(true);
    expect(answerReady("code", "11", numeric, { ...choices, multiple: true })).toBe(false);
    expect(answerReady("code", "4", numeric, { ...choices, multiple: true })).toBe(false);
  });

  it("requires a complete unambiguous matching and exact scenario code constraints", () => {
    expect(answerReady("matching", "_21", numeric)).toBe(false);
    expect(answerReady("matching", "121", numeric)).toBe(false);
    expect(answerReady("matching", "321", numeric)).toBe(true);
    const code = { ...numeric, digits: "123" };
    const exactThree = { minLength: 3, maxLength: 3 };
    expect(answerReady("code", "11", code, exactThree)).toBe(false);
    expect(answerReady("code", "111", code, exactThree)).toBe(true);
    expect(answerReady("code", "111", code, { ...exactThree, unique: true })).toBe(false);
    expect(answerReady("code", "06 45", numeric, { minLength: 4, maxLength: 8, ignoreSpaces: true })).toBe(true);
  });
});
