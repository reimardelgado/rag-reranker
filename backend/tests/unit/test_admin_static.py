"""Admin panel static serving at ``/admin/`` (T6a, S3, S7).

``admin/dist/index.html`` with SPA fallback and ``admin/dist/assets/*``,
strict CSP, no framing, no path traversal; a Spanish placeholder when the
panel is not built.  ``/admin/web-search`` and the token guard are unchanged.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import admin_api

CSP = ("default-src 'self'; frame-ancestors 'none'; img-src 'self' data: https:; "
       "style-src 'self' 'unsafe-inline'; frame-src 'self'")
INDEX = "<!doctype html><title>Panel</title><div id=app></div>"


@pytest.fixture
def dist(tmp_path):
    root = tmp_path / "dist"
    (root / "assets" / "fonts").mkdir(parents=True)
    (root / "index.html").write_text(INDEX, encoding="utf-8")
    (root / "assets" / "app.js").write_text("console.log('panel')", encoding="utf-8")
    (root / "assets" / "fonts" / "a.woff2").write_bytes(b"wOF2")
    (tmp_path / "secreto.txt").write_text("NO-DEBE-SALIR", encoding="utf-8")
    return root


def client_for(dist_dir=None):
    app = FastAPI()
    app.include_router(admin_api.create_admin_static_router(dist_dir=dist_dir))
    return TestClient(app)


def assert_panel_headers(response):
    assert response.headers["content-security-policy"] == CSP
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_index_with_security_headers(dist):
    response = client_for(dist).get("/admin/")
    assert response.status_code == 200 and response.text == INDEX
    assert response.headers["content-type"].startswith("text/html")
    assert_panel_headers(response)


def test_bare_admin_redirects_to_slash(dist):
    response = client_for(dist).get("/admin", follow_redirects=False)
    assert response.status_code in (307, 308) and response.headers["location"] == "/admin/"


@pytest.mark.parametrize("path", ["/admin/sitios", "/admin/sitios/museo/apariencia", "/admin/login"])
def test_spa_fallback(dist, path):
    response = client_for(dist).get(path)
    assert response.status_code == 200 and response.text == INDEX
    assert_panel_headers(response)


def test_assets_are_served(dist):
    client = client_for(dist)
    js = client.get("/admin/assets/app.js")
    assert js.status_code == 200 and js.text == "console.log('panel')"
    assert js.headers["content-type"].startswith("text/javascript")
    assert_panel_headers(js)
    assert client.get("/admin/assets/fonts/a.woff2").headers["content-type"] == "font/woff2"
    assert client.get("/admin/assets/falta.js").status_code == 404


@pytest.mark.parametrize("path", [
    "/admin/assets/..%2F..%2Fsecreto.txt",
    "/admin/assets/..%2Fsecreto.txt",
    "/admin/assets/%2E%2E/%2E%2E/secreto.txt",
    "/admin/assets/.hidden",
    "/admin/assets/..\\..\\secreto.txt",
    "/admin/assets/C:%5Cwindows%5Cwin.ini",
])
def test_asset_traversal_is_blocked(dist, path):
    response = client_for(dist).get(path)
    assert response.status_code == 404
    assert "NO-DEBE-SALIR" not in response.text


@pytest.mark.parametrize("path", ["/admin/..%2Fsecreto.txt", "/admin/..%2F..%2Fsecreto.txt"])
def test_non_asset_traversal_only_gets_the_index(dist, path):
    response = client_for(dist).get(path)
    assert "NO-DEBE-SALIR" not in response.text


def test_unknown_api_path_is_json_404(dist):
    response = client_for(dist).get("/admin/v1/no-existe")
    assert (response.status_code, response.json()) == (404, {"detail": "Not Found"})


def test_placeholder_when_not_built(tmp_path):
    response = client_for(tmp_path / "no-existe").get("/admin/")
    assert response.status_code == 200
    assert "El panel de administración todavía no está compilado" in response.text
    assert '<html lang="es">' in response.text
    assert_panel_headers(response)
    assert client_for(tmp_path / "no-existe").get("/admin/assets/app.js").status_code == 404


def test_dist_dir_from_env(dist, monkeypatch):
    monkeypatch.setenv("ADMIN_DIST_DIR", str(dist))
    assert client_for().get("/admin/").text == INDEX


# ------------------------------------------------------------ wired into the app


def test_app_serves_panel_api_and_keeps_existing_admin_routes(app_module, monkeypatch):
    client = TestClient(app_module.app, base_url="https://testserver")
    # placeholder or built panel, always with the panel headers
    assert_panel_headers(client.get("/admin/"))
    assert client.get("/admin/v1/me").status_code == 401
    assert client.get("/admin/v1/me").headers["cache-control"] == "no-store"
    # /admin/web-search: still token based, unchanged (404 without token)
    web = client.get("/admin/web-search")
    assert web.status_code == 404 and "content-security-policy" not in web.headers
    # maintenance guard still answers before the body
    assert client.post("/ingest").status_code == 404
    monkeypatch.setenv("ADMIN_API_TOKEN", "t" * 40)
    assert client.post("/rebuild_bm25").status_code == 401


def test_app_admin_ingest_reuses_the_existing_logic(app_module):
    import os

    from backend import admin_users, settings_store

    store = settings_store.SettingsStore(os.environ["SETTINGS_DB_PATH"])
    admin_users.AdminUsers(store).create("ana", "contraseña-segura-1", actor="test")
    client = TestClient(app_module.app, base_url="https://testserver")
    login = client.post("/admin/v1/login", json={"username": "ana", "password": "contraseña-segura-1"})
    csrf = {"X-CSRF-Token": login.json()["csrf_token"]}
    response = client.post("/admin/v1/content/ingest", headers=csrf,
                           files={"file": ("notas.txt", b"hola", "text/plain")})
    assert (response.status_code, response.json()) == (400, {"detail": "Solo se aceptan PDFs"})
    status = client.get("/admin/v1/content/status").json()
    assert status == {"bm25": {"ready": False, "docs_indexed": 0}}


@pytest.fixture
def web_admin_token(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_ADMIN_TOKEN", "w" * 40)


def test_app_web_search_admin_works_with_token(web_admin_token, app_module):
    client = TestClient(app_module.app)
    auth = {"Authorization": "Bearer " + "w" * 40}
    status = client.get("/admin/web-search", headers=auth)
    assert status.status_code == 200 and "modo" in status.json()
    changed = client.post("/admin/web-search", headers=auth, json={"mode": "off"})
    assert changed.json()["modo"] == "off"
