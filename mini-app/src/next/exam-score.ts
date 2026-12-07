import { bank, type Run } from "../store";

/** Historical runs may refer to a question no longer present on this device. */
export function examMaximum(run: Pick<Run, "items" | "total">): number | undefined {
  if (!run.items.length || run.items.length !== run.total) return undefined;
  let points = 0;
  for (const item of run.items) {
    const limit = bank.get(item.id)?.maxScore;
    if (limit === undefined) return undefined;
    points += limit;
  }
  return points;
}
