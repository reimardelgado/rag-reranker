"""Hardening before exposing the backend to third-party sites (T3).

- Maintenance endpoints require ``ADMIN_API_TOKEN`` (404 when unset, 401 on a
  missing or wrong token) and a rejected request never touches the index.
- CORS never combines ``*`` with credentials; unset means no cross-origin access.
- Error responses never echo exception text; they carry an opaque ``error_id``.
"""
import logging
import re
from unittest.mock import MagicMock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend import admin_auth

TOKEN = "s3cr3t-admin-token"
PROTECTED = [
    ("post", "/ingest"),
    ("post", "/rebuild_bm25"),
    ("post", "/retrieve_debug"),
    ("post", "/rerank_test"),
]
LEAK = "clave-interna-filtrada 403 https://proveedor/v1?key=abc"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)


# ------------------------------------------------------------ dependency alone


def _mini_app(spy):
    mini = FastAPI()

    @mini.post("/op", dependencies=[Depends(admin_auth.require_admin)])
    def op():
        spy()
        return {"ok": True}

    return TestClient(mini)


def test_unset_token_hides_endpoint_with_404(monkeypatch):
    spy = MagicMock()
    client = _mini_app(spy)
    for value in (None, "", "   "):
        if value is None:
            monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
        else:
            monkeypatch.setenv("ADMIN_API_TOKEN", value)
        r = client.post("/op", headers={"Authorization": f"Bearer {value or 'x'}"})
        assert r.status_code == 404
    spy.assert_not_called()


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Bearer wrong"},
    {"Authorization": f"Basic {TOKEN}"},
    {"Authorization": "Bearer "},
    {"Authorization": TOKEN},
])
def test_missing_or_wrong_token_gives_401_with_bearer_challenge(monkeypatch, headers):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    spy = MagicMock()
    r = _mini_app(spy).post("/op", headers=headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    assert TOKEN not in r.text
    spy.assert_not_called()


def test_correct_token_reaches_handler(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    spy = MagicMock()
    r = _mini_app(spy).post("/op", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    spy.assert_called_once()


def test_comparison_uses_hmac_compare_digest(monkeypatch):
    calls = []
    real = admin_auth.hmac.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(admin_auth.hmac, "compare_digest", spy)
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    _mini_app(MagicMock()).post("/op", headers={"Authorization": "Bearer nope"})
    assert calls


# ------------------------------------------------------------ CORS settings


@pytest.mark.parametrize("raw, origins, credentials, warns", [
    (None, [], False, False),
    ("", [], False, False),
    (" , ", [], False, False),
    ("https://a.example, https://b.example", ["https://a.example", "https://b.example"], True, False),
    ("*", ["*"], False, True),
    ("https://a.example,*", ["*"], False, True),
])
def test_cors_settings(app_module, caplog, raw, origins, credentials, warns):
    with caplog.at_level(logging.WARNING):
        got = app_module.cors_settings(raw)
    assert got == (origins, credentials)
    assert any("CORS" in rec.getMessage() for rec in caplog.records) == warns


def _cors_kwargs(module):
    from fastapi.middleware.cors import CORSMiddleware

    (mw,) = [m for m in module.app.user_middleware if m.cls is CORSMiddleware]
    return mw.kwargs


def test_cors_default_is_no_cross_origin(app_module):
    kwargs = _cors_kwargs(app_module)
    assert kwargs["allow_origins"] == [] and kwargs["allow_credentials"] is False
    r = TestClient(app_module.app).get("/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers


def test_cors_wildcard_never_allows_credentials(monkeypatch):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*")
    monkeypatch.setenv("ENABLE_WATCHER", "false")
    monkeypatch.setenv("ENABLE_BM25_AUTOBUILD", "false")
    from backend.tests.conftest import _load_app  # noqa: PLC0415

    module = _load_app(monkeypatch, "rag_backend_cors_app")
    kwargs = _cors_kwargs(module)
    assert kwargs["allow_origins"] == ["*"] and kwargs["allow_credentials"] is False
    r = TestClient(module.app).get("/health", headers={"Origin": "https://x.example"})
    assert r.headers.get("access-control-allow-origin") == "*"
    assert "access-control-allow-credentials" not in r.headers


# ------------------------------------------------------------ app routes


def _app_with_spies(app_module, monkeypatch):
    collection = MagicMock()
    monkeypatch.setattr(app_module, "collection", collection)
    rebuild = MagicMock(return_value=0)
    monkeypatch.setattr(app_module, "build_bm25_from_chroma", rebuild)
    embedder = MagicMock()
    monkeypatch.setattr(app_module, "get_embedder", embedder)
    rerank = MagicMock(return_value=[])
    monkeypatch.setattr(app_module, "rerank_blocks", rerank)
    debug = MagicMock(return_value={"ok": True})
    monkeypatch.setattr(app_module.retrieval_core, "retrieve_debug_data", debug)
    return TestClient(app_module.app), [collection, rebuild, embedder, rerank, debug]


def _call(client, method, path, headers):
    if path == "/ingest":
        return client.post(path, headers=headers,
                           files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")},
                           data={"force": "true"})
    if path == "/rebuild_bm25":
        return client.post(path, headers=headers)
    if path == "/rerank_test":
        return client.post(path, headers=headers, json={"query": "q", "blocks": ["b"]})
    return client.post(path, headers=headers, json={"query": "q"})


@pytest.mark.parametrize("method, path", PROTECTED)
def test_protected_route_404_when_token_unset_and_no_side_effects(app_module, monkeypatch,
                                                                  method, path):
    client, spies = _app_with_spies(app_module, monkeypatch)
    r = _call(client, method, path, {"Authorization": "Bearer anything"})
    assert r.status_code == 404
    for spy in spies:
        assert spy.mock_calls == [], f"{path} touched state: {spy.mock_calls}"


@pytest.mark.parametrize("method, path", PROTECTED)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_protected_route_401_and_no_side_effects(app_module, monkeypatch, method, path, headers):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    client, spies = _app_with_spies(app_module, monkeypatch)
    r = _call(client, method, path, headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    for spy in spies:
        assert spy.mock_calls == [], f"{path} touched state: {spy.mock_calls}"


def test_correct_token_reaches_rebuild_and_ingest(app_module, monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    client, (collection, rebuild, *_rest) = _app_with_spies(app_module, monkeypatch)
    auth = {"Authorization": f"Bearer {TOKEN}"}
    assert _call(client, "post", "/rebuild_bm25", auth).status_code == 200
    rebuild.assert_called_once()
    # The handler runs: force=true deletes by source before parsing the (invalid) PDF.
    _call(client, "post", "/ingest", auth)
    collection.delete.assert_called_once_with(where={"source": "a.pdf"})


def test_public_routes_stay_open(app_module, monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    client = TestClient(app_module.app)
    assert client.get("/health").status_code == 200
    assert client.get("/bm25_status").status_code == 200


def test_openapi_declares_bearer_scheme_on_protected_routes_only(app_module):
    spec = app_module.app.openapi()
    schemes = spec["components"]["securitySchemes"]
    (name,) = [k for k, v in schemes.items() if v.get("type") == "http" and v.get("scheme") == "bearer"]
    for method, path in PROTECTED:
        assert {name: []} in spec["paths"][path][method]["security"], path
    for path in ("/answer", "/retrieve", "/retrieve_hybrid", "/health"):
        for op in spec["paths"][path].values():
            assert "security" not in op, path


# ------------------------------------------------------------ no leaked errors


def _assert_opaque(body, caplog):
    assert LEAK not in str(body)
    assert "RuntimeError" not in str(body)
    assert re.fullmatch(r"[0-9a-f]{32}", body["error_id"])
    logged = [rec for rec in caplog.records if body["error_id"] in rec.getMessage()]
    assert logged and any(rec.exc_info and LEAK in str(rec.exc_info[1]) for rec in logged)


def test_answer_502_hides_exception_text(app_module, monkeypatch, caplog):
    monkeypatch.setattr(app_module.retrieval_core, "retrieve_answer_blocks",
                        lambda *a, **k: ("general", ["[a.pdf p.1] bloque"]))

    async def boom(*args, **kwargs):
        raise RuntimeError(LEAK)

    monkeypatch.setattr(app_module, "call_llm_with_fallback", boom)
    with caplog.at_level(logging.ERROR):
        r = TestClient(app_module.app).post("/answer", json={"query": "q"})
    assert r.status_code == 502
    body = r.json()
    assert body["answer"] == "No se pudo generar la respuesta. Inténtalo de nuevo más tarde."
    assert body["query"] == "q" and body["contexts"] == ["[a.pdf p.1] bloque"]
    _assert_opaque(body, caplog)


def test_rebuild_and_rerank_errors_hide_exception_text(app_module, monkeypatch, caplog):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)

    def boom(*args, **kwargs):
        raise RuntimeError(LEAK)

    monkeypatch.setattr(app_module, "build_bm25_from_chroma", boom)
    monkeypatch.setattr(app_module, "rerank_blocks", boom)
    client = TestClient(app_module.app)
    auth = {"Authorization": f"Bearer {TOKEN}"}
    with caplog.at_level(logging.ERROR):
        r1 = client.post("/rebuild_bm25", headers=auth)
        r2 = client.post("/rerank_test", headers=auth, json={"query": "q", "blocks": ["b"]})
    for r in (r1, r2):
        assert r.status_code == 500
        assert isinstance(r.json()["detail"], str)
        _assert_opaque(r.json(), caplog)


# ------------------------------------------------------------ callers


def _load_watch_and_ingest(monkeypatch, project_root):
    import importlib.util
    import sys
    import types

    fake_config = types.ModuleType("config")
    fake_config.settings = types.SimpleNamespace(
        DOCS_PATH="/tmp/docs", CHROMA_HOST="chroma", CHROMA_PORT=8000,
        COLLECTION="kb_docs", EMBED_MODEL="m",
    )
    monkeypatch.setitem(sys.modules, "config", fake_config)
    path = project_root / "backend" / "watch_and_ingest.py"
    spec = importlib.util.spec_from_file_location("watch_and_ingest_under_test", path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "watch_and_ingest_under_test", module)
    spec.loader.exec_module(module)
    return module


class _Resp:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b'{"ok": true}'


@pytest.mark.parametrize("token, expected", [(TOKEN, f"Bearer {TOKEN}"), (None, None)])
def test_watch_and_ingest_rebuild_posts_with_bearer(monkeypatch, project_root, token, expected):
    if token:
        monkeypatch.setenv("ADMIN_API_TOKEN", token)
    module = _load_watch_and_ingest(monkeypatch, project_root)
    seen = []

    def fake_urlopen(request, timeout):
        seen.append(request)
        return _Resp()

    module.rebuild_bm25(urlopen=fake_urlopen)
    (request,) = seen
    assert request.get_method() == "POST"
    assert request.full_url.endswith("/rebuild_bm25?batch=1000")
    assert request.get_header("Authorization") == expected


# ------------------------------------------------------------ in-process watcher


def _watcher_post(calls):
    class Resp:
        status_code = 200
        text = "{}"

        def json(self):
            return {"ok": True, "skipped": False, "pages": 1, "chunks": 1}

    def post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return Resp()

    return post


def test_watcher_sends_bearer_token_on_ingest(monkeypatch, tmp_path):
    from backend import watcher

    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    calls = []
    handler = watcher.DocHandler(post=_watcher_post(calls), stable=lambda p: True)
    assert handler.ingest(str(pdf)) is not None
    (call,) = calls
    assert call["url"].endswith("/ingest")
    assert call["headers"] == {"Authorization": f"Bearer {TOKEN}"}


def test_watcher_without_token_sends_no_auth_header(monkeypatch, tmp_path):
    from backend import watcher

    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    calls = []
    watcher.DocHandler(post=_watcher_post(calls), stable=lambda p: True).ingest(str(pdf))
    (call,) = calls
    assert "Authorization" not in (call.get("headers") or {})


@pytest.mark.parametrize("token, warns", [(None, True), ("", True), (TOKEN, False)])
def test_watcher_start_warns_once_when_token_unset(monkeypatch, caplog, tmp_path, token, warns):
    from backend import watcher

    if token is not None:
        monkeypatch.setenv("ADMIN_API_TOKEN", token)

    class FakeObserver:
        def __init__(self, *a, **k):
            pass

        def schedule(self, *a, **k):
            pass

        def start(self):
            pass

        def stop(self):
            pass

        def join(self):
            pass

    def stop_loop(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(watcher, "PollingObserver", FakeObserver)
    monkeypatch.setattr(watcher, "Observer", FakeObserver)
    monkeypatch.setattr(watcher, "SCAN_ON_START", False)
    monkeypatch.setattr(watcher, "DOCS_DIR", str(tmp_path))
    monkeypatch.setattr(watcher.time, "sleep", stop_loop)
    with caplog.at_level(logging.WARNING, logger="rag-pro.watcher"):
        watcher.start_watcher()  # must not crash
    hits = [r for r in caplog.records if "ADMIN_API_TOKEN" in r.getMessage()]
    assert len(hits) == (1 if warns else 0)
    if warns:
        assert hits[0].levelno == logging.WARNING
        assert "rechaz" in hits[0].getMessage()
