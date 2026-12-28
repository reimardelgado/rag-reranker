import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { boot } from "../src/loader/core";

const LOADER = "https://chat.example/widget/v1/assets/widget.js";
const FRAME = "https://chat.example/widget/v1/frame?key=pk_abc";

type Attrs = Record<string, string>;

function script(attrs: Attrs, parent: Element = document.body): HTMLScriptElement {
  const s = document.createElement("script");
  // jsdom does not fetch or run external scripts: the element is only data here.
  s.src = LOADER;
  for (const [name, value] of Object.entries({ "data-site-key": "pk_abc", ...attrs })) s.setAttribute(name, value);
  parent.appendChild(s);
  return s;
}

function box(id: string): HTMLDivElement {
  const div = document.createElement("div");
  div.id = id;
  document.body.appendChild(div);
  return div;
}

const tick = () => new Promise((r) => setTimeout(r, 0));

let shadows: ShadowRoot[];
let scrolled: Element[];

beforeEach(() => {
  delete window.AsistenteIbero;
  document.body.innerHTML = "";
  shadows = [];
  scrolled = [];
  const attach = HTMLElement.prototype.attachShadow;
  vi.spyOn(HTMLElement.prototype, "attachShadow").mockImplementation(function (this: HTMLElement, init) {
    const root = attach.call(this, init);
    shadows.push(root);
    return root;
  });
  // jsdom has no scrollIntoView; record which element was asked to scroll.
  Element.prototype.scrollIntoView = function (this: Element) {
    scrolled.push(this);
  };
});

afterEach(() => {
  vi.restoreAllMocks();
  delete window.AsistenteIbero;
  document.body.innerHTML = "";
});

describe("page mode", () => {
  it("renders the chat full-height inside the target container", () => {
    const target = box("asistente-ibero");
    boot(script({ "data-mode": "page", "data-target": "#asistente-ibero" }));
    const iframe = target.querySelector("iframe")!;
    expect(iframe).not.toBeNull();
    expect(iframe.src).toBe(`${FRAME}&mode=page`);
    expect(iframe.title).toBe("Chat de Asistente Íbero UJA");
    expect(target.style.minHeight).toBe("100vh");
    expect(target.style.display).toBe("flex");
    expect(iframe.style.flex).toBe("1 1 auto");
    expect(iframe.style.width).toBe("100%");
    expect(target.querySelector("a")).toBeNull();
  });

  it("keeps the container's own height when it has one", () => {
    const target = box("asistente-ibero");
    Object.defineProperty(target, "clientHeight", { value: 720 });
    boot(script({ "data-mode": "page", "data-target": "#asistente-ibero" }));
    expect(target.querySelector("iframe")).not.toBeNull();
    expect(target.style.minHeight).toBe("");
  });

  it("open() brings the page-mode chat into view instead of leaving the page", () => {
    const target = box("asistente-ibero");
    boot(script({ "data-mode": "page", "data-target": "#asistente-ibero" }));
    window.AsistenteIbero!.open();
    expect(scrolled).toEqual([target.querySelector("iframe")]);
  });

  it("without a target, adds a fallback link after the script", () => {
    const s = script({ "data-mode": "page" });
    boot(s);
    const link = s.nextElementSibling as HTMLAnchorElement;
    expect(link.tagName).toBe("A");
    expect(link.href).toBe(`${FRAME}&mode=page`);
    expect(link.textContent).toBe("Abrir Asistente Íbero UJA");
    expect(link.className).toBe("asistente-ibero-link");
    expect(document.querySelector("iframe")).toBeNull();
  });

  it("data-label sets the fallback link text", () => {
    const s = script({ "data-mode": "page", "data-label": "Pregunta al museo" });
    boot(s);
    expect((s.nextElementSibling as HTMLAnchorElement).textContent).toBe("Pregunta al museo");
  });
});

describe("bubble launcher", () => {
  function launcher(): HTMLButtonElement {
    expect(shadows).toHaveLength(1);
    return shadows[0].querySelector("button.launcher")!;
  }

  it("keeps the default accessible name", () => {
    boot(script({}));
    expect(launcher().getAttribute("aria-label")).toBe("Abrir chat de Asistente Íbero UJA");
  });

  it("uses data-label as the accessible name", () => {
    boot(script({ "data-label": "Pregunta al museo" }));
    expect(launcher().getAttribute("aria-label")).toBe("Pregunta al museo");
  });
});

describe("inline mode (unchanged)", () => {
  it("mounts a 600px iframe in the target", () => {
    const target = box("chat");
    boot(script({ "data-mode": "inline", "data-target": "#chat" }));
    const iframe = target.querySelector("iframe")!;
    expect(iframe.src).toBe(`${FRAME}&mode=inline`);
    expect(iframe.style.height).toBe("600px");
  });

  it("warns when the target does not exist", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    boot(script({ "data-mode": "inline", "data-target": "#nada" }));
    expect(warn).toHaveBeenCalledWith("[Asistente Íbero] no se encontró data-target #nada");
    expect(document.querySelector("iframe")).toBeNull();
  });
});

describe("SPA cleanup", () => {
  it("open() never points at a removed block", () => {
    const a = box("a");
    const b = box("b");
    boot(script({ "data-mode": "inline", "data-target": "#a" }));
    boot(script({ "data-mode": "inline", "data-target": "#b" }));
    window.AsistenteIbero!.open();
    expect(scrolled).toEqual([a.querySelector("iframe")]);
    a.remove();
    window.AsistenteIbero!.open();
    expect(scrolled[1]).toBe(b.querySelector("iframe"));
  });

  it("an emptied container no longer counts as a mounted chat", () => {
    const a = box("a");
    const b = box("b");
    boot(script({ "data-mode": "inline", "data-target": "#a" }));
    boot(script({ "data-mode": "inline", "data-target": "#b" }));
    a.replaceChildren();
    window.AsistenteIbero!.toggle();
    expect(scrolled).toEqual([b.querySelector("iframe")]);
  });

  it("prunes a removed block on its own (MutationObserver) and drops its listeners", async () => {
    const a = box("a");
    boot(script({ "data-mode": "inline", "data-target": "#a" }));
    const removed = vi.spyOn(window, "removeEventListener");
    a.remove();
    await tick();
    expect(removed).toHaveBeenCalledWith("message", expect.any(Function));
  });

  it("prunes a removed bubble so open() falls back to the inline block", () => {
    const a = box("a");
    boot(script({}));
    boot(script({ "data-mode": "inline", "data-target": "#a" }));
    document.querySelector("[data-asistente-ibero]")!.remove();
    window.AsistenteIbero!.open();
    expect(scrolled).toEqual([a.querySelector("iframe")]);
  });
});

describe("window.AsistenteIbero.mount()", () => {
  it("mounts new script tags and is idempotent", () => {
    box("a");
    boot(script({ "data-mode": "inline", "data-target": "#a" }));
    const api = window.AsistenteIbero!;
    const b = box("b");
    script({ "data-mode": "inline", "data-target": "#b" });
    expect(b.querySelector("iframe")).toBeNull();
    api.mount();
    expect(b.querySelector("iframe")).not.toBeNull();
    api.mount();
    expect(document.querySelectorAll("iframe")).toHaveLength(2);
    expect(window.AsistenteIbero).toBe(api);
  });

  it("re-mounts into a new target that replaced a removed one", () => {
    const first = box("chat");
    boot(script({ "data-mode": "inline", "data-target": "#chat" }));
    first.remove();
    const second = box("chat");
    window.AsistenteIbero!.mount();
    expect(second.querySelector("iframe")).not.toBeNull();
    window.AsistenteIbero!.open();
    expect(scrolled).toEqual([second.querySelector("iframe")]);
  });

  it("does not mount a second bubble for the same script", () => {
    boot(script({}));
    window.AsistenteIbero!.mount();
    expect(document.querySelectorAll("[data-asistente-ibero]")).toHaveLength(1);
  });

  it("ignores scripts that are not the loader", () => {
    boot(script({}));
    const other = document.createElement("script");
    other.src = "https://otro.example/captcha.js";
    other.setAttribute("data-site-key", "pk_otro");
    other.setAttribute("data-mode", "page");
    document.body.appendChild(other);
    window.AsistenteIbero!.mount();
    expect(other.nextElementSibling).toBeNull();
  });

  it("a later copy of the loader mounts through the first one", () => {
    boot(script({}));
    const api = window.AsistenteIbero!;
    const b = box("b");
    boot(script({ "data-mode": "inline", "data-target": "#b" }));
    expect(window.AsistenteIbero).toBe(api);
    expect(b.querySelector("iframe")).not.toBeNull();
    // The bubble's iframe lives in a closed shadow root: count hosts and blocks.
    expect(document.querySelectorAll("[data-asistente-ibero]")).toHaveLength(1);
    expect(document.querySelectorAll("iframe")).toHaveLength(1);
  });
});
