import { makeMessage, originOf, readMessage } from "../lib/messaging";
import type { WidgetMessage } from "../lib/messaging";

/**
 * Frame side of the postMessage channel. The parent origin comes from
 * location.ancestorOrigins or document.referrer; if neither is available, the
 * first "hello" from window.parent fixes it (the backend's CSP
 * frame-ancestors already limits who can be that parent). Outgoing messages
 * always target that exact origin, never "*".
 */
export class FrameBridge {
  private parentOrigin: string | null;
  private queue: WidgetMessage[] = [];
  private listeners: ((m: WidgetMessage) => void)[] = [];
  readonly embedded: boolean;

  constructor(private win: Window = window) {
    this.embedded = win.parent !== win;
    const ancestors = (win.location as Location & { ancestorOrigins?: DOMStringList }).ancestorOrigins;
    this.parentOrigin = this.embedded ? originOf(ancestors?.[0]) ?? originOf(win.document.referrer) : null;
    if (this.embedded) win.addEventListener("message", this.onMessage);
  }

  private onMessage = (event: MessageEvent) => {
    if (this.parentOrigin === null && event.source === this.win.parent) {
      const probe = readMessage(event, { origin: event.origin, source: this.win.parent });
      if (probe?.type === "hello") this.parentOrigin = event.origin;
    }
    if (this.parentOrigin === null) return;
    const message = readMessage(event, { origin: this.parentOrigin, source: this.win.parent });
    if (!message) return;
    if (message.type === "hello") this.flush();
    for (const listener of this.listeners) listener(message);
  };

  private flush() {
    const pending = this.queue;
    this.queue = [];
    for (const m of pending) this.send(m);
  }

  send(message: WidgetMessage): void {
    if (!this.embedded) return;
    if (this.parentOrigin === null) {
      this.queue.push(message);
      return;
    }
    this.win.parent.postMessage(message, this.parentOrigin);
  }

  on(listener: (m: WidgetMessage) => void): () => void {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }
}

export { makeMessage };
