/**
 * Splits an answer into its prose and the sources block the backend appends
 * (backend/api/chat.py render_sources_section):
 *
 *   list:      "\n\n---\n**Fuentes**\n- [doc.pdf p.7]"
 *   collapsed: "\n\n<details><summary>Fuentes (1)</summary>\n\n- [doc.pdf p.7]\n\n</details>"
 *
 * Web sources use the title "Fuentes web (no verificadas)" and lines
 * "[title](url)" (backend/web_search.py web_source_lines).
 */
export interface Source {
  label: string;
  url?: string;
  web: boolean;
}

export interface SplitAnswer {
  body: string;
  sources: Source[];
}

const TITLE = "(Fuentes|Fuentes web \\(no verificadas\\))";
const BLOCK_START = new RegExp(`\\n\\n(?:---\\n\\*\\*${TITLE}\\*\\*\\n|<details><summary>${TITLE} \\(\\d+\\)</summary>\\n\\n)`, "g");
const LIST_BLOCK = new RegExp(`^\\n\\n---\\n\\*\\*${TITLE}\\*\\*\\n(- [^\\n]*(?:\\n- [^\\n]*)*)`);
const DETAILS_BLOCK = new RegExp(
  `^\\n\\n<details><summary>${TITLE} \\(\\d+\\)</summary>\\n\\n((?:- [^\\n]*\\n)+)\\n</details>`,
);
// A trailing fragment that may grow into a block start while streaming.
const PARTIAL_TAIL = /\n\n(?:-{1,3}(?:\n\**[^\n]*)?|<[^\n]*)?$|\n$/;

export function splitAnswer(text: string, options: { partial?: boolean } = {}): SplitAnswer {
  BLOCK_START.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = BLOCK_START.exec(text))) {
    const parsed = parseBlocks(text.slice(match.index));
    if (parsed) return { body: text.slice(0, match.index), sources: parsed };
    if (options.partial) return { body: text.slice(0, match.index), sources: [] };
  }
  if (options.partial) return { body: text.replace(PARTIAL_TAIL, ""), sources: [] };
  return { body: text, sources: [] };
}

function parseBlocks(rest: string): Source[] | null {
  const sources: Source[] = [];
  while (rest.length > 0) {
    const block = LIST_BLOCK.exec(rest) ?? DETAILS_BLOCK.exec(rest);
    if (!block) return rest.trim() === "" ? sources : null;
    const web = block[1] !== "Fuentes";
    const lines = block[2].split("\n").filter((l) => l.startsWith("- "));
    for (const line of lines) sources.push(parseLine(line.slice(2).trim(), web));
    rest = rest.slice(block[0].length);
  }
  return sources;
}

function parseLine(line: string, web: boolean): Source {
  const link = /^\[(.+)\]\((\S+)\)$/.exec(line);
  if (link) {
    const url = safeUrl(link[2]);
    return url ? { label: link[1], url, web } : { label: link[1], web };
  }
  const tag = /^\[(.+)\]$/.exec(line);
  return { label: tag ? tag[1] : line, web };
}

function safeUrl(raw: string): string | null {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}
