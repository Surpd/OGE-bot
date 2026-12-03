import { describe, expect, it } from "vitest";
import { questions, topics } from "../src/questions";
import { byId, checkAnswer, createSession } from "../src/session-model";

describe("offline question bank", () => {
  it("covers all 25 numbers and accepts all 57 canonical short answers", () => {
    expect(topics).toHaveLength(25);
    expect(questions).toHaveLength(63);
    expect(byId.size).toBe(63);
    for (const question of questions) {
      expect(question.prompt).not.toBe("");
      expect(question.solution).not.toBe("");
      if (question.format === "written") {
        expect(question.maxScore).toBe(2);
        expect(question.criteria).toHaveLength(3);
        expect(question.atlasId).toMatch(/^oge-part2-/);
        expect(question.source?.[0]).toMatch(/^https:\/\//);
        expect(checkAnswer(question, question.answer)).toBeNull();
      } else {
        expect(question.maxScore).toBe(1);
        expect(checkAnswer(question, question.answer), question.id).toBe(true);
      }
    }
  });

  it("only gives the written condition image before review", () => {
    expect(byId.get("22-1")?.image).toBeUndefined();
    expect(byId.get("22-1")?.solutionImage).toBe("22-1-solution.png");
    expect(byId.get("23-1")?.image).toBe("23-1-condition.png");
    expect(byId.get("23-1")?.solutionImage).toBeUndefined();
    expect(byId.get("24-1")?.solutionImage).toBe("24-1-solution.png");
  });

  it("compares exact decimals with either separator and accepts a Unicode minus", () => {
    expect(checkAnswer(byId.get("6-1")!, " +0010.5000 ")).toBe(true);
    expect(checkAnswer(byId.get("6-1")!, "10,50000000000001")).toBe(false);
    expect(checkAnswer(byId.get("9-2")!, "−03,50")).toBe(true);
    expect(checkAnswer(byId.get("6-1")!, "10.5 руб")).toBeNull();
    expect(checkAnswer(byId.get("6-1")!, "1e1")).toBeNull();
  });

  it("keeps sequence order and rejects invalid symbols, lengths, and duplicates", () => {
    expect(checkAnswer(byId.get("11-1")!, "312")).toBe(true);
    expect(checkAnswer(byId.get("11-1")!, "321")).toBe(false);
    expect(checkAnswer(byId.get("11-1")!, "311")).toBeNull();
    expect(checkAnswer(byId.get("11-1")!, "3 1 2")).toBeNull();
    expect(checkAnswer(byId.get("19-1")!, "11")).toBeNull();
    expect(checkAnswer(byId.get("1-2")!, "123")).toBeNull();
  });
});

describe("session setup", () => {
  it("discards unknown and duplicate IDs and persistently stores an exam deadline", () => {
    const exam = createSession(
      "exam",
      ["6-1", "unavailable", "6-1", "21-1"],
      "Экзамен",
      1000,
    );
    expect(exam.ids).toEqual(["6-1", "21-1"]);
    expect(exam.deadline).toBe(1000 + 235 * 60_000);
    expect(exam.entries).toEqual({});
    expect(
      createSession("practice", ["6-1"], "Практика", 1000).deadline,
    ).toBeNull();
  });
});
