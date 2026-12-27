import { describe, expect, it } from "vitest";
import { SseDecoder } from "../src/lib/sse";

const frame = (content: string) =>
  `data: ${JSON.stringify({ choices: [{ index: 0, delta: { content } }] })}\n\n`;

describe("SseDecoder", () => {
  it("emits one delta per complete OpenAI-style frame", () => {
    const d = new SseDecoder();
    expect(d.push(frame("Hola") + frame(", mundo"))).toEqual([
      { type: "delta", content: "Hola" },
      { type: "delta", content: ", mundo" },
    ]);
  });

  it("joins frames split across chunks, including inside a UTF-8 word", () => {
    const d = new SseDecoder();
    const whole = frame("Cerámica íbera");
    const out = [...d.push(whole.slice(0, 7)), ...d.push(whole.slice(7, 30)), ...d.push(whole.slice(30))];
    expect(out).toEqual([{ type: "delta", content: "Cerámica íbera" }]);
  });

  it("accepts CRLF line endings", () => {
    const d = new SseDecoder();
    expect(d.push(frame("a").replace(/\n/g, "\r\n"))).toEqual([{ type: "delta", content: "a" }]);
  });

  it("joins multi-line data fields of one event with a newline", () => {
    const d = new SseDecoder();
    const json = JSON.stringify({ choices: [{ delta: { content: "x" } }] });
    // Two data lines form one payload joined by "\n", which is valid JSON
    // whitespace between ":" and "[".
    const cut = json.indexOf("[");
    const out = d.push(`data: ${json.slice(0, cut)}\ndata: ${json.slice(cut)}\n\n`);
    expect(out).toEqual([{ type: "delta", content: "x" }]);
  });

  it("reports [DONE] and ignores comments, other fields and empty deltas", () => {
    const d = new SseDecoder();
    const out = d.push(
      ": ping\n\nevent: message\nid: 3\n" +
        frame("fin") +
        `data: ${JSON.stringify({ choices: [{ delta: { role: "assistant" } }] })}\n\n` +
        "data: [DONE]\n\n",
    );
    expect(out).toEqual([{ type: "delta", content: "fin" }, { type: "done" }]);
  });

  it("skips malformed lines without throwing and keeps decoding", () => {
    const d = new SseDecoder();
    const out = d.push("data: {no es json\n\n" + "data: 42\n\n" + "basura sin dos puntos\n\n" + frame("ok"));
    expect(out).toEqual([{ type: "delta", content: "ok" }]);
  });

  it("surfaces provider error frames", () => {
    const d = new SseDecoder();
    const out = d.push(`data: ${JSON.stringify({ error: { message: "x", type: "provider_error" } })}\n\n`);
    expect(out).toEqual([{ type: "error", message: "x" }]);
  });

  it("flushes a final event that lacks the trailing blank line on end()", () => {
    const d = new SseDecoder();
    expect(d.push("data: [DONE]")).toEqual([]);
    expect(d.end()).toEqual([{ type: "done" }]);
  });
});
