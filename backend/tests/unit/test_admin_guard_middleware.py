"""Admin auth before body parsing (L6).

A pure ASGI guard rejects unauthenticated calls to the admin-protected paths
before the request body is read: uploads are never buffered and invalid
JSON never reaches the validator (no 422 for unauthenticated callers).  The
T3 semantics hold: 404 when ``ADMIN_API_TOKEN`` is unset, 401 with
``WWW-Authenticate: Bearer`` otherwise.
"""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from backend import admin_auth

TOKEN = "s3cr3t-admin-token"
PROTECTED = ["/ingest", "/rebuild_bm25", "/retrieve_debug", "/rerank_test"]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)


def _call(app, path, headers=(), body=b"x" * 1024, method="POST"):
    """Drive the ASGI app directly, recording every receive() call."""
    received = []
    sent = []

    async def receive():
        received.append(True)
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"test"), (b"content-type", b"multipart/form-data; boundary=x"),
                    *headers],
        "client": ("127.0.0.1", 1234),
        "server": ("test", 80),
    }
    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    body_bytes = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], dict(start["headers"]), body_bytes, received


@pytest.mark.parametrize("path", PROTECTED)
def test_unset_token_404_without_reading_body(app_module, path):
    status, headers, body, received = _call(app_module.app, path,
                                            [(b"authorization", b"Bearer x")])
    assert status == 404
    assert json.loads(body) == {"detail": "Not Found"}
    assert received == []


@pytest.mark.parametrize("path", PROTECTED)
@pytest.mark.parametrize("auth", [None, b"Bearer wrong", b"Basic " + TOKEN.encode(), b"Bearer ",
                                  TOKEN.encode()])
def test_bad_token_401_without_reading_body(app_module, monkeypatch, path, auth):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    headers = [] if auth is None else [(b"authorization", auth)]
    status, resp_headers, body, received = _call(app_module.app, path, headers)
    assert status == 401
    assert resp_headers[b"www-authenticate"] == b"Bearer"
    assert json.loads(body) == {"detail": "Token de administración inválido."}
    assert TOKEN.encode() not in body
    assert received == []


def test_valid_token_passes_through_to_the_handler(app_module, monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    # Invalid JSON with a valid token: the request reaches FastAPI, which
    # reads the body and validates it (422), proving the guard let it through.
    status, _h, _b, received = _call(
        app_module.app, "/retrieve_debug",
        [(b"authorization", b"bearer " + TOKEN.encode())], body=b"{no json",
    )
    assert status == 422
    assert received


def test_invalid_json_without_token_is_401_not_422(app_module, monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    client = TestClient(app_module.app)
    r = client.post("/retrieve_debug", content=b"{no json",
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    monkeypatch.delenv("ADMIN_API_TOKEN")
    r = client.post("/retrieve_debug", content=b"{no json",
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 404


def test_public_paths_are_not_guarded(app_module, monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    client = TestClient(app_module.app)
    assert client.get("/health").status_code == 200
    # Lookalike paths are not the protected ones.
    assert client.post("/ingest-x").status_code == 404
    assert client.post("/retrieve", content=b"{no json",
                       headers={"Content-Type": "application/json"}).status_code == 422


def test_dependency_remains_as_second_layer(app_module):
    for path in PROTECTED:
        route = next(r for r in app_module.app.routes if getattr(r, "path", None) == path)
        assert any(d.call is admin_auth.require_admin for d in route.dependant.dependencies), path


def test_guard_is_installed_once_on_the_app(app_module):
    guards = [m for m in app_module.app.user_middleware
              if m.cls is admin_auth.AdminGuardMiddleware]
    assert len(guards) == 1
    assert set(guards[0].kwargs["paths"]) == set(PROTECTED)


def test_guard_ignores_non_http_scopes():
    calls = []

    async def inner(scope, receive, send):
        calls.append(scope["type"])

    guard = admin_auth.AdminGuardMiddleware(inner, paths=PROTECTED)
    asyncio.run(guard({"type": "lifespan"}, None, None))
    assert calls == ["lifespan"]
