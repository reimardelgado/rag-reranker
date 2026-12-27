/**
 * Typed client for the admin API (/admin/v1, backend/admin_api.py).
 *
 * Session: HttpOnly cookie "admin_session" (sent by the browser, same origin)
 * plus the CSRF token from /login or /me, sent as X-CSRF-Token on every
 * state-changing request. A 401 means the session is gone (onUnauthorized);
 * a 403 on a state-changing request re-fetches /me for a fresh token and
 * retries once.
 *
 * Every response shape lives here; the normalizers accept both the wrapped
 * bodies the backend sends ({settings: ...}, {sites: [...]}) and bare ones, so
 * a contract mismatch is fixed in one place.
 */

export type SettingSource = "db" | "env" | "default" | "site" | "global";

export interface SettingEntry {
  value: unknown;
  source: SettingSource | string;
  /** Site detail only: the value stored at site scope (null when inherited). */
  site_value?: unknown;
}
export type SettingsMap = Record<string, SettingEntry>;

export interface Me {
  username: string;
  csrf_token: string;
}

export interface Site {
  id: string;
  name: string;
  public_key: string;
  allowed_origins: string[];
  enabled: boolean;
  created_at: string;
}

export interface SiteDetail {
  site: Site;
  settings: SettingsMap;
  public_config?: PublicConfig;
}

export interface PublicConfig {
  site?: string;
  display_name?: string;
  greeting?: string;
  suggestions?: string[];
  tone?: string;
  theme?: unknown;
  sources_display?: string;
}

export interface Bm25Status {
  ready?: boolean;
  docs_indexed?: number;
}

export interface WebSearchBudget {
  day?: string;
  day_count?: number;
  month?: string;
  month_count?: number;
  max_per_day?: number;
  max_per_month?: number;
}

export interface AuditEntry {
  id: number;
  at: string;
  actor: string;
  scope: string;
  key: string;
  old_value: unknown;
  new_value: unknown;
}

export interface Overview {
  health: { ok?: boolean; [key: string]: unknown };
  bm25: Bm25Status;
  sites: { total: number; enabled: number };
  web_search: { mode: string; shadow?: boolean; provider: string; budget: WebSearchBudget };
  audit: AuditEntry[];
}

export interface AuditPage {
  items: AuditEntry[];
  limit: number;
  offset: number;
}

export interface AdminUser {
  username: string;
  created_at?: string | null;
  last_login_at?: string | null;
  disabled: boolean;
  locked?: boolean;
}

export interface Snippets {
  bubble: string;
  inline: string;
  page: string;
}

export interface IngestResult {
  ok?: boolean;
  skipped?: boolean;
  reason?: string;
  pages?: number;
  chunks?: number;
  bm25_docs_indexed?: number;
}

export interface RebuildResult {
  ok?: boolean;
  docs_indexed?: number;
  seconds?: number;
}

export interface SitePatch {
  name?: string;
  origins?: string[];
  enabled?: boolean;
  settings?: Record<string, unknown>;
}

export const NETWORK_ERROR = "No se pudo conectar con el servidor. Comprueba la conexión y vuelve a intentarlo.";
const INVALID_REQUEST = "La solicitud no es válida.";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public errorId?: string,
  ) {
    super(message);
  }
}
export class UnauthorizedError extends ApiError {}
export class RateLimitedError extends ApiError {
  constructor(
    message: string,
    public retryAfter: number,
  ) {
    super(429, message);
  }
}

function genericMessage(status: number): string {
  if (status === 400 || status === 422) return INVALID_REQUEST;
  if (status === 404) return "No se encontró lo que buscas.";
  if (status === 413) return "El archivo supera el tamaño máximo permitido.";
  if (status === 429) return "Demasiadas solicitudes. Espera un momento y vuelve a intentarlo.";
  if (status === 503) return "El servicio no está disponible ahora mismo.";
  return `Error del servidor (HTTP ${status}). Inténtalo de nuevo más tarde.`;
}

function retryAfterSeconds(value: string | null): number {
  if (!value) return 60;
  const n = parseInt(value.trim(), 10);
  if (Number.isFinite(n) && n > 0) return Math.min(n, 3600);
  const at = Date.parse(value);
  return Number.isNaN(at) ? 60 : Math.max(1, Math.min(3600, Math.ceil((at - Date.now()) / 1000)));
}

async function errorFrom(response: Response): Promise<ApiError> {
  let detail: unknown;
  let errorId: string | undefined;
  try {
    const body = (await response.json()) as { detail?: unknown; error_id?: unknown };
    detail = body?.detail;
    if (typeof body?.error_id === "string") errorId = body.error_id;
  } catch {
    /* not JSON */
  }
  let message = typeof detail === "string" && detail.trim() !== "" ? detail : genericMessage(response.status);
  if (errorId) message += ` (código ${errorId})`;
  if (response.status === 429) return new RateLimitedError(message, retryAfterSeconds(response.headers.get("Retry-After")));
  if (response.status === 401) return new UnauthorizedError(401, message, errorId);
  return new ApiError(response.status, message, errorId);
}

function unwrap<T>(body: unknown, key: string): T {
  if (body && typeof body === "object" && key in (body as object)) return (body as Record<string, unknown>)[key] as T;
  return body as T;
}

function normalizeSettings(body: unknown): SettingsMap {
  const raw = unwrap<Record<string, unknown>>(body, "settings") ?? {};
  const out: SettingsMap = {};
  for (const [key, entry] of Object.entries(raw)) {
    if (entry && typeof entry === "object" && "value" in (entry as object)) {
      const e = entry as Record<string, unknown>;
      out[key] = { value: e.value, source: String(e.source ?? "default") };
      if ("site_value" in e) out[key].site_value = e.site_value;
    } else out[key] = { value: entry, source: "default" };
  }
  return out;
}

function normalizeMe(body: unknown): Me {
  const b = (body ?? {}) as { username?: unknown; user?: { username?: unknown }; csrf_token?: unknown };
  return { username: String(b.user?.username ?? b.username ?? ""), csrf_token: String(b.csrf_token ?? "") };
}

function normalizeSiteDetail(body: unknown): SiteDetail {
  const b = (body ?? {}) as Record<string, unknown>;
  const site = (b.site && typeof b.site === "object" ? b.site : b) as Site;
  return {
    site,
    settings: normalizeSettings(b.settings ?? {}),
    public_config: b.public_config as PublicConfig | undefined,
  };
}

function normalizeOverview(body: unknown): Overview {
  const b = (body ?? {}) as Record<string, unknown>;
  const sites = b.sites;
  const ws = (b.web_search ?? {}) as Record<string, unknown>;
  return {
    health: (b.health as Overview["health"]) ?? {},
    bm25: (b.bm25 as Bm25Status) ?? {},
    sites:
      typeof sites === "number"
        ? { total: sites, enabled: sites }
        : ((sites as Overview["sites"]) ?? { total: Number(b.site_count ?? 0), enabled: Number(b.site_count ?? 0) }),
    web_search: {
      mode: String(ws.mode ?? "off"),
      shadow: ws.shadow as boolean | undefined,
      provider: String(ws.provider ?? "none"),
      budget: (ws.budget as WebSearchBudget) ?? {},
    },
    audit: (b.audit ?? b.recent_audit ?? []) as AuditEntry[],
  };
}

export interface AdminApiOptions {
  base?: string;
  fetch?: typeof fetch;
  onUnauthorized?: () => void;
  xhr?: () => XMLHttpRequest;
}

export class AdminApi {
  readonly base: string;
  private readonly fetchImpl: typeof fetch;
  private readonly xhrFactory: () => XMLHttpRequest;
  private csrf: string | null = null;
  onUnauthorized: (() => void) | undefined;

  constructor(options: AdminApiOptions = {}) {
    this.base = (options.base ?? "/admin/v1").replace(/\/$/, "");
    this.fetchImpl = options.fetch ?? ((input, init) => fetch(input, init));
    this.xhrFactory = options.xhr ?? (() => new XMLHttpRequest());
    this.onUnauthorized = options.onUnauthorized;
  }

  setCsrf(token: string | null) {
    this.csrf = token;
  }

  private async send(method: string, path: string, body?: unknown, raw?: BodyInit): Promise<Response> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET" && this.csrf) headers["X-CSRF-Token"] = this.csrf;
    try {
      return await this.fetchImpl(this.base + path, {
        method,
        headers,
        credentials: "same-origin",
        body: raw ?? (body !== undefined ? JSON.stringify(body) : undefined),
      });
    } catch {
      throw new ApiError(0, NETWORK_ERROR);
    }
  }

  /** Re-reads /me for a fresh CSRF token; false when the session is gone. */
  private async refreshCsrf(): Promise<boolean> {
    const response = await this.send("GET", "/me");
    if (response.status === 401) {
      this.onUnauthorized?.();
      throw await errorFrom(response);
    }
    if (!response.ok) return false;
    this.csrf = normalizeMe(await response.json()).csrf_token;
    return true;
  }

  private async request<T>(
    method: string,
    path: string,
    body?: unknown,
    options: { auth?: boolean; retry?: boolean } = {},
  ): Promise<T> {
    let response = await this.send(method, path, body);
    if (response.status === 403 && method !== "GET" && options.retry !== false && (await this.refreshCsrf())) {
      response = await this.send(method, path, body);
    }
    if (!response.ok) {
      const error = await errorFrom(response);
      if (error instanceof UnauthorizedError && options.auth !== false) this.onUnauthorized?.();
      throw error;
    }
    if (response.status === 204) return undefined as T;
    try {
      return (await response.json()) as T;
    } catch {
      return undefined as T;
    }
  }

  // ---- session ----
  async login(username: string, password: string): Promise<Me> {
    const me = normalizeMe(await this.request("POST", "/login", { username, password }, { auth: false, retry: false }));
    this.csrf = me.csrf_token;
    return me;
  }

  async logout(): Promise<void> {
    try {
      await this.request("POST", "/logout", undefined, { auth: false, retry: false });
    } finally {
      this.csrf = null;
    }
  }

  async me(): Promise<Me> {
    const me = normalizeMe(await this.request("GET", "/me", undefined, { auth: false }));
    this.csrf = me.csrf_token;
    return me;
  }

  async changePassword(current: string, next: string): Promise<void> {
    await this.request("POST", "/me/password", { current, new: next });
  }

  // ---- overview, settings ----
  async overview(): Promise<Overview> {
    return normalizeOverview(await this.request("GET", "/overview"));
  }

  async getSettings(): Promise<SettingsMap> {
    return normalizeSettings(await this.request("GET", "/settings"));
  }

  async patchSettings(changes: Record<string, unknown>): Promise<SettingsMap> {
    return normalizeSettings(await this.request("PATCH", "/settings", changes));
  }

  // ---- sites ----
  async listSites(): Promise<Site[]> {
    return unwrap<Site[]>(await this.request("GET", "/sites"), "sites") ?? [];
  }

  async createSite(site: { id: string; name: string; origins: string[] }): Promise<Site> {
    return unwrap<Site>(await this.request("POST", "/sites", site), "site");
  }

  async getSite(id: string): Promise<SiteDetail> {
    return normalizeSiteDetail(await this.request("GET", `/sites/${encodeURIComponent(id)}`));
  }

  async patchSite(id: string, patch: SitePatch): Promise<SiteDetail> {
    return normalizeSiteDetail(await this.request("PATCH", `/sites/${encodeURIComponent(id)}`, patch));
  }

  async rotateKey(id: string): Promise<Site> {
    return unwrap<Site>(await this.request("POST", `/sites/${encodeURIComponent(id)}/rotate-key`), "site");
  }

  async snippet(id: string): Promise<Snippets> {
    return unwrap<Snippets>(await this.request("GET", `/sites/${encodeURIComponent(id)}/snippet`), "snippets");
  }

  async previewConfig(id: string, draft: Record<string, unknown>): Promise<PublicConfig> {
    return unwrap<PublicConfig>(
      await this.request("POST", `/sites/${encodeURIComponent(id)}/preview-config`, draft),
      "config",
    );
  }

  // ---- audit ----
  async audit(query: { limit?: number; offset?: number; scope?: string } = {}): Promise<AuditPage> {
    const params = new URLSearchParams();
    params.set("limit", String(query.limit ?? 50));
    params.set("offset", String(query.offset ?? 0));
    if (query.scope) params.set("scope", query.scope);
    const body = await this.request<unknown>("GET", `/audit?${params}`);
    if (Array.isArray(body)) return { items: body as AuditEntry[], limit: query.limit ?? 50, offset: query.offset ?? 0 };
    const b = body as Partial<AuditPage>;
    return { items: b.items ?? [], limit: b.limit ?? query.limit ?? 50, offset: b.offset ?? query.offset ?? 0 };
  }

  // ---- users ----
  async listUsers(): Promise<AdminUser[]> {
    return unwrap<AdminUser[]>(await this.request("GET", "/users"), "users") ?? [];
  }

  async createUser(username: string, password: string): Promise<AdminUser> {
    return unwrap<AdminUser>(await this.request("POST", "/users", { username, password }), "user");
  }

  async setUserDisabled(username: string, disabled: boolean): Promise<AdminUser> {
    return unwrap<AdminUser>(
      await this.request("PATCH", `/users/${encodeURIComponent(username)}`, { disabled }),
      "user",
    );
  }

  // ---- content ----
  async contentStatus(): Promise<Bm25Status> {
    return unwrap<Bm25Status>(await this.request("GET", "/content/status"), "bm25") ?? {};
  }

  async rebuildBm25(): Promise<RebuildResult> {
    return (await this.request<RebuildResult>("POST", "/content/rebuild-bm25")) ?? {};
  }

  /** Multipart upload with progress (XMLHttpRequest: fetch has no upload progress). */
  ingest(file: File, onProgress?: (fraction: number) => void, retried = false): Promise<IngestResult> {
    return new Promise<IngestResult>((resolve, reject) => {
      const xhr = this.xhrFactory();
      xhr.open("POST", this.base + "/content/ingest");
      xhr.withCredentials = true;
      xhr.setRequestHeader("Accept", "application/json");
      if (this.csrf) xhr.setRequestHeader("X-CSRF-Token", this.csrf);
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) onProgress(event.loaded / event.total);
      };
      xhr.onerror = () => reject(new ApiError(0, NETWORK_ERROR));
      xhr.onload = () => {
        const response = new Response(xhr.responseText || null, {
          status: xhr.status,
          headers: { "content-type": "application/json", "retry-after": xhr.getResponseHeader("Retry-After") ?? "" },
        });
        if (response.ok) {
          response.json().then(resolve, () => resolve({}));
          return;
        }
        if (response.status === 403 && !retried) {
          this.refreshCsrf().then(
            (ok) => (ok ? this.ingest(file, onProgress, true).then(resolve, reject) : errorFrom(response).then(reject)),
            reject,
          );
          return;
        }
        errorFrom(response).then((error) => {
          if (error instanceof UnauthorizedError) this.onUnauthorized?.();
          reject(error);
        });
      };
      const form = new FormData();
      form.append("file", file, file.name);
      xhr.send(form);
    });
  }
}
