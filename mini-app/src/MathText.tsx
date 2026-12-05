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
        .split(/(\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\])/g)
        .map((part, index) =>
          part.startsWith("\\(") || part.startsWith("\\[") ? (
            <Formula
              key={index}
              value={part.slice(2, -2)}
              block={part.startsWith("\\[")}
            />
          ) : (
            part
          ),
        )}
    </span>
  );
}
