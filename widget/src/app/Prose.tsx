import type { ComponentChildren } from "preact";

/**
 * Minimal, safe rendering of the answer text: paragraphs, bullet and numbered
 * lists, **bold** and [links](https://...). Builds nodes, never HTML strings.
 * Inside a block, runs of list lines become a list and the other lines a
 * paragraph, so "Lead line:\n- a\n- b" renders as a paragraph and a list.
 */
const BULLET = /^\s*[-*•] /;
const NUMBERED = /^\s*\d+[.)] /;

type Run = { kind: "p" | "ul" | "ol"; lines: string[] };

function kindOf(line: string): Run["kind"] {
  if (BULLET.test(line)) return "ul";
  if (NUMBERED.test(line)) return "ol";
  return "p";
}

function runs(block: string): Run[] {
  const out: Run[] = [];
  for (const line of block.split("\n")) {
    const kind = kindOf(line);
    const last = out[out.length - 1];
    if (last && last.kind === kind) last.lines.push(line);
    else out.push({ kind, lines: [line] });
  }
  return out;
}

export function Prose({ text }: { text: string }) {
  const blocks = text.trim().split(/\n{2,}/).filter((b) => b.trim() !== "");
  return (
    <>
      {blocks.flatMap((block, i) =>
        runs(block).map((run, r) => {
          const key = `${i}-${r}`;
          if (run.kind === "ul") {
            return (
              <ul key={key}>
                {run.lines.map((l, j) => (
                  <li key={j}>{inline(l.replace(BULLET, ""))}</li>
                ))}
              </ul>
            );
          }
          if (run.kind === "ol") {
            return (
              <ol key={key}>
                {run.lines.map((l, j) => (
                  <li key={j}>{inline(l.replace(NUMBERED, ""))}</li>
                ))}
              </ol>
            );
          }
          return (
            <p key={key}>
              {run.lines.map((l, j) => (
                <>
                  {j > 0 && <br />}
                  {inline(l)}
                </>
              ))}
            </p>
          );
        }),
      )}
    </>
  );
}

const INLINE = /\*\*([^*]+)\*\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g;

function inline(text: string): ComponentChildren {
  const out: ComponentChildren[] = [];
  let last = 0;
  INLINE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1] !== undefined) out.push(<strong>{m[1]}</strong>);
    else
      out.push(
        <a href={m[3]} target="_blank" rel="noopener noreferrer">
          {m[2]}
        </a>,
      );
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
