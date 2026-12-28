"""Bearer-token guard for maintenance endpoints (``ADMIN_API_TOKEN``).

Default-deny, like ``/admin/web-search``: without a configured token the
protected endpoints answer 404, so they only exist where an operator enabled
them.  A missing or wrong token answers 401 with ``WWW-Authenticate: Bearer``.
The token is read on every request and compared in constant time.

Usage::

    @app.post("/ingest", dependencies=[Depends(require_admin)])

:class:`AdminGuardMiddleware` applies the same check as a pure ASGI
middleware *before* the request body is read, so an unauthenticated upload is
never buffered and invalid JSON never yields 422 to an unauthenticated
caller.  The dependency stays on each route as a second layer.
"""
from __future__ import annotations

from collections.abc import Iterable
import hmac
import json
import os
from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ADMIN_TOKEN_ENV = "ADMIN_API_TOKEN"
INVALID_TOKEN_DETAIL = "Token de administración inválido."
# Routes protected by the guard middleware (and by require_admin).
ADMIN_PROTECTED_PATHS = ("/ingest", "/rebuild_bm25", "/retrieve_debug", "/rerank_test")

# auto_error=False: a missing or malformed header must reach require_admin so
# that an unset token still answers 404 instead of 403/401.  The scheme makes
# Swagger (/docs) show the "Authorize" button for these routes.
admin_bearer = HTTPBearer(
    auto_error=False,
    scheme_name="AdminBearer",
    description="Token de administración (`ADMIN_API_TOKEN`).",
)


def configured_admin_token() -> str:
    """The configured token, or ``""`` when unset or blank."""
    return (os.getenv(ADMIN_TOKEN_ENV) or "").strip()


def _token_matches(supplied: str, expected: str) -> bool:
    return bool(supplied) and hmac.compare_digest(supplied.encode(), expected.encode())


def require_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(admin_bearer),
) -> None:
    expected = configured_admin_token()
    if not expected:
        raise HTTPException(status_code=404, detail="Not Found")
    supplied = (credentials.credentials or "").strip() if credentials else ""
    if not _token_matches(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail=INVALID_TOKEN_DETAIL,
            headers={"WWW-Authenticate": "Bearer"},
        )


def _bearer_from_header(value: str) -> str:
    """Token of an ``Authorization: Bearer <token>`` header, like HTTPBearer."""
    scheme, _, credentials = value.partition(" ")
    if scheme.lower() != "bearer":
        return ""
    return credentials.strip()


class AdminGuardMiddleware:
    """Pure ASGI guard for ``paths``: answers 404/401 without calling ``receive``."""

    def __init__(self, app, paths: Iterable[str] = ADMIN_PROTECTED_PATHS) -> None:
        self.app = app
        self.paths = frozenset(paths)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("path") not in self.paths:
            await self.app(scope, receive, send)
            return
        expected = configured_admin_token()
        if not expected:
            await self._reject(send, 404, {"detail": "Not Found"}, ())
            return
        header = ""
        for name, value in scope.get("headers") or ():
            if name.lower() == b"authorization":
                header = value.decode("latin-1")
                break
        if not _token_matches(_bearer_from_header(header), expected):
            await self._reject(
                send, 401, {"detail": INVALID_TOKEN_DETAIL},
                ((b"www-authenticate", b"Bearer"),),
            )
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send, status: int, body: dict, extra_headers) -> None:
        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode()),
                *extra_headers,
            ],
        })
        await send({"type": "http.response.body", "body": payload})
