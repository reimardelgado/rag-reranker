import { afterEach, describe, expect, it, vi } from "vitest";
import { COLOR_TOKENS, PRESETS, resolveTheme } from "../src/lib/theme";
import { passesAA } from "../src/lib/contrast";

afterEach(() => vi.restoreAllMocks());

describe("COLOR_TOKENS", () => {
  it("maps every configurable color to one CSS custom property", () => {
    expect(COLOR_TOKENS).toEqual({
      primary: "--c-action",
      on_primary: "--c-on-action",
      header_bg: "--c-header-bg",
      header_text: "--c-header-text",
      background: "--c-bg",
      surface: "--c-surface",
      text: "--c-text",
      user_bubble: "--c-user-bg",
      user_text: "--c-user-text",
    });
  });

  it("every preset defines every color and passes its own AA pairs", () => {
    const warn = vi.fn();
    for (const preset of ["ceramica", "cuaderno", "habitual"] as const) {
      expect(Object.keys(PRESETS[preset].colors).sort()).toEqual(Object.keys(COLOR_TOKENS).sort());
      const t = resolveTheme({ preset }, warn);
      for (const [key, token] of Object.entries(COLOR_TOKENS)) {
        expect(t.vars[token]).toBe(PRESETS[preset].colors[key as keyof typeof COLOR_TOKENS]);
      }
    }
    expect(warn).not.toHaveBeenCalled();
  });
});

describe("resolveTheme", () => {
  it("defaults to ceramica, bottom-right and no logo", () => {
    const t = resolveTheme(undefined, vi.fn());
    expect(t.preset).toBe("ceramica");
    expect(t.position).toBe("bottom-right");
    expect(t.logoUrl).toBeNull();
    expect(t.vars["--c-action"]).toBe("#6b2a1e");
  });

  it("applies colors over the preset tokens", () => {
    const warn = vi.fn();
    const t = resolveTheme(
      {
        preset: "habitual",
        position: "bottom-left",
        logo_url: "https://example.org/logo.svg",
        colors: {
          primary: "#0B5D3B",
          on_primary: "#FFFFFF",
          header_bg: "#0B3D2E",
          header_text: "#F4F1E8",
          background: "#FAFAF7",
          surface: "#ECEFE9",
          text: "#14201A",
          user_bubble: "#0B5D3B",
          user_text: "#FFFFFF",
        },
      },
      warn,
    );
    expect(warn).not.toHaveBeenCalled();
    expect(t.preset).toBe("habitual");
    expect(t.position).toBe("bottom-left");
    expect(t.logoUrl).toBe("https://example.org/logo.svg");
    expect(t.vars).toMatchObject({
      "--c-action": "#0b5d3b",
      "--c-on-action": "#ffffff",
      "--c-header-bg": "#0b3d2e",
      "--c-header-text": "#f4f1e8",
      "--c-bg": "#fafaf7",
      "--c-surface": "#ecefe9",
      "--c-text": "#14201a",
      "--c-user-bg": "#0b5d3b",
      "--c-user-text": "#ffffff",
    });
  });

  it("treats top-level theme.primary as an alias of colors.primary (colors win)", () => {
    expect(resolveTheme({ primary: "#1f4e79" }, vi.fn()).vars["--c-action"]).toBe("#1f4e79");
    expect(resolveTheme({ primary: "#1f4e79", colors: { primary: "#5a1a10" } }, vi.fn()).vars["--c-action"]).toBe(
      "#5a1a10",
    );
  });

  it("ignores and warns about an override that fails AA against its pair", () => {
    const warn = vi.fn();
    // Pale yellow action under the slip-colored ceramica label text: fails.
    const t = resolveTheme({ colors: { primary: "#f5e663" } }, warn);
    expect(t.vars["--c-action"]).toBe(PRESETS.ceramica.colors.primary);
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0][0])).toContain("primary");
  });

  it("drops both members of a failing pair when both were overridden", () => {
    const warn = vi.fn();
    const t = resolveTheme({ colors: { header_bg: "#777777", header_text: "#888888", surface: "#ffffff" } }, warn);
    expect(t.vars["--c-header-bg"]).toBe(PRESETS.ceramica.colors.header_bg);
    expect(t.vars["--c-header-text"]).toBe(PRESETS.ceramica.colors.header_text);
    expect(t.vars["--c-surface"]).toBe("#ffffff");
    expect(warn).toHaveBeenCalled();
  });

  it("checks text against both background and surface", () => {
    const warn = vi.fn();
    // Dark surface override makes the default ink text fail on bot bubbles.
    const t = resolveTheme({ colors: { surface: "#2a2a2a" } }, warn);
    expect(t.vars["--c-surface"]).toBe(PRESETS.ceramica.colors.surface);
    expect(warn).toHaveBeenCalledTimes(1);
  });

  it("ignores malformed colors, unknown keys and unknown presets with a warning", () => {
    const warn = vi.fn();
    const t = resolveTheme(
      { preset: "neon", colors: { primary: "red", text: "#12", bogus: "#000000" }, position: "top" },
      warn,
    );
    expect(t.preset).toBe("ceramica");
    expect(t.position).toBe("bottom-right");
    expect(t.vars["--c-action"]).toBe(PRESETS.ceramica.colors.primary);
    expect(t.vars["--c-text"]).toBe(PRESETS.ceramica.colors.text);
    expect(Object.values(t.vars)).not.toContain("#000000");
    expect(warn).toHaveBeenCalled();
  });

  it("rejects non-https logo URLs", () => {
    expect(resolveTheme({ logo_url: "http://example.org/l.png" }, vi.fn()).logoUrl).toBeNull();
    expect(resolveTheme({ logo_url: "javascript:alert(1)" }, vi.fn()).logoUrl).toBeNull();
  });

  it("derives muted, header-muted and field tokens that keep AA for any accepted palette", () => {
    const palettes = [
      { preset: "ceramica" },
      { preset: "cuaderno" },
      { preset: "habitual" },
      // Dark custom palette: light text on a dark ground.
      { preset: "habitual", colors: { background: "#102018", surface: "#1b2e24", text: "#eef3ee" } },
      // Borderline 4.6:1 body text.
      { preset: "habitual", colors: { text: "#737373" } },
    ];
    for (const theme of palettes) {
      const v = resolveTheme(theme, vi.fn()).vars;
      for (const ground of [v["--c-bg"], v["--c-surface"], v["--c-field"]]) {
        expect(passesAA(v["--c-muted"], ground)).toBe(true);
        expect(passesAA(v["--c-text"], ground)).toBe(true);
      }
      expect(passesAA(v["--c-header-muted"], v["--c-header-bg"])).toBe(true);
    }
  });

  it("derives a readable accent for links and chips from the action color", () => {
    // AA against background and surface: the action color itself.
    expect(resolveTheme({ preset: "habitual" }, vi.fn()).vars["--c-accent-text"]).toBe("#2563eb");
    // A bright action that is fine for its button label but not as text on
    // the light ground falls back to the body text color.
    const t = resolveTheme({ preset: "habitual", colors: { primary: "#ff9f1c", on_primary: "#1a1a1a" } }, vi.fn());
    expect(t.vars["--c-action"]).toBe("#ff9f1c");
    expect(t.vars["--c-accent-text"]).toBe(PRESETS.habitual.colors.text);
  });
});

describe("band paint (--c-band)", () => {
  it("paints the preset motifs with the primary color when it stands out from the header", () => {
    const t = resolveTheme({ preset: "ceramica" }, vi.fn());
    expect(t.vars["--c-band"]).toBe(PRESETS.ceramica.colors.primary);
  });

  it("falls back to the header text when the primary is too close to the header ground", () => {
    const colors = { primary: "#0b3d2e", on_primary: "#ffffff", header_bg: "#0b3d2e", header_text: "#ffffff" };
    const t = resolveTheme({ preset: "ceramica", colors }, vi.fn());
    expect(t.vars["--c-band"]).toBe("#ffffff");
  });
});
