"""Sites that embed the widget: slug id, public key and allowed origins.

Every site has a public key (``pk_...``) that identifies it in the widget
snippet; it is public by design and is never a secret.  ``allowed_origins``
lists the exact ``scheme://host[:port]`` origins whose pages may embed the
widget iframe (enforced with CSP ``frame-ancestors``).  A disabled site is
invisible to the public API.

The table lives in the settings database (:mod:`settings_store`), and every
change writes an ``audit_log`` row in the same transaction; a rejected
change writes nothing.

Operator CLI until the admin panel exists::

    python -m backend.sites create portal-a --name "Portal A" --origin https://portal-a.es
    python -m backend.sites list
    python -m backend.sites origins portal-a https://portal-a.es https://www.portal-a.es
    python -m backend.sites origins portal-a --clear
    python -m backend.sites disable portal-a
    python -m backend.sites enable portal-a
    python -m backend.sites rotate-key portal-a
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import sys
from typing import Any, TextIO
from urllib.parse import urlsplit

try:
    from backend import settings_store
except ImportError:  # Docker runs the backend modules as top-level imports.
    import settings_store

MAX_ORIGINS = 20
_SITE_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_PUBLIC_KEY_RE = re.compile(r"pk_[A-Za-z0-9_-]{32}")
_HOST_LABEL_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_DEFAULT_PORTS = {"http": 80, "https": 443}


class SiteError(ValueError):
    """A change the registry refuses; the message is user-facing (Spanish)."""


class SiteNotFoundError(SiteError):
    pass


class InvalidOriginError(SiteError):
    pass


@dataclass(frozen=True)
class Site:
    id: str
    name: str
    public_key: str
    allowed_origins: tuple[str, ...]
    enabled: bool
    created_at: str


# ================== Validation ==================


def validate_site_id(value: Any) -> str:
    if not isinstance(value, str) or not _SITE_ID_RE.fullmatch(value):
        raise SiteError(
            f"Id de sitio inválido: {value!r} (usa minúsculas, números y guiones; "
            "empieza por letra o número; máximo 63 caracteres)."
        )
    return value


def _validate_name(value: Any) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
        raise SiteError("El nombre debe tener entre 1 y 100 caracteres.")
    return value.strip()


def _validate_actor(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SiteError("Falta el autor del cambio (actor).")
    return value.strip()


def _valid_host(host: str) -> bool:
    if host.startswith("[") and host.endswith("]"):
        try:
            return ipaddress.ip_address(host[1:-1]).version == 6
        except ValueError:
            return False
    if len(host) > 253 or not host.isascii():
        return False
    return all(_HOST_LABEL_RE.fullmatch(label) for label in host.split("."))


def normalise_origin(value: Any) -> str:
    """``scheme://host[:port]`` in lower case, default port dropped.

    Rejects wildcards, paths (even a trailing ``/``), queries, fragments,
    credentials, non-ASCII hosts (use punycode) and anything that is not
    http(s).
    """
    error = InvalidOriginError(
        f"Origen inválido: {value!r} (usa esquema://host[:puerto], por ejemplo "
        "https://www.ejemplo.es, sin ruta ni barra final)"
    )
    if not isinstance(value, str) or not value or value != value.strip():
        raise error
    if any(ord(ch) < 0x21 or ord(ch) == 0x7F for ch in value):
        raise error
    match = re.fullmatch(r"([A-Za-z]+)://([^/?#@]+)", value)
    if not match:
        raise error
    scheme = match.group(1).lower()
    if scheme not in _DEFAULT_PORTS:
        raise error
    netloc = match.group(2).lower()
    try:
        parts = urlsplit(f"{scheme}://{netloc}")
        port = parts.port
    except ValueError:
        raise error from None
    host = netloc.rsplit(":", 1)[0] if port is not None or netloc.endswith(":") else netloc
    if netloc.endswith(":") or not host or not _valid_host(host):
        raise error
    if port is not None and not 1 <= port <= 65535:
        raise error
    if port is None or port == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def normalise_origins(values: Iterable[Any]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise InvalidOriginError("Los orígenes deben ser una lista.")
    result: list[str] = []
    for value in values:
        origin = normalise_origin(value)
        if origin not in result:
            result.append(origin)
    if len(result) > MAX_ORIGINS:
        raise InvalidOriginError(f"Se admiten como máximo {MAX_ORIGINS} orígenes por sitio.")
    return tuple(result)


def new_public_key() -> str:
    return "pk_" + secrets.token_urlsafe(24)


def key_fingerprint(public_key: str) -> str:
    """Short, non-reversible tag of a key, so session tokens die on rotation."""
    return hashlib.sha256(public_key.encode("utf-8")).hexdigest()[:16]


# ================== Registry ==================


_COLUMNS = "id, name, public_key, allowed_origins, enabled, created_at"


def _row_to_site(row: Sequence[Any]) -> Site:
    return Site(
        id=row[0],
        name=row[1],
        public_key=row[2],
        allowed_origins=tuple(json.loads(row[3])),
        enabled=bool(row[4]),
        created_at=row[5],
    )


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class SiteRegistry:
    """CRUD over the ``sites`` table, audited in ``audit_log``."""

    def __init__(self, store: settings_store.SettingsStore) -> None:
        self.store = store

    # ---- reads ----
    def get(self, site_id: str) -> Site | None:
        if not isinstance(site_id, str) or not _SITE_ID_RE.fullmatch(site_id):
            return None
        with self.store.read_connection() as conn:
            row = conn.execute(f"SELECT {_COLUMNS} FROM sites WHERE id = ?", (site_id,)).fetchone()
        return None if row is None else _row_to_site(row)

    def get_by_key(self, public_key: Any) -> Site | None:
        if not isinstance(public_key, str) or not _PUBLIC_KEY_RE.fullmatch(public_key):
            return None
        with self.store.read_connection() as conn:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM sites WHERE public_key = ?", (public_key,)
            ).fetchone()
        return None if row is None else _row_to_site(row)

    def list(self) -> list[Site]:
        with self.store.read_connection() as conn:
            rows = conn.execute(f"SELECT {_COLUMNS} FROM sites ORDER BY id").fetchall()
        return [_row_to_site(row) for row in rows]

    # ---- writes ----
    def create(self, site_id: str, name: str, origins: Iterable[str] = (), *, actor: str) -> Site:
        site_id = validate_site_id(site_id)
        name = _validate_name(name)
        allowed = normalise_origins(origins)
        actor = _validate_actor(actor)
        site = Site(site_id, name, new_public_key(), allowed, True, settings_store.utc_now())
        with self.store.write_transaction() as conn:
            if conn.execute("SELECT 1 FROM sites WHERE id = ?", (site_id,)).fetchone():
                raise SiteError(f"Ya existe un sitio con id {site_id!r}.")
            conn.execute(
                f"INSERT INTO sites ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?)",
                (site.id, site.name, site.public_key, json.dumps(list(allowed)), 1, site.created_at),
            )
            settings_store.insert_audit(
                conn, at=site.created_at, actor=actor, scope=f"site:{site_id}", key="site.created",
                old_json=None,
                new_json=_dump({
                    "name": name, "public_key": site.public_key,
                    "allowed_origins": list(allowed), "enabled": True,
                }),
            )
        return site

    def set_origins(self, site_id: str, origins: Iterable[str], *, actor: str) -> Site:
        allowed = normalise_origins(origins)
        return self._update(site_id, "allowed_origins", json.dumps(list(allowed)),
                            "site.allowed_origins", list(allowed), actor)

    def set_enabled(self, site_id: str, enabled: bool, *, actor: str) -> Site:
        if not isinstance(enabled, bool):
            raise SiteError("enabled debe ser true o false.")
        return self._update(site_id, "enabled", int(enabled), "site.enabled", enabled, actor)

    def rotate_key(self, site_id: str, *, actor: str) -> Site:
        key = new_public_key()
        return self._update(site_id, "public_key", key, "site.public_key", key, actor)

    def set_name(self, site_id: str, name: str, *, actor: str) -> Site:
        return self.update(site_id, name=name, actor=actor)

    def update(
        self, site_id: str, *, name: str | None = None, origins: Iterable[str] | None = None,
        enabled: bool | None = None, actor: str, conn: sqlite3.Connection | None = None,
    ) -> Site:
        """Change several fields at once; ``None`` leaves a field as is.

        Everything is validated before writing.  With ``conn`` the writes and
        their audit rows join the caller's transaction (from
        ``store.write_transaction()``), so they commit or roll back together
        with the caller's other writes.
        """
        actor = _validate_actor(actor)
        changes: list[tuple[str, Any, str, Any]] = []
        if name is not None:
            clean = _validate_name(name)
            changes.append(("name", clean, "site.name", clean))
        if origins is not None:
            allowed = normalise_origins(origins)
            changes.append(("allowed_origins", json.dumps(list(allowed)), "site.allowed_origins",
                            list(allowed)))
        if enabled is not None:
            if not isinstance(enabled, bool):
                raise SiteError("enabled debe ser true o false.")
            changes.append(("enabled", int(enabled), "site.enabled", enabled))
        if conn is not None:
            return self._apply(conn, site_id, changes, actor)
        with self.store.write_transaction() as own:
            return self._apply(own, site_id, changes, actor)

    def _update(self, site_id: str, column: str, stored: Any, audit_key: str,
                audit_value: Any, actor: str) -> Site:
        actor = _validate_actor(actor)
        with self.store.write_transaction() as conn:
            return self._apply(conn, site_id, [(column, stored, audit_key, audit_value)], actor)

    @staticmethod
    def _apply(conn: sqlite3.Connection, site_id: str,
               changes: Sequence[tuple[str, Any, str, Any]], actor: str) -> Site:
        """Write validated ``(column, stored, audit_key, audit_value)`` changes
        and one audit row per real change, inside ``conn``'s transaction."""
        row = conn.execute(f"SELECT {_COLUMNS} FROM sites WHERE id = ?", (site_id,)).fetchone()
        if row is None:
            raise SiteNotFoundError(f"No existe el sitio {site_id!r}.")
        before = _row_to_site(row)
        current = {
            "name": before.name,
            "allowed_origins": list(before.allowed_origins),
            "enabled": before.enabled,
            "public_key": before.public_key,
        }
        changed = False
        for column, stored, audit_key, audit_value in changes:
            old_value = current[column]
            if old_value == audit_value:
                continue
            conn.execute(f"UPDATE sites SET {column} = ? WHERE id = ?", (stored, site_id))
            settings_store.insert_audit(
                conn, at=settings_store.utc_now(), actor=actor, scope=f"site:{site_id}",
                key=audit_key, old_json=_dump(old_value), new_json=_dump(audit_value),
            )
            changed = True
        if not changed:
            return before
        after = conn.execute(f"SELECT {_COLUMNS} FROM sites WHERE id = ?", (site_id,)).fetchone()
        return _row_to_site(after)


# ================== CLI ==================


def _origins_text(origins: Sequence[str]) -> str:
    if not origins:
        return "(ninguno; el widget no se podrá incrustar en ninguna página)"
    return ", ".join(origins)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backend.sites",
        description="Gestiona los sitios que pueden incrustar el widget del asistente.",
    )
    parser.add_argument("--actor", default="cli", help="Autor que queda en el registro de cambios.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="comando")
    create = sub.add_parser("create", help="Crea un sitio y muestra su clave pública.")
    create.add_argument("site_id", help="Identificador (minúsculas, números y guiones).")
    create.add_argument("--name", required=True, help="Nombre descriptivo del sitio.")
    create.add_argument("--origin", action="append", default=[],
                        help="Origen permitido (https://host[:puerto]); se puede repetir.")
    sub.add_parser("list", help="Lista los sitios.")
    origins = sub.add_parser("origins", help="Reemplaza los orígenes permitidos de un sitio.")
    origins.add_argument("site_id")
    origins.add_argument("origins", nargs="*", help="Orígenes permitidos.")
    origins.add_argument("--clear", action="store_true", help="Deja el sitio sin orígenes.")
    for name, text in (("disable", "Desactiva un sitio."), ("enable", "Activa un sitio."),
                       ("rotate-key", "Genera una clave pública nueva.")):
        sub.add_parser(name, help=text).add_argument("site_id")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run the CLI; returns the exit code (0 ok, 1 refused, 2 usage error)."""
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    args = _parser().parse_args(argv)
    env = os.environ if environ is None else environ

    def fail(message: str) -> int:
        print(f"Error: {message}", file=err)
        return 1

    if args.command == "origins" and not args.origins and not args.clear:
        return fail("indica al menos un origen, o usa --clear para dejar el sitio sin orígenes.")
    try:
        store = settings_store.SettingsStore(settings_store.settings_db_path(env))
    except settings_store.SettingsUnavailableError as exc:
        return fail(str(exc))
    registry = SiteRegistry(store)
    try:
        if args.command == "create":
            site = registry.create(args.site_id, args.name, args.origin, actor=args.actor)
            print(f"Sitio creado: {site.id} ({site.name})", file=out)
            print(f"Clave pública: {site.public_key}", file=out)
            print(f"Orígenes permitidos: {_origins_text(site.allowed_origins)}", file=out)
        elif args.command == "list":
            found = registry.list()
            if not found:
                print("No hay sitios registrados.", file=out)
            for site in found:
                state = "activo" if site.enabled else "desactivado"
                print(f"{site.id} [{state}] {site.name}", file=out)
                print(f"  clave: {site.public_key}", file=out)
                print(f"  orígenes: {_origins_text(site.allowed_origins)}", file=out)
        elif args.command == "origins":
            site = registry.set_origins(args.site_id, [] if args.clear else args.origins,
                                        actor=args.actor)
            print(f"Orígenes de {site.id}: {_origins_text(site.allowed_origins)}", file=out)
        elif args.command in ("disable", "enable"):
            site = registry.set_enabled(args.site_id, args.command == "enable", actor=args.actor)
            state = "activado" if site.enabled else "desactivado"
            print(f"Sitio {site.id} {state}.", file=out)
        elif args.command == "rotate-key":
            site = registry.rotate_key(args.site_id, actor=args.actor)
            print(f"Nueva clave pública de {site.id}: {site.public_key}", file=out)
            print("La clave anterior deja de funcionar y las sesiones abiertas se cierran.",
                  file=out)
    except SiteError as exc:
        return fail(str(exc))
    except sqlite3.Error as exc:
        return fail(f"no se pudo acceder a la base de ajustes ({exc}).")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through subprocess
    sys.exit(main())
