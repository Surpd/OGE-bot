import { useEffect, useRef, useState } from "react";
import Keyboard from "react-simple-keyboard";
import type { KeyboardReactInterface } from "react-simple-keyboard";
import "react-simple-keyboard/build/css/index.css";

export type NumericInputPolicy = {
  instruction: string;
  digits?: string;
  minus?: boolean;
  decimal?: boolean;
};

export function answerReady(
  input: "numeric" | "choice" | "code" | "matching",
  draft: string,
  policy: NumericInputPolicy,
  options: {
    count?: number;
    choices?: string[];
    multiple?: boolean;
    minLength?: number;
    maxLength?: number;
    unique?: boolean;
    ignoreSpaces?: boolean;
  } = {},
): boolean {
  const value = options.ignoreSpaces ? draft.trim().replace(/[ \u00a0]/g, "") : draft.trim();
  if (!value) return false;
  if (options.choices && !options.multiple) return options.choices.includes(value);

  const allowed = policy.digits ?? (input === "matching" ? "123" : "0123456789");
  if (options.multiple || input === "matching" || input === "code") {
    const digits = [...value];
    const choices = options.choices ?? allowed;
    if (!digits.every((digit) => choices.includes(digit))) return false;
    const requireUnique = input === "matching" || options.multiple || options.unique;
    if (requireUnique && new Set(digits).size !== digits.length) return false;
    if (input === "matching") return value === draft && digits.length === (options.count ?? 3);
    return digits.length >= (options.minLength ?? 1) && digits.length <= (options.maxLength ?? 48);
  }
  if (input === "choice") return false;

  const normalized = value.replace("−", "-").replace("٫", ",");
  if (policy.minus === false && normalized.startsWith("-")) return false;
  const number = policy.decimal === false
    ? /^[+-]?\p{Nd}+$/u
    : /^[+-]?(?:\p{Nd}+(?:[,.]\p{Nd}+)?|[,.]\p{Nd}+)$/u;
  return number.test(normalized) && (!policy.digits || [...normalized].every((symbol) =>
    !/\p{Nd}/u.test(symbol) || allowed.includes(symbol),
  ));
}

const keyDisplay = { "{bksp}": "⌫", "-": "−" };
const keyAttributes = [
  {
    attribute: "type",
    value: "button",
    buttons: "0 1 2 3 4 5 6 7 8 9 - , {bksp}",
  },
  { attribute: "aria-label", value: "Удалить символ", buttons: "{bksp}" },
  { attribute: "aria-label", value: "Минус", buttons: "-" },
  { attribute: "aria-label", value: "Запятая", buttons: "," },
];

export function MatchingAnswer({
  policy,
  letters = ["А", "Б", "В"],
  options = ["1", "2", "3"],
  value,
  onChange,
}: {
  policy: NumericInputPolicy;
  letters?: string[];
  options?: string[];
  value: string;
  onChange: (value: string) => void;
}) {
  const [manual, setManual] = useState(false);
  return (
    <>
      {manual ? (
        <NumberAnswer policy={policy} value={value.replaceAll("_", "")} onChange={onChange} />
      ) : (
        <fieldset className="ln-answer-matching">
          <legend>Соответствия</legend>
          <div>
            {letters.map((letter, index) => (
              <label key={letter}>
                {letter}
                <select
                  aria-label={`Соответствие для ${letter}`}
                  value={value[index] === "_" ? "" : value[index] ?? ""}
                  onChange={(event) => {
                    const complete = letters.map((_, position) => (
                      position === index ? event.target.value || "_" : value[position] || "_"
                    ));
                    onChange(complete.join(""));
                  }}
                >
                  <option value="">—</option>
                  {options.map((number) => (
                    <option key={number} value={number} disabled={
                      letters.some((_, position) => position !== index && value[position] === number)
                    }>{number}</option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {!manual && policy.instruction && <p className="ln-format">{policy.instruction}</p>}
      <button type="button" className="ln-text-button ln-matching-toggle" onClick={() => setManual(!manual)}>
        {manual ? "Выбрать соответствия" : "Ввести цифры"}
      </button>
    </>
  );
}

export function NumberAnswer({
  policy,
  value,
  onChange,
}: {
  policy: NumericInputPolicy;
  value: string;
  onChange: (value: string) => void;
}) {
  const keyboard = useRef<KeyboardReactInterface | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [keypad, setKeypad] = useState(false);
  const available = [...(policy.digits ?? "0123456789")];
  const fullKeyboard = policy.digits === undefined;
  const symbols = [
    ...(policy.minus !== false ? ["-"] : []),
    ...(policy.decimal !== false ? [","] : []),
    "{bksp}",
  ];
  const restricted = [...available, ...symbols];
  const columns = Math.ceil(restricted.length / 3);
  const layout = {
    default: fullKeyboard
      ? [
          "7 8 9 {bksp}",
          policy.minus === false ? "4 5 6" : "4 5 6 -",
          policy.decimal === false ? "1 2 3 0" : "1 2 3 0 ,",
        ]
      : Array.from({ length: Math.ceil(restricted.length / columns) }, (_, row) =>
          restricted.slice(row * columns, (row + 1) * columns).join(" "),
        ),
  };
  useEffect(() => {
    const current = keyboard.current;
    const input = inputRef.current;
    if (!current || !input || current.getInput() === value) return;
    current.setInput(value);
    current.setCaretPosition(
      input.selectionStart ?? value.length,
      input.selectionEnd ?? value.length,
    );
  }, [value]);

  return (
    <>
      <label className="ln-field-label" htmlFor="next-answer">
        Ответ
      </label>
      <input
        id="next-answer"
        ref={inputRef}
        className="ln-answer-input"
        value={value}
        inputMode="none"
        autoComplete="off"
        maxLength={48}
        placeholder="Введи ответ"
        aria-describedby={policy.instruction ? "next-answer-help" : undefined}
        onFocus={() => setKeypad(true)}
        onClick={() => setKeypad(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setKeypad(false);
        }}
        onChange={(event) => onChange(event.target.value)}
        onSelect={(event) => {
          const input = event.currentTarget;
          keyboard.current?.setCaretPosition(
            input.selectionStart,
            input.selectionEnd,
          );
        }}
      />
      <div className="ln-input-meta">
        {policy.instruction && <p className="ln-format" id="next-answer-help">{policy.instruction}</p>}
        <button type="button" className="ln-text-button" aria-expanded={keypad} aria-controls="next-keypad" onClick={() => setKeypad((open) => !open)}>
          {keypad ? "Скрыть клавиши" : "Показать клавиши"}
        </button>
      </div>
      <div id="next-keypad" hidden={!keypad} className="ln-keypad" data-full={fullKeyboard || undefined} role="group" aria-label="Клавиатура">
        {keypad && (
          <Keyboard
            useButtonTag
            preventMouseDownDefault
            keyboardRef={(instance: KeyboardReactInterface) => {
              keyboard.current = instance;
              instance.setInput(value);
              const input = inputRef.current;
              if (input) instance.setCaretPosition(input.selectionStart, input.selectionEnd);
            }}
            layout={layout}
            display={keyDisplay}
            mergeDisplay
            buttonAttributes={keyAttributes}
            maxLength={48}
            onChange={(answer) => {
              onChange(answer);
              const caret = keyboard.current?.getCaretPosition() ?? answer.length;
              requestAnimationFrame(() =>
                inputRef.current?.setSelectionRange(caret, caret),
              );
            }}
          />
        )}
      </div>
    </>
  );
}
