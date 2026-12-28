/**
 * Incremental decoder for the OpenAI-style SSE stream of POST /widget/v1/chat.
 *
 * Frames look like `data: {"choices":[{"delta":{"content":"..."}}]}` followed
 * by a blank line, and the stream ends with `data: [DONE]`. Several `data:`
 * lines in one event are joined with "\n" (SSE spec). Malformed payloads are
 * skipped so one bad frame never breaks the answer.
 */
export type SseFrame =
  | { type: "delta"; content: string }
  | { type: "done" }
  | { type: "error"; message: string };

export class SseDecoder {
  private buffer = "";
  private data: string[] = [];

  push(chunk: string): SseFrame[] {
    this.buffer += chunk;
    const out: SseFrame[] = [];
    let newline: number;
    while ((newline = this.buffer.indexOf("\n")) >= 0) {
      let line = this.buffer.slice(0, newline);
      this.buffer = this.buffer.slice(newline + 1);
      if (line.endsWith("\r")) line = line.slice(0, -1);
      this.line(line, out);
    }
    return out;
  }

  /** Flush whatever is left when the stream closes. */
  end(): SseFrame[] {
    const out: SseFrame[] = [];
    if (this.buffer) {
      const rest = this.buffer.replace(/\r$/, "");
      this.buffer = "";
      this.line(rest, out);
    }
    this.dispatch(out);
    return out;
  }

  private line(line: string, out: SseFrame[]): void {
    if (line === "") {
      this.dispatch(out);
      return;
    }
    if (line.startsWith(":")) return; // comment / keep-alive
    const colon = line.indexOf(":");
    if (colon < 0) return; // a field name alone carries nothing we use
    const field = line.slice(0, colon);
    let value = line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "data") this.data.push(value);
  }

  private dispatch(out: SseFrame[]): void {
    if (this.data.length === 0) return;
    const payload = this.data.join("\n");
    this.data = [];
    const frame = interpret(payload);
    if (frame) out.push(frame);
  }
}

function interpret(payload: string): SseFrame | null {
  if (payload.trim() === "[DONE]") return { type: "done" };
  let parsed: unknown;
  try {
    parsed = JSON.parse(payload);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object") return null;
  const record = parsed as Record<string, unknown>;
  if (record.error && typeof record.error === "object") {
    const message = (record.error as Record<string, unknown>).message;
    return { type: "error", message: typeof message === "string" ? message : "error" };
  }
  const choices = record.choices;
  if (!Array.isArray(choices) || !choices[0] || typeof choices[0] !== "object") return null;
  const choice = choices[0] as Record<string, unknown>;
  const delta = (choice.delta ?? choice.message) as Record<string, unknown> | undefined;
  const content = delta && typeof delta === "object" ? delta.content : undefined;
  if (typeof content !== "string" || content === "") return null;
  return { type: "delta", content };
}
