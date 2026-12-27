import type { ColorKey, PresetName, Position } from "@widget/lib/theme";
import type { PublicConfig, SettingsMap, SiteDetail } from "./api";
import { COLOR_KEYS, isHex } from "./aa";
import type { Values } from "./draft";

/** Settings a site can override (backend settings_store.SITE_DEFAULTS). */
export const SITE_KEYS = [
  "site.display_name",
  "site.greeting",
  "site.suggestions",
  "site.tone",
  "site.theme",
  "chat.sources_display",
  "web_search.enabled",
  "rate_limit.per_minute",
] as const;

/** Global scope adds the live web-search switches. */
export const GLOBAL_KEYS = [...SITE_KEYS, "web_search.mode", "web_search.shadow"] as const;

export const APPEARANCE_KEYS = ["site.display_name", "site.greeting", "site.suggestions", "site.tone", "site.theme"];

export const DEFAULTS: Values = {
  "site.display_name": "Asistente Íbero UJA",
  "site.greeting": "¡Hola! Soy el Asistente Íbero UJA. Pregúntame sobre arqueología íbera.",
  "site.suggestions": [],
  "site.tone": "tu",
  "site.theme": { preset: "ceramica", colors: {}, logo_url: "", position: "bottom-right" },
  "chat.sources_display": "collapsed",
  "web_search.enabled": true,
  "rate_limit.per_minute": 20,
  "web_search.mode": "off",
  "web_search.shadow": false,
};

export const MAX_SUGGESTIONS = 4;

export type Scope = { kind: "global" } | { kind: "site"; id: string };

export interface ThemeValue {
  preset: PresetName;
  colors: Partial<Record<ColorKey, string>>;
  logo_url: string;
  position: Position;
}

export function normalizeTheme(raw: unknown): ThemeValue {
  const t = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
  const preset: PresetName = t.preset === "cuaderno" || t.preset === "habitual" ? t.preset : "ceramica";
  const colorsIn = t.colors && typeof t.colors === "object" ? (t.colors as Record<string, unknown>) : {};
  const colors: Partial<Record<ColorKey, string>> = {};
  if (isHex(t.primary)) colors.primary = (t.primary as string).toLowerCase(); // legacy root alias
  for (const key of COLOR_KEYS) {
    const v = colorsIn[key];
    if (isHex(v)) colors[key] = v.trim().toLowerCase();
  }
  return {
    preset,
    colors,
    logo_url: typeof t.logo_url === "string" ? t.logo_url : "",
    position: t.position === "bottom-left" ? "bottom-left" : "bottom-right",
  };
}

function valueOf(map: SettingsMap | undefined, key: string): unknown {
  const entry = map?.[key];
  return entry === undefined ? DEFAULTS[key] : entry.value;
}

/** The saved values a form starts from. */
export function baseValues(scope: Scope, global: SettingsMap, detail?: SiteDetail): Values {
  const out: Values = {};
  if (scope.kind === "global") {
    for (const key of GLOBAL_KEYS) out[key] = valueOf(global, key);
    out["site.theme"] = normalizeTheme(out["site.theme"]);
    return out;
  }
  for (const key of SITE_KEYS) {
    out[key] = detail?.settings[key] !== undefined ? detail.settings[key].value : valueOf(global, key);
  }
  // The effective theme has its colors fully resolved; the form edits only
  // the overrides, so start from the stored value (site, else global).
  const stored = detail?.settings["site.theme"]?.site_value;
  out["site.theme"] = normalizeTheme(stored ?? valueOf(global, "site.theme"));
  return out;
}

/** Values as they will be sent: trimmed, without empty suggestions. */
export function cleanValues(values: Values): Values {
  const out: Values = { ...values };
  if (Array.isArray(out["site.suggestions"])) {
    out["site.suggestions"] = (out["site.suggestions"] as string[]).map((s) => s.trim()).filter((s) => s !== "");
  }
  if (typeof out["site.display_name"] === "string") out["site.display_name"] = (out["site.display_name"] as string).trim();
  if (out["site.theme"]) {
    const t = out["site.theme"] as ThemeValue;
    out["site.theme"] = { ...t, logo_url: t.logo_url.trim() };
  }
  return out;
}

/** The public widget config the preview renders and /preview-config validates. */
export function publicConfig(values: Values): PublicConfig {
  const v = cleanValues(values);
  return {
    display_name: v["site.display_name"] as string,
    greeting: v["site.greeting"] as string,
    suggestions: v["site.suggestions"] as string[],
    tone: v["site.tone"] as string,
    theme: v["site.theme"],
    sources_display: v["chat.sources_display"] as string,
  };
}

export const MODE_LABELS: Record<string, string> = {
  fallback: "Sólo si faltan documentos",
  always: "Siempre",
  off: "Desactivada",
};

export const SOURCES_LABELS: Record<string, string> = {
  hidden: "Ocultas",
  list: "En lista",
  collapsed: "Plegables",
};
