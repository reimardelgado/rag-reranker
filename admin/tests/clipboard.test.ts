import { afterEach, describe, expect, it, vi } from "vitest";
import { copyText } from "../src/lib/clipboard";

afterEach(() => vi.restoreAllMocks());

describe("copyText", () => {
  it("uses the async clipboard API when present", async () => {
    const writeText = vi.fn(async () => {});
    expect(await copyText("<script>", { clipboard: { writeText } } as unknown as Navigator)).toBe(true);
    expect(writeText).toHaveBeenCalledWith("<script>");
  });

  it("falls back to a hidden textarea and execCommand", async () => {
    const exec = vi.fn(() => true);
    (document as unknown as { execCommand: unknown }).execCommand = exec;
    expect(await copyText("hola", {} as Navigator)).toBe(true);
    expect(exec).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).toBeNull();
  });

  it("returns false when nothing works", async () => {
    const writeText = vi.fn(async () => {
      throw new Error("denied");
    });
    (document as unknown as { execCommand: unknown }).execCommand = () => false;
    expect(await copyText("x", { clipboard: { writeText } } as unknown as Navigator)).toBe(false);
  });
});
