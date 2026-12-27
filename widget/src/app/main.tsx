import { render } from "preact";
import "@fontsource/alegreya/latin-600.css";
import "@fontsource/alegreya-sans/latin-400.css";
import "@fontsource/alegreya-sans/latin-500.css";
import "@fontsource/alegreya-sans/latin-700.css";
import "@fontsource/atkinson-hyperlegible/latin-400.css";
import "@fontsource/atkinson-hyperlegible/latin-700.css";
import "@fontsource/red-hat-mono/latin-500.css";
import "@fontsource/red-hat-mono/latin-700.css";
import "./styles.css";
import { App } from "./App";
import type { Mode } from "./App";
import { FrameBridge } from "./bridge";
import { WidgetApi } from "../lib/api";
import { applyTheme, resolveTheme } from "../lib/theme";

const params = new URLSearchParams(location.search);
const key = params.get("key") ?? "";
const modeParam = params.get("mode");
const mode: Mode = modeParam === "inline" || modeParam === "page" ? modeParam : "bubble";
// Served at <prefix>/frame; the API lives next to it at <prefix>/config etc.
const base = /\/frame\/?$/.test(location.pathname) ? location.pathname.replace(/\/frame\/?$/, "") : "/widget/v1";

function sessionStore(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

applyTheme(document.documentElement, resolveTheme(undefined, () => {}));
const bridge = new FrameBridge();
const effectiveMode: Mode = bridge.embedded ? mode : "page";

render(
  <App
    siteKey={key}
    mode={effectiveMode}
    api={new WidgetApi({ base, key })}
    storage={sessionStore()}
    bridge={bridge}
  />,
  document.getElementById("app")!,
);
