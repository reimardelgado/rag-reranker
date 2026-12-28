import { contrastRatio, passesAA } from "@widget/lib/contrast";
import { AA_PAIRS, PRESETS } from "@widget/lib/theme";
import type { ColorKey, PresetName } from "@widget/lib/theme";

/**
 * Client-side AA check for the appearance draft. Same rule as the backend
 * (docs/widget-api.md): a text/ground pair is checked when at least one of
 * its two colors is overridden; the other comes from the preset. The widget's
 * own contrast math and pair list are reused through the @widget alias.
 */
export const COLOR_KEYS: ColorKey[] = [
  "primary",
  "on_primary",
  "header_bg",
  "header_text",
  "background",
  "surface",
  "text",
  "user_bubble",
  "user_text",
];

export const COLOR_LABELS: Record<ColorKey, string> = {
  primary: "Principal",
  on_primary: "Texto sobre principal",
  header_bg: "Fondo de cabecera",
  header_text: "Texto de cabecera",
  background: "Fondo",
  surface: "Superficie",
  text: "Texto",
  user_bubble: "Burbuja del usuario",
  user_text: "Texto del usuario",
};

export const AA_MINIMUM = 4.5;

export interface ThemeColorsDraft {
  preset: PresetName;
  colors: Partial<Record<ColorKey, string>>;
}

export interface AaWarning {
  fg: ColorKey;
  bg: ColorKey;
  fgHex: string;
  bgHex: string;
  ratio: number;
  message: string;
  /** A text color that passes on the current ground. */
  suggestion?: string;
}

const HEX = /^#[0-9a-f]{6}$/i;

export function isHex(value: unknown): value is string {
  return typeof value === "string" && HEX.test(value.trim());
}

export function effectiveColors(theme: ThemeColorsDraft): Record<ColorKey, string> {
  const preset = PRESETS[theme.preset] ?? PRESETS.ceramica;
  const out = { ...preset.colors };
  for (const key of COLOR_KEYS) {
    const v = theme.colors[key];
    if (isHex(v)) out[key] = v.trim().toLowerCase();
  }
  return out;
}

/** Truncated (never rounded up) to two decimals, Spanish comma: 2,16:1. */
export function formatRatio(ratio: number): string {
  const truncated = Math.floor(ratio * 100 + 1e-9) / 100;
  return truncated.toFixed(2).replace(".", ",") + ":1";
}

function suggest(fgDefault: string, bgHex: string): string | undefined {
  const candidates = [fgDefault, "#1e1712", "#ffffff", "#000000"];
  const passing = candidates.filter((c) => passesAA(c, bgHex));
  if (passing.length === 0) return undefined;
  return passing.includes(fgDefault) ? fgDefault : passing.sort((a, b) => contrastRatio(b, bgHex) - contrastRatio(a, bgHex))[0];
}

export function aaWarnings(theme: ThemeColorsDraft): AaWarning[] {
  const colors = effectiveColors(theme);
  const preset = PRESETS[theme.preset] ?? PRESETS.ceramica;
  const warnings: AaWarning[] = [];
  for (const [fg, bg] of AA_PAIRS) {
    if (!isHex(theme.colors[fg]) && !isHex(theme.colors[bg])) continue;
    const ratio = contrastRatio(colors[fg], colors[bg]);
    if (ratio >= AA_MINIMUM) continue;
    warnings.push({
      fg,
      bg,
      fgHex: colors[fg],
      bgHex: colors[bg],
      ratio,
      message:
        `${COLOR_LABELS[fg]} sobre ${COLOR_LABELS[bg]} (${colors[fg]} sobre ${colors[bg]}): ` +
        `contraste ${formatRatio(ratio)}; el mínimo es 4,5:1.`,
      suggestion: suggest(preset.colors[fg], colors[bg]),
    });
  }
  return warnings;
}
