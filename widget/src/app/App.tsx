import { useCallback, useEffect, useMemo, useRef, useState } from "preact/hooks";
import type { TargetedEvent, TargetedKeyboardEvent } from "preact";
import { ConfigUnavailableError, OfflineError, RateLimitedError, WidgetApi } from "../lib/api";
import type { WidgetConfig } from "../lib/api";
import { microcopy } from "../lib/copy";
import type { Microcopy } from "../lib/copy";
import { loadConversation, messagesForRequest, saveConversation } from "../lib/history";
import type { ChatMessage } from "../lib/history";
import { makeMessage } from "../lib/messaging";
import type { WidgetMessage } from "../lib/messaging";
import { splitAnswer } from "../lib/sources";
import type { Source } from "../lib/sources";
import { applyTheme, resolveTheme } from "../lib/theme";
import type { ResolvedTheme } from "../lib/theme";
import { Prose } from "./Prose";

export type Mode = "bubble" | "inline" | "page";
type SourcesDisplay = "hidden" | "list" | "collapsed";

export interface Bridge {
  send(message: WidgetMessage): void;
  on(listener: (message: WidgetMessage) => void): () => void;
}

export interface AppProps {
  siteKey: string;
  mode: Mode;
  api: WidgetApi;
  storage: Storage | null;
  bridge?: Bridge;
  /** Element that receives the theme tokens (default: this document's <html>). */
  themeRoot?: HTMLElement;
  /** Silence resolveTheme's console warnings (the admin preview shows them itself). */
  quietTheme?: boolean;
}

const DEFAULT_NAME = "Asistente Íbero UJA";
const MAX_INPUT = 4000;

type ConfigState =
  | { status: "loading" }
  | { status: "ready"; config: WidgetConfig; theme: ResolvedTheme }
  | { status: "unavailable" }
  | { status: "error" };

type Phase = "idle" | "thinking" | "streaming";
type Failure = { kind: "generic" } | { kind: "offline" } | { kind: "rate"; until: number } | null;

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter((w) => /^\p{Lu}/u.test(w))
    .slice(0, 2)
    .map((w) => w[0])
    .join("");
}

function sourcesDisplay(value: unknown): SourcesDisplay {
  return value === "hidden" || value === "list" ? value : "collapsed";
}

export function App({ siteKey, mode, api, storage, bridge, themeRoot, quietTheme }: AppProps) {
  const [state, setState] = useState<ConfigState>({ status: "loading" });
  const [messages, setMessages] = useState<ChatMessage[]>(() => loadConversation(storage, siteKey));
  const [phase, setPhase] = useState<Phase>("idle");
  const [failure, setFailure] = useState<Failure>(null);
  const [draft, setDraft] = useState("");
  const [online, setOnline] = useState(() => (typeof navigator === "undefined" ? true : navigator.onLine !== false));
  const [now, setNow] = useState(() => Date.now());

  const openRef = useRef(mode !== "bubble");
  const unreadRef = useRef(0);
  const panelRef = useRef<HTMLElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const messagesRef = useRef(messages);
  messagesRef.current = messages;

  const config = state.status === "ready" ? state.config : undefined;
  const name = config?.display_name?.trim() || DEFAULT_NAME;
  const copy: Microcopy = useMemo(() => microcopy(config?.tone, name), [config?.tone, name]);
  const display = sourcesDisplay(config?.sources_display);

  // ---- config ----
  useEffect(() => {
    let cancelled = false;
    api
      .getConfig()
      .then((cfg) => {
        if (cancelled) return;
        const theme = quietTheme ? resolveTheme(cfg.theme, () => {}) : resolveTheme(cfg.theme);
        applyTheme(themeRoot ?? document.documentElement, theme);
        setState({ status: "ready", config: cfg, theme });
        bridge?.send(
          makeMessage("ready", {
            name: (cfg.display_name?.trim() || DEFAULT_NAME).slice(0, 80),
            position: theme.position,
            preset: theme.preset,
            launcher: { action: theme.colors.primary, onAction: theme.colors.on_primary },
          }),
        );
      })
      .catch((error) => {
        if (cancelled) return;
        setState({ status: error instanceof ConfigUnavailableError ? "unavailable" : "error" });
      });
    return () => {
      cancelled = true;
    };
  }, [api]);

  // ---- online / offline ----
  useEffect(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, []);

  // ---- rate-limit countdown ----
  useEffect(() => {
    if (failure?.kind !== "rate") return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [failure]);
  const waitSeconds = failure?.kind === "rate" ? Math.max(0, Math.ceil((failure.until - now) / 1000)) : 0;

  // ---- loader messages ----
  useEffect(() => {
    if (!bridge) return;
    return bridge.on((message) => {
      if (message.type === "open") {
        openRef.current = true;
        unreadRef.current = 0;
        bridge.send(makeMessage("unread", { count: 0 }));
        setTimeout(() => inputRef.current?.focus(), 0);
      } else if (message.type === "close") {
        openRef.current = false;
      }
    });
  }, [bridge]);

  // ---- keep the latest message in view ----
  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages, phase, failure]);

  // ---- inline: tell the loader how tall the content wants to be ----
  useEffect(() => {
    if (mode !== "inline" || !bridge || !panelRef.current || !logRef.current) return;
    const panel = panelRef.current;
    const log = logRef.current;
    const wanted = panel.scrollHeight - log.clientHeight + log.scrollHeight;
    if (wanted > 0) bridge.send(makeMessage("resize", { height: Math.min(720, Math.max(440, wanted)) }));
  }, [mode, bridge, messages, state.status]);

  const persist = useCallback(
    (next: ChatMessage[]) => {
      setMessages(next);
      saveConversation(storage, siteKey, next);
    },
    [storage, siteKey],
  );

  const run = useCallback(
    async (history: ChatMessage[]) => {
      setFailure(null);
      setPhase("thinking");
      let answer = "";
      try {
        for await (const chunk of api.chat(messagesForRequest(history))) {
          answer += chunk;
          setPhase("streaming");
          setMessages([...history, { role: "assistant", content: answer }]);
        }
        if (answer.trim() === "") throw new Error("empty");
        persist([...history, { role: "assistant", content: answer }]);
        if (!openRef.current) {
          unreadRef.current += 1;
          bridge?.send(makeMessage("unread", { count: unreadRef.current }));
        }
      } catch (error) {
        setMessages(history);
        if (error instanceof RateLimitedError) {
          setNow(Date.now());
          setFailure({ kind: "rate", until: Date.now() + error.retryAfter * 1000 });
        } else if (error instanceof OfflineError) setFailure({ kind: "offline" });
        else if (error instanceof ConfigUnavailableError) setState({ status: "unavailable" });
        else setFailure({ kind: "generic" });
      } finally {
        setPhase("idle");
      }
    },
    [api, bridge, persist],
  );

  const busy = phase !== "idle";
  const blocked = busy || !online || waitSeconds > 0;

  const send = useCallback(
    (text: string) => {
      const question = text.trim().slice(0, MAX_INPUT);
      if (blocked) return;
      if (!question) {
        // Enviar stays available (and wine-red) with an empty field: an empty
        // submit only returns the focus to the field.
        inputRef.current?.focus();
        return;
      }
      const history = [...messagesRef.current, { role: "user" as const, content: question }];
      persist(history);
      setDraft("");
      void run(history);
    },
    [blocked, persist, run],
  );

  const retry = () => {
    const history = messagesRef.current;
    if (blocked || history.length === 0 || history[history.length - 1].role !== "user") return;
    void run(history);
  };

  const onSubmit = (event: TargetedEvent<HTMLFormElement>) => {
    event.preventDefault();
    send(draft);
  };

  // ---- keyboard: Escape closes the bubble; Tab stays inside its panel ----
  const onKeyDown = (event: TargetedKeyboardEvent<HTMLElement>) => {
    if (mode !== "bubble") return;
    if (event.key === "Escape") {
      event.preventDefault();
      bridge?.send(makeMessage("request-close"));
      return;
    }
    if (event.key !== "Tab" || !panelRef.current) return;
    const focusables = [
      ...panelRef.current.querySelectorAll<HTMLElement>(
        "a[href], button:not([disabled]), input:not([disabled]), summary, [tabindex]:not([tabindex='-1'])",
      ),
    ].filter((el) => el.offsetParent !== null || el === document.activeElement);
    if (focusables.length === 0) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  const theme = state.status === "ready" ? state.theme : null;

  return (
    <section
      class="panel"
      data-mode={mode}
      ref={panelRef}
      onKeyDown={onKeyDown}
      role={mode === "bubble" ? "dialog" : undefined}
      aria-modal={mode === "bubble" ? "true" : undefined}
      aria-labelledby="ai-title"
    >
      <header class="head">
        <div class="head__top">
          {theme?.logoUrl ? (
            <img class="logo" src={theme.logoUrl} alt="" width={36} height={36} referrerpolicy="no-referrer" />
          ) : (
            <span class="avatar" aria-hidden="true">
              {initials(name)}
            </span>
          )}
          <div class="head__titles">
            <h1 id="ai-title">{name}</h1>
            {state.status === "ready" && <p>{copy.status}</p>}
          </div>
          {mode === "bubble" && (
            <button
              class="close"
              type="button"
              aria-label={copy.close}
              onClick={() => bridge?.send(makeMessage("request-close"))}
            >
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
                <path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" />
              </svg>
            </button>
          )}
        </div>
        <div class="band" aria-hidden="true" />
      </header>

      <div class="log" ref={logRef}>
        {state.status === "loading" && <p class="notice" role="status">Cargando…</p>}
        {state.status === "unavailable" && <p class="notice notice--center">{copy.unavailable}</p>}
        {state.status === "error" && (
          <div class="errata" role="alert">
            <p class="errata__title">{copy.errorTitle}</p>
            <p>{copy.loadError}</p>
          </div>
        )}
        {state.status === "ready" && (
          <>
            {!online && (
              <div class="errata errata--offline" role="status">
                <p>{copy.offline}</p>
              </div>
            )}
            <div role="log" aria-label="Conversación" class="log__list">
              <div class="msg msg--bot">
                <span class="strata" aria-hidden="true" />
                <div class="bubble">
                  <p>{config?.greeting?.trim() || copy.greetingFallback}</p>
                </div>
              </div>
              {(config?.suggestions?.length ?? 0) > 0 && (
                <ul class="chips" aria-label={copy.suggestions}>
                  {config!.suggestions!.slice(0, 4).map((s) => (
                    <li key={s}>
                      <button class="chip" type="button" disabled={blocked} onClick={() => send(s)}>
                        {s}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <div class="msg msg--user" key={i}>
                    <div class="bubble">
                      <span class="who">{copy.you}</span>
                      <p>{m.content}</p>
                    </div>
                  </div>
                ) : (
                  <Answer
                    key={i}
                    text={m.content}
                    streaming={phase === "streaming" && i === messages.length - 1}
                    display={display}
                    copy={copy}
                    name={name}
                  />
                ),
              )}
              {phase === "thinking" && (
                <div class="msg msg--bot msg--thinking" aria-hidden="true">
                  <span class="strata" />
                  <div class="bubble">
                    <span class="dots">
                      <i />
                      <i />
                      <i />
                    </span>
                  </div>
                </div>
              )}
            </div>
            {failure && failure.kind !== "rate" && (
              <div class="errata" role="alert">
                <p class="errata__title">{copy.errorTitle}</p>
                <p>{failure.kind === "offline" ? copy.offline : copy.retryHint}</p>
                <button class="secondary" type="button" onClick={retry} disabled={blocked}>
                  {copy.retry}
                </button>
              </div>
            )}
            {failure?.kind === "rate" && (
              <div class="errata" role="alert">
                <p class="errata__title">{copy.errorTitle}</p>
                <p>{waitSeconds > 0 ? copy.rateLimited(waitSeconds) : copy.rateReady}</p>
                <button class="secondary" type="button" onClick={retry} disabled={blocked}>
                  {copy.retry}
                </button>
              </div>
            )}
          </>
        )}
      </div>
      <p class="vh" role="status" aria-live="polite">
        {busy ? copy.typing : ""}
      </p>

      {state.status === "ready" && (
        <form class="composer" onSubmit={onSubmit}>
          <label class="vh" for="ai-input">
            {copy.inputLabel}
          </label>
          <input
            id="ai-input"
            ref={inputRef}
            type="text"
            autocomplete="off"
            enterkeyhint="send"
            maxLength={MAX_INPUT}
            placeholder={copy.placeholder}
            value={draft}
            onInput={(e) => setDraft(e.currentTarget.value)}
            autoFocus={mode === "page"}
          />
          <button class="send" type="submit" disabled={blocked}>
            {copy.send}
          </button>
        </form>
      )}
      <footer class="foot">{copy.footer}</footer>
    </section>
  );
}

function Answer(props: { text: string; streaming: boolean; display: SourcesDisplay; copy: Microcopy; name: string }) {
  const { body, sources } = splitAnswer(props.text, { partial: props.streaming });
  const shown = props.display === "hidden" || props.streaming ? [] : sources;
  return (
    <article class="msg msg--bot" aria-busy={props.streaming ? "true" : undefined}>
      <span class="strata" aria-hidden="true">
        {shown.map((s, i) => (
          <i key={i} class={s.web ? "layer layer--web" : "layer"} style={{ "--i": i }}>
            <span>{String(i + 1).padStart(2, "0")}</span>
          </i>
        ))}
      </span>
      <div class="bubble">
        <span class="vh">{props.name}: </span>
        <Prose text={body} />
        {shown.length > 0 && <Sources sources={shown} display={props.display} copy={props.copy} />}
      </div>
    </article>
  );
}

function Sources({ sources, display, copy }: { sources: Source[]; display: SourcesDisplay; copy: Microcopy }) {
  const list = (
    <ol class="sources" aria-label={copy.sources}>
      {sources.map((s, i) => (
        <li key={i} class={s.web ? "src src--web" : "src"}>
          <span class="src__n">{i + 1}</span>
          <span class="src__body">
            {s.web && (
              <span class="tag">
                {copy.internet}
                <span class="vh"> ({copy.internetHint})</span>
              </span>
            )}
            {s.url ? (
              <a href={s.url} target="_blank" rel="noopener noreferrer">
                {s.label}
              </a>
            ) : (
              <span>{s.label}</span>
            )}
          </span>
        </li>
      ))}
    </ol>
  );
  if (display === "collapsed") {
    return (
      <details class="sources-box">
        <summary>{copy.sourcesToggle(sources.length)}</summary>
        {list}
      </details>
    );
  }
  return list;
}
