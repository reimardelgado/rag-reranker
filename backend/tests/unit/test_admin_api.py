"""Admin API ``/admin/v1`` (T6a, S3, S6, S7, S11, S12).

Local login with a secure cookie session and CSRF header, hot global
settings (web search applies live), sites, snippet, live preview, audit,
users and content.  Every state change is audited with the username.
"""
import json
import logging
import re

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend import admin_api
from backend import admin_users as au
from backend import settings_store as ss
from backend import web_search as ws
from backend import web_search_gate as gate
from backend.sites import SiteRegistry

PASSWORD = "contraseña-segura-1"
NEW_PASSWORD = "otra-contraseña-2"
LOGGER = logging.getLogger("test-admin-api")
GENERIC_LOGIN = {"detail": "Usuario o contraseña incorrectos."}
SESSION_401 = {"detail": "Sesión no válida o caducada. Vuelve a iniciar sesión."}
CSRF_403 = {"detail": "Falta el token CSRF o no es válido."}
BASE = "https://testserver"


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Harness:
    def __init__(self, tmp_path, *, environ=None, max_upload_bytes=4096, store=True):
        self.clock = Clock()
        self.db = str(tmp_path / "settings.db")
        self.store = ss.SettingsStore(self.db) if store else None
        self.users = au.AdminUsers(self.store, clock=self.clock) if store else None
        self.sites = SiteRegistry(self.store) if store else None
        config = ws.WebSearchConfig.from_environ({
            "WEB_SEARCH_GATE_SHADOW": "false", "WEB_SEARCH_PROVIDER": "fake",
            "WEB_SEARCH_MODE": "fallback",
        })
        self.web = ws.WebSearchService(config, ws.build_provider(config), LOGGER, settings=self.store)
        self.ingested = []
        self.ingest_error = None
        self.rebuild_error = None
        self.environ = environ if environ is not None else {}

        def ingest(filename, data, ocr, force):
            if self.ingest_error is not None:
                raise self.ingest_error
            self.ingested.append((filename, data, ocr, force))
            return {"ok": True, "skipped": False, "pages": 1, "chunks": 3}

        def rebuild():
            if self.rebuild_error is not None:
                raise self.rebuild_error
            return {"ok": True, "docs_indexed": 42}

        app = FastAPI()
        app.add_middleware(admin_api.AdminHeadersMiddleware)
        self.router = admin_api.create_admin_api_router(
            store=self.store, users=self.users, sites=self.sites, web_search=self.web,
            ingest=ingest, rebuild_bm25=rebuild,
            bm25_status=lambda: {"ready": True, "docs_indexed": 42},
            health=lambda: {"ok": True},
            max_upload_bytes=max_upload_bytes, environ=self.environ, logger=LOGGER,
        )
        app.include_router(self.router)
        self.app = app

    def client(self, base_url=BASE):
        return TestClient(self.app, base_url=base_url)

    def admin(self, username="ana", password=PASSWORD, create=True):
        if create:
            self.users.create(username, password, actor="test")
        client = self.client()
        response = client.post("/admin/v1/login", json={"username": username, "password": password})
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return client

    def audit(self):
        return self.store.list_audit(1000)


@pytest.fixture
def h(tmp_path):
    return Harness(tmp_path)


# ------------------------------------------------------------ login, cookie, session


def test_login_sets_secure_cookie_and_returns_csrf(h):
    h.users.create("ana", PASSWORD, actor="test")
    response = h.client().post("/admin/v1/login", json={"username": "ana", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "ana" and len(body["csrf_token"]) >= 32
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("admin_session=")
    flags = {part.strip().lower() for part in cookie.split(";")[1:]}
    assert {"httponly", "samesite=strict", "path=/admin", "secure", "max-age=86400"} <= flags
    assert response.headers["cache-control"] == "no-store"


def test_insecure_cookie_only_with_env(tmp_path):
    h = Harness(tmp_path, environ={"ADMIN_COOKIE_INSECURE": "1"})
    h.users.create("ana", PASSWORD, actor="test")
    response = h.client("http://testserver").post(
        "/admin/v1/login", json={"username": "ana", "password": PASSWORD})
    flags = {part.strip().lower() for part in response.headers["set-cookie"].split(";")[1:]}
    assert "secure" not in flags and "httponly" in flags


def test_login_failures_are_identical(h):
    h.users.create("ana", PASSWORD, actor="test")
    h.users.create("bob", PASSWORD, actor="test")
    h.users.create("eva", PASSWORD, actor="test")
    h.users.set_disabled("eva", True, actor="test")
    for _ in range(5):
        h.users.authenticate("bob", "incorrecta-123")
    client = h.client()
    attempts = [
        {"username": "nadie", "password": PASSWORD},
        {"username": "ana", "password": "incorrecta-123"},
        {"username": "bob", "password": PASSWORD},  # locked
        {"username": "eva", "password": PASSWORD},  # disabled
    ]
    responses = [client.post("/admin/v1/login", json=body) for body in attempts]
    assert {(r.status_code, r.text) for r in responses} == {(401, json.dumps(GENERIC_LOGIN, ensure_ascii=False, separators=(",", ":")))}
    assert all("set-cookie" not in r.headers for r in responses)


def test_login_rejects_non_json_and_bad_shape(h):
    client = h.client()
    assert client.post("/admin/v1/login", data={"username": "a", "password": "b"}).status_code == 415
    assert client.post("/admin/v1/login", json=["ana"]).status_code == 422
    assert client.post("/admin/v1/login", json={"username": 1, "password": 2}).status_code == 422


def test_login_is_rate_limited_per_ip(h):
    client = h.client()
    codes = [client.post("/admin/v1/login", json={"username": "x", "password": "y"}).status_code
             for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


def test_me_returns_user_and_csrf(h):
    client = h.admin()
    me = client.get("/admin/v1/me").json()
    assert me["username"] == "ana" and me["csrf_token"] == client.headers["X-CSRF-Token"]


def test_session_idle_expiry_through_api(h):
    client = h.admin()
    h.clock.now += 8 * 3600
    response = client.get("/admin/v1/me")
    assert (response.status_code, response.json()) == (401, SESSION_401)


def test_session_absolute_expiry_through_api(h):
    client = h.admin()
    for _ in range(3):
        h.clock.now += 7 * 3600
        assert client.get("/admin/v1/me").status_code == 200
    h.clock.now += 3 * 3600
    assert client.get("/admin/v1/me").status_code == 401


@pytest.mark.parametrize("token", [None, "", "incorrecto"])
def test_csrf_missing_or_wrong_is_403_and_changes_nothing(h, token):
    client = h.admin()
    audit = h.audit()
    headers = {} if token is None else {"X-CSRF-Token": token}
    del client.headers["X-CSRF-Token"]
    response = client.patch("/admin/v1/settings", json={"site.tone": "usted"}, headers=headers)
    assert (response.status_code, response.json()) == (403, CSRF_403)
    assert h.store.get("site.tone") is None and h.audit() == audit
    assert client.post("/admin/v1/sites", json={"id": "x", "name": "X"}, headers=headers).status_code == 403
    assert h.sites.list() == []
    assert client.post("/admin/v1/logout", headers=headers).status_code == 403
    assert client.get("/admin/v1/me").status_code == 200


def test_cross_origin_request_is_refused(h):
    client = h.admin()
    response = client.patch("/admin/v1/settings", json={"site.tone": "usted"},
                            headers={"Origin": "https://evil.example"})
    assert response.status_code == 403 and h.store.get("site.tone") is None
    same = client.patch("/admin/v1/settings", json={"site.tone": "usted"},
                        headers={"Origin": BASE})
    assert same.status_code == 200


def test_logout_deletes_the_session(h):
    client = h.admin()
    response = client.post("/admin/v1/logout")
    assert response.status_code == 200
    assert "admin_session=" in response.headers["set-cookie"]
    assert client.get("/admin/v1/me").status_code == 401
    assert h.users.session_count() == 0


def test_password_change_invalidates_other_sessions(h):
    first = h.admin()
    second = h.admin(create=False)
    wrong = first.post("/admin/v1/me/password", json={"current": "mala-contraseña", "new": NEW_PASSWORD})
    assert wrong.status_code == 400 and second.get("/admin/v1/me").status_code == 200
    short = first.post("/admin/v1/me/password", json={"current": PASSWORD, "new": "corta"})
    assert (short.status_code, short.json()["detail"]) == (
        422, "La contraseña debe tener al menos 12 caracteres.")
    ok = first.post("/admin/v1/me/password", json={"current": PASSWORD, "new": NEW_PASSWORD})
    assert ok.status_code == 200
    assert first.get("/admin/v1/me").status_code == 200
    assert second.get("/admin/v1/me").status_code == 401
    assert h.users.authenticate("ana", NEW_PASSWORD) is not None
    assert ("ana", "admin", "admin.user.password") in {
        (a["actor"], a["scope"], a["key"]) for a in h.audit()}


# ------------------------------------------------------------ unauthenticated


def _admin_routes(router):
    for route in router.routes:
        path = getattr(route, "path", "")
        if path.startswith("/admin/v1/") and path != "/admin/v1/login":
            for method in route.methods - {"HEAD"}:
                yield method, path.replace("{site_id}", "museo").replace("{username}", "ana")


def test_every_route_but_login_requires_a_session(h):
    client = h.client()
    routes = list(_admin_routes(h.router))
    assert len(routes) >= 20
    for method, path in routes:
        response = client.request(method, path, json={})
        assert (response.status_code, response.json()) == (401, SESSION_401), (method, path)
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_without_settings_db_the_api_answers_503(tmp_path):
    h = Harness(tmp_path, store=False)
    response = h.client().post("/admin/v1/login", json={"username": "a", "password": "b"})
    assert response.status_code == 503
    assert h.client().get("/admin/v1/me").status_code == 503


# ------------------------------------------------------------ overview and audit


def test_overview(h):
    client = h.admin()
    h.sites.create("museo", "Museo", [], actor="test")
    body = client.get("/admin/v1/overview").json()
    assert body["health"] == {"ok": True}
    assert body["bm25"] == {"ready": True, "docs_indexed": 42}
    assert body["sites"] == {"total": 1, "enabled": 1}
    assert body["web_search"]["mode"] == "fallback" and body["web_search"]["provider"] == "fake"
    assert "budget" in body["web_search"] and body["web_search"]["shadow"] is False
    assert len(body["audit"]) <= 10 and body["audit"][0]["key"] == "site.created"


def test_audit_paging_and_scope(h):
    client = h.admin()
    for tone in ("usted", "tu", "usted"):
        h.store.set("site.tone", tone, actor="test")
    h.sites.create("museo", "Museo", [], actor="test")
    page = client.get("/admin/v1/audit", params={"limit": 2, "offset": 1}).json()
    assert (page["limit"], page["offset"], len(page["items"])) == (2, 1, 2)
    scoped = client.get("/admin/v1/audit", params={"scope": "site:museo"}).json()["items"]
    assert [a["key"] for a in scoped] == ["site.created"]
    assert client.get("/admin/v1/audit", params={"limit": 0}).status_code == 422
    assert client.get("/admin/v1/audit", params={"limit": "x"}).status_code == 422


# ------------------------------------------------------------ global settings


def test_get_settings_reports_value_and_source(tmp_path):
    h = Harness(tmp_path, environ={"WEB_SEARCH_GATE_SHADOW": "false"})
    client = h.admin()
    h.store.set("site.tone", "usted", actor="test")
    settings = client.get("/admin/v1/settings").json()["settings"]
    assert set(settings) == set(ss.REGISTRY)
    assert settings["site.tone"]["value"] == "usted" and settings["site.tone"]["source"] == "db"
    assert settings["site.greeting"]["source"] == "default"
    assert settings["web_search.mode"] == {**settings["web_search.mode"],
                                           "value": "fallback", "source": "default"}
    assert settings["web_search.shadow"]["source"] == "env"
    assert settings["rate_limit.per_minute"]["value"] == 20
    assert settings["web_search.enabled"]["hot"] is True


def test_patch_settings_is_atomic(h):
    client = h.admin()
    audit = h.audit()
    response = client.patch("/admin/v1/settings", json={
        "site.tone": "usted", "rate_limit.per_minute": 999, "web_search.mode": "off"})
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Valor inválido para rate_limit.per_minute:")
    assert h.store.get("site.tone") is None and h.store.get("rate_limit.per_minute") is None
    assert h.web.mode is gate.WebSearchMode.FALLBACK
    assert h.audit() == audit
    unknown = client.patch("/admin/v1/settings", json={"site.tone": "usted", "no.existe": 1})
    assert unknown.status_code == 422 and h.store.get("site.tone") is None
    assert client.patch("/admin/v1/settings", json={}).status_code == 422
    assert client.patch("/admin/v1/settings", json={"web_search.mode": None}).status_code == 422
    assert h.audit() == audit


def test_patch_settings_applies_web_search_live_and_persists(tmp_path):
    h = Harness(tmp_path)
    client = h.admin()
    response = client.patch("/admin/v1/settings", json={
        "web_search.mode": "OFF", "web_search.shadow": True, "site.tone": "usted"})
    assert response.status_code == 200
    body = response.json()["settings"]
    assert body["web_search.mode"]["value"] == "off" and body["web_search.mode"]["source"] == "db"
    assert (h.web.mode, h.web.shadow) == (gate.WebSearchMode.OFF, True)
    rows = [(a["actor"], a["key"], a["new_value"]) for a in h.audit() if a["scope"] == "global"]
    assert sorted(rows) == sorted([
        ("ana", "web_search.mode", "off"), ("ana", "web_search.shadow", True),
        ("ana", "site.tone", "usted")])
    restarted = ws.WebSearchService(h.web.config, None, LOGGER, settings=ss.SettingsStore(h.db))
    assert (restarted.mode, restarted.shadow) == (gate.WebSearchMode.OFF, True)


def test_patch_settings_null_resets_to_default(h):
    client = h.admin()
    h.store.set("site.tone", "usted", actor="test")
    assert client.patch("/admin/v1/settings", json={"site.tone": None}).status_code == 200
    assert h.store.get("site.tone") is None
    assert h.audit()[0]["new_value"] is None and h.audit()[0]["actor"] == "ana"


# ------------------------------------------------------------ sites


def test_sites_create_get_patch_rotate(h):
    client = h.admin()
    created = client.post("/admin/v1/sites", json={
        "id": "museo", "name": "Museo", "origins": ["https://Museo.es:443"]})
    assert created.status_code == 201
    site = created.json()
    assert re.fullmatch(r"pk_[A-Za-z0-9_-]{32}", site["public_key"])
    assert site["allowed_origins"] == ["https://museo.es"]
    assert client.post("/admin/v1/sites", json={"id": "museo", "name": "Otra"}).status_code == 409
    bad = client.post("/admin/v1/sites", json={"id": "Museo!", "name": "X"})
    assert bad.status_code == 422 and bad.json()["detail"].startswith("Id de sitio inválido")
    assert [s["id"] for s in client.get("/admin/v1/sites").json()["sites"]] == ["museo"]

    patched = client.patch("/admin/v1/sites/museo", json={
        "name": "Museo de Jaén", "origins": ["https://www.museo.es"], "enabled": False,
        "settings": {"site.tone": "usted", "site.theme": {"preset": "cuaderno"}}})
    assert patched.status_code == 200, patched.text
    detail = patched.json()
    assert detail["site"]["name"] == "Museo de Jaén" and detail["site"]["enabled"] is False
    assert detail["site"]["allowed_origins"] == ["https://www.museo.es"]
    assert detail["settings"]["site.tone"] == {"value": "usted", "source": "site", "site_value": "usted"}
    assert detail["settings"]["site.greeting"]["source"] == "default"
    assert detail["public_config"]["theme"]["colors"]["primary"] == "#ff4f8b"
    keys = {(a["actor"], a["key"]) for a in h.audit() if a["scope"] == "site:museo"}
    assert {("ana", "site.name"), ("ana", "site.allowed_origins"), ("ana", "site.enabled"),
            ("ana", "site.tone"), ("ana", "site.theme")} <= keys

    old_key = detail["site"]["public_key"]
    rotated = client.post("/admin/v1/sites/museo/rotate-key").json()
    assert rotated["public_key"] != old_key and h.sites.get("museo").public_key == rotated["public_key"]
    assert client.get("/admin/v1/sites/nada").status_code == 404
    assert client.post("/admin/v1/sites/nada/rotate-key").status_code == 404


def test_patch_site_is_atomic(h):
    client = h.admin()
    h.sites.create("museo", "Museo", [], actor="test")
    audit = h.audit()
    for body in (
        {"name": "Nuevo", "settings": {"site.tone": "vos"}},
        {"name": "Nuevo", "origins": ["https://*.museo.es"]},
        {"name": "Nuevo", "settings": {"web_search.mode": "off"}},
        {"name": "Nuevo", "color": "rojo"},
        {"name": "", "enabled": False},
    ):
        response = client.patch("/admin/v1/sites/museo", json=body)
        assert response.status_code == 422, body
    assert h.sites.get("museo").name == "Museo" and h.sites.get("museo").enabled
    assert h.store.get("site.tone", scope="site:museo") is None
    assert h.audit() == audit
    assert client.patch("/admin/v1/sites/nada", json={"name": "X"}).status_code == 404


def test_snippet_for_the_three_modes(tmp_path):
    h = Harness(tmp_path, environ={"PUBLIC_BASE_URL": "https://chat.uja.es/"})
    client = h.admin()
    key = h.sites.create("museo", "Museo", [], actor="test").public_key
    body = client.get("/admin/v1/sites/museo/snippet").json()
    loader = "https://chat.uja.es/widget/v1/assets/widget.js"
    assert body["loader_url"] == loader
    snippets = body["snippets"]
    assert set(snippets) == {"bubble", "inline", "page"}
    for mode, html in snippets.items():
        assert f'src="{loader}"' in html
        assert f'data-site-key="{key}"' in html
        assert f'data-mode="{mode}"' in html
    assert "data-target" not in snippets["bubble"]
    for mode in ("inline", "page"):
        assert 'data-target="#asistente-ibero"' in snippets[mode]
        assert '<div id="asistente-ibero"' in snippets[mode]
    assert client.get("/admin/v1/sites/nada/snippet").status_code == 404


def test_snippet_uses_request_base_url_without_env(h):
    client = h.admin()
    h.sites.create("museo", "Museo", [], actor="test")
    body = client.get("/admin/v1/sites/museo/snippet").json()
    assert body["loader_url"] == "https://testserver/widget/v1/assets/widget.js"


def test_preview_config_validates_without_saving(h):
    client = h.admin()
    h.sites.create("museo", "Museo", [], actor="test")
    audit = h.audit()
    bad = client.post("/admin/v1/sites/museo/preview-config", json={
        "theme": {"preset": "habitual", "colors": {"primary": "#7fb2ff"}}})
    assert bad.status_code == 422
    assert bad.json()["detail"] == (
        "Valor inválido para site.theme: el par on_primary/primary (#ffffff sobre #7fb2ff) "
        "tiene un contraste de 2.16:1 y WCAG AA exige al menos 4.5:1")
    ok = client.post("/admin/v1/sites/museo/preview-config", json={
        "theme": {"preset": "habitual", "colors": {"primary": "#1E3A5F"}}, "tone": "usted"})
    assert ok.status_code == 200
    config = ok.json()["config"]
    assert config["site"] == "museo" and config["tone"] == "usted"
    assert config["theme"]["colors"]["primary"] == "#1e3a5f"
    assert config["theme"]["colors"]["background"] == "#ffffff"
    assert client.post("/admin/v1/sites/museo/preview-config", json={"bogus": 1}).status_code == 422
    assert h.store.get("site.theme", scope="site:museo") is None
    assert h.store.get("site.tone", scope="site:museo") is None
    assert h.audit() == audit


# ------------------------------------------------------------ users


def test_users_list_create_and_disable_rules(h):
    client = h.admin()
    listed = client.get("/admin/v1/users").json()["users"]
    assert [u["username"] for u in listed] == ["ana"]
    assert "password_hash" not in listed[0] and "password" not in json.dumps(listed)
    created = client.post("/admin/v1/users", json={"username": "bob", "password": PASSWORD})
    assert created.status_code == 201 and created.json()["username"] == "bob"
    assert client.post("/admin/v1/users", json={"username": "bob", "password": PASSWORD}).status_code == 409
    assert client.post("/admin/v1/users", json={"username": "eva", "password": "corta"}).status_code == 422

    me = client.patch("/admin/v1/users/ana", json={"disabled": True})
    assert me.status_code == 409 and not h.users.get("ana").disabled

    bob = h.admin("bob", create=False)
    assert client.patch("/admin/v1/users/bob", json={"disabled": True}).status_code == 200
    assert h.users.get("bob").disabled
    assert bob.get("/admin/v1/me").status_code == 401
    assert client.patch("/admin/v1/users/nadie", json={"disabled": True}).status_code == 404
    assert client.patch("/admin/v1/users/bob", json={"disabled": "si"}).status_code == 422
    assert ("ana", "admin.user.disabled") in {(a["actor"], a["key"]) for a in h.audit()}


# ------------------------------------------------------------ content


def test_ingest_passes_file_to_the_existing_logic(h):
    client = h.admin()
    response = client.post("/admin/v1/content/ingest",
                           files={"file": ("../docs\\informe.pdf", b"%PDF-1.4 hola", "application/pdf")},
                           data={"ocr": "true"})
    assert response.status_code == 200, response.text
    assert response.json()["chunks"] == 3
    assert h.ingested == [("informe.pdf", b"%PDF-1.4 hola", True, False)]


def test_upload_over_the_cap_is_413_and_nothing_is_ingested(h):
    client = h.admin()
    big = b"%PDF" + b"x" * 5000
    response = client.post("/admin/v1/content/ingest", files={"file": ("a.pdf", big, "application/pdf")})
    assert response.status_code == 413
    assert response.json() == {"detail": "El archivo supera el tamaño máximo permitido."}
    # chunked body without Content-Length: enforced while streaming
    boundary = "limite"
    def chunks():
        yield (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.pdf\"\r\n"
               "Content-Type: application/pdf\r\n\r\n").encode()
        for _ in range(100):
            yield b"x" * 1024
        yield f"\r\n--{boundary}--\r\n".encode()
    streamed = client.post("/admin/v1/content/ingest", content=chunks(),
                           headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    assert streamed.status_code == 413
    assert h.ingested == []


def test_ingest_errors_are_opaque(h):
    client = h.admin()
    h.ingest_error = RuntimeError("secreto interno http://chroma:8000 clave=abc")
    response = client.post("/admin/v1/content/ingest", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert response.status_code == 500
    body = response.json()
    assert body["detail"] == "No se pudo procesar el documento. Inténtalo de nuevo más tarde."
    assert re.fullmatch(r"[0-9a-f]{32}", body["error_id"])
    assert "secreto" not in response.text
    h.ingest_error = HTTPException(status_code=400, detail="PDF inválido")
    response = client.post("/admin/v1/content/ingest", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert (response.status_code, response.json()) == (400, {"detail": "PDF inválido"})
    missing = client.post("/admin/v1/content/ingest", files={"ocr": (None, "true")})
    assert missing.status_code == 422


def test_rebuild_and_status(h):
    client = h.admin()
    assert client.post("/admin/v1/content/rebuild-bm25").json() == {"ok": True, "docs_indexed": 42}
    assert client.get("/admin/v1/content/status").json()["bm25"] == {"ready": True, "docs_indexed": 42}
    h.rebuild_error = RuntimeError("detalle interno")
    failed = client.post("/admin/v1/content/rebuild-bm25")
    assert failed.status_code == 500 and "detalle" not in failed.text and "error_id" in failed.json()


# ------------------------------------------------------------ env helpers


@pytest.mark.parametrize("raw,expected", [(None, 100), ("", 100), ("5", 5)])
def test_max_upload_from_environ(raw, expected):
    environ = {} if raw is None else {"ADMIN_MAX_UPLOAD_MB": raw}
    assert admin_api.max_upload_bytes_from_environ(environ) == expected * 1024 * 1024


@pytest.mark.parametrize("raw", ["0", "-1", "mucho", "100001"])
def test_invalid_max_upload_fails_fast(raw):
    with pytest.raises(ValueError):
        admin_api.max_upload_bytes_from_environ({"ADMIN_MAX_UPLOAD_MB": raw})
