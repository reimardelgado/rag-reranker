import { describe, expect, it } from "vitest";
import { changedKeys, deepEqual, diff, isDirty } from "../src/lib/draft";

const base = {
  "site.tone": "tu",
  "site.suggestions": ["a", "b"],
  "site.theme": { preset: "ceramica", colors: {}, logo_url: "", position: "bottom-right" },
};

describe("draft", () => {
  it("deepEqual ignores object key order but not array order", () => {
    expect(deepEqual({ a: 1, b: { c: [1, 2] } }, { b: { c: [1, 2] }, a: 1 })).toBe(true);
    expect(deepEqual([1, 2], [2, 1])).toBe(false);
    expect(deepEqual({ a: 1 }, { a: 1, b: undefined })).toBe(false);
  });

  it("a fresh draft is clean", () => {
    const draft = structuredClone(base);
    expect(isDirty(base, draft)).toBe(false);
    expect(diff(base, draft)).toEqual({});
  });

  it("diff holds only the changed keys, with their whole new value", () => {
    const draft = structuredClone(base);
    draft["site.theme"].colors = { primary: "#004b87" } as never;
    draft["site.tone"] = "usted";
    expect(changedKeys(base, draft).sort()).toEqual(["site.theme", "site.tone"]);
    expect(diff(base, draft)).toEqual({
      "site.tone": "usted",
      "site.theme": { preset: "ceramica", colors: { primary: "#004b87" }, logo_url: "", position: "bottom-right" },
    });
  });

  it("reverting a change makes the draft clean again", () => {
    const draft = structuredClone(base);
    draft["site.suggestions"] = ["a", "b", "c"];
    expect(isDirty(base, draft)).toBe(true);
    draft["site.suggestions"] = ["a", "b"];
    expect(isDirty(base, draft)).toBe(false);
  });
});
