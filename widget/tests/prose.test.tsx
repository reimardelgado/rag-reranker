import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { render } from "preact";
import { Prose } from "../src/app/Prose";

let root: HTMLElement;
beforeEach(() => {
  root = document.createElement("div");
  document.body.appendChild(root);
});
afterEach(() => {
  render(null, root);
  root.remove();
});

describe("Prose", () => {
  it("renders a lead line followed by bullet lines as a paragraph and a list", () => {
    render(<Prose text={"Lo que hoy se puede visitar:\n- la muralla,\n- la puerta del santuario."} />, root);
    expect([...root.children].map((c) => c.tagName)).toEqual(["P", "UL"]);
    expect(root.querySelector("p")!.textContent).toBe("Lo que hoy se puede visitar:");
    expect([...root.querySelectorAll("li")].map((li) => li.textContent)).toEqual([
      "la muralla,",
      "la puerta del santuario.",
    ]);
    expect(root.textContent).not.toContain("- ");
  });

  it("keeps a trailing line after a numbered list as its own paragraph", () => {
    render(<Prose text={"Pasos:\n1. Reserva la visita\n2. Llega a las 10:00\nSe ruega puntualidad."} />, root);
    expect([...root.children].map((c) => c.tagName)).toEqual(["P", "OL", "P"]);
    expect(root.querySelectorAll("ol li")).toHaveLength(2);
    expect(root.lastElementChild!.textContent).toBe("Se ruega puntualidad.");
  });

  it("still renders a plain block as one paragraph with line breaks", () => {
    render(<Prose text={"Primera línea\nsegunda línea"} />, root);
    expect([...root.children].map((c) => c.tagName)).toEqual(["P"]);
    expect(root.querySelectorAll("br")).toHaveLength(1);
  });

  it("still renders a block of only bullets as one list", () => {
    render(<Prose text={"- uno\n- dos"} />, root);
    expect([...root.children].map((c) => c.tagName)).toEqual(["UL"]);
    expect(root.querySelectorAll("li")).toHaveLength(2);
  });
});
