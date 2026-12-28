"""Local admin users and their sessions for the admin panel (T6a, S7).

Users live in the settings database (``admin_users``, schema v3, see
:data:`settings_store._MIGRATIONS`), next to the settings and the sites.

* **Passwords**: stdlib ``hashlib.scrypt`` (n=2**14, r=8, p=1, 16-byte random
  salt, 32-byte key), stored as ``scrypt$n$r$p$<salt b64>$<hash b64>`` and
  compared in constant time.  At least 12 characters (at most 1024).
* **Lockout**: the 5th consecutive failure locks the account for 15 minutes.
  Failures while locked do not extend the lock.  An unknown user, a wrong
  password, a locked and a disabled account all return ``None`` after one
  scrypt computation (an unknown user hashes a dummy), so neither the answer
  nor the timing tells them apart.
* **Sessions** (``admin_sessions``): the cookie carries 32 random bytes; only
  their SHA-256 is stored.  Idle timeout 8 h, absolute 24 h.  Each session
  has its own CSRF token.  Changing a password closes the user's other
  sessions; disabling a user or resetting a password from the CLI closes
  all of them.

Operator CLI (the password is never read from argv)::

    python -m backend.admin_users create ana            # asks twice (getpass)
    echo "$PASS" | python -m backend.admin_users create ana --password-stdin
    python -m backend.admin_users list
    python -m backend.admin_users disable ana
    python -m backend.admin_users enable ana
    python -m backend.admin_users reset-password ana    # also clears the lock
"""

from __future__ import annotations

import argparse
import base64
import binascii
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import datetime as _dt
import getpass as _getpass
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import sys
import threading
import time
from typing import Any, TextIO

try:
    from backend import settings_store
except ImportError:  # Docker runs the backend modules as top-level imports.
    import settings_store

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
KEY_BYTES = 32
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024
MAX_FAILED_ATTEMPTS = 5
LOCK_SECONDS = 15 * 60
SESSION_IDLE_SECONDS = 8 * 3600
SESSION_ABSOLUTE_SECONDS = 24 * 3600
AUDIT_SCOPE = "admin"

_USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{1,63}")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{32,128}")


class AdminUserError(ValueError):
    """A change that is refused; the message is user-facing (Spanish)."""


class AdminUserNotFoundError(AdminUserError):
    pass


class AdminConflictError(AdminUserError):
    """Duplicate user, self-disable or disabling the last enabled admin."""


# ================== Passwords ==================


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=KEY_BYTES,
        maxmem=128 * r * n * 2,
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: Any) -> bool:
    """Constant-time check of ``password`` against a :func:`hash_password` string."""
    if not isinstance(stored, str) or not isinstance(password, str):
        return False
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.b64decode(parts[4], validate=True)
        expected = base64.b64decode(parts[5], validate=True)
    except (ValueError, binascii.Error):
        return False
    # Only the parameters this module writes: a tampered row cannot make
    # login arbitrarily expensive.
    if (n, r, p) != (SCRYPT_N, SCRYPT_R, SCRYPT_P) or not salt or len(expected) != KEY_BYTES:
        return False
    try:
        actual = _scrypt(password, salt, n, r, p)
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(actual, expected)


_dummy_hash: str | None = None
_dummy_lock = threading.Lock()


def _dummy() -> str:
    """A real hash of a random password, so unknown users cost one scrypt."""
    global _dummy_hash
    with _dummy_lock:
        if _dummy_hash is None:
            _dummy_hash = hash_password(secrets.token_urlsafe(16))
        return _dummy_hash


def validate_password(password: Any) -> str:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise AdminUserError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AdminUserError(f"La contraseña admite como máximo {MAX_PASSWORD_LENGTH} caracteres.")
    return password


def normalise_username(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    return value if _USERNAME_RE.fullmatch(value) else None


def validate_username(value: Any) -> str:
    username = normalise_username(value)
    if username is None:
        raise AdminUserError(
            "Nombre de usuario inválido: usa de 2 a 64 caracteres entre minúsculas, números, "
            "punto, guion y guion bajo, empezando por letra o número."
        )
    return username


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ================== Records ==================


@dataclass(frozen=True)
class AdminUser:
    id: int
    username: str
    created_at: str
    last_login_at: str | None
    disabled: bool
    failed_attempts: int
    locked_until: float | None

    def locked(self, now: float) -> bool:
        return self.locked_until is not None and now < self.locked_until

    def public(self, now: float) -> dict[str, Any]:
        """Safe view for the API (never the hash)."""
        return {
            "username": self.username,
            "created_at": self.created_at,
            "last_login_at": self.last_login_at,
            "disabled": self.disabled,
            "locked": self.locked(now),
        }


@dataclass(frozen=True)
class AdminSession:
    token_hash: str
    user_id: int
    username: str
    created_at: float
    last_seen_at: float
    expires_at: float
    csrf_token: str


_USER_COLUMNS = ("id, username, created_at, last_login_at, disabled, failed_attempts, "
                 "locked_until")


def _row_to_user(row: Sequence[Any]) -> AdminUser:
    return AdminUser(
        id=row[0], username=row[1], created_at=row[2], last_login_at=row[3],
        disabled=bool(row[4]), failed_attempts=int(row[5] or 0), locked_until=row[6],
    )


def _iso(epoch: float) -> str:
    return _dt.datetime.fromtimestamp(epoch, _dt.timezone.utc).isoformat(timespec="seconds")


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


# ================== Registry ==================


class AdminUsers:
    """Users and sessions over the settings DB; the clock is injectable."""

    def __init__(self, store: settings_store.SettingsStore,
                 clock: Callable[[], float] = time.time) -> None:
        self.store = store
        self.clock = clock

    # ---- reads ----
    def get(self, username: Any) -> AdminUser | None:
        name = normalise_username(username)
        if name is None:
            return None
        with self.store.read_connection() as conn:
            row = conn.execute(
                f"SELECT {_USER_COLUMNS} FROM admin_users WHERE username = ?", (name,)
            ).fetchone()
        return None if row is None else _row_to_user(row)

    def list(self) -> list[AdminUser]:
        with self.store.read_connection() as conn:
            rows = conn.execute(
                f"SELECT {_USER_COLUMNS} FROM admin_users ORDER BY username"
            ).fetchall()
        return [_row_to_user(row) for row in rows]

    def session_count(self) -> int:
        with self.store.read_connection() as conn:
            return conn.execute("SELECT COUNT(*) FROM admin_sessions").fetchone()[0]

    # ---- users ----
    def create(self, username: Any, password: Any, *, actor: str) -> AdminUser:
        name = validate_username(username)
        password = validate_password(password)
        password_hash = hash_password(password)
        created_at = _iso(self.clock())
        with self.store.write_transaction() as conn:
            if conn.execute("SELECT 1 FROM admin_users WHERE username = ?", (name,)).fetchone():
                raise AdminConflictError(f"Ya existe el administrador {name!r}.")
            conn.execute(
                "INSERT INTO admin_users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (name, password_hash, created_at),
            )
            settings_store.insert_audit(
                conn, at=settings_store.utc_now(), actor=actor, scope=AUDIT_SCOPE,
                key="admin.user.created", old_json=None,
                new_json=_dump({"username": name, "disabled": False}),
            )
            row = conn.execute(
                f"SELECT {_USER_COLUMNS} FROM admin_users WHERE username = ?", (name,)
            ).fetchone()
        return _row_to_user(row)

    def set_disabled(self, username: Any, disabled: bool, *, actor: str,
                     acting_username: str | None = None) -> AdminUser:
        if not isinstance(disabled, bool):
            raise AdminUserError("disabled debe ser true o false.")
        name = normalise_username(username)
        with self.store.write_transaction() as conn:
            row = None if name is None else conn.execute(
                f"SELECT {_USER_COLUMNS} FROM admin_users WHERE username = ?", (name,)
            ).fetchone()
            if row is None:
                raise AdminUserNotFoundError(f"No existe el administrador {username!r}.")
            user = _row_to_user(row)
            if user.disabled == disabled:
                return user
            if disabled:
                if acting_username is not None and acting_username == user.username:
                    raise AdminConflictError("No puedes desactivar tu propia cuenta.")
                enabled = conn.execute(
                    "SELECT COUNT(*) FROM admin_users WHERE disabled = 0"
                ).fetchone()[0]
                if enabled <= 1:
                    raise AdminConflictError(
                        "No se puede desactivar el último administrador activo."
                    )
                conn.execute("DELETE FROM admin_sessions WHERE user_id = ?", (user.id,))
            conn.execute("UPDATE admin_users SET disabled = ? WHERE id = ?", (int(disabled), user.id))
            settings_store.insert_audit(
                conn, at=settings_store.utc_now(), actor=actor, scope=f"{AUDIT_SCOPE}",
                key="admin.user.disabled", old_json=_dump(user.disabled), new_json=_dump(disabled),
            )
            row = conn.execute(f"SELECT {_USER_COLUMNS} FROM admin_users WHERE id = ?",
                               (user.id,)).fetchone()
        return _row_to_user(row)

    def set_password(self, username: Any, new_password: Any, *, actor: str,
                     keep_token_hash: str | None = None) -> None:
        """Replace the password, clear the lockout and close every session of
        the user except ``keep_token_hash``."""
        new_password = validate_password(new_password)
        password_hash = hash_password(new_password)
        name = normalise_username(username)
        with self.store.write_transaction() as conn:
            row = None if name is None else conn.execute(
                "SELECT id FROM admin_users WHERE username = ?", (name,)
            ).fetchone()
            if row is None:
                raise AdminUserNotFoundError(f"No existe el administrador {username!r}.")
            conn.execute(
                "UPDATE admin_users SET password_hash = ?, failed_attempts = 0, "
                "locked_until = NULL WHERE id = ?",
                (password_hash, row[0]),
            )
            conn.execute(
                "DELETE FROM admin_sessions WHERE user_id = ? AND token_hash IS NOT ?",
                (row[0], keep_token_hash),
            )
            settings_store.insert_audit(
                conn, at=settings_store.utc_now(), actor=actor, scope=AUDIT_SCOPE,
                key="admin.user.password", old_json=None,
                new_json=_dump({"username": name}),
            )

    def change_password(self, username: str, current: Any, new_password: Any, *,
                        keep_token_hash: str | None) -> bool:
        """Self-service change: ``False`` when ``current`` is wrong (nothing
        changes); raises :class:`AdminUserError` for an invalid new password."""
        validate_password(new_password)
        with self.store.read_connection() as conn:
            row = conn.execute(
                "SELECT password_hash FROM admin_users WHERE username = ?", (username,)
            ).fetchone()
        if row is None or not verify_password(current if isinstance(current, str) else "", row[0]):
            return False
        self.set_password(username, new_password, actor=username, keep_token_hash=keep_token_hash)
        return True

    # ---- login ----
    def authenticate(self, username: Any, password: Any) -> AdminUser | None:
        """The user on success; ``None`` for every kind of failure."""
        password = password if isinstance(password, str) else ""
        name = normalise_username(username)
        row = None
        if name is not None:
            with self.store.read_connection() as conn:
                row = conn.execute(
                    f"SELECT {_USER_COLUMNS}, password_hash FROM admin_users WHERE username = ?",
                    (name,),
                ).fetchone()
        if row is None:
            verify_password(password, _dummy())
            return None
        user = _row_to_user(row[:7])
        matches = verify_password(password, row[7])
        now = self.clock()
        if user.disabled or user.locked(now):
            return None
        with self.store.write_transaction() as conn:
            current = conn.execute(
                "SELECT failed_attempts, locked_until FROM admin_users WHERE id = ?", (user.id,)
            ).fetchone()
            if current is None:
                return None
            attempts, locked_until = int(current[0] or 0), current[1]
            if locked_until is not None and now < locked_until:
                return None  # locked by a concurrent attempt
            if not matches:
                attempts += 1
                if attempts >= MAX_FAILED_ATTEMPTS:
                    conn.execute(
                        "UPDATE admin_users SET failed_attempts = 0, locked_until = ? WHERE id = ?",
                        (now + LOCK_SECONDS, user.id),
                    )
                else:
                    conn.execute(
                        "UPDATE admin_users SET failed_attempts = ?, locked_until = NULL "
                        "WHERE id = ?",
                        (attempts, user.id),
                    )
                return None
            conn.execute(
                "UPDATE admin_users SET failed_attempts = 0, locked_until = NULL, "
                "last_login_at = ? WHERE id = ?",
                (_iso(now), user.id),
            )
            row = conn.execute(f"SELECT {_USER_COLUMNS} FROM admin_users WHERE id = ?",
                               (user.id,)).fetchone()
        return _row_to_user(row)

    # ---- sessions ----
    def create_session(self, user: AdminUser) -> tuple[str, AdminSession]:
        """A new session; returns the raw cookie token (shown once) and the record."""
        now = self.clock()
        token = secrets.token_urlsafe(32)
        session = AdminSession(
            token_hash=token_hash(token), user_id=user.id, username=user.username,
            created_at=now, last_seen_at=now, expires_at=now + SESSION_ABSOLUTE_SECONDS,
            csrf_token=secrets.token_urlsafe(32),
        )
        with self.store.write_transaction() as conn:
            conn.execute(
                "DELETE FROM admin_sessions WHERE expires_at <= ? OR last_seen_at <= ?",
                (now, now - SESSION_IDLE_SECONDS),
            )
            conn.execute(
                "INSERT INTO admin_sessions (token_hash, user_id, created_at, last_seen_at, "
                "expires_at, csrf_token) VALUES (?, ?, ?, ?, ?, ?)",
                (session.token_hash, session.user_id, session.created_at, session.last_seen_at,
                 session.expires_at, session.csrf_token),
            )
        return token, session

    def session_for_token(self, token: Any) -> AdminSession | None:
        """The live session of ``token`` (refreshing its idle timer), or ``None``.
        Expired sessions and sessions of disabled users are deleted."""
        if not isinstance(token, str) or not _TOKEN_RE.fullmatch(token):
            return None
        hashed = token_hash(token)
        now = self.clock()
        with self.store.write_transaction() as conn:
            row = conn.execute(
                "SELECT s.token_hash, s.user_id, u.username, s.created_at, s.last_seen_at, "
                "s.expires_at, s.csrf_token, u.disabled FROM admin_sessions s "
                "JOIN admin_users u ON u.id = s.user_id WHERE s.token_hash = ?",
                (hashed,),
            ).fetchone()
            if row is None:
                conn.execute("DELETE FROM admin_sessions WHERE token_hash = ?", (hashed,))
                return None
            expired = now >= row[5] or now >= row[4] + SESSION_IDLE_SECONDS
            if expired or row[7]:
                conn.execute("DELETE FROM admin_sessions WHERE token_hash = ?", (hashed,))
                return None
            conn.execute("UPDATE admin_sessions SET last_seen_at = ? WHERE token_hash = ?",
                         (now, hashed))
        return AdminSession(
            token_hash=row[0], user_id=row[1], username=row[2], created_at=row[3],
            last_seen_at=now, expires_at=row[5], csrf_token=row[6],
        )

    def delete_session(self, hashed: str) -> None:
        with self.store.write_transaction() as conn:
            conn.execute("DELETE FROM admin_sessions WHERE token_hash = ?", (hashed,))


# ================== CLI ==================

_ARGV_PASSWORD_HINT = (
    "la contraseña nunca se pasa como argumento: se pide por teclado o se lee de la entrada "
    "estándar con --password-stdin."
)


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """argparse that never echoes the offending arguments (they may be a
    password) and does not exit by itself."""

    def error(self, message: str) -> None:  # noqa: D401 - argparse hook
        raise _UsageError()


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -m backend.admin_users",
        description="Gestiona los administradores del panel (usuario y contraseña locales).",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="comando",
                                parser_class=_Parser)
    for name, text in (
        ("create", "Crea un administrador."),
        ("reset-password", "Cambia la contraseña, desbloquea y cierra todas sus sesiones."),
    ):
        command = sub.add_parser(name, help=text, allow_abbrev=False)
        command.add_argument("username", help="Nombre de usuario.")
        command.add_argument("--password-stdin", action="store_true",
                             help="Lee la contraseña de la entrada estándar (una línea).")
    sub.add_parser("list", help="Lista los administradores.", allow_abbrev=False)
    for name, text in (("disable", "Desactiva un administrador."),
                       ("enable", "Activa un administrador.")):
        sub.add_parser(name, help=text, allow_abbrev=False).add_argument("username")
    return parser


def _read_password(args, stdin: TextIO, ask: Callable[[str], str]) -> str:
    if args.password_stdin:
        # Bytes as UTF-8 when possible: on Windows a piped text stdin uses the
        # ANSI code page, and "ñ" would be stored differently from the browser's.
        buffer = getattr(stdin, "buffer", None)
        line = buffer.readline().decode("utf-8") if buffer is not None else stdin.readline()
        return line.rstrip("\r\n")
    first = ask("Contraseña: ")
    second = ask("Repite la contraseña: ")
    if first != second:
        raise AdminUserError("las contraseñas no coinciden.")
    return first


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    getpass: Callable[[str], str] | None = None,
) -> int:
    """Run the CLI; returns the exit code (0 ok, 1 refused, 2 usage error)."""
    import os

    out = stdout or sys.stdout
    err = stderr or sys.stderr
    source = stdin or sys.stdin
    ask = getpass or _getpass.getpass
    env = os.environ if environ is None else environ
    parser = _parser()
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    except _UsageError:
        print(parser.format_usage().rstrip(), file=err)
        print(f"Error: comando no válido; {_ARGV_PASSWORD_HINT}", file=err)
        return 2

    def fail(message: str) -> int:
        print(f"Error: {message}", file=err)
        return 1

    try:
        store = settings_store.SettingsStore(settings_store.settings_db_path(env))
    except settings_store.SettingsUnavailableError as exc:
        return fail(str(exc))
    users = AdminUsers(store)
    try:
        if args.command == "create":
            name = validate_username(args.username)
            password = _read_password(args, source, ask)
            user = users.create(name, password, actor="cli")
            print(f"Administrador creado: {user.username}", file=out)
        elif args.command == "reset-password":
            if users.get(args.username) is None:
                raise AdminUserNotFoundError(f"No existe el administrador {args.username!r}.")
            password = _read_password(args, source, ask)
            users.set_password(args.username, password, actor="cli")
            print(f"Contraseña cambiada para {normalise_username(args.username)}. "
                  "Se han cerrado todas sus sesiones y se ha quitado el bloqueo.", file=out)
        elif args.command == "list":
            found = users.list()
            if not found:
                print("No hay administradores. Crea el primero con: "
                      "python -m backend.admin_users create <usuario>", file=out)
            now = users.clock()
            for user in found:
                state = ("desactivado" if user.disabled
                         else "bloqueado" if user.locked(now) else "activo")
                last = user.last_login_at or "nunca"
                print(f"{user.username} [{state}] creado {user.created_at}, "
                      f"último acceso {last}", file=out)
        elif args.command in ("disable", "enable"):
            user = users.set_disabled(args.username, args.command == "disable", actor="cli")
            state = "desactivado" if user.disabled else "activado"
            print(f"Administrador {user.username} {state}.", file=out)
    except AdminUserError as exc:
        return fail(str(exc))
    except (EOFError, KeyboardInterrupt):
        return fail("operación cancelada.")
    except sqlite3.Error as exc:
        return fail(f"no se pudo acceder a la base de ajustes ({exc}).")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through subprocess
    sys.exit(main())
