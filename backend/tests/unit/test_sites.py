"""Sites registry and operator CLI (T4, S2, S6).

Each site has a slug id, a public key ``pk_...``, an allowlist of exact
origins and an enabled flag.  Every change is audited; a rejected change
leaves the database untouched.
"""
import os
import re
import sqlite3
import subprocess
import sys

import pytest

from backend import settings_store as ss
from backend import sites

KEY_RE = re.compile(r"pk_[A-Za-z0-9_-]{32}")


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "settings.db")


@pytest.fixture
def registry(db):
    return sites.SiteRegistry(ss.SettingsStore(db))


def snapshot(path):
    with sqlite3.connect(path) as conn:
        return (
            conn.execute("SELECT * FROM sites ORDER BY id").fetchall(),
            conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall(),
        )


# ------------------------------------------------------------ registry


def test_create_get_list_and_audit(registry):
    site = registry.create("portal-a", "Portal A", ["https://a.example", "http://localhost:5173"],
                           actor="cli")
    assert site.id == "portal-a" and site.name == "Portal A"
    assert KEY_RE.fullmatch(site.public_key)
    assert site.allowed_origins == ("https://a.example", "http://localhost:5173")
    assert site.enabled is True and site.created_at
    assert registry.get("portal-a") == site
    assert registry.get_by_key(site.public_key) == site
    assert registry.get("nada") is None
    assert registry.get_by_key("pk_" + "x" * 32) is None
    assert registry.get_by_key("no-es-una-clave") is None
    registry.create("otro", "Otro", [], actor="cli")
    assert [s.id for s in registry.list()] == ["otro", "portal-a"]
    audit = registry.store.list_audit(10)
    assert [(r["actor"], r["scope"], r["key"]) for r in audit] == [
        ("cli", "site:otro", "site.created"),
        ("cli", "site:portal-a", "site.created"),
    ]
    assert audit[1]["old_value"] is None
    assert audit[1]["new_value"] == {
        "name": "Portal A",
        "public_key": site.public_key,
        "allowed_origins": ["https://a.example", "http://localhost:5173"],
        "enabled": True,
    }


def test_keys_are_unique_per_site(registry):
    a = registry.create("a", "A", [], actor="cli")
    b = registry.create("b", "B", [], actor="cli")
    assert a.public_key != b.public_key


def test_update_origins_enable_disable_rotate_are_audited(registry):
    site = registry.create("portal-a", "Portal A", ["https://a.example"], actor="cli")
    updated = registry.set_origins("portal-a", ["https://B.example:8443", "https://a.example"],
                                   actor="admin")
    assert updated.allowed_origins == ("https://b.example:8443", "https://a.example")
    assert registry.set_enabled("portal-a", False, actor="admin").enabled is False
    assert registry.get_by_key(site.public_key).enabled is False
    assert registry.set_enabled("portal-a", True, actor="admin").enabled is True
    rotated = registry.rotate_key("portal-a", actor="admin")
    assert KEY_RE.fullmatch(rotated.public_key) and rotated.public_key != site.public_key
    assert registry.get_by_key(site.public_key) is None
    assert registry.get_by_key(rotated.public_key).id == "portal-a"
    audit = list(reversed(registry.store.list_audit(10)))
    assert [(r["key"], r["old_value"], r["new_value"]) for r in audit[1:]] == [
        ("site.allowed_origins", ["https://a.example"], ["https://b.example:8443", "https://a.example"]),
        ("site.enabled", True, False),
        ("site.enabled", False, True),
        ("site.public_key", site.public_key, rotated.public_key),
    ]
    assert all(r["actor"] == "admin" and r["scope"] == "site:portal-a" for r in audit[1:])


def test_set_name_is_audited_and_validated(registry, db):
    registry.create("a", "A", [], actor="cli")
    assert registry.set_name("a", "  Museo  ", actor="ana").name == "Museo"
    latest = registry.store.list_audit(1)[0]
    assert (latest["key"], latest["old_value"], latest["new_value"], latest["actor"]) == (
        "site.name", "A", "Museo", "ana")
    before = snapshot(db)
    with pytest.raises(sites.SiteError):
        registry.set_name("a", "", actor="ana")
    assert registry.set_name("a", "Museo", actor="ana").name == "Museo"  # no-op
    assert snapshot(db) == before


def test_update_applies_several_fields_at_once(registry):
    registry.create("a", "A", [], actor="cli")
    site = registry.update("a", name="B", origins=["https://A.example"], enabled=False, actor="ana")
    assert (site.name, site.allowed_origins, site.enabled) == ("B", ("https://a.example",), False)
    keys = [r["key"] for r in reversed(registry.store.list_audit(10))][1:]
    assert keys == ["site.name", "site.allowed_origins", "site.enabled"]


def test_update_rejection_changes_nothing(registry, db):
    registry.create("a", "A", [], actor="cli")
    before = snapshot(db)
    for kwargs in ({"name": "B", "origins": ["https://*.x"]}, {"name": "B", "enabled": "no"}):
        with pytest.raises(sites.SiteError):
            registry.update("a", actor="ana", **kwargs)
    with pytest.raises(sites.SiteNotFoundError):
        registry.update("zz", name="B", actor="ana")
    assert snapshot(db) == before


def test_update_inside_a_caller_transaction_rolls_back_together(registry, db):
    registry.create("a", "A", [], actor="cli")
    before = snapshot(db)
    with pytest.raises(RuntimeError):
        with registry.store.write_transaction() as conn:
            assert registry.update("a", name="B", actor="ana", conn=conn).name == "B"
            raise RuntimeError("fallo posterior")
    assert snapshot(db) == before


def test_noop_changes_write_no_audit(registry):
    registry.create("a", "A", ["https://a.example"], actor="cli")
    registry.set_enabled("a", True, actor="cli")
    registry.set_origins("a", ["https://A.example"], actor="cli")
    assert len(registry.store.list_audit(10)) == 1


@pytest.mark.parametrize("origin, normalised", [
    ("https://a.example", "https://a.example"),
    ("HTTPS://A.Example", "https://a.example"),
    ("https://a.example:443", "https://a.example"),
    ("http://a.example:80", "http://a.example"),
    ("http://localhost:5173", "http://localhost:5173"),
    ("https://127.0.0.1:8443", "https://127.0.0.1:8443"),
    ("https://[::1]:8443", "https://[::1]:8443"),
    ("https://xn--espaa-rta.example", "https://xn--espaa-rta.example"),
])
def test_valid_origins_are_normalised(origin, normalised):
    assert sites.normalise_origin(origin) == normalised


BAD_ORIGINS = [
    "*",
    "https://*.example",
    "a.example",
    "ftp://a.example",
    "https://a.example/",
    "https://a.example/ruta",
    "https://a.example?x=1",
    "https://a.example#x",
    "https://user@a.example",
    "https://a.example:0",
    "https://a.example:70000",
    "https://a.example:abc",
    "https://",
    "https://a b.example",
    "https://españa.example",
    "null",
    "",
    " https://a.example",
    "https://a.example\n",
    "javascript:alert(1)",
    "https://a..example",
    "https://-a.example",
]


@pytest.mark.parametrize("bad", BAD_ORIGINS)
def test_bad_origin_rejected_and_db_unchanged(registry, db, bad):
    registry.create("portal-a", "Portal A", ["https://a.example"], actor="cli")
    before = snapshot(db)
    with pytest.raises(sites.InvalidOriginError) as excinfo:
        registry.set_origins("portal-a", ["https://ok.example", bad], actor="cli")
    assert "Origen inválido" in str(excinfo.value)
    with pytest.raises(sites.InvalidOriginError):
        registry.create("portal-b", "Portal B", [bad], actor="cli")
    assert snapshot(db) == before


def test_too_many_origins_rejected(registry, db):
    registry.create("a", "A", [], actor="cli")
    before = snapshot(db)
    many = [f"https://s{i}.example" for i in range(sites.MAX_ORIGINS + 1)]
    with pytest.raises(sites.InvalidOriginError):
        registry.set_origins("a", many, actor="cli")
    assert snapshot(db) == before


@pytest.mark.parametrize("site_id", ["", "A", "a b", "a_b", "-a", "a" * 64, "á", "a/b"])
def test_bad_site_id_rejected(registry, db, site_id):
    before = snapshot(db)
    with pytest.raises(sites.SiteError):
        registry.create(site_id, "Nombre", [], actor="cli")
    assert snapshot(db) == before


@pytest.mark.parametrize("name", ["", "   ", "n" * 101])
def test_bad_name_rejected(registry, db, name):
    before = snapshot(db)
    with pytest.raises(sites.SiteError):
        registry.create("a", name, [], actor="cli")
    assert snapshot(db) == before


def test_duplicate_and_missing_site(registry, db):
    registry.create("a", "A", [], actor="cli")
    before = snapshot(db)
    with pytest.raises(sites.SiteError, match="Ya existe"):
        registry.create("a", "Otra", [], actor="cli")
    for call in (
        lambda: registry.set_origins("nada", [], actor="cli"),
        lambda: registry.set_enabled("nada", False, actor="cli"),
        lambda: registry.rotate_key("nada", actor="cli"),
    ):
        with pytest.raises(sites.SiteNotFoundError, match="No existe el sitio"):
            call()
    with pytest.raises(sites.SiteError):
        registry.create("b", "B", [], actor="  ")
    assert snapshot(db) == before


# ------------------------------------------------------------ CLI


def cli(db, *argv):
    import io

    out, err = io.StringIO(), io.StringIO()
    code = sites.main(list(argv), environ={"SETTINGS_DB_PATH": db}, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def test_cli_create_list_and_lifecycle(db):
    code, out, err = cli(db, "create", "portal-a", "--name", "Portal A",
                         "--origin", "https://a.example", "--origin", "https://b.example")
    assert (code, err) == (0, "")
    key = KEY_RE.search(out).group(0)
    assert out == (
        "Sitio creado: portal-a (Portal A)\n"
        f"Clave pública: {key}\n"
        "Orígenes permitidos: https://a.example, https://b.example\n"
    )

    code, out, err = cli(db, "list")
    assert (code, err) == (0, "")
    assert out == (
        "portal-a [activo] Portal A\n"
        f"  clave: {key}\n"
        "  orígenes: https://a.example, https://b.example\n"
    )

    code, out, err = cli(db, "origins", "portal-a", "https://c.example")
    assert (code, out, err) == (0, "Orígenes de portal-a: https://c.example\n", "")
    code, out, err = cli(db, "origins", "portal-a", "--clear")
    assert code == 0 and out == (
        "Orígenes de portal-a: (ninguno; el widget no se podrá incrustar en ninguna página)\n"
    )

    assert cli(db, "disable", "portal-a") == (0, "Sitio portal-a desactivado.\n", "")
    assert "[desactivado]" in cli(db, "list")[1]
    assert cli(db, "enable", "portal-a") == (0, "Sitio portal-a activado.\n", "")

    code, out, err = cli(db, "rotate-key", "portal-a")
    new_key = KEY_RE.search(out).group(0)
    assert code == 0 and err == "" and new_key != key
    assert out == (
        f"Nueva clave pública de portal-a: {new_key}\n"
        "La clave anterior deja de funcionar y las sesiones abiertas se cierran.\n"
    )
    actors = {r["actor"] for r in sites.SiteRegistry(ss.SettingsStore(db)).store.list_audit(20)}
    assert actors == {"cli"}


def test_cli_list_empty(db):
    assert cli(db, "list") == (0, "No hay sitios registrados.\n", "")


def test_cli_errors_exit_1_in_spanish_and_change_nothing(db):
    cli(db, "create", "portal-a", "--name", "Portal A")
    before = snapshot(db)
    code, out, err = cli(db, "create", "portal-b", "--name", "B", "--origin", "https://b.example/")
    assert (code, out) == (1, "")
    assert err.startswith("Error: Origen inválido: 'https://b.example/'")
    assert cli(db, "disable", "nada") == (1, "", "Error: No existe el sitio 'nada'.\n")
    code, out, err = cli(db, "create", "portal-a", "--name", "Otra")
    assert (code, out) == (1, "") and err == "Error: Ya existe un sitio con id 'portal-a'.\n"
    code, out, err = cli(db, "origins", "portal-a")
    assert code == 1 and out == "" and "--clear" in err
    assert snapshot(db) == before


def test_cli_usage_error_exits_2(db):
    with pytest.raises(SystemExit) as excinfo:
        cli(db, "borrar", "x")
    assert excinfo.value.code == 2


def test_cli_unavailable_database_exits_1(tmp_path):
    blocker = tmp_path / "archivo"
    blocker.write_text("x")
    code, out, err = cli(str(blocker / "s.db"), "list")
    assert code == 1 and out == "" and err.startswith("Error: No se puede abrir")


def test_cli_runs_as_module(db, project_root):
    env = {**os.environ, "SETTINGS_DB_PATH": db, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(
        [sys.executable, "-m", "backend.sites", "create", "demo", "--name", "Demo"],
        cwd=project_root, env=env, capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode("utf-8").startswith("Sitio creado: demo (Demo)")
    result = subprocess.run(
        [sys.executable, "-m", "backend.sites", "disable", "nada"],
        cwd=project_root, env=env, capture_output=True, timeout=60,
    )
    assert result.returncode == 1
    assert result.stderr.decode("utf-8").strip() == "Error: No existe el sitio 'nada'."
