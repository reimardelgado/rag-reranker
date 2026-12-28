import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "preact";
import { act } from "preact/test-utils";
import { App } from "../src/app/App";
import { WidgetApi } from "../src/lib/api";

const CONFIG = {
  display_name: "Asistente Íbero UJA",
  greeting: "Hola, soy el Asistente Íbero UJA. ¿Qué quieres saber sobre los íberos de Jaén?",
  suggestions: ["¿Qué es el santuario de Castellar?", "¿Dónde está el oppidum de Puente Tablas?"],
  tone: "tu",
  theme: { preset: "ceramica", primary: "#6b2a1e", logo_url: "", position: "bottom-right" },
  sources_display: "list",
};

const delta = (c: string) => `data: ${JSON.stringify({ choices: [{ delta: { content: c } }] })}\n\n`;

function respond(status: number, body: string, type = "application/json") {
  return new Response(body, { status, headers: { "content-type": type } });
}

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

let root: HTMLElement;

beforeEach(() => {
  sessionStorage.clear();
  root = document.createElement("div");
  document.body.appendChild(root);
  Element.prototype.scrollTo = function () {};
});

afterEach(() => {
  render(null, root);
  root.remove();
});

function mount(responses: Response[]) {
  const calls: string[] = [];
  const fetchMock = vi.fn(async (url: string | URL | Request) => {
    calls.push(String(url));
    const next = responses.shift();
    if (!next) throw new Error("unexpected " + String(url));
    return next;
  }) as unknown as typeof fetch;
  const api = new WidgetApi({ base: "/w", key: "pk_demo", fetch: fetchMock });
  render(<App siteKey="pk_demo" mode="inline" api={api} storage={sessionStorage} />, root);
  return calls;
}

describe("App", () => {
  it("shows the configured greeting and suggestion chips", async () => {
    mount([respond(200, JSON.stringify(CONFIG))]);
    await waitFor(() => expect(root.textContent).toContain(CONFIG.greeting));
    const chips = [...root.querySelectorAll<HTMLButtonElement>("[aria-label='Preguntas sugeridas'] button")];
    expect(chips.map((c) => c.textContent)).toEqual(CONFIG.suggestions);
    expect(root.querySelector("[role='log']")).not.toBeNull();
    const input = root.querySelector<HTMLInputElement>("textarea, input[type='text']");
    expect(input?.getAttribute("placeholder")).toBe("Escribe tu pregunta…");
    expect(document.documentElement.dataset.preset).toBe("ceramica");
  });

  it("sends a chip and renders the streamed answer with its sources", async () => {
    const calls = mount([
      respond(200, JSON.stringify(CONFIG)),
      respond(200, JSON.stringify({ token: "T", expires_in: 1800 })),
      respond(
        200,
        delta("Está al norte de Jaén.") +
          delta("\n\n---\n**Fuentes**\n- [jaen.pdf p.112]") +
          delta("\n\n---\n**Fuentes web (no verificadas)**\n- [Ruta](https://example.org/r)") +
          "data: [DONE]\n\n",
        "text/event-stream",
      ),
    ]);
    await waitFor(() => expect(root.querySelector("[aria-label='Preguntas sugeridas'] button")).not.toBeNull());
    await act(async () => {
      root.querySelector<HTMLButtonElement>("[aria-label='Preguntas sugeridas'] button")!.click();
    });
    await waitFor(() => expect(root.textContent).toContain("Está al norte de Jaén."));
    await waitFor(() => expect(root.querySelector("ol[aria-label='Fuentes']")).not.toBeNull());
    const log = root.querySelector("[role='log']")!;
    expect(log.textContent).toContain("¿Qué es el santuario de Castellar?");
    expect(log.textContent).not.toContain("**Fuentes**");
    const items = [...root.querySelectorAll("ol[aria-label='Fuentes'] li")].map((li) => li.textContent);
    expect(items[0]).toContain("jaen.pdf p.112");
    expect(items[1]).toContain("Internet");
    expect(root.querySelector<HTMLAnchorElement>("ol[aria-label='Fuentes'] a")?.href).toBe("https://example.org/r");
    expect(calls).toEqual(["/w/config?key=pk_demo", "/w/session", "/w/chat"]);
    const stored = JSON.parse(sessionStorage.getItem("asistente-ibero:conversation:pk_demo")!);
    expect(stored).toHaveLength(2);
  });

  it("keeps Enviar available with an empty field; an empty submit sends nothing and focuses the field", async () => {
    const calls = mount([respond(200, JSON.stringify(CONFIG))]);
    await waitFor(() => expect(root.querySelector(".send")).not.toBeNull());
    const send = root.querySelector<HTMLButtonElement>(".send")!;
    expect(send.disabled).toBe(false);
    await act(async () => {
      send.click();
    });
    expect(calls).toEqual(["/w/config?key=pk_demo"]);
    expect(document.activeElement).toBe(root.querySelector("#ai-input"));
    expect(root.querySelectorAll(".msg--user")).toHaveLength(0);
  });

  it("shows the neutral unavailable message on 404 config", async () => {
    mount([respond(404, JSON.stringify({ detail: "Not Found" }))]);
    await waitFor(() => expect(root.textContent).toContain("El asistente no está disponible en este sitio"));
  });

  it("shows the wait from Retry-After when rate limited", async () => {
    mount([
      respond(200, JSON.stringify(CONFIG)),
      respond(200, JSON.stringify({ token: "T", expires_in: 1800 })),
      new Response("{}", { status: 429, headers: { "Retry-After": "12" } }),
    ]);
    await waitFor(() => expect(root.querySelector("[aria-label='Preguntas sugeridas'] button")).not.toBeNull());
    await act(async () => {
      root.querySelector<HTMLButtonElement>("[aria-label='Preguntas sugeridas'] button")!.click();
    });
    await waitFor(() => expect(root.textContent).toMatch(/Podrás preguntar de nuevo en 1[12] s\./));
  });

  it("warns on the console when a configured color pair fails AA (real frames)", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    mount([respond(200, JSON.stringify({ ...CONFIG, theme: { preset: "ceramica", colors: { primary: "#f5e663" } } }))]);
    await waitFor(() => expect(root.textContent).toContain(CONFIG.greeting));
    expect(warn).toHaveBeenCalledTimes(1);
    expect(String(warn.mock.calls[0][0])).toContain("theme.colors.primary");
    warn.mockRestore();
  });
});
