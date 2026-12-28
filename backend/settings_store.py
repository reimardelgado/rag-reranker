"""Persistent, audited store for admin-managed settings (SQLite, stdlib only).

Settings live in ``SETTINGS_DB_PATH`` (default ``/app/data/settings.db``) so
they survive restarts.  Every value belongs to a *scope*: ``global`` or
``site:<id>`` (per-site overrides, see :meth:`SettingsStore.effective_site_config`).

The same database holds the ``sites`` table (:mod:`sites`) and, from v3,
the ``admin_users`` and ``admin_sessions`` tables (:mod:`admin_users`).  Schema changes
are additive migrations keyed by version (:data:`_MIGRATIONS`); opening a
database applies the missing ones idempotently.

Only keys in :data:`REGISTRY` are accepted.  Each key has a validator that
normalises the value (or rejects it) and a ``hot`` flag: ``True`` means the
setting applies without a restart.  A rejected write changes nothing.

Every change writes the new value and one ``audit_log`` row in the same
transaction; setting an identical value is a no-op and writes no audit row.

Callers read :meth:`SettingsStore.effective`: the stored value, or ``None`` so
they fall back to the environment.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
import copy
from dataclasses import dataclass
import datetime as _dt
import json
import logging
import math
import os
import re
import sqlite3
import threading
from typing import Any
from urllib.parse import urlsplit

_LOG = logging.getLogger(__name__)

DEFAULT_DB_PATH = "/app/data/settings.db"
SCHEMA_VERSION = 3
GLOBAL_SCOPE = "global"
_SITE_ID_PATTERN = r"[A-Za-z0-9_-]{1,64}"
_SCOPE_RE = re.compile(r"global|site:" + _SITE_ID_PATTERN)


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


# ---- per-site keys (scope site:<id> overrides global, which overrides SITE_DEFAULTS) ----


def _text(min_len: int, max_len: int) -> Callable[[Any], str]:
    def validate(value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError(f"debe ser texto, no {value!r}")
        value = value.strip()
        if not min_len <= len(value) <= max_len:
            raise ValueError(f"debe tener entre {min_len} y {max_len} caracteres")
        return value

    return validate


def _suggestions(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("debe ser una lista de textos")
    if len(value) > 4:
        raise ValueError("admite como máximo 4 sugerencias")
    item = _text(1, 120)
    return [item(entry) for entry in value]


_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
THEME_PRESETS = ("ceramica", "cuaderno", "habitual")
COLOR_KEYS = (
    "primary", "on_primary", "header_bg", "header_text", "background",
    "surface", "text", "user_bubble", "user_text",
)
# Default palette of each preset, taken from the approved mocks:
# ceramica = .impeccable/mocks/decision/model-pick.html ("Cerámica íbera"),
# cuaderno = assigned.html ("Cuaderno de excavación"), habitual = canon.html
# ("Lo habitual").  Every pair in CONTRAST_PAIRS passes WCAG AA here.
PRESET_COLORS: dict[str, dict[str, str]] = {
    "ceramica": {
        "primary": "#6b2a1e", "on_primary": "#f2e6d6",
        "header_bg": "#d9b48f", "header_text": "#1e1712",
        "background": "#f2e6d6", "surface": "#e7ccae", "text": "#1e1712",
        "user_bubble": "#6b2a1e", "user_text": "#f2e6d6",
    },
    "cuaderno": {
        "primary": "#ff4f8b", "on_primary": "#1e1712",
        "header_bg": "#3b2a1e", "header_text": "#e6e0d3",
        "background": "#e6e0d3", "surface": "#efeadf", "text": "#1e1712",
        "user_bubble": "#3b2a1e", "user_text": "#e6e0d3",
    },
    "habitual": {
        "primary": "#2563eb", "on_primary": "#ffffff",
        "header_bg": "#2563eb", "header_text": "#ffffff",
        "background": "#ffffff", "surface": "#f3f4f6", "text": "#111827",
        "user_bubble": "#2563eb", "user_text": "#ffffff",
    },
}
# (foreground, background) pairs that must reach WCAG AA for normal text.
CONTRAST_PAIRS = (
    ("on_primary", "primary"),
    ("header_text", "header_bg"),
    ("text", "background"),
    ("text", "surface"),
    ("user_text", "user_bubble"),
)
MIN_CONTRAST = 4.5
_THEME_DEFAULTS = {
    "preset": "ceramica",
    "colors": {},
    "logo_url": "",
    "position": "bottom-right",
}


def _relative_luminance(color: str) -> float:
    channels = []
    for start in (1, 3, 5):
        c = int(color[start:start + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(first: str, second: str) -> float:
    """WCAG 2.x contrast ratio of two ``#rrggbb`` colours (1.0 to 21.0)."""
    high, low = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def resolved_colors(theme: Mapping[str, Any]) -> dict[str, str]:
    """The full palette: the preset's defaults with the theme's overrides."""
    return {**PRESET_COLORS[theme["preset"]], **theme.get("colors", {})}


def _same_color(first: Any, second: Any) -> bool:
    """Case-insensitive equality of two colour values."""
    if isinstance(first, str) and isinstance(second, str):
        return first.strip().lower() == second.strip().lower()
    return first == second


def _colors(value: Any, preset: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError("colors debe ser un objeto")
    unknown = set(value) - set(COLOR_KEYS)
    if unknown:
        raise ValueError(f"colores desconocidos: {', '.join(sorted(map(str, unknown)))}")
    given: dict[str, str] = {}
    for key in COLOR_KEYS:
        if key not in value:
            continue
        color = value[key]
        if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color.strip()):
            raise ValueError(f"colors.{key} debe ser un color #RRGGBB, no {color!r}")
        given[key] = color.strip().lower()
    palette = {**PRESET_COLORS[preset], **given}
    for foreground, background in CONTRAST_PAIRS:
        if foreground not in given and background not in given:
            continue  # both from the preset, which already passes
        ratio = contrast_ratio(palette[foreground], palette[background])
        if ratio < MIN_CONTRAST:
            shown = math.floor(ratio * 100) / 100  # never round a failure up to 4.50
            raise ValueError(
                f"el par {foreground}/{background} ({palette[foreground]} sobre "
                f"{palette[background]}) tiene un contraste de {shown:.2f}:1 y WCAG AA "
                f"exige al menos {MIN_CONTRAST}:1"
            )
    return given


def _https_url(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("logo_url debe ser texto")
    value = value.strip()
    if value == "":
        return ""
    parts = urlsplit(value)
    if (
        len(value) > 500
        or parts.scheme != "https"
        or not parts.hostname
        or any(ch.isspace() or ord(ch) < 0x20 for ch in value)
    ):
        raise ValueError("logo_url debe ser una URL https:// o estar vacío")
    return value


def _theme(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError("debe ser un objeto con preset, colors, logo_url y position")
    unknown = set(value) - set(_THEME_DEFAULTS) - {"primary"}
    if unknown:
        raise ValueError(f"campos desconocidos: {', '.join(sorted(map(str, unknown)))}")
    merged = {**_THEME_DEFAULTS, **value}
    preset = _one_of(*THEME_PRESETS)(merged["preset"])
    colors = merged["colors"]
    if "primary" in value:
        # Legacy alias: top-level primary is colors.primary.
        if not isinstance(colors, dict):
            raise ValueError("colors debe ser un objeto")
        if "primary" in colors and not _same_color(colors["primary"], value["primary"]):
            raise ValueError("primary y colors.primary no coinciden; usa solo colors.primary")
        colors = {**colors, "primary": value["primary"]}
    return {
        "preset": preset,
        "colors": _colors(colors, preset),
        "logo_url": _https_url(merged["logo_url"]),
        "position": _one_of("bottom-right", "bottom-left")(merged["position"]),
    }


def _int_range(low: int, high: int) -> Callable[[Any], int]:
    def validate(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"debe ser un entero entre {low} y {high}, no {value!r}")
        return value

    return validate


register("site.display_name", _text(1, 60), hot=True,
         description="Nombre visible del asistente (1-60 caracteres).")
register("site.greeting", _text(0, 300), hot=True,
         description="Saludo inicial (hasta 300 caracteres).")
register("site.suggestions", _suggestions, hot=True,
         description="Hasta 4 preguntas sugeridas de hasta 120 caracteres.")
register("site.tone", _one_of("tu", "usted"), hot=True,
         description="Tratamiento: tu (cercano) o usted (formal).")
register("site.theme", _theme, hot=True,
         description="Apariencia: preset (ceramica, cuaderno o habitual), colors (#RRGGBB, "
                     "contraste AA), logo_url (https o vacío), position.")
register("chat.sources_display", _one_of("hidden", "list", "collapsed"), hot=True,
         description="Fuentes en las respuestas del widget: hidden, list o collapsed.")
register("web_search.enabled", _boolean, hot=True,
         description="Búsqueda en internet en el widget; solo restringe el modo global.")
register("rate_limit.per_minute", _int_range(1, 120), hot=True,
         description="Solicitudes por minuto por sitio e IP (1-120).")

SITE_DEFAULTS: dict[str, Any] = {
    "site.display_name": "Asistente Íbero UJA",
    "site.greeting": "¡Hola! Soy el Asistente Íbero UJA. Pregúntame sobre arqueología íbera.",
    "site.suggestions": [],
    "site.tone": "tu",
    "site.theme": dict(_THEME_DEFAULTS),
    "chat.sources_display": "collapsed",
    "web_search.enabled": True,
    "rate_limit.per_minute": 20,
}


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


def validate_changes(
    changes: Any, *, allowed: Any = None
) -> dict[str, Any]:
    """Validate a ``{key: value}`` batch before any write.

    Returns the normalised values; ``None`` stays ``None`` (it means "remove
    the stored value").  ``allowed`` restricts the keys (for example
    :data:`SITE_DEFAULTS` for a site scope).  The first problem raises
    :class:`SettingsError` with the registry's Spanish message.
    """
    if not isinstance(changes, Mapping):
        raise InvalidSettingError("Los ajustes deben ser un objeto {clave: valor}.")
    normalised: dict[str, Any] = {}
    for key, value in changes.items():
        _spec(key)
        if allowed is not None and key not in allowed:
            raise InvalidSettingError(f"El ajuste {key} no se puede cambiar en este ámbito.")
        normalised[key] = None if value is None else normalise(key, value)
    return normalised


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

# Additive migrations: version -> statements.  Every statement is idempotent,
# so a half-applied migration is simply applied again.
_MIGRATIONS: dict[int, tuple[str, ...]] = {
    2: (
        """CREATE TABLE IF NOT EXISTS sites (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            public_key TEXT NOT NULL UNIQUE,
            allowed_origins TEXT NOT NULL DEFAULT '[]',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )""",
    ),
    # Local admin users and their sessions (admin_users.py).  Times used for
    # comparisons (lock, session expiry) are epoch seconds; the rest is ISO.
    3: (
        """CREATE TABLE IF NOT EXISTS admin_users (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_login_at TEXT,
            disabled INTEGER NOT NULL DEFAULT 0,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until REAL
        )""",
        """CREATE TABLE IF NOT EXISTS admin_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at REAL NOT NULL,
            last_seen_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            csrf_token TEXT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS admin_sessions_user ON admin_sessions (user_id)",
    ),
}


def utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def insert_audit(
    conn: sqlite3.Connection, *, at: str, actor: str, scope: str, key: str,
    old_json: str | None, new_json: str | None,
) -> None:
    """Write one ``audit_log`` row inside the caller's transaction."""
    conn.execute(
        "INSERT INTO audit_log (at, actor, scope, key, old_value_json, new_value_json) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (at, actor, scope, key, old_json, new_json),
    )


def _write_setting(
    conn: sqlite3.Connection, *, scope: str, key: str, new_json: str | None, actor: str, at: str
) -> bool:
    """Upsert (or delete, with ``new_json=None``) one value and audit it,
    inside the caller's transaction.  Returns ``False`` for a no-op."""
    row = conn.execute(
        "SELECT value_json FROM settings WHERE scope = ? AND key = ?", (scope, key)
    ).fetchone()
    old_json = None if row is None else row[0]
    if old_json == new_json:
        return False
    if new_json is None:
        conn.execute("DELETE FROM settings WHERE scope = ? AND key = ?", (scope, key))
    else:
        conn.execute(
            "INSERT INTO settings (scope, key, value_json, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (scope, key) DO UPDATE SET "
            "value_json = excluded.value_json, updated_at = excluded.updated_at, "
            "updated_by = excluded.updated_by",
            (scope, key, new_json, at, actor),
        )
    insert_audit(conn, at=at, actor=actor, scope=scope, key=key, old_json=old_json, new_json=new_json)
    return True


def _check_actor(actor: Any) -> str:
    if not isinstance(actor, str) or not actor.strip():
        raise InvalidSettingError("actor es obligatorio")
    return actor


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
                    current = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
                    if current is not None and current > SCHEMA_VERSION:
                        raise SettingsUnavailableError(
                            f"{path}: esquema v{current} más nuevo que el soportado (v{SCHEMA_VERSION})"
                        )
                    for version in sorted(_MIGRATIONS):
                        if current is None or version > current:
                            for statement in _MIGRATIONS[version]:
                                conn.execute(statement)
                    if current is None:
                        conn.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))
                    elif current < SCHEMA_VERSION:
                        conn.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION,))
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

    @contextmanager
    def read_connection(self) -> Iterator[sqlite3.Connection]:
        """A short-lived connection for reads (other tables in this DB)."""
        with closing(self._connect()) as conn:
            yield conn

    @contextmanager
    def write_transaction(self) -> Iterator[sqlite3.Connection]:
        """Serialised ``BEGIN IMMEDIATE`` transaction: commit on success,
        roll back on any exception (so a rejected change writes nothing)."""
        with self._lock, closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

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
        _check_actor(actor)
        with self.write_transaction() as conn:
            return _write_setting(
                conn, scope=scope, key=key, new_json=_dump(new), actor=actor, at=utc_now()
            )

    def set_many(
        self, changes: Mapping[str, Any], *, actor: str, scope: str = GLOBAL_SCOPE,
        allowed: Any = None,
    ) -> list[str]:
        """Validate every change, then write them all in one transaction.

        All-or-nothing: one invalid key raises before anything is written.
        ``None`` removes the stored value.  Returns the keys that changed.
        """
        normalised = validate_changes(changes, allowed=allowed)
        _check_scope(scope)
        _check_actor(actor)
        with self.write_transaction() as conn:
            return self.apply_changes(conn, normalised, actor=actor, scope=scope)

    @staticmethod
    def apply_changes(
        conn: sqlite3.Connection, normalised: Mapping[str, Any], *, actor: str, scope: str
    ) -> list[str]:
        """Write already validated changes (:func:`validate_changes`) inside the
        caller's transaction, so other writes can share it."""
        _check_scope(scope)
        _check_actor(actor)
        at = utc_now()
        changed = []
        for key, value in normalised.items():
            new_json = None if value is None else _dump(value)
            if _write_setting(conn, scope=scope, key=key, new_json=new_json, actor=actor, at=at):
                changed.append(key)
        return changed

    def stored_values(self, scope: str = GLOBAL_SCOPE) -> dict[str, Any]:
        """Valid stored values of ``scope`` (unreadable or invalid rows are skipped)."""
        _check_scope(scope)
        with closing(self._connect()) as conn:
            found = conn.execute(
                "SELECT key, value_json FROM settings WHERE scope = ?", (scope,)
            ).fetchall()
        values: dict[str, Any] = {}
        for key, raw in found:
            if key not in REGISTRY:
                continue
            try:
                values[key] = normalise(key, json.loads(raw))
            except (ValueError, SettingsError):
                _LOG.warning("[settings] valor no válido para %s en %s; se ignora", key, scope)
        return values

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

    def effective_site_config(
        self, site_id: str, global_web_mode: str | None = None
    ) -> dict[str, Any]:
        """Merged per-site config: ``site:<id>`` > ``global`` > :data:`SITE_DEFAULTS`.

        Stored values that are unreadable or no longer validate are skipped
        (the next level applies), as in :meth:`effective`.
        ``web_search.enabled`` can only restrict: with ``global_web_mode``
        ``"off"`` it is always ``False``.
        """
        site_scope = _check_scope(f"site:{site_id}")
        with closing(self._connect()) as conn:
            found = conn.execute(
                "SELECT scope, key, value_json FROM settings WHERE scope IN (?, ?)",
                (GLOBAL_SCOPE, site_scope),
            ).fetchall()
        stored: dict[tuple[str, str], str] = {(row[0], row[1]): row[2] for row in found}
        config: dict[str, Any] = {}
        for key, default in SITE_DEFAULTS.items():
            value = copy.deepcopy(default)
            for scope in (site_scope, GLOBAL_SCOPE):
                raw = stored.get((scope, key))
                if raw is None:
                    continue
                try:
                    value = normalise(key, json.loads(raw))
                    break
                except (ValueError, SettingsError):
                    _LOG.warning("[settings] valor no válido para %s en %s; se ignora", key, scope)
            config[key] = value
        config["site.theme"]["colors"] = resolved_colors(config["site.theme"])
        if global_web_mode == "off":
            config["web_search.enabled"] = False
        return config

    def list_audit(
        self, limit: int = 50, *, offset: int = 0, scope: str | None = None
    ) -> list[dict[str, Any]]:
        """Most recent audit rows first; ``scope`` filters by exact scope."""
        limit = max(0, int(limit))
        offset = max(0, int(offset))
        where, params = ("", ()) if scope is None else ("WHERE scope = ? ", (scope,))
        with closing(self._connect()) as conn:
            found = conn.execute(
                "SELECT id, at, actor, scope, key, old_value_json, new_value_json "
                f"FROM audit_log {where}ORDER BY id DESC LIMIT ? OFFSET ?",
                (*params, limit, offset),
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
