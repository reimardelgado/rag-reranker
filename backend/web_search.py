"""Provider-independent web search for the text chat route (phase 2, common part).

``web_search_gate`` decides whether the internal corpus is enough.  This module
turns that decision into an outcome for one chat turn:

* internal only (no web), or
* internal + web evidence blocks, labelled as unverified, or
* an abstention message, when the corpus is not enough and the web is off or
  unavailable (decision of 2026-12-09).

Everything here is the same whatever the provider: the cache, the daily/monthly budget, the circuit
breaker, the timeout, the runtime switch and the user's explicit request
("busca en internet ...").  A provider is an adapter that returns
:class:`WebSearchResult`: ``searxng`` and ``gemini`` live in
:mod:`web_search_providers`; ``fake`` is an offline one for tests and demos.

Shadow mode (the default) keeps the phase-1 behaviour: log only.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
import dataclasses
from dataclasses import dataclass
import datetime as _dt
import json
import os
import re
import secrets
import sqlite3
import tempfile
import threading
import time
from typing import Protocol

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

try:
    from backend import settings_store
    from backend import web_search_gate as gate
except ImportError:  # Docker runs the backend modules as top-level imports.
    import settings_store
    import web_search_gate as gate

SETTINGS_ACTOR = "admin-token"


# ================== Provider contract ==================


@dataclass(frozen=True)
class WebItem:
    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class WebSearchResult:
    items: tuple[WebItem, ...]
    # Billable searches the provider ran (Gemini grounding may run several).
    searches_used: int = 1


class WebSearchError(Exception):
    """Provider failure; ``status_code`` drives the circuit breaker."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class WebSearchProvider(Protocol):
    name: str

    async def search(self, query: str, max_results: int) -> WebSearchResult: ...


class FakeWebSearchProvider:
    """Deterministic, offline provider for tests and demos. Never real data.

    ``fail_status`` makes every call fail with that HTTP status, to exercise
    the circuit breaker end to end.
    """

    name = "fake"

    def __init__(self, fail_status: int | None = None) -> None:
        self.fail_status = fail_status
        self.calls = 0

    async def search(self, query: str, max_results: int) -> WebSearchResult:
        self.calls += 1
        if self.fail_status is not None:
            raise WebSearchError("fallo simulado", status_code=self.fail_status)
        slug = re.sub(r"[^a-z0-9]+", "-", gate._fold(query)).strip("-")[:60] or "consulta"
        items = tuple(
            WebItem(
                title=f"Resultado de prueba {index} (no es información real)",
                url=f"https://example.invalid/{slug}/{index}",
                snippet=(
                    f"Resultado simulado número {index} para «{query}». "
                    "Lo genera el proveedor de prueba; no procede de internet."
                ),
            )
            for index in range(1, min(max_results, 2) + 1)
        )
        return WebSearchResult(items=items, searches_used=1)


# ================== Configuration ==================

_PROVIDERS = ("none", "fake", "searxng", "gemini")
DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"
DEFAULT_SEARXNG_URL = "http://searxng:8080"


@dataclass(frozen=True)
class WebSearchConfig:
    gate: gate.WebSearchGateConfig = gate.WebSearchGateConfig()
    provider: str = "none"
    max_results: int = 5
    max_snippet_chars: int = 1200
    timeout_seconds: float = 20.0
    max_per_day: int = 50
    max_per_month: int = 1000
    budget_file: str | None = None
    cache_ttl_seconds: int = 86400
    cache_max_entries: int = 512
    breaker_cooldown_seconds: int = 300
    admin_token: str | None = None
    fake_fail_status: int | None = None
    searxng_url: str = DEFAULT_SEARXNG_URL
    searxng_language: str = "es"
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_api_key: str | None = dataclasses.field(default=None, repr=False)

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> "WebSearchConfig":
        def raw(name: str) -> str | None:
            value = environ.get(name)
            if value is None or not value.strip():
                return None
            return value.strip()

        def integer(name: str, default: int, low: int, high: int) -> int:
            value = raw(name)
            if value is None:
                return default
            try:
                parsed = int(value)
            except ValueError:
                raise gate.WebSearchConfigError(f"{name} no es un entero: {value!r}") from None
            if not low <= parsed <= high:
                raise gate.WebSearchConfigError(f"{name} debe estar en [{low}, {high}], no {value!r}")
            return parsed

        provider = (raw("WEB_SEARCH_PROVIDER") or "none").lower()
        if provider not in _PROVIDERS:
            raise gate.WebSearchConfigError(
                f"WEB_SEARCH_PROVIDER inválido: {provider!r} (disponibles: {', '.join(_PROVIDERS)})"
            )

        admin_token = raw("WEB_SEARCH_ADMIN_TOKEN")
        if admin_token is not None and (
            not 32 <= len(admin_token.encode("utf-8")) <= 512
            or any(ord(c) < 0x21 or ord(c) == 0x7F for c in admin_token)
        ):
            raise gate.WebSearchConfigError(
                "WEB_SEARCH_ADMIN_TOKEN debe tener 32-512 bytes imprimibles, sin espacios"
            )

        fail_raw = raw("WEB_SEARCH_FAKE_FAIL_STATUS")
        fake_fail_status = integer("WEB_SEARCH_FAKE_FAIL_STATUS", 0, 400, 599) if fail_raw else None

        searxng_url = raw("WEB_SEARCH_SEARXNG_URL") or cls.searxng_url
        if not re.fullmatch(r"https?://[^\s/]+(/\S*)?", searxng_url):
            raise gate.WebSearchConfigError(
                f"WEB_SEARCH_SEARXNG_URL debe ser una URL http(s): {searxng_url!r}"
            )
        searxng_language = raw("WEB_SEARCH_SEARXNG_LANGUAGE") or cls.searxng_language
        if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z]{2})?|all|auto", searxng_language):
            raise gate.WebSearchConfigError(
                f"WEB_SEARCH_SEARXNG_LANGUAGE inválido: {searxng_language!r} (p. ej. es, es-ES, all, auto)"
            )
        gemini_model = raw("WEB_SEARCH_GEMINI_MODEL") or cls.gemini_model
        if not re.fullmatch(r"[a-z0-9][a-z0-9.\-]{1,80}", gemini_model):
            raise gate.WebSearchConfigError(f"WEB_SEARCH_GEMINI_MODEL inválido: {gemini_model!r}")
        gemini_api_key = raw("GEMINI_API_KEY")
        if gemini_api_key is not None and any(ord(c) < 0x21 or ord(c) == 0x7F for c in gemini_api_key):
            raise gate.WebSearchConfigError("GEMINI_API_KEY contiene espacios o caracteres de control")
        if provider == "gemini" and gemini_api_key is None:
            raise gate.WebSearchConfigError("WEB_SEARCH_PROVIDER=gemini necesita GEMINI_API_KEY")

        return cls(
            gate=gate.WebSearchGateConfig.from_environ(environ),
            provider=provider,
            max_results=integer("WEB_SEARCH_MAX_RESULTS", cls.max_results, 1, 10),
            max_snippet_chars=integer("WEB_SEARCH_MAX_SNIPPET_CHARS", cls.max_snippet_chars, 100, 8000),
            timeout_seconds=float(integer("WEB_SEARCH_TIMEOUT_SECONDS", int(cls.timeout_seconds), 1, 120)),
            max_per_day=integer("WEB_SEARCH_MAX_PER_DAY", cls.max_per_day, 0, 100000),
            max_per_month=integer("WEB_SEARCH_MAX_PER_MONTH", cls.max_per_month, 0, 1000000),
            budget_file=raw("WEB_SEARCH_BUDGET_FILE"),
            cache_ttl_seconds=integer("WEB_SEARCH_CACHE_TTL_SECONDS", cls.cache_ttl_seconds, 0, 30 * 86400),
            cache_max_entries=integer("WEB_SEARCH_CACHE_MAX_ENTRIES", cls.cache_max_entries, 1, 100000),
            breaker_cooldown_seconds=integer(
                "WEB_SEARCH_BREAKER_COOLDOWN_SECONDS", cls.breaker_cooldown_seconds, 1, 86400
            ),
            admin_token=admin_token,
            fake_fail_status=fake_fail_status,
            searxng_url=searxng_url,
            searxng_language=searxng_language,
            gemini_model=gemini_model,
            gemini_api_key=gemini_api_key,
        )


def build_provider(config: WebSearchConfig) -> WebSearchProvider | None:
    if config.provider == "fake":
        return FakeWebSearchProvider(fail_status=config.fake_fail_status)
    if config.provider in ("searxng", "gemini"):
        try:
            from backend import web_search_providers as providers
        except ImportError:  # Docker runs the backend modules as top-level imports.
            import web_search_providers as providers
        if config.provider == "searxng":
            return providers.SearxngWebSearchProvider(config.searxng_url, config.searxng_language)
        return providers.GeminiWebSearchProvider(config.gemini_api_key or "", config.gemini_model)
    return None


# ================== Cache, budget, breaker ==================


class ResultCache:
    """TTL + LRU cache of provider results, keyed by the normalized query."""

    def __init__(self, ttl_seconds: int, max_entries: int, clock: Callable[[], float] = time.monotonic):
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, tuple[float, WebSearchResult]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def key(provider: str, query: str) -> str:
        return provider + "\x00" + " ".join(gate._fold(query).split())

    def get(self, key: str) -> WebSearchResult | None:
        if self.ttl <= 0:
            return None
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            stored_at, result = entry
            if self._clock() - stored_at > self.ttl:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return result

    def put(self, key: str, result: WebSearchResult) -> None:
        if self.ttl <= 0:
            return
        with self._lock:
            self._entries[key] = (self._clock(), result)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)


class SearchBudget:
    """Daily and monthly caps on billable searches (UTC calendar).

    Optionally persisted to a JSON file so a restart does not reset the
    month.  One backend replica is assumed (as for grounded images).
    """

    def __init__(
        self,
        max_per_day: int,
        max_per_month: int,
        path: str | None = None,
        today: Callable[[], _dt.date] = lambda: _dt.datetime.now(_dt.timezone.utc).date(),
    ):
        self.max_per_day = max_per_day
        self.max_per_month = max_per_month
        self.path = path
        self._today = today
        self._lock = threading.Lock()
        self._state = {"day": "", "day_count": 0, "month": "", "month_count": 0}
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    loaded = json.load(handle)
                self._state.update(
                    {k: loaded[k] for k in self._state if k in loaded}
                )
            except (OSError, ValueError, TypeError):
                pass  # a corrupt file must not block startup; counts restart

    def _roll(self) -> None:
        today = self._today()
        day, month = today.isoformat(), today.strftime("%Y-%m")
        if self._state["day"] != day:
            self._state["day"], self._state["day_count"] = day, 0
        if self._state["month"] != month:
            self._state["month"], self._state["month_count"] = month, 0

    def try_reserve(self) -> bool:
        """Reserve one search; ``False`` when a cap is reached."""

        with self._lock:
            self._roll()
            if (
                self._state["day_count"] >= self.max_per_day
                or self._state["month_count"] >= self.max_per_month
            ):
                return False
            self._state["day_count"] += 1
            self._state["month_count"] += 1
            self._save()
            return True

    def add(self, extra: int) -> None:
        """Account for searches beyond the one reserved."""

        if extra <= 0:
            return
        with self._lock:
            self._roll()
            self._state["day_count"] += extra
            self._state["month_count"] += extra
            self._save()

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            self._roll()
            return {
                **self._state,
                "max_per_day": self.max_per_day,
                "max_per_month": self.max_per_month,
            }

    def _save(self) -> None:
        if not self.path:
            return
        directory = os.path.dirname(os.path.abspath(self.path))
        try:
            os.makedirs(directory, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=directory, prefix=".web-budget-")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._state, handle)
            os.replace(tmp, self.path)
        except OSError:
            pass  # counting in memory still protects this process


class CircuitBreaker:
    """Stops calling a failing provider.

    401/402/403 (credentials or billing) open it until a manual reset; 429,
    5xx, timeouts and network errors open it for ``cooldown_seconds``.
    """

    HARD_STATUSES = frozenset({401, 402, 403})

    def __init__(self, cooldown_seconds: int, clock: Callable[[], float] = time.monotonic):
        self.cooldown = cooldown_seconds
        self._clock = clock
        self._open_until: float | None = None
        self._hard = False
        self.last_error: str | None = None

    def allows(self) -> bool:
        if self._hard:
            return False
        return self._open_until is None or self._clock() >= self._open_until

    def record_failure(self, error: str, status_code: int | None) -> None:
        self.last_error = error if status_code is None else f"{status_code}: {error}"
        if status_code in self.HARD_STATUSES:
            self._hard = True
        else:
            self._open_until = self._clock() + self.cooldown

    def record_success(self) -> None:
        self._open_until = None

    def reset(self) -> None:
        self._open_until, self._hard, self.last_error = None, False, None

    def snapshot(self) -> dict[str, object]:
        if self._hard:
            state = "abierto_hasta_reinicio"
        elif not self.allows():
            state = "abierto"
        else:
            state = "cerrado"
        remaining = (
            max(0, round(self._open_until - self._clock()))
            if self._open_until is not None and not self._hard and not self.allows()
            else 0
        )
        return {"estado": state, "segundos_restantes": remaining, "ultimo_error": self.last_error}


# ================== Outcome and service ==================

ABSTAIN_WEB_OFF = (
    "No encuentro evidencia suficiente en el corpus documental para responder a "
    "esta pregunta, y la búsqueda en internet está desactivada. Prueba a "
    "reformularla o a preguntar por un tema que cubran los documentos."
)
ABSTAIN_WEB_UNAVAILABLE = (
    "No encuentro evidencia suficiente en el corpus documental para responder a "
    "esta pregunta, y la búsqueda en internet no está disponible en este momento. "
    "Prueba más tarde o reformula la pregunta."
)
ABSTAIN_NO_WEB_RESULTS = (
    "No encuentro evidencia suficiente en el corpus documental ni resultados en "
    "internet para responder a esta pregunta."
)


@dataclass(frozen=True)
class WebOutcome:
    decision: gate.SufficiencyDecision | None = None
    web_items: tuple[WebItem, ...] = ()
    abstain_message: str | None = None


def web_evidence_blocks(items: Sequence[WebItem]) -> list[str]:
    return [f"[web: {item.title} — {item.url}]\n{item.snippet}" for item in items]


def web_source_lines(items: Sequence[WebItem]) -> list[str]:
    return [f"[{item.title}]({item.url})" for item in items]


class WebSearchService:
    def __init__(
        self,
        config: WebSearchConfig,
        provider: WebSearchProvider | None,
        logger,
        *,
        clock: Callable[[], float] = time.monotonic,
        budget: SearchBudget | None = None,
        settings: "settings_store.SettingsStore | None" = None,
    ) -> None:
        self.config = config
        self.provider = provider
        self.logger = logger
        self.settings = settings
        self._mode = config.gate.mode
        self._shadow = config.gate.shadow
        if settings is not None:
            stored_mode = settings.effective("web_search.mode")
            if stored_mode is not None:
                self._mode = gate.WebSearchMode(stored_mode)
            stored_shadow = settings.effective("web_search.shadow")
            if stored_shadow is not None:
                self._shadow = stored_shadow
        self.cache = ResultCache(config.cache_ttl_seconds, config.cache_max_entries, clock)
        self.budget = budget or SearchBudget(
            config.max_per_day, config.max_per_month, config.budget_file
        )
        self.breaker = CircuitBreaker(config.breaker_cooldown_seconds, clock)
        self.stats = {"internas": 0, "web": 0, "cache": 0, "abstenciones": 0, "degradadas": 0}

    # ---- runtime switch ----
    @property
    def mode(self) -> gate.WebSearchMode:
        return self._mode

    @property
    def shadow(self) -> bool:
        return self._shadow

    def set_mode(self, mode: gate.WebSearchMode | None = None, shadow: bool | None = None) -> None:
        if mode is not None:
            self._mode = mode
        if shadow is not None:
            self._shadow = shadow
        self.logger.info("[web-search] modo=%s sombra=%s (cambio en caliente)", self._mode.value, self._shadow)

    def switch(
        self, mode: gate.WebSearchMode | None = None, shadow: bool | None = None, actor: str = SETTINGS_ACTOR
    ) -> bool:
        """Apply a change now and persist it.  Returns ``False`` when it could
        not be persisted (no store, or the write failed): it then lasts until
        the next restart."""
        persisted = True
        if mode is not None or shadow is not None:
            if self.settings is None:
                persisted = False
            else:
                try:
                    if mode is not None:
                        self.settings.set("web_search.mode", mode.value, actor=actor)
                    if shadow is not None:
                        self.settings.set("web_search.shadow", shadow, actor=actor)
                except (OSError, sqlite3.Error) as exc:
                    persisted = False
                    self.logger.warning("[web-search] no se pudo guardar el cambio: %s", exc)
        self.set_mode(mode=mode, shadow=shadow)
        return persisted

    def status(self) -> dict[str, object]:
        return {
            "modo": self._mode.value,
            "sombra": self._shadow,
            "proveedor": self.provider.name if self.provider else "none",
            "presupuesto": self.budget.snapshot(),
            "disyuntor": self.breaker.snapshot(),
            "cache_entradas": len(self.cache),
            "contadores": dict(self.stats),
        }

    # ---- one chat turn ----
    async def resolve(
        self, query: str, scored: Sequence[tuple[float | None, str]], *, allow_web: bool = True
    ) -> WebOutcome:
        """Decide one chat turn.  ``allow_web=False`` forces mode ``off`` for
        this call only (per-site restriction); it never changes the global
        mode and can never enable the web when the global mode is ``off``."""
        if gate.is_internal_task(query):
            return WebOutcome()
        mode = gate.restricted_mode(self._mode, allow_web=allow_web)
        gate_config = dataclasses.replace(self.config.gate, mode=mode)
        blocks = [gate.ScoredBlock(block=b, score=s) for (s, b) in scored]

        if self._shadow:
            decision = gate.observe_in_shadow(query, blocks, gate_config, self.logger)
            return WebOutcome(decision=decision)

        if gate.is_small_talk(query):
            self.logger.info("[web-gate] modo=%s: conversacional, no se evalúa", mode.value)
            return WebOutcome()

        decision = gate.assess_sufficiency(query, blocks, gate_config)
        forced = gate.wants_web(query) and mode is not gate.WebSearchMode.OFF
        action = gate.GateAction.WEB if forced else decision.action
        fields = decision.as_log_fields()
        if forced:
            fields["forzada_por_usuario"] = True

        if action is gate.GateAction.INTERNAL:
            self.stats["internas"] += 1
            self.logger.info("[web-gate] modo=%s: solo corpus interno %s", mode.value, fields)
            return WebOutcome(decision=decision)
        if action is gate.GateAction.ABSTAIN:
            self.stats["abstenciones"] += 1
            self.logger.info("[web-gate] modo=%s: abstención %s", mode.value, fields)
            return WebOutcome(decision=decision, abstain_message=ABSTAIN_WEB_OFF)

        items, problem = await self._search(query)
        if items:
            self.logger.info(
                "[web-gate] modo=%s: buscó fuera (%d resultados) %s", mode.value, len(items), fields
            )
            return WebOutcome(decision=decision, web_items=items)

        # The web could not help: keep internal evidence when it is enough.
        if decision.sufficient:
            self.stats["degradadas"] += 1
            self.logger.info(
                "[web-gate] modo=%s: web no disponible (%s), solo corpus interno %s",
                mode.value, problem, fields,
            )
            return WebOutcome(decision=decision)
        self.stats["abstenciones"] += 1
        self.logger.info(
            "[web-gate] modo=%s: abstención, web no disponible (%s) %s", mode.value, problem, fields
        )
        message = ABSTAIN_NO_WEB_RESULTS if problem == "sin_resultados" else ABSTAIN_WEB_UNAVAILABLE
        return WebOutcome(decision=decision, abstain_message=message)

    async def _search(self, query: str) -> tuple[tuple[WebItem, ...], str | None]:
        if self.provider is None:
            return (), "sin_proveedor"
        key = ResultCache.key(self.provider.name, query)
        cached = self.cache.get(key)
        if cached is not None:
            self.stats["cache"] += 1
            return cached.items, None if cached.items else "sin_resultados"
        if not self.breaker.allows():
            return (), "disyuntor_abierto"
        if not self.budget.try_reserve():
            return (), "presupuesto_agotado"
        try:
            result = await asyncio.wait_for(
                self.provider.search(query, self.config.max_results),
                timeout=self.config.timeout_seconds,
            )
        except asyncio.TimeoutError:
            self.breaker.record_failure("tiempo agotado", None)
            self.logger.warning("[web-search] tiempo agotado (%ss)", self.config.timeout_seconds)
            return (), "tiempo_agotado"
        except WebSearchError as exc:
            self.breaker.record_failure(str(exc), exc.status_code)
            self.logger.warning("[web-search] error del proveedor %s: %s", exc.status_code, exc)
            return (), "error_proveedor"
        except Exception as exc:  # network or adapter bug: never break the chat
            self.breaker.record_failure(type(exc).__name__, None)
            self.logger.warning("[web-search] error inesperado: %s", exc)
            return (), "error_proveedor"
        self.breaker.record_success()
        self.budget.add(max(1, result.searches_used) - 1)
        items = tuple(
            WebItem(
                title=item.title.strip()[:200] or item.url,
                url=item.url.strip(),
                snippet=item.snippet.strip()[: self.config.max_snippet_chars],
            )
            for item in result.items[: self.config.max_results]
            if item.url.strip().lower().startswith(("http://", "https://"))
        )
        clean = WebSearchResult(items=items, searches_used=result.searches_used)
        self.cache.put(key, clean)
        self.stats["web"] += 1
        return items, None if items else "sin_resultados"


def build_service(environ: Mapping[str, str], logger) -> WebSearchService:
    """Mode and shadow come from the settings DB when stored, else from env."""
    config = WebSearchConfig.from_environ(environ)
    settings = settings_store.open_store(environ, logger)
    service = WebSearchService(config, build_provider(config), logger, settings=settings)
    logger.info(
        "[web-search] modo=%s sombra=%s proveedor=%s tope=%d/día %d/mes ajustes=%s",
        service.mode.value, service.shadow, config.provider,
        config.max_per_day, config.max_per_month,
        settings.path if settings is not None else "no persistentes",
    )
    return service


# ================== Admin endpoints (runtime switch) ==================


class WebSearchSwitch(BaseModel):
    mode: str | None = None
    shadow: bool | None = None
    reset_breaker: bool = False


def create_admin_router(service: WebSearchService) -> APIRouter:
    """``GET/POST /admin/web-search``, protected by ``WEB_SEARCH_ADMIN_TOKEN``.

    Without a configured token the endpoints answer 404: the switch only
    exists where an operator enabled it.  ``mode`` and ``shadow`` changes are
    saved in the settings DB (``SETTINGS_DB_PATH``, audited with actor
    ``admin-token``) and survive restarts; ``reset_breaker`` is runtime only.
    If the DB is unavailable the change still applies until the next restart
    and the response adds ``"persistido": false``.
    """

    router = APIRouter()

    def check(authorization: str | None) -> None:
        expected = service.config.admin_token
        if not expected:
            raise HTTPException(status_code=404, detail="Not Found")
        supplied = ""
        if authorization and authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
        if not supplied or not secrets.compare_digest(supplied.encode(), expected.encode()):
            raise HTTPException(status_code=401, detail="Token de administración inválido.")

    @router.get("/admin/web-search")
    def web_search_status(authorization: str | None = Header(default=None)):
        check(authorization)
        return service.status()

    @router.post("/admin/web-search")
    def web_search_switch(body: WebSearchSwitch, authorization: str | None = Header(default=None)):
        check(authorization)
        mode = None
        if body.mode is not None:
            try:
                mode = gate.WebSearchMode(body.mode.strip().lower())
            except ValueError:
                raise HTTPException(
                    status_code=422, detail="mode debe ser off, fallback o always."
                ) from None
        if body.reset_breaker:
            service.breaker.reset()
        persisted = service.switch(mode=mode, shadow=body.shadow)
        status = service.status()
        if not persisted:
            status["persistido"] = False
        return status

    return router
