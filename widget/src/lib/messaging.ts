/**
 * postMessage protocol between the loader (host page) and the chat frame.
 * Both sides accept a message only when it comes from the one expected origin
 * (and, when known, the expected window) and has a known, well-formed shape.
 */
export const NS = "asistente-ibero";
export const VERSION = 1;

const HEX = /^#[0-9a-f]{6}$/i;

export interface LauncherTheme {
  action: string;
  onAction: string;
}

export type WidgetMessage =
  // loader -> frame
  | { ns: typeof NS; v: 1; type: "hello" }
  | { ns: typeof NS; v: 1; type: "open" }
  | { ns: typeof NS; v: 1; type: "close" }
  // frame -> loader
  | { ns: typeof NS; v: 1; type: "ready"; name?: string; position?: "bottom-right" | "bottom-left"; preset?: string; launcher?: LauncherTheme }
  | { ns: typeof NS; v: 1; type: "request-close" }
  | { ns: typeof NS; v: 1; type: "unread"; count: number }
  | { ns: typeof NS; v: 1; type: "resize"; height: number };

export type MessageType = WidgetMessage["type"];
type Payload<T extends MessageType> = Omit<Extract<WidgetMessage, { type: T }>, "ns" | "v" | "type">;

export function makeMessage<T extends MessageType>(type: T, payload?: Payload<T>): Extract<WidgetMessage, { type: T }> {
  return { ns: NS, v: VERSION, type, ...(payload ?? {}) } as Extract<WidgetMessage, { type: T }>;
}

export interface Expected {
  origin: string;
  source?: unknown;
}

export interface IncomingEvent {
  origin: string;
  source: unknown;
  data: unknown;
}

function validOrigin(origin: string): boolean {
  return /^https?:\/\/[^/\s]+$/.test(origin);
}

export function readMessage(event: IncomingEvent, expected: Expected): WidgetMessage | null {
  if (!validOrigin(expected.origin) || event.origin !== expected.origin) return null;
  if (expected.source !== undefined && event.source !== expected.source) return null;
  const d = event.data;
  if (!d || typeof d !== "object") return null;
  const m = d as Record<string, unknown>;
  if (m.ns !== NS || m.v !== VERSION || typeof m.type !== "string") return null;
  switch (m.type) {
    case "hello":
    case "open":
    case "close":
    case "request-close":
      return { ns: NS, v: 1, type: m.type };
    case "unread":
      return Number.isInteger(m.count) && (m.count as number) >= 0 && (m.count as number) < 1000
        ? { ns: NS, v: 1, type: "unread", count: m.count as number }
        : null;
    case "resize":
      return typeof m.height === "number" && Number.isFinite(m.height) && m.height > 0 && m.height < 10000
        ? { ns: NS, v: 1, type: "resize", height: Math.round(m.height) }
        : null;
    case "ready": {
      const out: Extract<WidgetMessage, { type: "ready" }> = { ns: NS, v: 1, type: "ready" };
      if (m.name !== undefined) {
        if (typeof m.name !== "string" || m.name.length > 80) return null;
        out.name = m.name;
      }
      if (m.position !== undefined) {
        if (m.position !== "bottom-right" && m.position !== "bottom-left") return null;
        out.position = m.position;
      }
      if (m.preset !== undefined) {
        if (m.preset !== "ceramica" && m.preset !== "cuaderno" && m.preset !== "habitual") return null;
        out.preset = m.preset;
      }
      if (m.launcher !== undefined) {
        const l = m.launcher as Record<string, unknown> | null;
        if (!l || typeof l !== "object" || !HEX.test(String(l.action)) || !HEX.test(String(l.onAction))) return null;
        out.launcher = { action: String(l.action), onAction: String(l.onAction) };
      }
      return out;
    }
    default:
      return null;
  }
}

/** Origin of a URL string, or null. */
export function originOf(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const origin = new URL(url).origin;
    return validOrigin(origin) ? origin : null;
  } catch {
    return null;
  }
}
