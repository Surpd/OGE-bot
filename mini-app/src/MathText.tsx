import katex from "katex";
import "katex/dist/katex.min.css";

export function Formula({
  value,
  block = false,
}: {
  value: string;
  block?: boolean;
}) {
  const html = katex.renderToString(value, {
    throwOnError: false,
    strict: false,
    displayMode: block,
    trust: false,
  });
  return (
    <span
      className={block ? "session-formula" : undefined}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

export function MathText({ text }: { text: string }) {
  return (
    <span className="session-math-text">
      {text
        .split(/(\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]|\$\$[^$]+\$\$|(?<!\$)\$[^$\n]+\$)/g)
        .map((part, index) =>
          index % 2 === 1 ? (
            <Formula
              key={index}
              value={part.startsWith("$") && !part.startsWith("$$")
                ? part.slice(1, -1)
                : part.slice(2, -2)}
              block={part.startsWith("\\[") || part.startsWith("$$")}
            />
          ) : (
            part
          ),
        )}
    </span>
  );
}
