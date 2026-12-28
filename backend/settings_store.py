"""Persistent, audited store for admin-managed settings (SQLite, stdlib only).

Settings live in ``SETTINGS_DB_PATH`` (default ``/app/data/settings.db``) so
they survive restarts.  Every value belongs to a *scope*: ``global`` today;
``site:<id>`` is reserved for per-site overrides.

Only keys in :data:`REGISTRY` are accepted.  Each key has a validator that
normalises the value (or rejects it) and a ``hot`` flag: ``True`` means the
setting applies without a restart.  A rejected write changes nothing.

Every change writes the new value and one ``audit_log`` row in the same
transaction; setting an identical value is a no-op and writes no audit row.

Callers read :meth:`SettingsStore.effective`: the stored value, or ``None`` so
they fall back to the environment.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass
import datetime as _dt
import json
import logging
import os
import re
import sqlite3
import threading
from typing import Any

_LOG = logging.getLogger(__name__)

DEFAULT_DB_PATH = "/app/data/settings.db"
SCHEMA_VERSION = 1
GLOBAL_SCOPE = "global"
_SCOPE_RE = re.compile(r"global|site:[A-Za-z0-9_-]{1,64}")


class SettingsError(ValueError):
    """A write or read the store refuses (unknown key, invalid value or scope)."""


class UnknownSettingError(SettingsError):
    pass


class InvalidSettingError(SettingsError):
    pass


class SettingsUnavailableError(RuntimeError):
    """The database cannot be opened or initialised."""


# ================== Registry ==================


@dataclass(frozen=True)
class SettingSpec:
    key: str
    validate: Callable[[Any], Any]
    hot: bool
    description: str = ""


REGISTRY: dict[str, SettingSpec] = {}


def register(key: str, validate: Callable[[Any], Any], *, hot: bool, description: str = "") -> None:
    REGISTRY[key] = SettingSpec(key, validate, hot, description)


def _one_of(*choices: str) -> Callable[[Any], str]:
    def validate(value: Any) -> str:
        if not isinstance(value, str) or value.strip().lower() not in choices:
            raise ValueError(f"debe ser uno de {', '.join(choices)}, no {value!r}")
        return value.strip().lower()

    return validate


def _boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"debe ser true o false, no {value!r}")
    return value


register(
    "web_search.mode", _one_of("off", "fallback", "always"), hot=True,
    description="Búsqueda en internet: off, fallback o always (WEB_SEARCH_MODE).",
)
register(
    "web_search.shadow", _boolean, hot=True,
    description="Modo sombra de la búsqueda en internet (WEB_SEARCH_GATE_SHADOW).",
)


def _spec(key: str) -> SettingSpec:
    spec = REGISTRY.get(key)
    if spec is None:
        raise UnknownSettingError(f"Ajuste desconocido: {key!r}")
    return spec


def _check_scope(scope: str) -> str:
    if not isinstance(scope, str) or not _SCOPE_RE.fullmatch(scope):
        raise InvalidSettingError(f"Ámbito inválido: {scope!r} (usa global o site:<id>)")
    return scope


def normalise(key: str, value: Any) -> Any:
    """Return the validated, normalised value or raise :class:`SettingsError`."""
    spec = _spec(key)
    try:
        return spec.validate(value)
    except SettingsError:
        raise
    except (TypeError, ValueError) as exc:
        raise InvalidSettingError(f"Valor inválido para {key}: {exc}") from None


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


# ================== Store ==================


_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)",
    """CREATE TABLE IF NOT EXISTS settings (
        scope TEXT NOT NULL,
        key TEXT NOT NULL,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_by TEXT NOT NULL,
        PRIMARY KEY (scope, key)
    )""",
    """CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY,
        at TEXT,
        actor TEXT,
        scope TEXT,
        key TEXT,
        old_value_json TEXT,
        new_value_json TEXT
    )""",
)


class SettingsStore:
    """Thread-safe: one connection per call, writes serialised by a lock and
    ``BEGIN IMMEDIATE`` (which also guards against other processes)."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.Lock()
        try:
            parent = os.path.dirname(os.path.abspath(path))
            os.makedirs(parent, exist_ok=True)
            with self._lock, closing(self._connect()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    for statement in _SCHEMA:
                        conn.execute(statement)
                    row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
                    if row[0] is None:
                        conn.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))
                    elif row[0] > SCHEMA_VERSION:
                        raise SettingsUnavailableError(
                            f"{path}: esquema v{row[0]} más nuevo que el soportado (v{SCHEMA_VERSION})"
                        )
                    conn.execute("COMMIT")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
        except SettingsUnavailableError:
            raise
        except (OSError, sqlite3.Error) as exc:
            raise SettingsUnavailableError(f"No se puede abrir {path}: {exc}") from exc

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def get(self, key: str, scope: str = GLOBAL_SCOPE) -> Any:
        """Stored value for ``key`` in ``scope``, or ``None`` when unset."""
        _spec(key)
        _check_scope(scope)
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT value_json FROM settings WHERE scope = ? AND key = ?", (scope, key)
            ).fetchone()
        return None if row is None else json.loads(row[0])

    def set(self, key: str, value: Any, actor: str, scope: str = GLOBAL_SCOPE) -> bool:
        """Store ``value`` and audit it.  Returns ``False`` for a no-op."""
        new = normalise(key, value)
        _check_scope(scope)
        if not isinstance(actor, str) or not actor.strip():
            raise InvalidSettingError("actor es obligatorio")
        new_json = _dump(new)
        now = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT value_json FROM settings WHERE scope = ? AND key = ?", (scope, key)
                ).fetchone()
                old_json = None if row is None else row[0]
                if old_json == new_json:
                    conn.execute("ROLLBACK")
                    return False
                conn.execute(
                    "INSERT INTO settings (scope, key, value_json, updated_at, updated_by) "
                    "VALUES (?, ?, ?, ?, ?) ON CONFLICT (scope, key) DO UPDATE SET "
                    "value_json = excluded.value_json, updated_at = excluded.updated_at, "
                    "updated_by = excluded.updated_by",
                    (scope, key, new_json, now, actor),
                )
                conn.execute(
                    "INSERT INTO audit_log (at, actor, scope, key, old_value_json, new_value_json) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (now, actor, scope, key, old_json, new_json),
                )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return True

    def effective(self, key: str) -> Any:
        """Global stored value, or ``None`` so the caller falls back to env.

        A stored value that is not valid JSON or no longer validates is
        ignored (``None``), so a hand-edited row never blocks startup.
        """
        try:
            value = self.get(key)
        except ValueError:
            _LOG.warning("[settings] valor ilegible para %s; se usa el entorno", key)
            return None
        if value is None:
            return None
        try:
            return normalise(key, value)
        except SettingsError:
            _LOG.warning("[settings] valor no válido para %s; se usa el entorno", key)
            return None

    def list_audit(self, limit: int = 50) -> list[dict[str, Any]]:
        """Most recent audit rows first."""
        limit = max(0, int(limit))
        with closing(self._connect()) as conn:
            found = conn.execute(
                "SELECT id, at, actor, scope, key, old_value_json, new_value_json "
                "FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "at": row[1],
                "actor": row[2],
                "scope": row[3],
                "key": row[4],
                "old_value": None if row[5] is None else json.loads(row[5]),
                "new_value": None if row[6] is None else json.loads(row[6]),
            }
            for row in found
        ]


def settings_db_path(environ: Mapping[str, str]) -> str:
    value = (environ.get("SETTINGS_DB_PATH") or "").strip()
    return value or DEFAULT_DB_PATH


def open_store(environ: Mapping[str, str], logger) -> SettingsStore | None:
    """Open the store, or log a warning and return ``None`` (fail safe)."""
    path = settings_db_path(environ)
    try:
        return SettingsStore(path)
    except SettingsUnavailableError as exc:
        logger.warning(
            "[settings] base de ajustes no disponible (%s); se usan las variables de entorno "
            "y los cambios no se guardarán",
            exc,
        )
        return None
