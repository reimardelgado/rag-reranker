"""Bearer-token guard for maintenance endpoints (``ADMIN_API_TOKEN``).

Default-deny, like ``/admin/web-search``: without a configured token the
protected endpoints answer 404, so they only exist where an operator enabled
them.  A missing or wrong token answers 401 with ``WWW-Authenticate: Bearer``.
The token is read on every request and compared in constant time.

Usage::

    @app.post("/ingest", dependencies=[Depends(require_admin)])
"""
from __future__ import annotations

import hmac
import os
from typing import Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ADMIN_TOKEN_ENV = "ADMIN_API_TOKEN"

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


def require_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(admin_bearer),
) -> None:
    expected = configured_admin_token()
    if not expected:
        raise HTTPException(status_code=404, detail="Not Found")
    supplied = (credentials.credentials or "").strip() if credentials else ""
    if not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(
            status_code=401,
            detail="Token de administración inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        )
