"""Admin API (``/admin/v1``) and admin panel static files (``/admin/``) (T6a).

S3 (manage settings such as web search), S6 (sites with key, origins,
appearance and features), S7 (local users with a secure session), S11/S12
(presets and AA-validated colours, with live preview).

Security:

* **Session cookie** ``admin_session``: HttpOnly, ``SameSite=Strict``,
  ``Path=/admin``, ``Secure`` unless ``ADMIN_COOKIE_INSECURE=1`` (only for
  ``http://localhost`` during development).  See :mod:`admin_users`.
* **CSRF**: every state-changing request needs ``X-CSRF-Token`` equal to the
  session's token (returned by ``/login`` and ``/me``).  A request whose
  ``Origin`` is not this server is refused as well.
* Every route except ``/login`` answers 401 without a valid session; the
  session and CSRF checks only use headers, so they run before the body is
  read.  JSON bodies must be ``application/json`` (a cross-site HTML form
  cannot send it).
* Responses under ``/admin/v1`` carry ``Cache-Control: no-store``,
  ``nosniff`` and ``X-Frame-Options: DENY`` (:class:`AdminHeadersMiddleware`).
* Unexpected errors are opaque: a Spanish message and an ``error_id`` that
  is in the log.
* Every change is written to ``audit_log`` with the username as actor.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import copy
import hmac
import html
import json
import logging
import mimetypes
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

try:
    from backend import rate_limit, settings_store, widget_api
    from backend import web_search_gate as gate
    from backend.admin_users import (
        SESSION_ABSOLUTE_SECONDS,
        AdminConflictError,
        AdminSession,
        AdminUserError,
        AdminUserNotFoundError,
        AdminUsers,
    )
    from backend.sites import SiteError, SiteNotFoundError, SiteRegistry
    from backend.web_search import WebSearchService
except ImportError:  # Docker runs the backend modules as top-level imports.
    import rate_limit
    import settings_store
    import web_search_gate as gate
    import widget_api
    from admin_users import (
        SESSION_ABSOLUTE_SECONDS,
        AdminConflictError,
        AdminSession,
        AdminUserError,
        AdminUserNotFoundError,
        AdminUsers,
    )
    from sites import SiteError, SiteNotFoundError, SiteRegistry
    from web_search import WebSearchService

ADMIN_API_PREFIX = "/admin/v1"
COOKIE_NAME = "admin_session"
COOKIE_PATH = "/admin"
INSECURE_COOKIE_ENV = "ADMIN_COOKIE_INSECURE"
PUBLIC_BASE_URL_ENV = "PUBLIC_BASE_URL"
MAX_UPLOAD_ENV = "ADMIN_MAX_UPLOAD_MB"
DIST_ENV = "ADMIN_DIST_DIR"
DEFAULT_MAX_UPLOAD_MB = 100
LOGIN_PER_MINUTE = 10
MAX_JSON_BYTES = 64 * 1024
# Multipart headers and boundaries around the file: the raw body may exceed
# the file cap by this much before the stream is cut.
MULTIPART_SLACK_BYTES = 64 * 1024
LOADER_PATH = "/widget/v1/assets/widget.js"
SNIPPET_TARGET_ID = "asistente-ibero"

PANEL_CSP = ("default-src 'self'; frame-ancestors 'none'; img-src 'self' data: https:; "
             "style-src 'self' 'unsafe-inline'; frame-src 'self'")
PANEL_HEADERS = {
    "Content-Security-Policy": PANEL_CSP,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}

LOGIN_FAILED = "Usuario o contraseña incorrectos."
SESSION_INVALID = "Sesión no válida o caducada. Vuelve a iniciar sesión."
CSRF_INVALID = "Falta el token CSRF o no es válido."
ORIGIN_INVALID = "Origen de la solicitud no permitido."
UNAVAILABLE = ("La base de ajustes no está disponible: el panel de administración no puede "
               "funcionar. Revisa SETTINGS_DB_PATH y el log del backend.")
JSON_REQUIRED = "El cuerpo debe ser JSON (Content-Type: application/json)."
JSON_INVALID = "El cuerpo debe ser un objeto JSON válido."
TOO_LARGE = "La solicitud es demasiado grande."
UPLOAD_TOO_LARGE = "El archivo supera el tamaño máximo permitido."
INGEST_FAILED = "No se pudo procesar el documento. Inténtalo de nuevo más tarde."
REBUILD_FAILED = "No se pudo reconstruir el índice BM25."
WRONG_PASSWORD = "La contraseña actual no es correcta."

# Short names accepted by /preview-config (the same fields as /widget/v1/config).
PREVIEW_FIELDS = {
    "display_name": "site.display_name",
    "greeting": "site.greeting",
    "suggestions": "site.suggestions",
    "tone": "site.tone",
    "theme": "site.theme",
    "sources_display": "chat.sources_display",
}
# Applied live through WebSearchService.switch; env var that seeds them.
LIVE_KEYS = {"web_search.mode": "WEB_SEARCH_MODE", "web_search.shadow": "WEB_SEARCH_GATE_SHADOW"}
SITE_KEYS = tuple(settings_store.SITE_DEFAULTS)

PLACEHOLDER_PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Panel de administración</title>
</head>
<body>
<main>
<h1>Panel de administración</h1>
<p>El panel de administración todavía no está compilado en este servidor.</p>
<p>La API de administración sí está disponible en <code>/admin/v1</code>. Consulta
<code>docs/admin.md</code> para crear el primer administrador.</p>
</main>
</body>
</html>
"""


def max_upload_bytes_from_environ(environ: Mapping[str, str]) -> int:
    """``ADMIN_MAX_UPLOAD_MB`` (default 100) in bytes; invalid values fail fast."""
    raw = (environ.get(MAX_UPLOAD_ENV) or "").strip()
    if not raw:
        return DEFAULT_MAX_UPLOAD_MB * 1024 * 1024
    if not raw.isdecimal() or not 1 <= int(raw) <= 10_000:
        raise ValueError(f"{MAX_UPLOAD_ENV} debe ser un entero entre 1 y 10000, no {raw!r}")
    return int(raw) * 1024 * 1024


def default_dist_dir() -> Path:
    configured = (os.getenv(DIST_ENV) or "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parent.parent / "admin" / "dist"


# ================== Headers ==================


class AdminHeadersMiddleware:
    """Adds ``no-store``, ``nosniff`` and ``DENY`` to every ``/admin/v1``
    response, including errors raised before a route runs."""

    _ADDED = (
        (b"cache-control", b"no-store"),
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
    )

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        path = scope.get("path", "") if scope["type"] == "http" else ""
        if path != ADMIN_API_PREFIX and not path.startswith(ADMIN_API_PREFIX + "/"):
            await self.app(scope, receive, send)
            return
        names = {name for name, _ in self._ADDED}

        async def send_with_headers(message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() not in names]
                message = {**message, "headers": [*headers, *self._ADDED]}
            await send(message)

        await self.app(scope, receive, send_with_headers)


# ================== Request helpers ==================


class _TooLarge(Exception):
    pass


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


async def _json_body(request: Request) -> dict:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=415, detail=JSON_REQUIRED)
    declared = request.headers.get("content-length")
    if declared and declared.isdecimal() and int(declared) > MAX_JSON_BYTES:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_JSON_BYTES:
            raise HTTPException(status_code=413, detail=TOO_LARGE)
    try:
        value = json.loads(bytes(body))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=422, detail=JSON_INVALID) from None
    if not isinstance(value, dict):
        raise HTTPException(status_code=422, detail=JSON_INVALID)
    return value


def _reject_unknown(body: Mapping[str, Any], allowed: set[str]) -> None:
    unknown = sorted(str(key) for key in set(body) - allowed)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos desconocidos: {', '.join(unknown)}.")


def _flag(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in ("1", "true", "on", "si", "sí", "yes")


def _safe_filename(raw: Any) -> str:
    name = str(raw or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in name) or len(name) > 255:
        return ""
    return name


def _site_dict(site) -> dict[str, Any]:
    return {
        "id": site.id,
        "name": site.name,
        "public_key": site.public_key,
        "allowed_origins": list(site.allowed_origins),
        "enabled": site.enabled,
        "created_at": site.created_at,
    }


# ================== API router ==================


def create_admin_api_router(
    *,
    store: settings_store.SettingsStore | None,
    users: AdminUsers | None,
    sites: SiteRegistry | None,
    web_search: WebSearchService,
    ingest: Callable[[str, bytes, bool, bool], Any],
    rebuild_bm25: Callable[[], Any],
    bm25_status: Callable[[], dict],
    health: Callable[[], dict] | None = None,
    limiter: rate_limit.TokenBucketLimiter | None = None,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_MB * 1024 * 1024,
    environ: Mapping[str, str] | None = None,
    logger: logging.Logger | None = None,
) -> APIRouter:
    """The ``/admin/v1`` JSON API.  ``ingest(filename, data, ocr, force)``,
    ``rebuild_bm25()`` and ``bm25_status()`` are the backend's existing
    content operations, injected so tests can fake them.  Without a settings
    store (``store``/``users``/``sites`` ``None``) every route answers 503."""

    log = logger or logging.getLogger("rag-pro.admin")
    bucket = limiter if limiter is not None else rate_limit.TokenBucketLimiter()

    def env() -> Mapping[str, str]:
        return os.environ if environ is None else environ

    def cookie_secure() -> bool:
        return (env().get(INSECURE_COOKIE_ENV) or "").strip().lower() not in ("1", "true")

    def configured_base_url() -> str:
        raw = (env().get(PUBLIC_BASE_URL_ENV) or "").strip().rstrip("/")
        if not raw:
            return ""
        parts = urlsplit(raw)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            log.warning("[admin] %s no es una URL http(s) válida; se ignora", PUBLIC_BASE_URL_ENV)
            return ""
        return raw

    def require_available() -> None:
        if store is None or users is None or sites is None:
            raise HTTPException(status_code=503, detail=UNAVAILABLE)

    def same_origin(request: Request) -> bool:
        origin = request.headers.get("origin")
        if origin is None:
            return True
        netloc = urlsplit(origin).netloc.lower() if "://" in origin else ""
        if not netloc:
            return False
        allowed = {request.headers.get("host", "").lower()}
        base = configured_base_url()
        if base:
            allowed.add(urlsplit(base).netloc.lower())
        return netloc in allowed

    def require_session(request: Request) -> AdminSession:
        require_available()
        session = users.session_for_token(request.cookies.get(COOKIE_NAME))
        if session is None:
            raise HTTPException(status_code=401, detail=SESSION_INVALID)
        if not same_origin(request):
            raise HTTPException(status_code=403, detail=ORIGIN_INVALID)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            supplied = request.headers.get("x-csrf-token", "")
            if not supplied or not hmac.compare_digest(
                supplied.encode("utf-8", "replace"), session.csrf_token.encode("utf-8")
            ):
                raise HTTPException(status_code=403, detail=CSRF_INVALID)
        return session

    def rate_limited(request: Request, purpose: str) -> Response | None:
        decision = bucket.hit(f"admin-{purpose}:{_client_ip(request)}", LOGIN_PER_MINUTE)
        return None if decision.allowed else rate_limit.too_many_requests(decision)

    def opaque(message: str, detail: str) -> JSONResponse:
        error_id = uuid.uuid4().hex
        log.exception("[admin] %s (error_id=%s)", message, error_id)
        return JSONResponse(status_code=500, content={"detail": detail, "error_id": error_id})

    def site_or_404(site_id: str):
        site = sites.get(site_id)
        if site is None:
            raise HTTPException(status_code=404, detail=f"No existe el sitio {site_id!r}.")
        return site

    def settings_view() -> dict[str, Any]:
        stored = store.stored_values(settings_store.GLOBAL_SCOPE)
        view: dict[str, Any] = {}
        for key, spec in settings_store.REGISTRY.items():
            if key in LIVE_KEYS:
                value: Any = web_search.mode.value if key == "web_search.mode" else web_search.shadow
                source = ("db" if key in stored
                          else "env" if (env().get(LIVE_KEYS[key]) or "").strip() else "default")
            else:
                value = stored.get(key, copy.deepcopy(settings_store.SITE_DEFAULTS.get(key)))
                source = "db" if key in stored else "default"
            view[key] = {"value": value, "source": source, "hot": spec.hot,
                         "description": spec.description}
        return {"settings": view}

    def site_detail(site) -> dict[str, Any]:
        config = store.effective_site_config(site.id, global_web_mode=web_search.mode.value)
        site_values = store.stored_values(f"site:{site.id}")
        global_values = store.stored_values(settings_store.GLOBAL_SCOPE)
        settings = {}
        for key in SITE_KEYS:
            source = ("site" if key in site_values
                      else "global" if key in global_values else "default")
            settings[key] = {"value": config[key], "source": source,
                             "site_value": site_values.get(key)}
        return {"site": _site_dict(site), "settings": settings,
                "public_config": widget_api.public_config(site.id, config)}

    router = APIRouter(prefix=ADMIN_API_PREFIX)

    # ---- session ----
    @router.post("/login")
    async def login(request: Request):
        require_available()
        limited = rate_limited(request, "login")
        if limited is not None:
            return limited
        if not same_origin(request):
            raise HTTPException(status_code=403, detail=ORIGIN_INVALID)
        body = await _json_body(request)
        username, password = body.get("username"), body.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            raise HTTPException(status_code=422, detail="Indica usuario y contraseña.")
        user = await run_in_threadpool(users.authenticate, username, password)
        if user is None:
            return JSONResponse(status_code=401, content={"detail": LOGIN_FAILED})
        token, session = users.create_session(user)
        response = JSONResponse({
            "username": user.username,
            "csrf_token": session.csrf_token,
            "expires_in": SESSION_ABSOLUTE_SECONDS,
        })
        response.set_cookie(
            COOKIE_NAME, token, max_age=SESSION_ABSOLUTE_SECONDS, path=COOKIE_PATH,
            secure=cookie_secure(), httponly=True, samesite="strict",
        )
        return response

    @router.post("/logout")
    def logout(session: AdminSession = Depends(require_session)):
        users.delete_session(session.token_hash)
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=cookie_secure(),
                               httponly=True, samesite="strict")
        return response

    @router.get("/me")
    def me(session: AdminSession = Depends(require_session)):
        user = users.get(session.username)
        return {
            "username": session.username,
            "csrf_token": session.csrf_token,
            "created_at": user.created_at if user else None,
            "last_login_at": user.last_login_at if user else None,
        }

    @router.post("/me/password")
    async def change_password(request: Request, session: AdminSession = Depends(require_session)):
        limited = rate_limited(request, "password")
        if limited is not None:
            return limited
        body = await _json_body(request)
        _reject_unknown(body, {"current", "new"})
        try:
            changed = await run_in_threadpool(
                users.change_password, session.username, body.get("current"), body.get("new"),
                keep_token_hash=session.token_hash,
            )
        except AdminUserError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if not changed:
            raise HTTPException(status_code=400, detail=WRONG_PASSWORD)
        return {"ok": True}

    # ---- overview and audit ----
    @router.get("/overview")
    def overview(session: AdminSession = Depends(require_session)):
        status = web_search.status()
        found = sites.list()
        return {
            "health": health() if health is not None else {"ok": True},
            "bm25": bm25_status(),
            "sites": {"total": len(found), "enabled": sum(1 for s in found if s.enabled)},
            "web_search": {
                "mode": status["modo"], "shadow": status["sombra"],
                "provider": status["proveedor"], "budget": status["presupuesto"],
            },
            "audit": store.list_audit(10),
        }

    @router.get("/audit")
    def audit(request: Request, session: AdminSession = Depends(require_session)):
        params = request.query_params
        try:
            limit = int(params.get("limit", "50"))
            offset = int(params.get("offset", "0"))
        except ValueError:
            raise HTTPException(status_code=422, detail="limit y offset deben ser enteros.") from None
        if not 1 <= limit <= 200 or offset < 0:
            raise HTTPException(status_code=422,
                                detail="limit debe estar entre 1 y 200 y offset no puede ser negativo.")
        scope = params.get("scope") or None
        if scope is not None and len(scope) > 100:
            raise HTTPException(status_code=422, detail="Ámbito inválido.")
        return {"items": store.list_audit(limit, offset=offset, scope=scope),
                "limit": limit, "offset": offset}

    # ---- global settings ----
    @router.get("/settings")
    def get_settings(session: AdminSession = Depends(require_session)):
        return settings_view()

    @router.patch("/settings")
    async def patch_settings(request: Request, session: AdminSession = Depends(require_session)):
        body = await _json_body(request)
        if not body:
            raise HTTPException(status_code=422, detail="Indica al menos un ajuste.")
        for key in LIVE_KEYS:
            if key in body and body[key] is None:
                raise HTTPException(status_code=422,
                                    detail=f"{key} no se puede borrar; elige un valor.")
        try:
            changes = settings_store.validate_changes(body)
            store.set_many(changes, actor=session.username)
        except settings_store.SettingsError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if any(key in changes for key in LIVE_KEYS):
            mode = changes.get("web_search.mode")
            # Already stored above (in the same transaction as the other keys),
            # so switch() only applies the change live: its own write is a no-op.
            web_search.switch(
                mode=gate.WebSearchMode(mode) if mode is not None else None,
                shadow=changes.get("web_search.shadow"),
                actor=session.username,
            )
        return settings_view()

    # ---- sites ----
    @router.get("/sites")
    def list_sites(session: AdminSession = Depends(require_session)):
        return {"sites": [_site_dict(site) for site in sites.list()]}

    @router.post("/sites")
    async def create_site(request: Request, session: AdminSession = Depends(require_session)):
        body = await _json_body(request)
        _reject_unknown(body, {"id", "name", "origins"})
        site_id = body.get("id")
        if isinstance(site_id, str) and sites.get(site_id) is not None:
            raise HTTPException(status_code=409, detail=f"Ya existe un sitio con id {site_id!r}.")
        try:
            site = sites.create(site_id, body.get("name"), body.get("origins") or [],
                                actor=session.username)
        except SiteError as exc:
            status = 409 if str(exc).startswith("Ya existe") else 422
            raise HTTPException(status_code=status, detail=str(exc)) from None
        return JSONResponse(status_code=201, content=_site_dict(site))

    @router.get("/sites/{site_id}")
    def get_site(site_id: str, session: AdminSession = Depends(require_session)):
        return site_detail(site_or_404(site_id))

    @router.patch("/sites/{site_id}")
    async def patch_site(site_id: str, request: Request,
                         session: AdminSession = Depends(require_session)):
        body = await _json_body(request)
        site_or_404(site_id)
        _reject_unknown(body, {"name", "origins", "enabled", "settings"})
        try:
            changes = settings_store.validate_changes(body.get("settings") or {},
                                                      allowed=SITE_KEYS)
            with store.write_transaction() as conn:
                sites.update(site_id, name=body.get("name"), origins=body.get("origins"),
                             enabled=body.get("enabled"), actor=session.username, conn=conn)
                store.apply_changes(conn, changes, actor=session.username, scope=f"site:{site_id}")
        except SiteNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except (SiteError, settings_store.SettingsError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        return site_detail(site_or_404(site_id))

    @router.post("/sites/{site_id}/rotate-key")
    def rotate_key(site_id: str, session: AdminSession = Depends(require_session)):
        site_or_404(site_id)
        try:
            site = sites.rotate_key(site_id, actor=session.username)
        except SiteNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        return _site_dict(site)

    @router.get("/sites/{site_id}/snippet")
    def snippet(site_id: str, request: Request, session: AdminSession = Depends(require_session)):
        site = site_or_404(site_id)
        base = configured_base_url() or str(request.base_url).rstrip("/")
        loader = base + LOADER_PATH
        src = html.escape(loader, quote=True)
        key = html.escape(site.public_key, quote=True)
        target = f"#{SNIPPET_TARGET_ID}"

        def script(mode: str, with_target: bool) -> str:
            extra = f' data-target="{target}"' if with_target else ""
            return (f'<script src="{src}" data-site-key="{key}" data-mode="{mode}"{extra} '
                    'defer></script>')

        return {
            "site": site.id,
            "base_url": base,
            "loader_url": loader,
            "snippets": {
                "bubble": script("bubble", False),
                "inline": (f'<div id="{SNIPPET_TARGET_ID}" style="height: 600px"></div>\n'
                           + script("inline", True)),
                "page": (f'<div id="{SNIPPET_TARGET_ID}" style="min-height: 100vh"></div>\n'
                         + script("page", True)),
            },
        }

    @router.post("/sites/{site_id}/preview-config")
    async def preview_config(site_id: str, request: Request,
                             session: AdminSession = Depends(require_session)):
        body = await _json_body(request)
        site = site_or_404(site_id)
        _reject_unknown(body, set(PREVIEW_FIELDS))
        try:
            draft = settings_store.validate_changes(
                {PREVIEW_FIELDS[field]: value for field, value in body.items()}
            )
        except settings_store.SettingsError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        config = store.effective_site_config(site.id, global_web_mode=web_search.mode.value)
        for key, value in draft.items():
            if value is None:
                continue
            value = copy.deepcopy(value)
            if key == "site.theme":
                value["colors"] = settings_store.resolved_colors(value)
            config[key] = value
        return {"config": widget_api.public_config(site.id, config)}

    # ---- users ----
    @router.get("/users")
    def list_users(session: AdminSession = Depends(require_session)):
        now = users.clock()
        return {"users": [user.public(now) for user in users.list()]}

    @router.post("/users")
    async def create_user(request: Request, session: AdminSession = Depends(require_session)):
        body = await _json_body(request)
        _reject_unknown(body, {"username", "password"})
        try:
            user = await run_in_threadpool(
                lambda: users.create(body.get("username"), body.get("password"),
                                     actor=session.username)
            )
        except AdminConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        except AdminUserError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        return JSONResponse(status_code=201, content=user.public(users.clock()))

    @router.patch("/users/{username}")
    async def patch_user(username: str, request: Request,
                         session: AdminSession = Depends(require_session)):
        body = await _json_body(request)
        _reject_unknown(body, {"disabled"})
        try:
            user = users.set_disabled(username, body.get("disabled"), actor=session.username,
                                      acting_username=session.username)
        except AdminUserNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except AdminConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        except AdminUserError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        return user.public(users.clock())

    # ---- content ----
    @router.post("/content/ingest")
    async def content_ingest(request: Request, session: AdminSession = Depends(require_session)):
        content_type = request.headers.get("content-type", "").lower()
        if not content_type.startswith("multipart/form-data"):
            raise HTTPException(status_code=415,
                                detail="Envía el PDF como multipart/form-data (campo file).")
        body_cap = max_upload_bytes + MULTIPART_SLACK_BYTES
        declared = request.headers.get("content-length")
        if declared and declared.isdecimal() and int(declared) > body_cap:
            return JSONResponse(status_code=413, content={"detail": UPLOAD_TOO_LARGE})
        received = 0
        receive = request.receive

        async def counted_receive():
            nonlocal received
            message = await receive()
            if message.get("type") == "http.request":
                received += len(message.get("body", b""))
                if received > body_cap:
                    raise _TooLarge()
            return message

        limited = Request(request.scope, counted_receive)
        try:
            form = await limited.form(max_files=1, max_fields=10)
        except _TooLarge:
            return JSONResponse(status_code=413, content={"detail": UPLOAD_TOO_LARGE})
        except Exception:
            raise HTTPException(status_code=400, detail="Formulario no válido.") from None
        try:
            upload = form.get("file")
            if not isinstance(upload, UploadFile):
                raise HTTPException(status_code=422, detail="Falta el archivo PDF (campo file).")
            filename = _safe_filename(upload.filename)
            if not filename:
                raise HTTPException(status_code=422, detail="El nombre del archivo no es válido.")
            data = await upload.read(max_upload_bytes + 1)
            if len(data) > max_upload_bytes:
                return JSONResponse(status_code=413, content={"detail": UPLOAD_TOO_LARGE})
            ocr, force = _flag(form.get("ocr")), _flag(form.get("force"))
            try:
                result = await run_in_threadpool(ingest, filename, data, ocr, force)
            except HTTPException as exc:
                if exc.status_code < 500:
                    raise
                return opaque(f"fallo al ingerir {filename}", INGEST_FAILED)
            except Exception:
                return opaque(f"fallo al ingerir {filename}", INGEST_FAILED)
            log.info("[admin] %s ingirió %s", session.username, filename)
            return result
        finally:
            await form.close()

    @router.post("/content/rebuild-bm25")
    async def content_rebuild(session: AdminSession = Depends(require_session)):
        try:
            result = await run_in_threadpool(rebuild_bm25)
        except Exception:
            return opaque("fallo al reconstruir BM25", REBUILD_FAILED)
        log.info("[admin] %s reconstruyó el índice BM25", session.username)
        return result

    @router.get("/content/status")
    def content_status(session: AdminSession = Depends(require_session)):
        return {"bm25": bm25_status()}

    return router


# ================== Panel static files ==================


def _panel_response(response: Response) -> Response:
    for name, value in PANEL_HEADERS.items():
        response.headers[name] = value
    return response


def create_admin_static_router(dist_dir: str | Path | None = None) -> APIRouter:
    """``/admin/`` and ``/admin/<path>``: the built panel (``index.html`` as
    SPA fallback, files under ``assets/``) or a Spanish placeholder.

    Include it **after** the API and ``/admin/web-search`` routers so they
    keep their paths.
    """
    router = APIRouter(include_in_schema=False)

    def dist() -> Path:
        return Path(dist_dir) if dist_dir is not None else default_dist_dir()

    def index() -> Response:
        page = dist() / "index.html"
        try:
            content = page.read_text(encoding="utf-8") if page.is_file() else PLACEHOLDER_PAGE
        except OSError:
            content = PLACEHOLDER_PAGE
        return _panel_response(HTMLResponse(content, headers={"Cache-Control": "no-cache"}))

    def not_found() -> Response:
        return _panel_response(JSONResponse(status_code=404, content={"detail": "Not Found"}))

    @router.get("/admin")
    def admin_root():
        return _panel_response(RedirectResponse(url="/admin/"))

    @router.get("/admin/")
    def admin_index():
        return index()

    @router.get("/admin/{panel_path:path}")
    def admin_path(panel_path: str):
        if panel_path == "v1" or panel_path.startswith("v1/"):
            return not_found()  # unknown API path: never the SPA page
        if panel_path == "assets" or panel_path.startswith("assets/"):
            path = widget_api.resolve_asset(dist() / "assets", panel_path[len("assets/"):])
            if path is None:
                return not_found()
            media_type = widget_api._CONTENT_TYPES.get(path.suffix.lower()) or (
                mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            )
            return _panel_response(FileResponse(path, media_type=media_type))
        return index()

    return router
