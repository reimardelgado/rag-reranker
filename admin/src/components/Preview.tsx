import { useEffect, useRef, useState } from "preact/hooks";
import { renderPreview } from "@widget/app/preview";
import type { WidgetConfig } from "@widget/lib/api";
import type { ChatMessage } from "@widget/lib/history";
import widgetCss from "@widget/app/styles.css?inline";
import alegreya600 from "@fontsource/alegreya/latin-600.css?inline";
import sans400 from "@fontsource/alegreya-sans/latin-400.css?inline";
import sans500 from "@fontsource/alegreya-sans/latin-500.css?inline";
import sans700 from "@fontsource/alegreya-sans/latin-700.css?inline";
import atkinson400 from "@fontsource/atkinson-hyperlegible/latin-400.css?inline";
import atkinson700 from "@fontsource/atkinson-hyperlegible/latin-700.css?inline";
import mono500 from "@fontsource/red-hat-mono/latin-500.css?inline";
import mono700 from "@fontsource/red-hat-mono/latin-700.css?inline";
import type { PublicConfig } from "../lib/api";

/**
 * Live preview: the widget's own App (via @widget/app/preview) rendered in a
 * same-origin iframe with the widget CSS and fonts injected there, so neither
 * stylesheet leaks into the other. Updates are debounced; no network.
 */
const FRAME_CSS = [alegreya600, sans400, sans500, sans700, atkinson400, atkinson700, mono500, mono700, widgetCss].join("\n");

export const SAMPLE_MESSAGES: ChatMessage[] = [
  { role: "user", content: "¿Dónde está el oppidum de Puente Tablas?" },
  {
    role: "assistant",
    content:
      "Está a pocos kilómetros al norte de Jaén, en una meseta sobre el río Guadalbullón. Fue un poblado íbero fortificado, con muralla, puerta monumental y palacio." +
      "\n\n---\n**Fuentes**\n- [Jaén, tierra íbera p.112]\n- [Memoria de excavación Puente Tablas 2019 p.34]",
  },
];

export const PREVIEW_DEBOUNCE_MS = 150;

function prepare(doc: Document): HTMLElement {
  const existing = doc.getElementById("app");
  if (existing) return existing;
  doc.documentElement.lang = "es";
  const style = doc.createElement("style");
  style.textContent = FRAME_CSS;
  doc.head.appendChild(style);
  const app = doc.createElement("div");
  app.id = "app";
  doc.body.appendChild(app);
  return app;
}

export function Preview({ config }: { config: PublicConfig }) {
  const frameRef = useRef<HTMLIFrameElement>(null);
  const mountRef = useRef<{ el: HTMLElement; unmount: () => void } | null>(null);
  const key = JSON.stringify(config);
  const [shown, setShown] = useState(config);
  const shownRef = useRef(shown);
  shownRef.current = shown;

  useEffect(() => {
    const timer = setTimeout(() => setShown(config), PREVIEW_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [key]);

  const draw = () => {
    const doc = frameRef.current?.contentDocument;
    if (!doc?.body) return;
    const el = prepare(doc);
    if (mountRef.current && mountRef.current.el !== el) mountRef.current = null; // document was replaced
    const unmount = renderPreview(el, shownRef.current as WidgetConfig, SAMPLE_MESSAGES);
    mountRef.current = { el, unmount };
  };

  useEffect(() => {
    const frame = frameRef.current!;
    // Firefox may swap the initial about:blank document on load: draw again.
    const onLoad = () => draw();
    frame.addEventListener("load", onLoad);
    draw();
    return () => {
      frame.removeEventListener("load", onLoad);
      mountRef.current?.unmount();
      mountRef.current = null;
    };
  }, []);

  useEffect(() => {
    draw();
  }, [shown]);

  return <iframe ref={frameRef} class="preview-frame" title="Vista previa del chat" />;
}
