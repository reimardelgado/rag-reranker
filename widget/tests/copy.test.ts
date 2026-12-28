import { describe, expect, it } from "vitest";
import { microcopy } from "../src/lib/copy";

describe("microcopy", () => {
  it("uses tú by default", () => {
    const c = microcopy("tu", "Asistente Íbero UJA");
    expect(c.placeholder).toBe("Escribe tu pregunta…");
    expect(c.inputLabel).toBe("Escribe tu pregunta");
    expect(c.greetingFallback).toBe("Hola, soy Asistente Íbero UJA. ¿Qué quieres saber sobre los íberos de Jaén?");
    expect(microcopy(undefined, "X").placeholder).toBe("Escribe tu pregunta…");
    expect(microcopy("vos", "X").placeholder).toBe("Escribe tu pregunta…");
  });

  it("uses usted when the site is formal", () => {
    const c = microcopy("usted", "Asistente Íbero UJA");
    expect(c.placeholder).toBe("Escriba su pregunta…");
    expect(c.inputLabel).toBe("Escriba su pregunta");
    expect(c.greetingFallback).toBe("Hola, soy Asistente Íbero UJA. ¿Qué desea saber sobre los íberos de Jaén?");
    expect(c.retryHint).toContain("Vuelva a intentarlo");
  });

  it("keeps shared labels and the typing announcement", () => {
    const c = microcopy("tu", "Asistente Íbero UJA");
    expect(c.send).toBe("Enviar");
    expect(c.retry).toBe("Reintentar");
    expect(c.typing).toBe("Asistente Íbero UJA está escribiendo…");
    expect(c.unavailable).toBe("El asistente no está disponible en este sitio");
    expect(c.rateLimited(12)).toBe("Has enviado muchas preguntas seguidas. Podrás preguntar de nuevo en 12 s.");
    expect(c.rateReady).toBe("Ya puedes volver a preguntar.");
    expect(microcopy("usted", "X").rateReady).toBe("Ya puede volver a preguntar.");
    expect(microcopy("usted", "X").rateLimited(1)).toBe(
      "Ha enviado muchas preguntas seguidas. Podrá preguntar de nuevo en 1 s.",
    );
  });
});
