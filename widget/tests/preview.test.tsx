import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act } from "preact/test-utils";
import { renderPreview } from "../src/app/preview";

const CONFIG = {
  display_name: "Museo Íbero",
  greeting: "Hola, soy el asistente del museo.",
  suggestions: ["¿Qué es un oppidum?", "¿Dónde está Puente Tablas?"],
  tone: "usted",
  theme: { preset: "cuaderno", colors: { primary: "#aa1144", on_primary: "#ffffff" }, logo_url: "", position: "bottom-left" },
  sources_display: "list",
};

const SAMPLE = [
  { role: "user" as const, content: "¿Dónde está el oppidum de Puente Tablas?" },
  {
    role: "assistant" as const,
    content: "Al norte de Jaén.\n\n---\n**Fuentes**\n- [Jaén, tierra íbera p.112]\n- [Memoria Puente Tablas 2019 p.34]",
  },
];

async function waitFor(check: () => void, timeout = 2000) {
  const start = Date.now();
  for (;;) {
    try {
      check();
      return;
    } catch (error) {
      if (Date.now() - start > timeout) throw error;
      await act(async () => {
        await new Promise((r) => setTimeout(r, 10));
      });
    }
  }
}

let frame: HTMLIFrameElement;
let doc: Document;
let container: HTMLElement;

beforeEach(() => {
  frame = document.createElement("iframe");
  document.body.appendChild(frame);
  doc = frame.contentDocument!;
  container = doc.createElement("div");
  container.id = "app";
  doc.body.appendChild(container);
  delete document.documentElement.dataset.preset;
  document.documentElement.removeAttribute("style");
});

afterEach(() => {
  frame.remove();
  vi.restoreAllMocks();
});

describe("renderPreview", () => {
  it("renders the real chat with the given config and sample messages, without network", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const unmount = renderPreview(container, CONFIG, SAMPLE);
    await waitFor(() => expect(container.textContent).toContain(CONFIG.greeting));
    expect(container.querySelector("h1")?.textContent).toBe("Museo Íbero");
    const chips = [...container.querySelectorAll("[aria-label='Preguntas sugeridas'] button")].map((b) => b.textContent);
    expect(chips).toEqual(CONFIG.suggestions);
    expect(container.textContent).toContain("Al norte de Jaén.");
    const sources = [...container.querySelectorAll("ol[aria-label='Fuentes'] li")].map((li) => li.textContent);
    expect(sources).toHaveLength(2);
    expect(sources[0]).toContain("Jaén, tierra íbera p.112");
    expect(container.querySelector("input")?.getAttribute("placeholder")).toBe("Escriba su pregunta…");
    expect(fetchSpy).not.toHaveBeenCalled();
    unmount();
    expect(container.innerHTML).toBe("");
  });

  it("themes the container's own document, never the host document", async () => {
    renderPreview(container, CONFIG, SAMPLE);
    await waitFor(() => expect(doc.documentElement.dataset.preset).toBe("cuaderno"));
    expect(doc.documentElement.style.getPropertyValue("--c-action")).toBe("#aa1144");
    expect(document.documentElement.dataset.preset).toBeUndefined();
    expect(document.documentElement.style.getPropertyValue("--c-action")).toBe("");
  });

  it("re-rendering with a new config updates the chat and keeps the conversation", async () => {
    renderPreview(container, CONFIG, SAMPLE);
    await waitFor(() => expect(container.textContent).toContain("Al norte de Jaén."));
    renderPreview(
      container,
      { ...CONFIG, display_name: "Otro nombre", sources_display: "collapsed", theme: { preset: "habitual" } },
      SAMPLE,
    );
    await waitFor(() => expect(container.querySelector("h1")?.textContent).toBe("Otro nombre"));
    await waitFor(() => expect(doc.documentElement.dataset.preset).toBe("habitual"));
    expect(container.querySelector("details.sources-box summary")?.textContent).toBe("Fuentes (2)");
    expect(container.textContent).toContain("Al norte de Jaén.");
  });

  it("does not warn on the console about failing AA pairs (the admin shows them)", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const failing = { ...CONFIG, theme: { preset: "ceramica", colors: { primary: "#f5e663" } } };
    renderPreview(container, failing, SAMPLE);
    await waitFor(() => expect(doc.documentElement.dataset.preset).toBe("ceramica"));
    renderPreview(container, { ...failing, display_name: "Otro" }, SAMPLE);
    await waitFor(() => expect(container.querySelector("h1")?.textContent).toBe("Otro"));
    // The failing pair still falls back to the preset color, as in the real widget.
    expect(doc.documentElement.style.getPropertyValue("--c-action")).toBe("#6b2a1e");
    expect(warn).not.toHaveBeenCalled();
  });

  it("can opt back into the warnings", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    renderPreview(container, { ...CONFIG, theme: { preset: "ceramica", colors: { primary: "#f5e663" } } }, SAMPLE, {
      warnTheme: true,
    });
    await waitFor(() => expect(warn).toHaveBeenCalledTimes(1));
    expect(String(warn.mock.calls[0][0])).toContain("theme.colors.primary");
  });
});
