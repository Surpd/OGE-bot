// Fuzzy match adapted from Kokonut UI Action Search Bar (MIT).
// Copyright (c) 2025 kokonutUI. License in next-docs/learning.md.
const wordBreak = /[\s\-_/.]/;
const isWordStart = (text: string, index: number) =>
  index === 0 || wordBreak.test(text[index - 1] ?? "");

function subsequence(text: string, query: string, preferWordStarts: boolean) {
  let score = 0;
  let previous: number | undefined;
  let from = 0;
  for (const character of query) {
    let index = text.indexOf(character, from);
    if (index < 0) return null;
    if (
      preferWordStarts &&
      (previous === undefined || index !== previous + 1)
    ) {
      for (let next = index; next < text.length; next++) {
        if (text[next] === character && isWordStart(text, next)) {
          index = next;
          break;
        }
      }
    }
    score += previous !== undefined && index === previous + 1 ? 6 : 1;
    score += isWordStart(text, index) ? 8 : 0;
    score -=
      previous === undefined ? index * 0.5 : (index - previous - 1) * 0.2;
    previous = index;
    from = index + 1;
  }
  return score;
}

export const normalize = (value: string) =>
  value.toLocaleLowerCase("ru").replace(/ё/g, "е").trim();

export function scoreMatch(label: string, value: string) {
  const text = normalize(label);
  const query = normalize(value);
  const index = text.indexOf(query);
  if (index >= 0) return 100 - index + (isWordStart(text, index) ? 30 : 0);
  const compact = query.replace(/\s+/g, "");
  return subsequence(text, compact, true) ?? subsequence(text, compact, false);
}
