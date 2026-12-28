"""Public API of the embeddable widget, mounted at ``/widget/v1`` (T4).

The widget runs in an iframe served by this backend (``/widget/v1/frame``), so
browser calls come from the backend's own origin.  Host-site restriction is
enforced with CSP ``frame-ancestors`` (the site's ``allowed_origins``) on the
iframe page, plus the public site key, short-lived session tokens and rate
limits.  v1 is text only (S8).

Default-deny: without ``WIDGET_SESSION_SECRET`` every route answers 404.

* ``GET  /config?key=pk_...``  public appearance/behaviour of the site.
* ``POST /session`` ``{key}``  ``{token, expires_in}``; the token is
  ``v1.<payload>.<sig>``: HMAC-SHA256 over site id, key fingerprint, expiry
  (30 min) and a random nonce.  Rotating the key or disabling the site
  invalidates open sessions.
* ``POST /chat`` (``Authorization: Bearer <token>``)  streams the answer as
  OpenAI ``chat.completion.chunk`` SSE, reusing the chat pipeline with the
  site's tone, sources display and web-search restriction.
* ``GET  /frame?key=...``  the iframe page; ``GET /assets/<path>`` its files.
  An unknown or disabled key on ``/frame`` gets a small Spanish HTML page
  (404) instead of JSON, so the iframe never shows raw text.  Both share a
  per-IP budget of ``STATIC_RATE_FACTOR`` x the API budget; over it,
  ``/frame`` answers the same styled page shell (429 + ``Retry-After``) and
  ``/assets`` keeps the JSON 429.
"""

from __future__ import annotations

import base64
from collections.abc import Awaitable, Callable
import hashlib
import hmac
import json
import logging
import mimetypes
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

try:
    from backend import rate_limit, settings_store
    from backend.chat_contracts import ChatCompletionRequest
    from backend.sites import SiteRegistry, key_fingerprint, normalise_origin
except ImportError:  # Docker runs the backend modules as top-level imports.
    import rate_limit
    import settings_store
    from chat_contracts import ChatCompletionRequest
    from sites import SiteRegistry, key_fingerprint, normalise_origin

WIDGET_PREFIX = "/widget/v1"
SECRET_ENV = "WIDGET_SESSION_SECRET"
DIST_ENV = "WIDGET_DIST_DIR"
IP_RATE_ENV = "WIDGET_IP_RATE_PER_MINUTE"
SESSION_TTL_SECONDS = 1800
DEFAULT_IP_PER_MINUTE = 60
# /frame and /assets: generous, so normal page loads never hit it.
STATIC_RATE_FACTOR = 4
MAX_MESSAGES = 20
MAX_MESSAGE_CHARS = 4000
MAX_CHAT_BODY_BYTES = 512 * 1024
MAX_SESSION_BODY_BYTES = 4 * 1024

OPAQUE_ERROR = "No se pudo generar la respuesta. Inténtalo de nuevo más tarde."
INVALID_SESSION = "Sesión no válida o caducada."
INVALID_REQUEST = "Solicitud no válida."
TOO_LARGE = "La solicitud es demasiado grande."

TONE_INSTRUCTIONS = {
    "tu": "Trata a la persona usuaria de tú, con un tono cercano, claro y amable.",
    "usted": "Trata a la persona usuaria de usted, con un tono formal, claro y respetuoso.",
}

_SAFE_HEADERS = {"X-Content-Type-Options": "nosniff"}
_NO_STORE = {**_SAFE_HEADERS, "Cache-Control": "no-store"}
_CONTENT_TYPES = {
    ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
    ".svg": "image/svg+xml", ".json": "application/json", ".woff2": "font/woff2",
    ".woff": "font/woff", ".png": "image/png", ".webp": "image/webp", ".ico": "image/x-icon",
    ".map": "application/json",
}
_ASSET_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")

PLACEHOLDER_PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Asistente</title>
</head>
<body>
<main>
<p>El asistente todavía no está disponible en este servidor. Vuelve a intentarlo más tarde.</p>
</main>
</body>
</html>
"""

# Status pages shown inside the iframe (unknown/disabled key, rate limit).
# Painted with the "Cerámica íbera" default tokens (DESIGN.md): slip ground
# #f2e6d6, fired-clay header #d9b48f, wine #6b2a1e for the rules and the seal,
# kiln ink #1e1712 text, burnt umber #4a3528 for the secondary line (all AA).
# Self-contained: no JS, no fonts, no external resources and no site data,
# so ``frame-ancestors *`` is harmless.
_STATUS_PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{title}</title>
<style>
*{{box-sizing:border-box}}
html,body{{height:100%;margin:0}}
body{{display:flex;flex-direction:column;background:#f2e6d6;color:#1e1712;
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
header{{display:flex;align-items:center;gap:12px;padding:12px 16px;background:#d9b48f;color:#1e1712;
border-bottom:3px solid #6b2a1e;box-shadow:0 3px 0 #d9b48f,0 4.5px 0 #6b2a1e}}
header svg{{flex:none;width:36px;height:36px}}
header p{{margin:0;font:600 18px/1.25 Georgia,"Times New Roman",serif}}
main{{flex:1;display:flex;flex-direction:column;justify-content:center;gap:8px;
width:100%;max-width:30em;margin:0 auto;padding:32px 24px}}
main::before{{content:"";width:40px;height:3px;margin-bottom:8px;background:#6b2a1e;border-radius:2px}}
h1{{margin:0;font:600 20px/1.3 Georgia,"Times New Roman",serif;color:#1e1712}}
main p{{margin:0;color:#4a3528;overflow-wrap:anywhere}}
@media (max-width:380px){{main{{padding:24px 16px}}h1{{font-size:19px}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}}}
</style>
</head>
<body>
<header>
<svg viewBox="0 0 36 36" aria-hidden="true" focusable="false">
<circle cx="18" cy="18" r="16.5" fill="#f2e6d6" stroke="#6b2a1e" stroke-width="1.5"/>
<g fill="none" stroke="#6b2a1e" stroke-width="2" stroke-linecap="round">
<path d="M8 23a10 10 0 0 1 20 0"/><path d="M11.5 23a6.5 6.5 0 0 1 13 0"/>
<path d="M15 23a3 3 0 0 1 6 0"/><path d="M6.5 26.5h23"/>
</g>
</svg>
<p>Asistente</p>
</header>
<main>
<h1>{heading}</h1>
<p>{line}</p>
</main>
</body>
</html>
"""


def _status_page(title: str, heading: str, line: str) -> str:
    return _STATUS_PAGE.format(title=title, heading=heading, line=line)


# Shown inside the iframe for an unknown or disabled key (byte-identical for both).
UNAVAILABLE_PAGE = _status_page(
    "Asistente no disponible",
    "El asistente no está disponible en este sitio",
    "Si eres responsable de esta página, revisa la clave del sitio y los dominios "
    "permitidos en el panel de administración.",
)


def rate_limited_page(retry_after: int) -> str:
    """The /frame 429 page; ``retry_after`` is the Retry-After header value."""
    seconds = int(retry_after)
    unit = "segundo" if seconds == 1 else "segundos"
    return _status_page(
        "Asistente ocupado",
        "Hay muchas solicitudes en este momento",
        f"Vuelve a intentarlo en {seconds} {unit}.",
    )

_UNAVAILABLE_HEADERS = {
    "Content-Security-Policy": "frame-ancestors *",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Cache-Control": "no-store",
}


class _Rejected(Exception):
    """Short-circuit a widget route with a prepared response."""

    def __init__(self, response: Response) -> None:
        self.response = response


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "Not Found"}, headers=_SAFE_HEADERS)


def _frame_unavailable() -> HTMLResponse:
    return HTMLResponse(UNAVAILABLE_PAGE, status_code=404, headers=_UNAVAILABLE_HEADERS)


def _frame_rate_limited(decision: rate_limit.RateDecision) -> HTMLResponse:
    return HTMLResponse(
        rate_limited_page(decision.retry_after), status_code=429,
        headers={**_UNAVAILABLE_HEADERS, "Retry-After": str(decision.retry_after)},
    )


def _unauthorized() -> JSONResponse:
    return JSONResponse(
        status_code=401, content={"detail": INVALID_SESSION},
        headers={**_NO_STORE, "WWW-Authenticate": "Bearer"},
    )


def _unprocessable(detail: str) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": detail}, headers=_NO_STORE)


def configured_secret() -> str:
    return (os.getenv(SECRET_ENV) or "").strip()


# ================== Session tokens ==================


@dataclass(frozen=True)
class SessionClaims:
    site_id: str
    key_fingerprint: str
    expires_at: int


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise ValueError("no es base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(secret: str, signed: str) -> str:
    return _b64encode(hmac.new(secret.encode("utf-8"), signed.encode("ascii"), hashlib.sha256).digest())


def issue_session_token(secret: str, site_id: str, public_key: str, now: float,
                        ttl: int = SESSION_TTL_SECONDS) -> str:
    claims = {"s": site_id, "k": key_fingerprint(public_key), "e": int(now) + ttl,
              "n": secrets.token_urlsafe(16)}
    payload = _b64encode(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signed = f"v1.{payload}"
    return f"{signed}.{_signature(secret, signed)}"


def verify_session_token(secret: str, token: str, now: float) -> SessionClaims | None:
    """Claims of a valid, unexpired token; ``None`` otherwise (constant-time check)."""
    if not secret or not isinstance(token, str) or len(token) > 1024:
        return None
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1":
        return None
    signed = f"{parts[0]}.{parts[1]}"
    try:
        expected = _signature(secret, signed)
    except UnicodeEncodeError:
        return None
    if not hmac.compare_digest(expected.encode("ascii"), parts[2].encode("utf-8", "replace")):
        return None
    try:
        claims = json.loads(_b64decode(parts[1]))
        site_id, fingerprint, expires = claims["s"], claims["k"], claims["e"]
    except (ValueError, KeyError, TypeError):
        return None
    if not (isinstance(site_id, str) and isinstance(fingerprint, str)
            and isinstance(expires, int) and not isinstance(expires, bool)):
        return None
    if now >= expires:
        return None
    return SessionClaims(site_id, fingerprint, expires)


# ================== Assets ==================


def resolve_asset(root: Path, rel: str) -> Path | None:
    """The file ``rel`` inside ``root``, or ``None`` for anything unsafe.

    Only plain relative segments (letters, digits, ``_ . -``, not starting
    with a dot) are accepted, and the resolved path must stay inside ``root``.
    """
    if not rel or "\\" in rel or "\x00" in rel or ":" in rel or rel.startswith("/"):
        return None
    segments = PurePosixPath(rel).parts
    if not segments or any(not _ASSET_SEGMENT.fullmatch(s) for s in segments):
        return None
    if any(s != part for s, part in zip(segments, rel.split("/"))) or len(segments) != len(rel.split("/")):
        return None
    try:
        base = root.resolve(strict=True)
        candidate = base.joinpath(*segments).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if not candidate.is_relative_to(base) or not candidate.is_file():
        return None
    return candidate


def default_dist_dir() -> Path:
    configured = (os.getenv(DIST_ENV) or "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parent.parent / "widget" / "dist"


def ip_rate_from_environ(environ) -> int:
    raw = (environ.get(IP_RATE_ENV) or "").strip()
    if not raw:
        return DEFAULT_IP_PER_MINUTE
    if not raw.isdecimal() or not 1 <= int(raw) <= 10_000:
        raise ValueError(f"{IP_RATE_ENV} debe ser un entero entre 1 y 10000, no {raw!r}")
    return int(raw)


# ================== Request helpers ==================


def _client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers and
    # --forwarded-allow-ips so this is the real client address.
    return request.client.host if request.client else "desconocida"


async def _read_body(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdecimal() and int(declared) > limit:
        raise _Rejected(JSONResponse(status_code=413, content={"detail": TOO_LARGE},
                                     headers=_NO_STORE))
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise _Rejected(JSONResponse(status_code=413, content={"detail": TOO_LARGE},
                                         headers=_NO_STORE))
    return bytes(body)


def _json_object(raw: bytes) -> dict:
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise _Rejected(_unprocessable(INVALID_REQUEST)) from None
    if not isinstance(value, dict):
        raise _Rejected(_unprocessable(INVALID_REQUEST))
    return value


def validate_messages(messages: Any) -> list[dict[str, str]]:
    """Client history: user/assistant text only, bounded; last turn is the user's."""
    if not isinstance(messages, list) or not messages:
        raise _Rejected(_unprocessable("Envía al menos un mensaje."))
    if len(messages) > MAX_MESSAGES:
        raise _Rejected(_unprocessable(f"Se admiten como máximo {MAX_MESSAGES} mensajes."))
    clean: list[dict[str, str]] = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            raise _Rejected(_unprocessable("Solo se admiten mensajes con rol user o assistant."))
        content = message.get("content")
        if not isinstance(content, str):
            raise _Rejected(_unprocessable("El contenido de cada mensaje debe ser texto."))
        if len(content) > MAX_MESSAGE_CHARS:
            raise _Rejected(_unprocessable(
                f"Cada mensaje admite como máximo {MAX_MESSAGE_CHARS} caracteres."
            ))
        clean.append({"role": message["role"], "content": content})
    if clean[-1]["role"] != "user" or not clean[-1]["content"].strip():
        raise _Rejected(_unprocessable("El último mensaje debe ser del usuario y no puede estar vacío."))
    return clean


def system_instruction(config: dict[str, Any]) -> str:
    return (
        f"Te llamas «{config['site.display_name']}». "
        + TONE_INSTRUCTIONS.get(config["site.tone"], TONE_INSTRUCTIONS["tu"])
    )


def public_config(site_id: str, config: dict[str, Any]) -> dict[str, Any]:
    return {
        "site": site_id,
        "display_name": config["site.display_name"],
        "greeting": config["site.greeting"],
        "suggestions": config["site.suggestions"],
        "tone": config["site.tone"],
        "theme": config["site.theme"],
        "sources_display": config["chat.sources_display"],
    }


# ================== Router ==================


def create_widget_router(
    *,
    sites: SiteRegistry | None,
    settings: settings_store.SettingsStore | None,
    run_chat: Callable[..., Awaitable[Any]],
    default_model: str,
    global_web_mode: Callable[[], str] | None = None,
    limiter: rate_limit.TokenBucketLimiter | None = None,
    ip_per_minute: int = DEFAULT_IP_PER_MINUTE,
    clock: Callable[[], float] = time.time,
    dist_dir: str | Path | None = None,
    secret: Callable[[], str] = configured_secret,
    logger: logging.Logger | None = None,
) -> APIRouter:
    log = logger or logging.getLogger("rag-pro.widget")
    # ``is None``, not ``or``: an empty limiter has len() == 0 and is falsy.
    bucket = limiter if limiter is not None else rate_limit.TokenBucketLimiter()

    def require_enabled() -> None:
        # Default-deny: the whole API exists only where an operator set the
        # secret (and the settings DB, which holds the sites, is available).
        if not secret() or sites is None or settings is None:
            raise HTTPException(status_code=404, detail="Not Found")

    router = APIRouter(prefix=WIDGET_PREFIX, dependencies=[Depends(require_enabled)])

    def dist() -> Path:
        return Path(dist_dir) if dist_dir is not None else default_dist_dir()

    def site_for_key(key: Any):
        site = sites.get_by_key(key)
        if site is None or not site.enabled:
            raise _Rejected(_not_found())
        return site

    def site_config(site_id: str) -> dict[str, Any]:
        mode = global_web_mode() if global_web_mode is not None else None
        return settings.effective_site_config(site_id, global_web_mode=mode)

    def limit(key: str, per_minute: int, page: bool = False) -> None:
        decision = bucket.hit(key, per_minute)
        if not decision.allowed:
            # /frame renders inside the iframe: a styled page, not raw JSON.
            raise _Rejected(_frame_rate_limited(decision) if page else rate_limit.too_many_requests(decision))

    def guarded(handler):
        async def wrapper(request: Request):
            try:
                return await handler(request)
            except _Rejected as rejected:
                return rejected.response

        wrapper.__name__ = handler.__name__
        return wrapper

    @router.get("/config")
    @guarded
    async def widget_config(request: Request):
        limit(f"ip:{_client_ip(request)}", ip_per_minute)
        site = site_for_key(request.query_params.get("key"))
        return JSONResponse(public_config(site.id, site_config(site.id)), headers=_NO_STORE)

    @router.post("/session")
    @guarded
    async def widget_session(request: Request):
        ip = _client_ip(request)
        limit(f"ip:{ip}", ip_per_minute)
        body = _json_object(await _read_body(request, MAX_SESSION_BODY_BYTES))
        if not isinstance(body.get("key"), str):
            raise _Rejected(_unprocessable(INVALID_REQUEST))
        site = site_for_key(body["key"])
        limit(f"session:{site.id}:{ip}", site_config(site.id)["rate_limit.per_minute"])
        token = issue_session_token(secret(), site.id, site.public_key, clock())
        return JSONResponse({"token": token, "expires_in": SESSION_TTL_SECONDS}, headers=_NO_STORE)

    @router.post("/chat")
    @guarded
    async def widget_chat(request: Request):
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        claims = verify_session_token(secret(), token.strip(), clock()) if scheme.lower() == "bearer" else None
        site = sites.get(claims.site_id) if claims else None
        if (
            site is None
            or not site.enabled
            or not hmac.compare_digest(key_fingerprint(site.public_key), claims.key_fingerprint)
        ):
            raise _Rejected(_unauthorized())
        config = site_config(site.id)
        limit(f"chat:{site.id}:{_client_ip(request)}", config["rate_limit.per_minute"])

        body = _json_object(await _read_body(request, MAX_CHAT_BODY_BYTES))
        if "key" in body and body["key"] != site.public_key:
            raise _Rejected(_unauthorized())
        stream = body.get("stream", True)
        if not isinstance(stream, bool):
            raise _Rejected(_unprocessable(INVALID_REQUEST))
        messages = validate_messages(body.get("messages"))

        req = ChatCompletionRequest.model_validate({
            "model": default_model,
            "messages": [{"role": "system", "content": system_instruction(config)}, *messages],
            "stream": stream,
        })
        try:
            result = await run_chat(
                req,
                sources_display=config["chat.sources_display"],
                allow_web=config["web_search.enabled"],
                force_sse=True,
            )
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            return _opaque(log, site.id, f"HTTP {exc.status_code}", detail.get("error_id"))
        except Exception:
            error_id = uuid.uuid4().hex
            log.exception("[widget] error en el chat del sitio %s (error_id=%s)", site.id, error_id)
            return _opaque(log, site.id, None, error_id)

        if isinstance(result, StreamingResponse):
            result.headers["Cache-Control"] = "no-store"
            result.headers["X-Accel-Buffering"] = "no"
            result.headers["X-Content-Type-Options"] = "nosniff"
            return result
        if isinstance(result, Response):
            if result.status_code >= 400:
                return _opaque(
                    log, site.id,
                    f"HTTP {result.status_code}: {bytes(result.body)[:500]!r}", None,
                )
            return result
        return JSONResponse(result, headers=_NO_STORE)

    def limit_static(request: Request, page: bool = False) -> None:
        limit(f"static:{_client_ip(request)}", ip_per_minute * STATIC_RATE_FACTOR, page=page)

    @router.get("/frame")
    @guarded
    async def widget_frame(request: Request):
        limit_static(request, page=True)
        site = sites.get_by_key(request.query_params.get("key"))
        if site is None or not site.enabled:
            return _frame_unavailable()
        ancestors = " ".join(_safe_origins(site.allowed_origins)) or "'none'"
        headers = {
            "Content-Security-Policy": f"frame-ancestors {ancestors}",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Cache-Control": "no-store",
        }
        index = dist() / "index.html"
        try:
            content = index.read_text(encoding="utf-8") if index.is_file() else PLACEHOLDER_PAGE
        except OSError:
            content = PLACEHOLDER_PAGE
        return HTMLResponse(content, headers=headers)

    @router.get("/assets/{asset_path:path}")
    @guarded
    async def widget_asset(request: Request):
        limit_static(request)
        path = resolve_asset(dist() / "assets", request.path_params.get("asset_path", ""))
        if path is None:
            return _not_found()
        media_type = _CONTENT_TYPES.get(path.suffix.lower()) or (
            mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        )
        return FileResponse(path, media_type=media_type, headers=_SAFE_HEADERS)

    return router


def _opaque(log: logging.Logger, site_id: str, cause: str | None, error_id: str | None) -> JSONResponse:
    error_id = error_id if isinstance(error_id, str) and re.fullmatch(r"[0-9a-f]{32}", error_id) else uuid.uuid4().hex
    if cause is not None:
        log.error("[widget] error en el chat del sitio %s: %s (error_id=%s)", site_id, cause, error_id)
    return JSONResponse(status_code=502, content={"detail": OPAQUE_ERROR, "error_id": error_id},
                        headers=_NO_STORE)


def _safe_origins(origins) -> list[str]:
    """Re-validate stored origins before they reach a response header.

    A hand-edited row must never inject extra CSP directives.
    """
    safe = []
    for origin in origins:
        try:
            safe.append(normalise_origin(origin))
        except Exception:
            continue
    return safe
