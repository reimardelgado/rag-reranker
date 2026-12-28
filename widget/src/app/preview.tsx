import { render } from "preact";
import { App } from "./App";
import type { Mode } from "./App";
import type { WidgetApi, WidgetConfig } from "../lib/api";
import { saveConversation } from "../lib/history";
import type { ChatMessage } from "../lib/history";

/**
 * Renders the real chat panel with a given config and sample conversation,
 * without network: used by the admin panel's live preview. The theme tokens
 * go on the container's own document root, so render it inside an iframe and
 * inject the widget styles there; nothing touches the host document.
 *
 * Calling it again on the same container updates the config and keeps the
 * conversation (the sample is only used on the first call). Returns a
 * function that unmounts the preview.
 */
export interface PreviewOptions {
  mode?: Mode;
  /**
   * Log the theme warnings (unknown keys, pairs below AA) to the console.
   * Off by default: the preview re-renders on every edit and the admin panel
   * already shows those problems next to the fields. Real frames always warn.
   */
  warnTheme?: boolean;
}

const PREVIEW_KEY = "preview";
export const PREVIEW_REPLY = "Esto es una vista previa: aquí aparecerá la respuesta del asistente.";

class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  get length() {
    return this.data.size;
  }
  clear() {
    this.data.clear();
  }
  getItem(key: string) {
    return this.data.get(key) ?? null;
  }
  key(index: number) {
    return [...this.data.keys()][index] ?? null;
  }
  removeItem(key: string) {
    this.data.delete(key);
  }
  setItem(key: string, value: string) {
    this.data.set(key, String(value));
  }
}

const storages = new WeakMap<HTMLElement, Storage>();

function previewApi(config: WidgetConfig): WidgetApi {
  const api = {
    getConfig: async () => config,
    async *chat() {
      yield PREVIEW_REPLY;
    },
  };
  return api as unknown as WidgetApi;
}

export function renderPreview(
  container: HTMLElement,
  config: WidgetConfig,
  sampleMessages: ChatMessage[] = [],
  options: PreviewOptions = {},
): () => void {
  let storage = storages.get(container);
  if (!storage) {
    storage = new MemoryStorage();
    saveConversation(storage, PREVIEW_KEY, sampleMessages);
    storages.set(container, storage);
  }
  render(
    <App
      siteKey={PREVIEW_KEY}
      mode={options.mode ?? "inline"}
      api={previewApi(config)}
      storage={storage}
      themeRoot={container.ownerDocument.documentElement}
      quietTheme={!options.warnTheme}
    />,
    container,
  );
  return () => {
    render(null, container);
    storages.delete(container);
  };
}
