/**
 * Asistente Íbero UJA — loader logic for host pages (framework-free).
 *
 *   <script src="https://HOST/widget/v1/assets/widget.js" data-site-key="pk_..."
 *           data-mode="bubble|inline|page" data-target="#selector"
 *           data-label="..." async></script>
 *
 * The chat runs in an iframe from HOST. Messages with the iframe are accepted
 * only from HOST and only from that iframe's window, and are sent only to HOST.
 *
 * One controller per page: the first copy of the loader that runs installs
 * window.AsistenteIbero; later copies (another <script> tag, or the same one
 * re-added by a single-page app) mount through it. Instances whose iframe or
 * target left the DOM are pruned (on every API call and by a MutationObserver),
 * so the API never points at a removed block.
 */
import { makeMessage, originOf, readMessage } from "../lib/messaging";
import type { WidgetMessage } from "../lib/messaging";

type Mode = "bubble" | "inline" | "page";

interface Instance {
  mode: Mode;
  script: HTMLScriptElement | null;
  alive(): boolean;
  destroy(): void;
  open(): void;
  close(): void;
  toggle(): void;
}

interface ScriptConfig {
  script: HTMLScriptElement | null;
  origin: string;
  src: string;
  mode: Mode;
  selector: string | null;
  label: string;
}

export interface PublicApi {
  open(): void;
  close(): void;
  toggle(): void;
  /** Mounts loader <script> tags and targets added since the last scan. */
  mount(): void;
}

type InternalApi = PublicApi & { __mountScript?: (script: HTMLScriptElement | null) => void };

const DEFAULT_NAME = "Asistente Íbero UJA";
const SVG_NS = "http://www.w3.org/2000/svg";
const LOADER_PATH = /\/widget\.js$/;

declare global {
  interface Window {
    AsistenteIbero?: InternalApi;
  }
}

function svgIcon(paths: string[], size: number): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  for (const d of paths) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "2");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    svg.appendChild(path);
  }
  return svg;
}

const CHAT_ICON = [
  "M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4h0A1.5 1.5 0 0 1 4 14.5z",
  "M8.5 12.5a3.5 3.5 0 0 1 7 0",
  "M10.5 12.5a1.5 1.5 0 0 1 3 0",
];
const CLOSE_ICON = ["M6 6l12 12", "M18 6L6 18"];

const LAUNCHER_CSS = `
:host { all: initial; }
.root { --ai-action: #6b2a1e; --ai-on-action: #f2e6d6; font: 15px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.launcher { position: fixed; z-index: 2147483000; bottom: 20px; right: 20px; width: 56px; height: 56px; border-radius: 50%;
  border: 2px solid var(--ai-on-action); background: var(--ai-action); color: var(--ai-on-action); display: grid; place-items: center;
  cursor: pointer; padding: 0; box-shadow: 0 6px 18px rgba(20, 12, 8, .28); transition: transform .2s cubic-bezier(.16,1,.3,1); }
.left .launcher { right: auto; left: 20px; }
.launcher:hover { transform: translateY(-2px); }
.launcher:focus-visible { outline: 3px solid var(--ai-action); outline-offset: 3px; box-shadow: 0 0 0 3px #fff, 0 6px 18px rgba(20,12,8,.28); }
.cuaderno .launcher { border-radius: 0; }
.badge { position: absolute; top: -4px; right: -4px; min-width: 22px; height: 22px; padding: 0 6px; border-radius: 11px;
  background: #fff; color: #1e1712; border: 2px solid var(--ai-action); font: 700 12px/18px system-ui, sans-serif; text-align: center; box-sizing: border-box; }
.badge[hidden], .panel[hidden], .icon[hidden] { display: none; }
.panel { position: fixed; z-index: 2147483000; bottom: 88px; right: 20px; width: 400px; height: 640px;
  max-height: calc(100vh - 108px); max-width: calc(100vw - 40px); border-radius: 16px; overflow: hidden;
  box-shadow: 0 18px 48px rgba(20, 12, 8, .30), 0 2px 6px rgba(20, 12, 8, .18); background: #fff; }
.left .panel { right: auto; left: 20px; }
.cuaderno .panel { border-radius: 0; }
.panel iframe { display: block; width: 100%; height: 100%; border: 0; }
.vh { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
@media (max-width: 480px) {
  .panel { inset: 0; width: 100%; height: 100%; max-width: none; max-height: none; border-radius: 0; }
  .open .launcher { display: none; }
}
@media (prefers-reduced-motion: no-preference) {
  .panel:not([hidden]) { animation: ai-rise .26s cubic-bezier(.16,1,.3,1); }
  @keyframes ai-rise { from { opacity: 0; transform: translateY(12px); } }
}
@media (prefers-reduced-motion: reduce) { .launcher { transition: none; } }
`;

function createIframe(src: string, name: string): HTMLIFrameElement {
  const iframe = document.createElement("iframe");
  iframe.src = src;
  iframe.title = `Chat de ${name}`;
  return iframe;
}

/** Adds a message listener for this iframe; returns its remover. */
function listen(origin: string, iframe: HTMLIFrameElement, handler: (m: WidgetMessage) => void): () => void {
  const onMessage = (event: MessageEvent) => {
    const message = readMessage(event, { origin, source: iframe.contentWindow });
    if (message) handler(message);
  };
  window.addEventListener("message", onMessage);
  return () => window.removeEventListener("message", onMessage);
}

function post(iframe: HTMLIFrameElement, origin: string, message: WidgetMessage): void {
  iframe.contentWindow?.postMessage(message, origin);
}

/** Calls `onChange` when nodes are added or removed under `node`'s parent. */
function watch(node: Node, onChange: () => void, subtree = true): () => void {
  const parent = node.parentNode;
  if (!parent || typeof MutationObserver === "undefined") return () => {};
  const observer = new MutationObserver(onChange);
  observer.observe(parent, { childList: true, subtree });
  return () => observer.disconnect();
}

function focusFrame(iframe: HTMLIFrameElement): void {
  iframe.scrollIntoView({ block: "nearest" });
  iframe.focus();
}

function mountBubble(cfg: ScriptConfig, onChange: () => void): Instance {
  const { origin, src, label } = cfg;
  const host = document.createElement("div");
  host.setAttribute("data-asistente-ibero", "");
  const shadow = host.attachShadow({ mode: "closed" });
  const style = document.createElement("style");
  style.textContent = LAUNCHER_CSS;
  const root = document.createElement("div");
  root.className = "root";

  const panel = document.createElement("div");
  panel.className = "panel";
  panel.id = "ai-panel";
  panel.hidden = true;
  const iframe = createIframe(src, DEFAULT_NAME);
  panel.appendChild(iframe);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "launcher";
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "ai-panel");
  button.setAttribute("aria-label", label || `Abrir chat de ${DEFAULT_NAME}`);
  const chatIcon = svgIcon(CHAT_ICON, 26);
  chatIcon.setAttribute("class", "icon");
  const closeIcon = svgIcon(CLOSE_ICON, 22);
  closeIcon.setAttribute("class", "icon");
  closeIcon.setAttribute("hidden", "");
  const badge = document.createElement("span");
  badge.className = "badge";
  badge.hidden = true;
  badge.setAttribute("aria-hidden", "true");
  const badgeText = document.createElement("span");
  badgeText.className = "vh";
  badgeText.id = "ai-unread";
  button.setAttribute("aria-describedby", "ai-unread");
  button.append(chatIcon, closeIcon, badge, badgeText);

  root.append(panel, button);
  shadow.append(style, root);
  (document.body || document.documentElement).appendChild(host);

  let isOpen = false;

  const setUnread = (count: number) => {
    badge.hidden = count === 0;
    badge.textContent = count > 9 ? "9+" : String(count);
    badgeText.textContent = count === 0 ? "" : count === 1 ? "1 respuesta nueva" : `${count} respuestas nuevas`;
  };

  const open = () => {
    if (isOpen) return;
    isOpen = true;
    panel.hidden = false;
    root.classList.add("open");
    button.setAttribute("aria-expanded", "true");
    chatIcon.setAttribute("hidden", "");
    closeIcon.removeAttribute("hidden");
    setUnread(0);
    post(iframe, origin, makeMessage("open"));
    iframe.focus();
  };

  const close = () => {
    if (!isOpen) return;
    isOpen = false;
    panel.hidden = true;
    root.classList.remove("open");
    button.setAttribute("aria-expanded", "false");
    closeIcon.setAttribute("hidden", "");
    chatIcon.removeAttribute("hidden");
    post(iframe, origin, makeMessage("close"));
    button.focus();
  };

  const onKey = (event: KeyboardEvent) => {
    if (event.key === "Escape" && isOpen) close();
  };
  button.addEventListener("click", () => (isOpen ? close() : open()));
  document.addEventListener("keydown", onKey);
  iframe.addEventListener("load", () => post(iframe, origin, makeMessage("hello")));

  const unlisten = listen(origin, iframe, (message) => {
    if (message.type === "request-close") close();
    else if (message.type === "unread") setUnread(isOpen ? 0 : message.count);
    else if (message.type === "ready") {
      const name = message.name || DEFAULT_NAME;
      if (!label) button.setAttribute("aria-label", `Abrir chat de ${name}`);
      iframe.title = `Chat de ${name}`;
      root.classList.toggle("left", message.position === "bottom-left");
      root.classList.toggle("cuaderno", message.preset === "cuaderno");
      if (message.launcher) {
        root.style.setProperty("--ai-action", message.launcher.action);
        root.style.setProperty("--ai-on-action", message.launcher.onAction);
      }
    }
  });
  const unwatch = watch(host, onChange, false); // host is a direct child of <body>

  return {
    mode: "bubble",
    script: cfg.script,
    alive: () => host.isConnected,
    destroy: () => {
      unlisten();
      unwatch();
      document.removeEventListener("keydown", onKey);
    },
    open,
    close,
    toggle: () => (isOpen ? close() : open()),
  };
}

/** Inline block or full-height page block inside `target`. */
function mountFrame(cfg: ScriptConfig, target: Element, onChange: () => void): Instance {
  const { origin, src, mode } = cfg;
  const iframe = createIframe(src, DEFAULT_NAME);
  const hasHeight = target instanceof HTMLElement && target.clientHeight > 0;
  if (mode === "page") {
    // The chat fills the container; one without a height gets the viewport's.
    if (target instanceof HTMLElement) {
      if (!hasHeight) target.style.minHeight = "100vh";
      target.style.display = "flex";
      target.style.flexDirection = "column";
    }
    iframe.style.cssText = "display:block;flex:1 1 auto;width:100%;min-height:0;border:0;";
  } else {
    iframe.style.cssText = `display:block;width:100%;border:0;height:${hasHeight ? "100%" : "600px"};`;
  }
  target.appendChild(iframe);
  iframe.addEventListener("load", () => post(iframe, origin, makeMessage("hello")));
  const unlisten = listen(origin, iframe, (message) => {
    if (message.type === "resize" && mode === "inline" && !hasHeight) iframe.style.height = `${message.height}px`;
    else if (message.type === "ready" && message.name) iframe.title = `Chat de ${message.name}`;
  });
  const unwatch = watch(target, onChange);
  const focus = () => focusFrame(iframe);
  return {
    mode,
    script: cfg.script,
    alive: () => target.isConnected && iframe.parentNode === target,
    destroy: () => {
      unlisten();
      unwatch();
    },
    open: focus,
    close: () => {},
    toggle: focus,
  };
}

/** Page mode without a container: a link after the script that opens the chat. */
function mountPageLink(cfg: ScriptConfig, onChange: () => void): Instance {
  const { script, src, label } = cfg;
  let link: HTMLAnchorElement | null = null;
  if (script && script.parentNode && document.body && document.body.contains(script)) {
    link = document.createElement("a");
    link.href = src;
    link.className = "asistente-ibero-link";
    link.textContent = label || `Abrir ${DEFAULT_NAME}`;
    script.parentNode.insertBefore(link, script.nextSibling);
  }
  const unwatch = link ? watch(link, onChange) : () => {};
  const go = () => window.location.assign(src);
  return {
    mode: "page",
    script,
    alive: () => (link ? link.isConnected : !script || script.isConnected),
    destroy: unwatch,
    open: go,
    close: () => {},
    toggle: go,
  };
}

function readScript(script: HTMLScriptElement | null, warn: boolean): ScriptConfig | null {
  if (!script || !script.src) return null;
  const origin = originOf(script.src);
  if (!origin) return null;
  const path = new URL(script.src).pathname;
  const base = /\/assets\/[^/]+$/.test(path) ? path.replace(/\/assets\/[^/]+$/, "") : "/widget/v1";
  const key = (script.getAttribute("data-site-key") || "").trim();
  if (!key) {
    if (warn) console.warn("[Asistente Íbero] falta data-site-key en la etiqueta <script>");
    return null;
  }
  const modeAttr = script.getAttribute("data-mode");
  const mode: Mode = modeAttr === "inline" || modeAttr === "page" ? modeAttr : "bubble";
  return {
    script,
    origin,
    src: `${origin}${base}/frame?key=${encodeURIComponent(key)}&mode=${mode}`,
    mode,
    selector: script.getAttribute("data-target"),
    label: (script.getAttribute("data-label") || "").trim().slice(0, 120),
  };
}

function findTarget(selector: string | null): Element | null {
  if (!selector) return null;
  try {
    return document.querySelector(selector);
  } catch {
    return null;
  }
}

function createController(): InternalApi {
  const instances: Instance[] = [];
  const known = new WeakSet<HTMLScriptElement>(); // loader scripts seen so far
  const warned = new WeakSet<HTMLScriptElement>();

  const prune = () => {
    for (let i = instances.length - 1; i >= 0; i--) {
      if (!instances[i].alive()) {
        instances[i].destroy();
        instances.splice(i, 1);
      }
    }
  };

  const mountScript = (script: HTMLScriptElement | null) => {
    if (script) known.add(script);
    const warn = !script || !warned.has(script);
    if (script) warned.add(script);
    const cfg = readScript(script, warn);
    if (!cfg) return;
    prune();
    if (script && instances.some((i) => i.script === script)) return;
    if (cfg.mode === "bubble") {
      instances.push(mountBubble(cfg, prune));
      return;
    }
    const target = findTarget(cfg.selector);
    if (!target && (cfg.mode === "inline" || cfg.selector)) {
      if (warn) console.warn(`[Asistente Íbero] no se encontró data-target ${cfg.selector ?? "(vacío)"}`);
      if (cfg.mode === "inline") return;
    }
    instances.push(target ? mountFrame(cfg, target, prune) : mountPageLink(cfg, prune));
  };

  const scan = () => {
    prune();
    document.querySelectorAll<HTMLScriptElement>("script[data-site-key]").forEach((script) => {
      let path = "";
      try {
        path = new URL(script.src).pathname;
      } catch {
        return;
      }
      if (known.has(script) || LOADER_PATH.test(path)) mountScript(script);
    });
  };

  // Several <script> tags (e.g. a bubble plus an inline block) share one
  // window.AsistenteIbero; it controls the bubble when there is one.
  const primary = (): Instance | undefined => {
    prune();
    return (
      instances.find((i) => i.mode === "bubble") ??
      instances.find((i) => i.mode === "inline") ??
      instances.find((i) => i.mode === "page")
    );
  };

  const api: InternalApi = {
    open: () => primary()?.open(),
    close: () => primary()?.close(),
    toggle: () => primary()?.toggle(),
    mount: scan,
  };
  Object.defineProperty(api, "__mountScript", { value: mountScript });
  return api;
}

function whenReady(run: () => void): void {
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run, { once: true });
  else run();
}

export function boot(script: HTMLScriptElement | null): void {
  let api = window.AsistenteIbero;
  if (!api || typeof api.__mountScript !== "function") {
    api = createController();
    window.AsistenteIbero = api;
  }
  const mountScript = api.__mountScript!;
  whenReady(() => mountScript(script));
}
