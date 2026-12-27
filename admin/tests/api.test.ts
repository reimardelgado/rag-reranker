import { describe, expect, it, vi } from "vitest";
import { AdminApi, ApiError, RateLimitedError, UnauthorizedError } from "../src/lib/api";
import { json, mockFetch } from "./helpers";

function client(responses: Parameters<typeof mockFetch>[0], onUnauthorized = vi.fn()) {
  const m = mockFetch(responses);
  const api = new AdminApi({ base: "/admin/v1", fetch: m.fetch, onUnauthorized });
  return { api, calls: m.calls, onUnauthorized };
}

describe("AdminApi", () => {
  it("logs in, keeps the CSRF token and sends it only on state-changing requests", async () => {
    const { api, calls } = client([
      json(200, { username: "ana", csrf_token: "tok-1", expires_in: 3600 }),
      json(200, { settings: { "site.tone": { value: "tu", source: "default" } } }),
      json(200, { settings: { "site.tone": { value: "usted", source: "db" } } }),
    ]);
    const me = await api.login("ana", "secreto-largo-1");
    expect(me).toEqual({ username: "ana", csrf_token: "tok-1" });
    const settings = await api.getSettings();
    expect(settings["site.tone"]).toEqual({ value: "tu", source: "default" });
    await api.patchSettings({ "site.tone": "usted" });

    expect(calls.map((c) => c.method + " " + c.url)).toEqual([
      "POST /admin/v1/login",
      "GET /admin/v1/settings",
      "PATCH /admin/v1/settings",
    ]);
    expect(calls[0].headers["x-csrf-token"]).toBeUndefined();
    expect(calls[1].headers["x-csrf-token"]).toBeUndefined();
    expect(calls[2].headers["x-csrf-token"]).toBe("tok-1");
    expect(calls[2].headers["content-type"]).toBe("application/json");
    expect(calls[2].body).toEqual({ "site.tone": "usted" });
  });

  it("accepts the login body with a nested user object", async () => {
    const { api } = client([json(200, { user: { username: "ana" }, csrf_token: "t" })]);
    expect(await api.login("ana", "x")).toEqual({ username: "ana", csrf_token: "t" });
  });

  it("on 401 calls onUnauthorized and throws UnauthorizedError", async () => {
    const { api, onUnauthorized } = client([json(401, { detail: "Sesión no válida o caducada." })]);
    await expect(api.overview()).rejects.toBeInstanceOf(UnauthorizedError);
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("a failed login is a generic 401 that does not trigger the session redirect", async () => {
    const { api, onUnauthorized } = client([json(401, { detail: "Usuario o contraseña incorrectos." })]);
    const error = await api.login("ana", "mala").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(401);
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("a rate-limited login exposes Retry-After", async () => {
    const { api } = client([json(429, { detail: "Demasiadas solicitudes." }, { "Retry-After": "42" })]);
    const error = await api.login("ana", "x").catch((e) => e);
    expect(error).toBeInstanceOf(RateLimitedError);
    expect(error.retryAfter).toBe(42);
  });

  it("on 403 re-fetches /me for a fresh CSRF token and retries once", async () => {
    const { api, calls } = client([
      json(200, { username: "ana", csrf_token: "old" }),
      json(403, { detail: "Falta el token CSRF o no es válido." }),
      json(200, { username: "ana", csrf_token: "new" }),
      json(200, { settings: {} }),
    ]);
    await api.login("ana", "x");
    await api.patchSettings({ "site.tone": "tu" });
    expect(calls.map((c) => c.method + " " + c.url)).toEqual([
      "POST /admin/v1/login",
      "PATCH /admin/v1/settings",
      "GET /admin/v1/me",
      "PATCH /admin/v1/settings",
    ]);
    expect(calls[1].headers["x-csrf-token"]).toBe("old");
    expect(calls[3].headers["x-csrf-token"]).toBe("new");
  });

  it("retries a 403 only once", async () => {
    const { api, calls } = client([
      json(403, { detail: "Falta el token CSRF o no es válido." }),
      json(200, { username: "ana", csrf_token: "new" }),
      json(403, { detail: "Falta el token CSRF o no es válido." }),
    ]);
    const error = await api.patchSettings({ "site.tone": "tu" }).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(403);
    expect(error.message).toBe("Falta el token CSRF o no es válido.");
    expect(calls).toHaveLength(3);
  });

  it("does not retry a 403 on a GET", async () => {
    const { api, calls } = client([json(403, { detail: "Origen de la solicitud no permitido." })]);
    await expect(api.overview()).rejects.toMatchObject({ status: 403 });
    expect(calls).toHaveLength(1);
  });

  it("422 carries the Spanish detail", async () => {
    const detail = "Valor inválido para site.tone: debe ser uno de tu, usted, no 'vos'";
    const { api } = client([json(422, { detail })]);
    await expect(api.patchSite("museo", { settings: { "site.tone": "vos" } })).rejects.toMatchObject({
      status: 422,
      message: detail,
    });
  });

  it("an opaque server error keeps its error_id", async () => {
    const { api } = client([json(500, { detail: "No se pudo reconstruir el índice BM25.", error_id: "ab12" })]);
    const error = await api.rebuildBm25().catch((e) => e);
    expect(error.errorId).toBe("ab12");
    expect(error.message).toBe("No se pudo reconstruir el índice BM25. (código ab12)");
  });

  it("a non-string detail falls back to a Spanish message", async () => {
    const { api } = client([json(422, { detail: [{ loc: ["body"], msg: "x" }] })]);
    await expect(api.overview()).rejects.toMatchObject({ message: "La solicitud no es válida." });
  });

  it("a network failure is a status 0 error in Spanish", async () => {
    const fetchFail = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }) as unknown as typeof fetch;
    const api = new AdminApi({ base: "/admin/v1", fetch: fetchFail });
    await expect(api.overview()).rejects.toMatchObject({
      status: 0,
      message: "No se pudo conectar con el servidor. Comprueba la conexión y vuelve a intentarlo.",
    });
  });

  it("builds the audit query and unwraps list bodies", async () => {
    const { api, calls } = client([
      json(200, { items: [{ id: 1, at: "2025-01-01T00:00:00Z", actor: "ana", scope: "global", key: "site.tone", old_value: "tu", new_value: "usted" }], limit: 25, offset: 50 }),
      json(200, { sites: [{ id: "museo", name: "Museo", public_key: "pk_x", allowed_origins: [], enabled: true, created_at: "" }] }),
      json(200, { site: "museo", snippets: { bubble: "<script b>", inline: "<div i>", page: "<div p>" } }),
      json(200, { config: { display_name: "X" } }),
    ]);
    const page = await api.audit({ limit: 25, offset: 50, scope: "site:museo" });
    expect(calls[0].url).toBe("/admin/v1/audit?limit=25&offset=50&scope=site%3Amuseo");
    expect(page.items).toHaveLength(1);
    expect((await api.listSites())[0].id).toBe("museo");
    expect((await api.snippet("museo")).inline).toBe("<div i>");
    expect((await api.previewConfig("museo", { tone: "tu" })).display_name).toBe("X");
  });
});
