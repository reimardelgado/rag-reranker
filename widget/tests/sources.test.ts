import { describe, expect, it } from "vitest";
import { splitAnswer } from "../src/lib/sources";

const LIST =
  "Está al norte de Jaén." +
  "\n\n---\n**Fuentes**\n- [ruiz.pdf p.511]\n- [jaen_tierra_ibera.pdf p.112]" +
  "\n\n---\n**Fuentes web (no verificadas)**\n- [Ruta de los Íberos](https://example.org/ruta)\n- [Malo](javascript:alert(1))";

const COLLAPSED =
  "Respuesta." +
  "\n\n<details><summary>Fuentes (1)</summary>\n\n- [ruiz.pdf p.12]\n\n</details>" +
  "\n\n<details><summary>Fuentes web (no verificadas) (1)</summary>\n\n- [Torre](https://example.invalid/t)\n\n</details>";

describe("splitAnswer", () => {
  it("parses the list format into document and internet sources", () => {
    expect(splitAnswer(LIST)).toEqual({
      body: "Está al norte de Jaén.",
      sources: [
        { label: "ruiz.pdf p.511", web: false },
        { label: "jaen_tierra_ibera.pdf p.112", web: false },
        { label: "Ruta de los Íberos", url: "https://example.org/ruta", web: true },
        { label: "Malo", web: true },
      ],
    });
  });

  it("parses the collapsed <details> format", () => {
    expect(splitAnswer(COLLAPSED)).toEqual({
      body: "Respuesta.",
      sources: [
        { label: "ruiz.pdf p.12", web: false },
        { label: "Torre", url: "https://example.invalid/t", web: true },
      ],
    });
  });

  it("leaves an answer without a trailing sources block untouched", () => {
    const text = "Texto con --- y **Fuentes** en medio.\n\nSigue el texto.";
    expect(splitAnswer(text)).toEqual({ body: text, sources: [] });
  });

  it("does not strip a sources-looking block that is followed by more prose", () => {
    const text = "Inicio\n\n---\n**Fuentes**\n- [a.pdf p.1]\n\nY luego más texto.";
    expect(splitAnswer(text)).toEqual({ body: text, sources: [] });
  });

  it("while streaming, hides a partially received trailing block", () => {
    const partial = "Está al norte.\n\n---\n**Fuentes**\n- [ruiz.pdf p.5";
    expect(splitAnswer(partial, { partial: true }).body).toBe("Está al norte.");
    expect(splitAnswer("Hola\n\n<details><summ", { partial: true }).body).toBe("Hola");
  });
});
