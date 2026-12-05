import { useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { ArrowUpRight, Search, X } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { questions, topics } from "../questions";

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

const normalize = (value: string) =>
  value.toLocaleLowerCase("ru").replace(/ё/g, "е").trim();

function scoreMatch(label: string, value: string) {
  const text = normalize(label);
  const query = normalize(value);
  const index = text.indexOf(query);
  if (index >= 0) return 100 - index + (isWordStart(text, index) ? 30 : 0);
  const compact = query.replace(/\s+/g, "");
  return subsequence(text, compact, true) ?? subsequence(text, compact, false);
}

const entries = topics.map((title, index) => {
  const no = index + 1;
  return {
    no,
    title,
    variants: questions
      .filter((question) => question.no === no)
      .map((question) => question.type),
  };
});

function findTopics(query: string) {
  const value = normalize(query);
  if (!value) return [];
  const number = /^(?:№\s*)?(\d+)$/.exec(value);
  if (number) return entries.filter((entry) => entry.no === Number(number[1]));
  return entries
    .flatMap((entry) => {
      const match = scoreMatch(entry.title, value);
      const variant = Math.max(
        -Infinity,
        ...entry.variants.map((title) => scoreMatch(title, value) ?? -Infinity),
      );
      const score = Math.max(match ?? -Infinity, variant / 2);
      return Number.isFinite(score) ? [{ entry, score }] : [];
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, 6)
    .map(({ entry }) => entry);
}

export function TopicSearch({ onSelect }: { onSelect: (no: number) => void }) {
  const listId = useId();
  const field = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [focused, setFocused] = useState(false);
  const reduce = useReducedMotion();
  const results = findTopics(query);
  const expanded = focused && query.trim().length > 0;
  const optionId = (index: number) => listId + "-option-" + index;

  function select(no: number) {
    setQuery("");
    setActive(0);
    setFocused(false);
    onSelect(no);
  }

  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      setFocused(false);
      return;
    }
    if (!expanded || !results.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const direction = event.key === "ArrowDown" ? 1 : -1;
      setActive((active + direction + results.length) % results.length);
    }
    if (event.key === "Enter") {
      event.preventDefault();
      select(results[active].no);
    }
  }

  return (
    <div
      className="ln-search"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget))
          setFocused(false);
      }}
    >
      <div className="ln-search-field">
        <Search size={20} aria-hidden="true" />
        <input
          ref={field}
          type="text"
          role="combobox"
          aria-label="Номер или тема задания"
          aria-autocomplete="list"
          aria-expanded={expanded}
          aria-controls={expanded ? listId : undefined}
          aria-activedescendant={
            expanded && results[active] ? optionId(active) : undefined
          }
          value={query}
          onFocus={() => setFocused(true)}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
            setFocused(true);
          }}
          onKeyDown={keyDown}
          placeholder="Номер или тема задания"
          autoComplete="off"
        />
        {query && (
          <button
            type="button"
            className="ln-icon"
            aria-label="Очистить поиск"
            onClick={() => {
              setQuery("");
              setActive(0);
              field.current?.focus();
            }}
          >
            <X size={17} />
          </button>
        )}
      </div>
      <AnimatePresence>
        {expanded && (
          <motion.div
            className="ln-search-results"
            initial={reduce ? false : { opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? undefined : { opacity: 0 }}
            transition={{ duration: 0.14 }}
          >
            {results.length === 0 && <p role="status">Ничего не найдено</p>}
            <div id={listId} role="listbox" aria-label="Темы">
              {results.map(({ no, title }, index) => (
                <button
                  id={optionId(index)}
                  key={no}
                  type="button"
                  role="option"
                  tabIndex={-1}
                  aria-selected={index === active}
                  onPointerMove={() => setActive(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => select(no)}
                >
                  <span className="ln-mini-number">{no}</span>
                  <span>{title}</span>
                  <ArrowUpRight size={16} aria-hidden="true" />
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
