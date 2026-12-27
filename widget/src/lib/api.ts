import { SseDecoder } from "./sse";
import type { ChatMessage } from "./history";

export interface WidgetConfig {
  display_name?: string;
  greeting?: string;
  suggestions?: string[];
  tone?: string;
  theme?: unknown;
  sources_display?: string;
}

export class ConfigUnavailableError extends Error {}
export class SessionError extends Error {}
export class OfflineError extends Error {}
export class ServerError extends Error {
  constructor(public status: number) {
    super(`HTTP ${status}`);
  }
}
export class ChatStreamError extends Error {}
export class RateLimitedError extends Error {
  constructor(public retryAfter: number) {
    super(`rate limited ${retryAfter}s`);
  }
}

const DEFAULT_RETRY_AFTER = 10;
const MAX_RETRY_AFTER = 3600;
/** Renew the session when less than this is left. */
const REFRESH_MARGIN_MS = 60_000;

export function parseRetryAfter(value: string | null, nowMs: number): number {
  if (value == null) return DEFAULT_RETRY_AFTER;
  const trimmed = value.trim();
  let seconds: number;
  if (/^\d+$/.test(trimmed)) seconds = parseInt(trimmed, 10);
  else {
    const at = Date.parse(trimmed);
    if (Number.isNaN(at)) return DEFAULT_RETRY_AFTER;
    seconds = Math.ceil((at - nowMs) / 1000);
  }
  return Math.min(MAX_RETRY_AFTER, Math.max(1, seconds));
}

export interface WidgetApiOptions {
  base: string;
  key: string;
  fetch?: typeof fetch;
  now?: () => number;
}

export class WidgetApi {
  private readonly base: string;
  private readonly key: string;
  private readonly fetchImpl: typeof fetch;
  private readonly now: () => number;
  private token: string | null = null;
  private expiresAt = 0;

  constructor(options: WidgetApiOptions) {
    this.base = options.base.replace(/\/$/, "");
    this.key = options.key;
    this.fetchImpl = options.fetch ?? ((input, init) => fetch(input, init));
    this.now = options.now ?? Date.now;
  }

  private async request(url: string, init?: RequestInit): Promise<Response> {
    try {
      return await this.fetchImpl(url, { credentials: "omit", ...init });
    } catch (error) {
      if ((error as Error)?.name === "AbortError") throw error;
      if (typeof navigator !== "undefined" && navigator.onLine === false) throw new OfflineError("offline");
      throw new ServerError(0);
    }
  }

  private rateLimited(response: Response): RateLimitedError {
    return new RateLimitedError(parseRetryAfter(response.headers.get("Retry-After"), this.now()));
  }

  async getConfig(): Promise<WidgetConfig> {
    const response = await this.request(`${this.base}/config?key=${encodeURIComponent(this.key)}`);
    if (response.status === 404) throw new ConfigUnavailableError("not found");
    if (response.status === 429) throw this.rateLimited(response);
    if (!response.ok) throw new ServerError(response.status);
    return (await response.json()) as WidgetConfig;
  }

  private async session(force: boolean): Promise<string> {
    if (!force && this.token && this.expiresAt - this.now() > REFRESH_MARGIN_MS) return this.token;
    this.token = null;
    const response = await this.request(`${this.base}/session`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key: this.key }),
    });
    if (response.status === 404) throw new ConfigUnavailableError("not found");
    if (response.status === 429) throw this.rateLimited(response);
    if (!response.ok) throw new ServerError(response.status);
    const body = (await response.json()) as { token?: unknown; expires_in?: unknown };
    if (typeof body.token !== "string" || typeof body.expires_in !== "number") throw new SessionError("bad session");
    this.token = body.token;
    this.expiresAt = this.now() + body.expires_in * 1000;
    return this.token;
  }

  private post(token: string, messages: ChatMessage[], signal?: AbortSignal): Promise<Response> {
    return this.request(`${this.base}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ messages, stream: true }),
      signal,
    });
  }

  /** Streams the answer text. Retries once with a new session on 401. */
  async *chat(messages: ChatMessage[], signal?: AbortSignal): AsyncGenerator<string> {
    let response = await this.post(await this.session(false), messages, signal);
    if (response.status === 401) {
      response = await this.post(await this.session(true), messages, signal);
      if (response.status === 401) {
        this.token = null;
        throw new SessionError("unauthorized");
      }
    }
    if (response.status === 429) throw this.rateLimited(response);
    if (!response.ok) throw new ServerError(response.status);

    const type = response.headers.get("content-type") ?? "";
    if (type.includes("application/json")) {
      const body = (await response.json()) as { choices?: { message?: { content?: unknown } }[] };
      const content = body.choices?.[0]?.message?.content;
      if (typeof content !== "string") throw new ChatStreamError("bad body");
      yield content;
      return;
    }
    if (!response.body) throw new ChatStreamError("no body");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const sse = new SseDecoder();
    try {
      for (;;) {
        const { value, done } = await reader.read();
        const frames = done ? sse.end() : sse.push(decoder.decode(value, { stream: true }));
        for (const frame of frames) {
          if (frame.type === "delta") yield frame.content;
          else if (frame.type === "error") throw new ChatStreamError(frame.message);
          else return;
        }
        if (done) return;
      }
    } finally {
      reader.releaseLock?.();
    }
  }
}
