import { createContext } from "preact";
import type { ComponentChildren, TargetedKeyboardEvent } from "preact";
import { useCallback, useContext, useEffect, useRef, useState } from "preact/hooks";

// ---------- Toasts ----------

type ToastKind = "ok" | "error";
interface Toast {
  id: number;
  message: string;
  kind: ToastKind;
}
type Notify = (message: string, kind?: ToastKind) => void;

const ToastContext = createContext<Notify>(() => {});

export function useToast(): Notify {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: ComponentChildren }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);
  const notify = useCallback<Notify>((message, kind = "ok") => {
    const id = next.current++;
    setToasts((list) => [...list.slice(-2), { id, message, kind }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), kind === "error" ? 8000 : 4000);
  }, []);
  return (
    <ToastContext.Provider value={notify}>
      {children}
      <div class="toasts" role="status" aria-live="polite" aria-atomic="false">
        {toasts.map((t) => (
          <p key={t.id} class={"toast toast--" + t.kind}>
            <Icon name={t.kind === "ok" ? "check" : "alert"} />
            <span>{t.message}</span>
          </p>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// ---------- Icons (authored SVG, one stroke weight) ----------

const PATHS: Record<string, string> = {
  check: "M5 12.5l4.5 4.5L19 7.5",
  alert: "M12 7v6M12 16.5v.5M10.3 3.9L2.6 17.5A2 2 0 0 0 4.3 20.5h15.4a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  chevron: "M6 9l6 6 6-6",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6L6 18",
  upload: "M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  copy: "M9 9h10v10H9zM5 15V5h10",
  reset: "M4 4v6h6M4.5 15a8 8 0 1 0 1.9-8.3L4 10",
};

export function Icon({ name, size = 18 }: { name: keyof typeof PATHS | string; size?: number }) {
  return (
    <svg class="icon" viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d={PATHS[name]} fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
  );
}

// ---------- States ----------

export function Skeleton({ lines = 3, label = "Cargando…" }: { lines?: number; label?: string }) {
  return (
    <div class="skeleton" role="status" aria-busy="true">
      <span class="vh">{label}</span>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} class="skeleton__line" style={{ width: `${90 - ((i * 17) % 40)}%` }} />
      ))}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div class="state state--error" role="alert">
      <Icon name="alert" />
      <p>{message}</p>
      {onRetry && (
        <button class="ghost" type="button" onClick={onRetry}>
          Reintentar
        </button>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ComponentChildren }) {
  return <p class="state state--empty">{children}</p>;
}

// ---------- Switch ----------

export function Switch(props: {
  id: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  label: ComponentChildren;
  describedBy?: string;
  disabled?: boolean;
  big?: boolean;
}) {
  return (
    <div class={props.big ? "switch switch--big" : "switch"}>
      <button
        id={props.id}
        type="button"
        role="switch"
        aria-checked={props.checked ? "true" : "false"}
        aria-describedby={props.describedBy}
        disabled={props.disabled}
        onClick={() => props.onChange(!props.checked)}
      >
        <span class="switch__track" aria-hidden="true">
          <span class="switch__thumb" />
        </span>
        <span class="switch__label">{props.label}</span>
        <span class="switch__state" aria-hidden="true">
          {props.checked ? "Activada" : "Desactivada"}
        </span>
      </button>
    </div>
  );
}

// ---------- Tabs (keyboard: arrows, Home, End) ----------

export interface TabItem {
  id: string;
  label: string;
}

export function TabList(props: {
  label: string;
  items: TabItem[];
  selected: string;
  onSelect: (id: string) => void;
  idPrefix: string;
  panelId: string;
  class?: string;
}) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const onKeyDown = (event: TargetedKeyboardEvent<HTMLDivElement>) => {
    const ids = props.items.map((i) => i.id);
    const at = ids.indexOf(props.selected);
    let next = -1;
    if (event.key === "ArrowRight") next = (at + 1) % ids.length;
    else if (event.key === "ArrowLeft") next = (at - 1 + ids.length) % ids.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = ids.length - 1;
    if (next < 0) return;
    event.preventDefault();
    props.onSelect(ids[next]);
    refs.current[ids[next]]?.focus();
  };
  return (
    <div role="tablist" aria-label={props.label} class={props.class} onKeyDown={onKeyDown}>
      {props.items.map((item, index) => {
        const selected = item.id === props.selected;
        const none = !props.items.some((i) => i.id === props.selected);
        return (
          <button
            key={item.id}
            ref={(el) => {
              refs.current[item.id] = el;
            }}
            id={`${props.idPrefix}-${item.id}`}
            role="tab"
            type="button"
            aria-selected={selected ? "true" : "false"}
            aria-controls={props.panelId}
            tabIndex={selected || (none && index === 0) ? 0 : -1}
            onClick={() => props.onSelect(item.id)}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

// ---------- Modal dialog ----------

const FOCUSABLE = "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

export function Modal(props: {
  title: string;
  onClose: () => void;
  children: ComponentChildren;
  describedBy?: string;
  role?: "dialog" | "alertdialog";
}) {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useRef("dlg-" + Math.random().toString(36).slice(2, 8)).current;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const first = ref.current?.querySelector<HTMLElement>("[data-autofocus]") ?? ref.current?.querySelector<HTMLElement>(FOCUSABLE);
    first?.focus();
    return () => previous?.focus?.();
  }, []);
  const onKeyDown = (event: TargetedKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      props.onClose();
      return;
    }
    if (event.key !== "Tab" || !ref.current) return;
    const items = [...ref.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
  return (
    <div class="backdrop" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div
        class="dialog"
        ref={ref}
        role={props.role ?? "dialog"}
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={props.describedBy}
        onKeyDown={onKeyDown}
      >
        <h2 id={titleId}>{props.title}</h2>
        {props.children}
      </div>
    </div>
  );
}

export function Confirm(props: {
  title: string;
  message: ComponentChildren;
  confirmLabel: string;
  busyLabel?: string;
  onConfirm: () => Promise<void> | void;
  onClose: () => void;
  danger?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const descId = useRef("cf-" + Math.random().toString(36).slice(2, 8)).current;
  const run = async () => {
    setBusy(true);
    setError("");
    try {
      await props.onConfirm();
      props.onClose();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <Modal title={props.title} onClose={props.onClose} describedBy={descId} role="alertdialog">
      <div id={descId} class="dialog__body">
        {props.message}
      </div>
      {error && (
        <p class="form-error" role="alert">
          {error}
        </p>
      )}
      <div class="dialog__actions">
        <button class="ghost" type="button" onClick={props.onClose} data-autofocus>
          Cancelar
        </button>
        <button class={props.danger ? "primary primary--danger" : "primary"} type="button" onClick={run} disabled={busy} aria-busy={busy}>
          {busy ? props.busyLabel ?? "Un momento…" : props.confirmLabel}
        </button>
      </div>
    </Modal>
  );
}
