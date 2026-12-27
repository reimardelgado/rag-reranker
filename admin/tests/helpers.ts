import { act } from "preact/test-utils";
import { vi } from "vitest";

export interface Call {
  url: string;
  method: string;
  headers: Record<string, string>;
  body: unknown;
}

export function json(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

/** A fetch mock that answers from a queue (or a router) and records every call. */
export function mockFetch(responses: Array<Response | ((call: Call) => Response)>) {
  const calls: Call[] = [];
  const fn = vi.fn(async (input: string | URL | Request, init: RequestInit = {}) => {
    const headers: Record<string, string> = {};
    new Headers(init.headers).forEach((v, k) => (headers[k] = v));
    let body: unknown = init.body;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        /* keep raw */
      }
    }
    const call: Call = { url: String(input), method: (init.method ?? "GET").toUpperCase(), headers, body };
    calls.push(call);
    const next = responses.shift();
    if (!next) throw new Error("unexpected request " + call.method + " " + call.url);
    return typeof next === "function" ? next(call) : next;
  });
  return { fetch: fn as unknown as typeof fetch, calls };
}

/** Same as mockFetch, but routes by "METHOD path" and keeps answering. */
export function routeFetch(routes: Record<string, (call: Call) => Response>) {
  const calls: Call[] = [];
  const fn = vi.fn(async (input: string | URL | Request, init: RequestInit = {}) => {
    const headers: Record<string, string> = {};
    new Headers(init.headers).forEach((v, k) => (headers[k] = v));
    let body: unknown = init.body;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        /* keep raw */
      }
    }
    const url = String(input);
    const call: Call = { url, method: (init.method ?? "GET").toUpperCase(), headers, body };
    calls.push(call);
    const path = url.replace(/\?.*$/, "");
    const handler = routes[call.method + " " + path];
    if (!handler) throw new Error("unexpected request " + call.method + " " + url);
    return handler(call);
  });
  return { fetch: fn as unknown as typeof fetch, calls };
}

export async function waitFor(check: () => void, timeout = 2000) {
  const start = Date.now();
  for (;;) {
    try {
      check();
      return;
    } catch (error) {
      if (Date.now() - start > timeout) throw error;
      await act(async () => {
        await new Promise((r) => setTimeout(r, 10));
      });
    }
  }
}

export function setValue(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, value: string) {
  el.value = value;
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}
