import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "preact";
import { act } from "preact/test-utils";
import { AdminApi } from "../src/lib/api";
import { Workbench } from "../src/components/Workbench";
import { json, routeFetch, setValue, waitFor } from "./helpers";
import type { Call } from "./helpers";

const THEME = { preset: "ceramica", colors: {}, logo_url: "", position: "bottom-right" };
const RESOLVED = {
  ...THEME,
  colors: {
    primary: "#6b2a1e", on_primary: "#f2e6d6", header_bg: "#d9b48f", header_text: "#1e1712",
    background: "#f2e6d6", surface: "#e7ccae", text: "#1e1712", user_bubble: "#6b2a1e", user_text: "#f2e6d6",
  },
};

const SITE_DETAIL = {
  site: { id: "museo", name: "Museo Íbero de Jaén", public_key: "pk_abc", allowed_origins: ["https://www.museo.es"], enabled: true, created_at: "2025-01-01T00:00:00Z" },
  settings: {
    "site.display_name": { value: "Asistente Íbero UJA", source: "default", site_value: null },
    "site.greeting": { value: "Hola, soy el asistente del museo.", source: "site", site_value: "Hola, soy el asistente del museo." },
    "site.suggestions": { value: ["¿Qué es un oppidum?"], source: "site", site_value: ["¿Qué es un oppidum?"] },
    "site.tone": { value: "tu", source: "default", site_value: null },
    "site.theme": { value: RESOLVED, source: "default", site_value: null },
    "chat.sources_display": { value: "collapsed", source: "default", site_value: null },
    "web_search.enabled": { value: true, source: "default", site_value: null },
    "rate_limit.per_minute": { value: 20, source: "default", site_value: null },
  },
};

const SETTINGS = {
  settings: {
    "web_search.mode": { value: "fallback", source: "env" },
    "web_search.shadow": { value: false, source: "default" },
    "web_search.enabled": { value: true, source: "default" },
    "chat.sources_display": { value: "collapsed", source: "default" },
    "site.display_name": { value: "Asistente Íbero UJA", source: "default" },
    "site.greeting": { value: "¡Hola!", source: "default" },
    "site.suggestions": { value: [], source: "default" },
    "site.tone": { value: "tu", source: "default" },
    "site.theme": { value: THEME, source: "default" },
    "rate_limit.per_minute": { value: 20, source: "default" },
  },
};

const AA_DETAIL =
  "Valor inválido para site.theme: el par on_primary/primary (#f2e6d6 sobre #d9b48f) tiene un contraste de 1.66:1 y WCAG AA exige al menos 4.5:1";

let root: HTMLElement;
beforeEach(() => {
  root = document.createElement("div");
  document.body.appendChild(root);
});
afterEach(() => {
  render(null, root);
  root.remove();
  vi.restoreAllMocks();
});

function previewDoc(): Document {
  const frame = root.querySelector<HTMLIFrameElement>("iframe[title='Vista previa del chat']");
  if (!frame?.contentDocument) throw new Error("no preview frame");
  return frame.contentDocument;
}

// A theme stored before the AA rule (or under older preset colors) that fails one pair.
const STORED_FAILING = { preset: "ceramica", colors: { header_text: "#7b5d47" }, logo_url: "", position: "bottom-right" };
const FAILING_DETAIL = {
  ...SITE_DETAIL,
  settings: {
    ...SITE_DETAIL.settings,
    "site.theme": {
      value: { ...RESOLVED, colors: { ...RESOLVED.colors, header_text: "#7b5d47" } },
      source: "site",
      site_value: STORED_FAILING,
    },
  },
};

function mount(
  tab: "apariencia" | "funciones" | "instalacion",
  extra: Record<string, (c: Call) => Response> = {},
  detail: unknown = SITE_DETAIL,
) {
  const r = routeFetch({
    "GET /admin/v1/sites/museo": () => json(200, detail),
    "GET /admin/v1/settings": () => json(200, SETTINGS),
    ...extra,
  });
  const api = new AdminApi({ fetch: r.fetch });
  api.setCsrf("csrf-1");
  render(<Workbench api={api} scope={{ kind: "site", id: "museo" }} tab={tab} />, root);
  return r.calls;
}

describe("Workbench · Apariencia", () => {
  it("renders the draft in the live preview and updates it after an edit", async () => {
    mount("apariencia");
    await waitFor(() => expect(previewDoc().body.textContent).toContain("Hola, soy el asistente del museo."));
    expect(previewDoc().documentElement.style.getPropertyValue("--c-action")).toBe("#6b2a1e");
    expect(previewDoc().body.textContent).toContain("¿Qué es un oppidum?");
    expect(root.textContent).not.toContain("Cambios sin guardar");

    const hex = root.querySelector<HTMLInputElement>("#color-primary")!;
    expect(hex.value).toBe("#6b2a1e");
    await act(async () => setValue(hex, "#004b87"));
    await waitFor(() => expect(previewDoc().documentElement.style.getPropertyValue("--c-action")).toBe("#004b87"));
    expect(root.textContent).toContain("Cambios sin guardar");

    const greeting = root.querySelector<HTMLTextAreaElement>("#text-greeting")!;
    await act(async () => setValue(greeting, "Bienvenida de prueba"));
    await waitFor(() => expect(previewDoc().body.textContent).toContain("Bienvenida de prueba"));
  });

  it("warns inline about AA contrast with the ratio and the minimum", async () => {
    mount("apariencia");
    await waitFor(() => expect(root.querySelector("#color-header_text")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-header_text")!, "#7b5d47"));
    await waitFor(() =>
      expect(root.querySelector("#aa-warnings")?.textContent).toContain("(#7b5d47 sobre #d9b48f): contraste 3,10:1"),
    );
    expect(root.querySelector("#aa-warnings")?.textContent).toContain("el mínimo es 4,5:1");
    expect(root.querySelector("#color-header_text")?.getAttribute("aria-invalid")).toBe("true");
  });

  it("saves only the changed keys and shows the server 422 text", async () => {
    // The server stays authoritative: a draft that passes the client check can still be rejected.
    const calls = mount("apariencia", {
      "PATCH /admin/v1/sites/museo": () => json(422, { detail: AA_DETAIL }),
    });
    await waitFor(() => expect(root.querySelector("#color-on_primary")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-primary")!, "#004b87"));
    await waitFor(() => expect(root.textContent).toContain("Cambios sin guardar"));
    const save = [...root.querySelectorAll("button")].find((b) => b.textContent === "Guardar")!;
    await act(async () => save.click());
    await waitFor(() => expect(root.querySelector("[role='alert'].save-error")?.textContent).toContain(AA_DETAIL));
    const patch = calls.find((c) => c.method === "PATCH")!;
    expect(patch.headers["x-csrf-token"]).toBe("csrf-1");
    expect(patch.body).toEqual({
      settings: { "site.theme": { preset: "ceramica", colors: { primary: "#004b87" }, logo_url: "", position: "bottom-right" } },
    });
    expect(root.textContent).toContain("Cambios sin guardar");
  });

  it("disables Guardar while a client-side AA check fails and says why", async () => {
    const calls = mount("apariencia");
    await waitFor(() => expect(root.querySelector("#color-header_text")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-header_text")!, "#7b5d47"));
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-primary")!, "#d9b48f"));
    await waitFor(() => expect(root.textContent).toContain("Cambios sin guardar"));
    const save = () => [...root.querySelectorAll("button")].find((b) => b.textContent === "Guardar")!;
    expect(save().disabled).toBe(true);
    const reason = root.querySelector("#save-blocked")!;
    expect(reason.textContent).toBe(
      "Corrige el contraste de: Texto sobre principal sobre Principal, Texto de cabecera sobre Fondo de cabecera.",
    );
    expect(save().getAttribute("aria-describedby")).toBe("save-blocked");
    await act(async () => save().click());
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);

    // Fixing every pair enables it again.
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-header_text")!, "#1e1712"));
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-primary")!, "#004b87"));
    await waitFor(() => expect(save().disabled).toBe(false));
    expect(root.querySelector("#save-blocked")).toBeNull();
    expect(save().hasAttribute("aria-describedby")).toBe(false);
  });

  it("with a stored theme failing AA, saves other settings and never sends the theme", async () => {
    const calls = mount("apariencia", { "PATCH /admin/v1/sites/museo": () => json(200, FAILING_DETAIL) }, FAILING_DETAIL);
    await waitFor(() => expect(root.querySelector("#text-greeting")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLTextAreaElement>("#text-greeting")!, "Bienvenida de prueba"));
    await waitFor(() => expect(root.textContent).toContain("Cambios sin guardar"));
    const save = () => [...root.querySelectorAll("button")].find((b) => b.textContent === "Guardar")!;
    expect(save().disabled).toBe(false);
    expect(root.querySelector("#save-blocked")).toBeNull();
    await act(async () => save().click());
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const patch = calls.find((c) => c.method === "PATCH")!;
    expect(patch.body).toEqual({ settings: { "site.greeting": "Bienvenida de prueba" } });
  });

  it("with a stored theme failing AA, blocks Guardar once the theme itself changes and still fails", async () => {
    const calls = mount("apariencia", {}, FAILING_DETAIL);
    await waitFor(() => expect(root.querySelector("#color-primary")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-primary")!, "#004b87"));
    await waitFor(() => expect(root.textContent).toContain("Cambios sin guardar"));
    const save = () => [...root.querySelectorAll("button")].find((b) => b.textContent === "Guardar")!;
    expect(save().disabled).toBe(true);
    expect(root.querySelector("#save-blocked")?.textContent).toBe(
      "Corrige el contraste de: Texto de cabecera sobre Fondo de cabecera.",
    );
    await act(async () => save().click());
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("shows a non-blocking notice listing the stored pairs that fail contrast", async () => {
    mount("apariencia", {}, FAILING_DETAIL);
    await waitFor(() => expect(root.querySelector("#aa-stored")).not.toBeNull());
    const notice = root.querySelector("#aa-stored")!;
    expect(notice.getAttribute("role")).toBe("status");
    expect(notice.textContent).toBe(
      "Los colores guardados no tienen contraste suficiente en: Texto de cabecera sobre Fondo de cabecera. " +
        "Puedes guardar otros ajustes; los colores sólo se guardarán cuando cumplan el mínimo de 4,5:1.",
    );
    // Nothing pending, so no save bar and no block.
    expect(root.textContent).not.toContain("Cambios sin guardar");
  });

  it("shows no stored-contrast notice when the stored colors pass", async () => {
    mount("apariencia");
    await waitFor(() => expect(root.querySelector("#color-primary")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-header_text")!, "#7b5d47"));
    await waitFor(() => expect(root.querySelector("#aa-warnings")?.textContent).toContain("contraste 3,10:1"));
    expect(root.querySelector("#aa-stored")).toBeNull();
  });

  it("Descartar restores the saved values", async () => {
    mount("apariencia");
    await waitFor(() => expect(root.querySelector("#color-primary")).not.toBeNull());
    await act(async () => setValue(root.querySelector<HTMLInputElement>("#color-primary")!, "#004b87"));
    await waitFor(() => expect(root.textContent).toContain("Cambios sin guardar"));
    const discard = [...root.querySelectorAll("button")].find((b) => b.textContent === "Descartar")!;
    await act(async () => discard.click());
    await waitFor(() => expect(root.querySelector<HTMLInputElement>("#color-primary")!.value).toBe("#6b2a1e"));
    expect(root.textContent).not.toContain("Cambios sin guardar");
  });
});

describe("Workbench · Instalación", () => {
  it("copies the snippet and says Copiado", async () => {
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    mount("instalacion", {
      "GET /admin/v1/sites/museo/snippet": () =>
        json(200, { snippets: { bubble: "<script data-mode=\"bubble\"></script>", inline: "<div></div>", page: "<div p></div>" } }),
    });
    await waitFor(() => expect(root.querySelector("pre code")?.textContent).toBe("<script data-mode=\"bubble\"></script>"));
    const copy = [...root.querySelectorAll("button")].find((b) => b.textContent === "Copiar")!;
    await act(async () => copy.click());
    await waitFor(() => expect(copy.textContent).toBe("Copiado"));
    expect(writeText).toHaveBeenCalledWith("<script data-mode=\"bubble\"></script>");
  });
});
