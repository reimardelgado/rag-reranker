import { contrastRatio, luminance, parseHex, passesAA } from "./contrast";

/**
 * Theme tokens. A site config chooses a preset and may override any color
 * (theme.colors, merged by the backend over the preset defaults). Each color
 * maps to one CSS custom property; every surface of the panel, the preset
 * motifs and the launcher read only these properties (plus color-mix()
 * derivatives), so the colors re-skin everything.
 */
export type ColorKey =
  | "primary"
  | "on_primary"
  | "header_bg"
  | "header_text"
  | "background"
  | "surface"
  | "text"
  | "user_bubble"
  | "user_text";

export type PresetName = "ceramica" | "cuaderno" | "habitual";
export type Position = "bottom-right" | "bottom-left";

export const COLOR_TOKENS: Record<ColorKey, string> = {
  primary: "--c-action",
  on_primary: "--c-on-action",
  header_bg: "--c-header-bg",
  header_text: "--c-header-text",
  background: "--c-bg",
  surface: "--c-surface",
  text: "--c-text",
  user_bubble: "--c-user-bg",
  user_text: "--c-user-text",
};

/** Derived: links, chip labels and source numbers on the light grounds. */
export const ACCENT_TOKEN = "--c-accent-text";
/** Derived: secondary text on background/surface/field, and on the header. */
export const MUTED_TOKEN = "--c-muted";
export const HEADER_MUTED_TOKEN = "--c-header-muted";
/** Derived: input field ground (a lifted background). */
export const FIELD_TOKEN = "--c-field";
/**
 * Derived: paint for the preset motifs drawn on the header (the painted band,
 * the header rule). The primary when it stands out from the header ground
 * (3:1, the non-text minimum), else the header text, so a palette whose
 * primary equals its header color never erases the motif.
 */
export const BAND_TOKEN = "--c-band";

/** Text/ground pairs that must reach AA (same list the backend validates). */
export const AA_PAIRS: ReadonlyArray<[ColorKey, ColorKey]> = [
  ["on_primary", "primary"],
  ["header_text", "header_bg"],
  ["text", "background"],
  ["text", "surface"],
  ["user_text", "user_bubble"],
];

export const PRESETS: Record<PresetName, { label: string; colors: Record<ColorKey, string> }> = {
  ceramica: {
    label: "Cerámica íbera",
    colors: {
      primary: "#6b2a1e", // iron-oxide wine: paint and actions
      on_primary: "#f2e6d6",
      header_bg: "#d9b48f", // fired clay
      header_text: "#1e1712",
      background: "#f2e6d6", // pale slip
      surface: "#e7ccae",
      text: "#1e1712", // kiln-black ink
      user_bubble: "#6b2a1e",
      user_text: "#f2e6d6",
    },
  },
  cuaderno: {
    label: "Cuaderno de excavación",
    colors: {
      primary: "#ff4f8b", // survey tape
      on_primary: "#1e1712",
      header_bg: "#3b2a1e", // humus
      header_text: "#e6e0d3",
      background: "#e6e0d3",
      surface: "#efeadf",
      text: "#1e1712",
      user_bubble: "#3b2a1e",
      user_text: "#e6e0d3",
    },
  },
  habitual: {
    label: "Lo habitual",
    colors: {
      primary: "#2563eb",
      on_primary: "#ffffff",
      header_bg: "#2563eb",
      header_text: "#ffffff",
      background: "#ffffff",
      surface: "#f3f4f6",
      text: "#111827",
      user_bubble: "#2563eb",
      user_text: "#ffffff",
    },
  },
};

export interface ResolvedTheme {
  preset: PresetName;
  position: Position;
  logoUrl: string | null;
  colors: Record<ColorKey, string>;
  vars: Record<string, string>;
}

type Warn = (message: string) => void;

function isPreset(value: unknown): value is PresetName {
  return value === "ceramica" || value === "cuaderno" || value === "habitual";
}

function normalizeHex(value: string): string {
  const rgb = parseHex(value)!;
  return "#" + rgb.map((c) => c.toString(16).padStart(2, "0")).join("");
}

export function resolveTheme(theme: unknown, warn: Warn = (m) => console.warn(m)): ResolvedTheme {
  const t = theme && typeof theme === "object" ? (theme as Record<string, unknown>) : {};
  let preset: PresetName = "ceramica";
  if (isPreset(t.preset)) preset = t.preset;
  else if (t.preset !== undefined) warn(`[Asistente Íbero] preset desconocido ${String(t.preset)}; se usa ceramica`);

  const defaults = PRESETS[preset].colors;
  const requested: Partial<Record<ColorKey, unknown>> = {};
  if (t.primary !== undefined) requested.primary = t.primary; // legacy alias
  const colorsIn = t.colors && typeof t.colors === "object" ? (t.colors as Record<string, unknown>) : {};
  for (const [key, value] of Object.entries(colorsIn)) {
    if (!(key in COLOR_TOKENS)) {
      warn(`[Asistente Íbero] color desconocido theme.colors.${key}; se ignora`);
      continue;
    }
    if (value === undefined || value === null || value === "") continue;
    requested[key as ColorKey] = value;
  }

  const overrides: Partial<Record<ColorKey, string>> = {};
  for (const [key, value] of Object.entries(requested) as [ColorKey, unknown][]) {
    if (parseHex(value)) overrides[key] = normalizeHex(value as string);
    else warn(`[Asistente Íbero] theme.colors.${key} no es un color #rrggbb; se ignora`);
  }

  // Defense in depth: the backend already validates AA, but a pair that fails
  // here drops its overridden member(s) and falls back to the preset tokens.
  // Repeat until stable, because dropping one color can affect another pair.
  const colors = (): Record<ColorKey, string> => ({ ...defaults, ...overrides });
  for (let changed = true; changed; ) {
    changed = false;
    const current = colors();
    for (const [fg, bg] of AA_PAIRS) {
      if (passesAA(current[fg], current[bg])) continue;
      const culprits = [fg, bg].filter((k) => k in overrides) as ColorKey[];
      if (culprits.length === 0) continue;
      for (const key of culprits) delete overrides[key];
      warn(
        `[Asistente Íbero] ${culprits.map((k) => "theme.colors." + k).join(" y ")} no alcanza contraste AA ` +
          `(${fg} sobre ${bg}); se usan los colores del preset`,
      );
      changed = true;
      break;
    }
  }

  const final = colors();
  const vars: Record<string, string> = {};
  for (const key of Object.keys(COLOR_TOKENS) as ColorKey[]) vars[COLOR_TOKENS[key]] = final[key];
  vars[ACCENT_TOKEN] =
    passesAA(final.primary, final.background) && passesAA(final.primary, final.surface) ? final.primary : final.text;
  // Lift the field toward white only when the text is the darker side, so the
  // move can only raise the text contrast.
  const textRgb = parseHex(final.text)!;
  const bgRgb = parseHex(final.background)!;
  const field = luminance(textRgb) < luminance(bgRgb) ? mixHex(final.background, "#ffffff", 0.6) : final.background;
  vars[FIELD_TOKEN] = field;
  vars[MUTED_TOKEN] = readableMix(final.text, [final.background, final.surface, field]);
  vars[HEADER_MUTED_TOKEN] = readableMix(final.header_text, [final.header_bg]);
  vars[BAND_TOKEN] = contrastRatio(final.primary, final.header_bg) >= 3 ? final.primary : final.header_text;

  const position: Position = t.position === "bottom-left" ? "bottom-left" : "bottom-right";
  return { preset, position, logoUrl: httpsUrl(t.logo_url), colors: final, vars };
}

/** Mix two hex colors in sRGB; weight is the share of the second color. */
export function mixHex(a: string, b: string, weight: number): string {
  const ca = parseHex(a)!;
  const cb = parseHex(b)!;
  return "#" + ca.map((c, i) => Math.round(c + (cb[i] - c) * weight).toString(16).padStart(2, "0")).join("");
}

/** The softest blend of fg toward the first ground that keeps AA on all grounds. */
function readableMix(fg: string, grounds: string[]): string {
  for (const weight of [0.3, 0.22, 0.15, 0.08]) {
    const candidate = mixHex(fg, grounds[0], weight);
    if (grounds.every((g) => passesAA(candidate, g))) return candidate;
  }
  return fg;
}

function httpsUrl(value: unknown): string | null {
  if (typeof value !== "string" || value.trim() === "") return null;
  try {
    const url = new URL(value.trim());
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

/** Apply the theme to a document root: preset attribute plus color tokens. */
export function applyTheme(root: HTMLElement, theme: ResolvedTheme): void {
  root.dataset.preset = theme.preset;
  for (const [name, value] of Object.entries(theme.vars)) root.style.setProperty(name, value);
}
