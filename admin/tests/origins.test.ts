import { describe, expect, it } from "vitest";
import { originError, normalizeOrigin } from "../src/lib/origins";

describe("origins", () => {
  it("accepts and normalizes exact origins", () => {
    expect(originError("https://www.museo.es")).toBeNull();
    expect(originError("http://localhost:5173")).toBeNull();
    expect(normalizeOrigin("https://Museo.es:443")).toBe("https://museo.es");
  });

  it("rejects wildcards, paths and other schemes with a Spanish reason", () => {
    expect(originError("https://*.museo.es")).toBe("No se admiten comodines (*).");
    expect(originError("https://museo.es/")).toBe("Sin ruta ni barra final: solo esquema://dominio[:puerto].");
    expect(originError("ftp://museo.es")).toBe("Debe empezar por https:// o http://.");
    expect(originError("museo.es")).toBe("Debe empezar por https:// o http://.");
  });
});
