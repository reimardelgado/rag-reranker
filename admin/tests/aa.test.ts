import { describe, expect, it } from "vitest";
import { aaWarnings, effectiveColors, formatRatio } from "../src/lib/aa";

describe("AA warnings", () => {
  it("formats the ratio truncated to two decimals with a comma", () => {
    expect(formatRatio(2.169)).toBe("2,16:1");
    expect(formatRatio(4.4999)).toBe("4,49:1");
    expect(formatRatio(21)).toBe("21,00:1");
  });

  it("no warnings for a preset without overrides", () => {
    for (const preset of ["ceramica", "cuaderno", "habitual"] as const) {
      expect(aaWarnings({ preset, colors: {} })).toEqual([]);
    }
  });

  it("checks a pair when one of its colors is overridden (backend example)", () => {
    const warnings = aaWarnings({ preset: "habitual", colors: { primary: "#7fb2ff" } });
    expect(warnings).toHaveLength(1);
    const w = warnings[0];
    expect([w.fg, w.bg]).toEqual(["on_primary", "primary"]);
    expect(w.fgHex).toBe("#ffffff");
    expect(w.bgHex).toBe("#7fb2ff");
    expect(formatRatio(w.ratio)).toBe("2,16:1");
    expect(w.message).toBe(
      "Texto sobre principal sobre Principal (#ffffff sobre #7fb2ff): contraste 2,16:1; el mínimo es 4,5:1.",
    );
    // The suggestion is a text color that passes on the chosen ground.
    expect(w.suggestion).toMatch(/^#[0-9a-f]{6}$/);
    expect(aaWarnings({ preset: "habitual", colors: { primary: "#7fb2ff", on_primary: w.suggestion! } })).toEqual([]);
  });

  it("a passing override gives no warning; a pair is not checked when neither color is overridden", () => {
    expect(aaWarnings({ preset: "ceramica", colors: { header_text: "#000000" } })).toEqual([]);
    const w = aaWarnings({ preset: "ceramica", colors: { header_text: "#7b5d47" } });
    expect(w.map((x) => x.fg + "/" + x.bg)).toEqual(["header_text/header_bg"]);
  });

  it("effective colors are the preset with the overrides on top", () => {
    const c = effectiveColors({ preset: "cuaderno", colors: { primary: "#AA0000" } });
    expect(c.primary).toBe("#aa0000");
    expect(c.header_bg).toBe("#3b2a1e");
  });
});
