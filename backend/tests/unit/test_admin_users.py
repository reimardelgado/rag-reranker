"""Local admin users, password hashing, lockout, sessions and CLI (T6a, S7).

Passwords use stdlib scrypt with a per-user salt; failures share one generic
error; 5 failed attempts lock the account for 15 minutes; sessions expire
after 8 h idle or 24 h absolute.  The CLI never takes a password in argv.
"""
import base64
import io
import sqlite3

import pytest

from backend import admin_users as au
from backend import settings_store as ss

PASSWORD = "contraseña-segura-1"
OTHER = "otra-contraseña-2"


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "settings.db")


@pytest.fixture
def store(db):
    return ss.SettingsStore(db)


@pytest.fixture
def users(store, clock):
    return au.AdminUsers(store, clock=clock)


def table(db, name):
    with sqlite3.connect(db) as conn:
        return conn.execute(f"SELECT * FROM {name}").fetchall()


# ------------------------------------------------------------ hashing


def test_hash_is_self_describing_scrypt_and_verifies():
    stored = au.hash_password(PASSWORD)
    scheme, n, r, p, salt, digest = stored.split("$")
    assert (scheme, n, r, p) == ("scrypt", "16384", "8", "1")
    assert len(base64.b64decode(salt)) == 16
    assert len(base64.b64decode(digest)) == 32
    assert au.verify_password(PASSWORD, stored) is True
    assert au.verify_password(PASSWORD + "x", stored) is False
    assert au.hash_password(PASSWORD) != stored  # random salt


@pytest.mark.parametrize("stored", ["", "scrypt$1$2", "md5$x$y$z$a$b", "scrypt$16384$8$1$@@$@@", None])
def test_malformed_hash_never_verifies(stored):
    assert au.verify_password(PASSWORD, stored) is False


def test_comparison_is_constant_time(monkeypatch):
    calls = []
    real = au.hmac.compare_digest
    monkeypatch.setattr(au.hmac, "compare_digest", lambda a, b: calls.append(1) or real(a, b))
    au.verify_password(PASSWORD, au.hash_password(PASSWORD))
    assert calls


# ------------------------------------------------------------ users


def test_create_stores_hash_not_password_and_audits(users, db):
    user = users.create("Ana", PASSWORD, actor="cli")
    assert user.username == "ana" and not user.disabled
    row = table(db, "admin_users")[0]
    assert PASSWORD not in repr(row) and row[2].startswith("scrypt$")
    audit = ss.SettingsStore(db).list_audit(10)
    assert [(a["actor"], a["scope"], a["key"], a["new_value"]) for a in audit] == [
        ("cli", "admin", "admin.user.created", {"username": "ana", "disabled": False})
    ]


@pytest.mark.parametrize("password,error", [
    ("corta-11chr", "La contraseña debe tener al menos 12 caracteres."),
    ("x" * 1025, "La contraseña admite como máximo 1024 caracteres."),
])
def test_password_policy_rejects_and_stores_nothing(users, db, password, error):
    with pytest.raises(au.AdminUserError) as exc:
        users.create("ana", password, actor="cli")
    assert str(exc.value) == error
    assert table(db, "admin_users") == [] and table(db, "audit_log") == []


def test_password_of_exactly_12_is_accepted(users):
    assert users.create("ana", "x" * 12, actor="cli").username == "ana"


@pytest.mark.parametrize("name", ["", "a", "-ana", "ana maría", "ana/../x", "a" * 65])
def test_invalid_username_is_rejected(users, db, name):
    with pytest.raises(au.AdminUserError):
        users.create(name, PASSWORD, actor="cli")
    assert table(db, "admin_users") == []


def test_duplicate_username_is_a_conflict(users):
    users.create("ana", PASSWORD, actor="cli")
    with pytest.raises(au.AdminConflictError):
        users.create("ANA", OTHER, actor="cli")


# ------------------------------------------------------------ login and lockout


def test_four_failures_do_not_lock_and_success_resets(users):
    users.create("ana", PASSWORD, actor="cli")
    for _ in range(4):
        assert users.authenticate("ana", "incorrecta-123") is None
    assert users.authenticate("ana", PASSWORD).username == "ana"
    assert users.get("ana").failed_attempts == 0
    # the counter started again: four more failures still do not lock
    for _ in range(4):
        users.authenticate("ana", "incorrecta-123")
    assert users.authenticate("ana", PASSWORD) is not None


def test_fifth_failure_locks_for_15_minutes(users, clock):
    users.create("ana", PASSWORD, actor="cli")
    for _ in range(5):
        assert users.authenticate("ana", "incorrecta-123") is None
    assert users.authenticate("ana", PASSWORD) is None
    clock.now += 15 * 60 - 1
    assert users.authenticate("ana", PASSWORD) is None
    clock.now += 1
    user = users.authenticate("ana", PASSWORD)
    assert user is not None and user.last_login_at is not None


def test_failures_while_locked_do_not_extend_the_lock(users, clock):
    users.create("ana", PASSWORD, actor="cli")
    for _ in range(5):
        users.authenticate("ana", "incorrecta-123")
    clock.now += 600
    for _ in range(10):
        users.authenticate("ana", "incorrecta-123")
    clock.now += 300
    assert users.authenticate("ana", PASSWORD) is not None


@pytest.mark.parametrize("case", ["unknown", "wrong", "locked", "disabled", "bad-name"])
def test_every_failure_hashes_once_and_returns_none(users, monkeypatch, case):
    users.create("ana", PASSWORD, actor="cli")
    users.create("bob", PASSWORD, actor="cli")
    if case == "locked":
        for _ in range(5):
            users.authenticate("ana", "incorrecta-123")
    if case == "disabled":
        users.set_disabled("ana", True, actor="cli")
    calls = []
    real = au.verify_password
    monkeypatch.setattr(au, "verify_password", lambda pw, h: calls.append(1) or real(pw, h))
    username = {"unknown": "nadie", "bad-name": "../x"}.get(case, "ana")
    password = "incorrecta-123" if case == "wrong" else PASSWORD
    assert users.authenticate(username, password) is None
    assert len(calls) == 1  # timing equalised: one scrypt per attempt


# ------------------------------------------------------------ disable / enable


def test_last_enabled_admin_cannot_be_disabled(users, db):
    users.create("ana", PASSWORD, actor="cli")
    before = table(db, "audit_log")
    with pytest.raises(au.AdminConflictError) as exc:
        users.set_disabled("ana", True, actor="cli")
    assert "último" in str(exc.value)
    assert not users.get("ana").disabled and table(db, "audit_log") == before


def test_self_disable_is_refused(users):
    users.create("ana", PASSWORD, actor="cli")
    users.create("bob", PASSWORD, actor="cli")
    with pytest.raises(au.AdminConflictError):
        users.set_disabled("ana", True, actor="ana", acting_username="ana")
    users.set_disabled("bob", True, actor="ana", acting_username="ana")
    assert users.get("bob").disabled


def test_disabling_kills_sessions(users):
    users.create("ana", PASSWORD, actor="cli")
    bob = users.create("bob", PASSWORD, actor="cli")
    token, _ = users.create_session(bob)
    users.set_disabled("bob", True, actor="ana")
    assert users.session_for_token(token) is None


# ------------------------------------------------------------ sessions


def test_session_stores_only_a_hash(users, db):
    token, session = users.create_session(users.create("ana", PASSWORD, actor="cli"))
    assert len(token) >= 43
    stored = table(db, "admin_sessions")[0]
    assert token not in repr(stored)
    assert stored[0] == au.token_hash(token) and len(stored[0]) == 64
    assert session.csrf_token and session.username == "ana"


def test_session_idle_timeout_is_8_hours(users, clock):
    token, _ = users.create_session(users.create("ana", PASSWORD, actor="cli"))
    clock.now += 8 * 3600 - 1
    assert users.session_for_token(token) is not None  # touches last_seen_at
    clock.now += 8 * 3600 - 1
    assert users.session_for_token(token) is not None
    clock.now += 8 * 3600
    assert users.session_for_token(token) is None
    clock.now -= 8 * 3600  # a deleted session never comes back
    assert users.session_for_token(token) is None


def test_session_absolute_timeout_is_24_hours(users, clock):
    token, _ = users.create_session(users.create("ana", PASSWORD, actor="cli"))
    for _ in range(3):
        clock.now += 7 * 3600
        assert users.session_for_token(token) is not None
    clock.now += 3 * 3600 - 1
    assert users.session_for_token(token) is not None
    clock.now += 1
    assert users.session_for_token(token) is None


@pytest.mark.parametrize("token", ["", "x", "a" * 500, None])
def test_unknown_tokens_are_rejected(users, token):
    assert users.session_for_token(token) is None


def test_password_change_keeps_only_the_current_session(users):
    ana = users.create("ana", PASSWORD, actor="cli")
    t1, s1 = users.create_session(ana)
    t2, _ = users.create_session(ana)
    assert users.change_password("ana", "mala-contraseña", OTHER, keep_token_hash=s1.token_hash) is False
    assert users.session_for_token(t2) is not None
    assert users.change_password("ana", PASSWORD, OTHER, keep_token_hash=s1.token_hash) is True
    assert users.session_for_token(t1) is not None
    assert users.session_for_token(t2) is None
    assert users.authenticate("ana", OTHER) is not None


def test_delete_session(users):
    token, session = users.create_session(users.create("ana", PASSWORD, actor="cli"))
    users.delete_session(session.token_hash)
    assert users.session_for_token(token) is None


# ------------------------------------------------------------ migration v2 -> v3


def test_v2_database_migrates_to_v3_keeping_data(tmp_path):
    path = tmp_path / "settings.db"
    with sqlite3.connect(path) as conn:
        for statement in ss._SCHEMA + ss._MIGRATIONS[2]:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_version (version) VALUES (2)")
        conn.execute("INSERT INTO settings VALUES ('global', 'site.tone', '\"usted\"', 'x', 'a')")
        conn.execute("INSERT INTO sites VALUES ('museo', 'Museo', 'pk_" + "a" * 32 + "', '[]', 1, 'x')")
        conn.execute("INSERT INTO audit_log (actor) VALUES ('antes')")
    for _ in range(2):  # idempotent
        store = ss.SettingsStore(str(path))
    assert ss.SCHEMA_VERSION == 3
    assert table(str(path), "schema_version") == [(3,)]
    assert store.get("site.tone") == "usted"
    assert len(table(str(path), "sites")) == 1 and len(table(str(path), "audit_log")) == 1
    with sqlite3.connect(path) as conn:
        user_cols = [r[1] for r in conn.execute("PRAGMA table_info(admin_users)")]
        session_cols = [r[1] for r in conn.execute("PRAGMA table_info(admin_sessions)")]
    assert user_cols == ["id", "username", "password_hash", "created_at", "last_login_at",
                         "disabled", "failed_attempts", "locked_until"]
    assert session_cols == ["token_hash", "user_id", "created_at", "last_seen_at",
                            "expires_at", "csrf_token"]


# ------------------------------------------------------------ CLI


def run_cli(db, *argv, stdin="", getpass=None):
    out, err = io.StringIO(), io.StringIO()
    code = au.main(
        list(argv), environ={"SETTINGS_DB_PATH": db}, stdin=io.StringIO(stdin),
        stdout=out, stderr=err, getpass=getpass or (lambda prompt="": pytest.fail("getpass")),
    )
    return code, out.getvalue(), err.getvalue()


def test_cli_create_with_password_stdin(db):
    code, out, err = run_cli(db, "create", "ana", "--password-stdin", stdin=PASSWORD + "\n")
    assert (code, err) == (0, "")
    assert out == "Administrador creado: ana\n"
    assert au.AdminUsers(ss.SettingsStore(db)).authenticate("ana", PASSWORD) is not None


def test_cli_password_stdin_is_utf8_and_crlf_safe(db):
    # A Windows pipe: text layer in the ANSI code page, UTF-8 bytes, CRLF.
    stdin = io.TextIOWrapper(io.BytesIO((PASSWORD + "\r\n").encode("utf-8")), encoding="cp1252")
    code = au.main(["create", "ana", "--password-stdin"], environ={"SETTINGS_DB_PATH": db},
                   stdin=stdin, stdout=io.StringIO(), stderr=io.StringIO())
    assert code == 0
    assert au.AdminUsers(ss.SettingsStore(db)).authenticate("ana", PASSWORD) is not None


def test_cli_create_asks_twice_with_getpass(db):
    answers = iter([PASSWORD, PASSWORD])
    code, out, _ = run_cli(db, "create", "ana", getpass=lambda prompt="": next(answers))
    assert code == 0 and "ana" in out


def test_cli_getpass_mismatch_stores_nothing(db):
    answers = iter([PASSWORD, OTHER])
    code, _, err = run_cli(db, "create", "ana", getpass=lambda prompt="": next(answers))
    assert code == 1 and err == "Error: las contraseñas no coinciden.\n"
    assert table(db, "admin_users") == []


@pytest.mark.parametrize("argv", [
    ("create", "ana", "--password", PASSWORD),
    ("create", "ana", f"--password={PASSWORD}"),
    ("create", "ana", PASSWORD),
    ("create", "ana", "--password-stdin", PASSWORD),
    ("reset-password", "ana", PASSWORD),
    ("create", "ana", "--pass", PASSWORD),
])
def test_cli_never_accepts_a_password_in_argv(db, argv):
    code, out, err = run_cli(db, *argv, stdin=OTHER + "\n")
    assert code == 2
    assert PASSWORD not in out + err
    assert "--password-stdin" in err
    ss.SettingsStore(db)
    assert table(db, "admin_users") == []


def test_cli_short_password_is_refused(db):
    code, _, err = run_cli(db, "create", "ana", "--password-stdin", stdin="corta\n")
    assert code == 1 and err == "Error: La contraseña debe tener al menos 12 caracteres.\n"


def test_cli_list_disable_enable_reset(db, clock):
    run_cli(db, "create", "ana", "--password-stdin", stdin=PASSWORD)
    run_cli(db, "create", "bob", "--password-stdin", stdin=PASSWORD)
    users = au.AdminUsers(ss.SettingsStore(db))
    for _ in range(5):
        users.authenticate("bob", "incorrecta-123")
    token, _ = users.create_session(users.get("ana"))

    code, out, _ = run_cli(db, "list")
    assert code == 0
    assert out.splitlines()[0].startswith("ana [activo]")
    assert "bob [bloqueado]" in out

    assert run_cli(db, "disable", "bob")[:2] == (0, "Administrador bob desactivado.\n")
    code, _, err = run_cli(db, "disable", "ana")
    assert code == 1 and "último" in err
    assert run_cli(db, "enable", "bob")[:2] == (0, "Administrador bob activado.\n")

    code, out, _ = run_cli(db, "reset-password", "ana", "--password-stdin", stdin=OTHER)
    assert code == 0 and out.startswith("Contraseña cambiada para ana.")
    assert users.session_for_token(token) is None  # every session closed
    code, _, _ = run_cli(db, "reset-password", "bob", "--password-stdin", stdin=OTHER)
    assert users.authenticate("bob", OTHER) is not None  # lock cleared

    code, _, err = run_cli(db, "disable", "nadie")
    assert code == 1 and err == "Error: No existe el administrador 'nadie'.\n"


def test_cli_list_empty(db):
    assert run_cli(db, "list")[:2] == (0, "No hay administradores. Crea el primero con: "
                                         "python -m backend.admin_users create <usuario>\n")


def test_cli_usage_error_is_exit_2(db):
    assert run_cli(db)[0] == 2
    assert run_cli(db, "borrar", "ana")[0] == 2
