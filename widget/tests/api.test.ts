import { describe, expect, it, vi } from "vitest";
import {
  ChatStreamError,
  ConfigUnavailableError,
  RateLimitedError,
  SessionError,
  WidgetApi,
  parseRetryAfter,
} from "../src/lib/api";

type Call = { url: string; init?: RequestInit };

function json(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

function sse(...frames: string[]) {
  return new Response(frames.join(""), { status: 200, headers: { "content-type": "text/event-stream" } });
}

const delta = (c: string) => `data: ${JSON.stringify({ choices: [{ delta: { content: c } }] })}\n\n`;

function mockFetch(responses: Response[]) {
  const calls: Call[] = [];
  const fn = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), init });
    const next = responses.shift();
    if (!next) throw new Error("unexpected fetch " + String(url));
    return next;
  });
  return { fn: fn as unknown as typeof fetch, calls };
}

async function collect(it: AsyncIterable<string>) {
  let out = "";
  for await (const chunk of it) out += chunk;
  return out;
}

const MSGS = [{ role: "user" as const, content: "Hola" }];

describe("WidgetApi", () => {
  it("loads config with the site key and maps 404 to unavailable", async () => {
    const ok = mockFetch([json(200, { display_name: "A" })]);
    const api = new WidgetApi({ base: "/widget/v1", key: "pk_a b", fetch: ok.fn });
    await expect(api.getConfig()).resolves.toEqual({ display_name: "A" });
    expect(ok.calls[0].url).toBe("/widget/v1/config?key=pk_a%20b");

    const missing = mockFetch([json(404, { detail: "Not Found" })]);
    await expect(new WidgetApi({ base: "/widget/v1", key: "x", fetch: missing.fn }).getConfig()).rejects.toBeInstanceOf(
      ConfigUnavailableError,
    );
  });

  it("opens a session, streams the answer with the bearer token and reuses the token", async () => {
    const m = mockFetch([
      json(200, { token: "T1", expires_in: 1800 }),
      sse(delta("Hola"), delta(" íbero"), "data: [DONE]\n\n"),
      sse(delta("otra"), "data: [DONE]\n\n"),
    ]);
    const api = new WidgetApi({ base: "/widget/v1", key: "pk", fetch: m.fn, now: () => 0 });
    expect(await collect(api.chat(MSGS))).toBe("Hola íbero");
    expect(await collect(api.chat(MSGS))).toBe("otra");
    expect(m.calls.map((c) => c.url)).toEqual(["/widget/v1/session", "/widget/v1/chat", "/widget/v1/chat"]);
    expect(JSON.parse(String(m.calls[0].init?.body))).toEqual({ key: "pk" });
    const headers = new Headers(m.calls[1].init?.headers);
    expect(headers.get("authorization")).toBe("Bearer T1");
    expect(JSON.parse(String(m.calls[1].init?.body))).toEqual({ messages: MSGS, stream: true });
  });

  it("refreshes the token before it expires", async () => {
    let now = 0;
    const m = mockFetch([
      json(200, { token: "T1", expires_in: 1800 }),
      sse("data: [DONE]\n\n"),
      json(200, { token: "T2", expires_in: 1800 }),
      sse("data: [DONE]\n\n"),
    ]);
    const api = new WidgetApi({ base: "/w", key: "pk", fetch: m.fn, now: () => now });
    await collect(api.chat(MSGS));
    now = 1800_000 - 30_000; // 30 s left: inside the refresh margin
    await collect(api.chat(MSGS));
    expect(new Headers(m.calls[3].init?.headers).get("authorization")).toBe("Bearer T2");
  });

  it("on 401 gets a new token and retries exactly once", async () => {
    const m = mockFetch([
      json(200, { token: "OLD", expires_in: 1800 }),
      json(401, { detail: "Sesión no válida o caducada." }),
      json(200, { token: "NEW", expires_in: 1800 }),
      sse(delta("ok"), "data: [DONE]\n\n"),
    ]);
    const api = new WidgetApi({ base: "/w", key: "pk", fetch: m.fn, now: () => 0 });
    expect(await collect(api.chat(MSGS))).toBe("ok");
    expect(m.calls.map((c) => c.url)).toEqual(["/w/session", "/w/chat", "/w/session", "/w/chat"]);
    expect(new Headers(m.calls[3].init?.headers).get("authorization")).toBe("Bearer NEW");
  });

  it("gives up with a SessionError after a second 401", async () => {
    const m = mockFetch([
      json(200, { token: "A", expires_in: 1800 }),
      json(401, {}),
      json(200, { token: "B", expires_in: 1800 }),
      json(401, {}),
    ]);
    const api = new WidgetApi({ base: "/w", key: "pk", fetch: m.fn, now: () => 0 });
    await expect(collect(api.chat(MSGS))).rejects.toBeInstanceOf(SessionError);
    expect(m.calls).toHaveLength(4);
  });

  it("maps 429 on chat or session to RateLimitedError with the Retry-After wait", async () => {
    const chat = mockFetch([json(200, { token: "A", expires_in: 1800 }), json(429, {}, { "Retry-After": "12" })]);
    const err = await collect(new WidgetApi({ base: "/w", key: "pk", fetch: chat.fn }).chat(MSGS)).catch((e) => e);
    expect(err).toBeInstanceOf(RateLimitedError);
    expect((err as RateLimitedError).retryAfter).toBe(12);

    const session = mockFetch([json(429, {}, { "Retry-After": "3" })]);
    const err2 = await collect(new WidgetApi({ base: "/w", key: "pk", fetch: session.fn }).chat(MSGS)).catch((e) => e);
    expect(err2).toBeInstanceOf(RateLimitedError);
    expect((err2 as RateLimitedError).retryAfter).toBe(3);
  });

  it("turns a provider error frame into a ChatStreamError", async () => {
    const m = mockFetch([
      json(200, { token: "A", expires_in: 1800 }),
      sse(delta("parcial"), `data: ${JSON.stringify({ error: { message: "x" } })}\n\n`, "data: [DONE]\n\n"),
    ]);
    await expect(collect(new WidgetApi({ base: "/w", key: "pk", fetch: m.fn }).chat(MSGS))).rejects.toBeInstanceOf(
      ChatStreamError,
    );
  });
});

describe("parseRetryAfter", () => {
  it("reads seconds, HTTP dates and falls back to a default", () => {
    expect(parseRetryAfter("7", 0)).toBe(7);
    expect(parseRetryAfter("0", 0)).toBe(1);
    const now = Date.parse("2026-01-01T00:00:00Z");
    expect(parseRetryAfter("Thu, 01 Jan 2026 00:00:20 GMT", now)).toBe(20);
    expect(parseRetryAfter(null, 0)).toBe(10);
    expect(parseRetryAfter("pronto", 0)).toBe(10);
    expect(parseRetryAfter("999999", 0)).toBe(3600);
  });
});
