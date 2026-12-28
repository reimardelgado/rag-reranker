import { describe, expect, it } from "vitest";
import { contrastRatio, parseHex, passesAA } from "../src/lib/contrast";

describe("contrast", () => {
  it("computes WCAG ratios", () => {
    expect(contrastRatio("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrastRatio("#ffffff", "#ffffff")).toBeCloseTo(1, 5);
    expect(contrastRatio("#2563EB", "#FFFFFF")).toBeCloseTo(5.17, 1);
  });

  it("applies the 4.5:1 AA threshold for normal text", () => {
    expect(passesAA("#767676", "#ffffff")).toBe(true); // 4.54
    expect(passesAA("#777777", "#ffffff")).toBe(false); // 4.48
  });

  it("parses only #rgb and #rrggbb", () => {
    expect(parseHex("#fff")).toEqual([255, 255, 255]);
    expect(parseHex("#6B2A1E")).toEqual([107, 42, 30]);
    expect(parseHex("red")).toBeNull();
    expect(parseHex("#12345")).toBeNull();
    expect(parseHex("#1234567")).toBeNull();
    expect(passesAA("red", "#fff")).toBe(false);
  });
});
