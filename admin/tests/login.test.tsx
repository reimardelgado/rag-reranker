import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { render } from "preact";
import { act } from "preact/test-utils";
import { AdminApi } from "../src/lib/api";
import { Login } from "../src/components/Login";
import { Root } from "../src/components/Root";
import { json, mockFetch, routeFetch, setValue, waitFor } from "./helpers";

let root: HTMLElement;
beforeEach(() => {
  root = document.createElement("div");
  document.body.appendChild(root);
  location.hash = "";
});
afterEach(() => {
  render(null, root);
  root.remove();
});

async function submit(username: string, password: string) {
  setValue(root.querySelector<HTMLInputElement>("#login-user")!, username);
  setValue(root.querySelector<HTMLInputElement>("#login-pass")!, password);
  await act(async () => {
    root.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  });
}

describe("Login", () => {
  it("labels both inputs", () => {
    const { fetch } = mockFetch([]);
    render(<Login api={new AdminApi({ fetch })} onLoggedIn={() => {}} />, root);
    expect(root.querySelector("label[for='login-user']")?.textContent).toBe("Usuario");
    expect(root.querySelector("label[for='login-pass']")?.textContent).toBe("Contraseña");
    expect(root.querySelector<HTMLInputElement>("#login-pass")!.type).toBe("password");
  });

  it("shows a generic error on 401 without echoing the username", async () => {
    const { fetch } = mockFetch([json(401, { detail: "Usuario o contraseña incorrectos." })]);
    render(<Login api={new AdminApi({ fetch })} onLoggedIn={() => {}} />, root);
    await submit("maria.secreta", "contraseña-mala");
    await waitFor(() => expect(root.querySelector("[role='alert']")?.textContent).toBe("Usuario o contraseña incorrectos."));
    expect(root.textContent).not.toContain("maria.secreta");
    expect(root.querySelector<HTMLInputElement>("#login-pass")!.value).toBe("");
  });

  it("shows a lockout message on 429", async () => {
    const { fetch } = mockFetch([json(429, { detail: "Demasiadas solicitudes." }, { "Retry-After": "90" })]);
    render(<Login api={new AdminApi({ fetch })} onLoggedIn={() => {}} />, root);
    await submit("ana", "x");
    await waitFor(() =>
      expect(root.querySelector("[role='alert']")?.textContent).toBe(
        "Demasiados intentos seguidos. Espera 2 min antes de volver a intentarlo.",
      ),
    );
  });

  it("keeps Entrar available when empty and names the missing fields instead of sending", async () => {
    const { fetch, calls } = mockFetch([]);
    render(<Login api={new AdminApi({ fetch })} onLoggedIn={() => {}} />, root);
    const button = root.querySelector<HTMLButtonElement>("button[type='submit']")!;
    expect(button.disabled).toBe(false);
    await submit("", "");
    expect(root.querySelector("[role='alert']")?.textContent).toBe("Escribe tu usuario y tu contraseña.");
    expect(document.activeElement).toBe(root.querySelector("#login-user"));
    await submit("ana", "");
    expect(document.activeElement).toBe(root.querySelector("#login-pass"));
    expect(calls).toHaveLength(0);
  });

  it("calls onLoggedIn with the session", async () => {
    const { fetch } = mockFetch([json(200, { username: "ana", csrf_token: "t" })]);
    let me: unknown = null;
    render(<Login api={new AdminApi({ fetch })} onLoggedIn={(m) => (me = m)} />, root);
    await submit("ana", "una-clave-larga");
    await waitFor(() => expect(me).toEqual({ username: "ana", csrf_token: "t" }));
  });
});

describe("Root", () => {
  it("shows the login form when /me answers 401", async () => {
    const { fetch } = routeFetch({ "GET /admin/v1/me": () => json(401, { detail: "Sesión no válida o caducada." }) });
    render(<Root api={new AdminApi({ fetch })} />, root);
    await waitFor(() => expect(root.querySelector("#login-user")).not.toBeNull());
  });

  it("returns to the login form when a later request answers 401", async () => {
    const { fetch } = routeFetch({
      "GET /admin/v1/me": () => json(200, { username: "ana", csrf_token: "t" }),
      "GET /admin/v1/overview": () => json(401, { detail: "Sesión no válida o caducada." }),
    });
    location.hash = "#/inicio";
    render(<Root api={new AdminApi({ fetch })} />, root);
    await waitFor(() => expect(root.querySelector("#login-user")).not.toBeNull());
    expect(root.textContent).toContain("Tu sesión ha caducado. Vuelve a entrar.");
  });
});
