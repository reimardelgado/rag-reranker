import asyncio
import datetime as dt
import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend import web_search as ws
from backend.api.chat import ChatDependencies, create_chat_router
from backend.web_search_gate import WebSearchConfigError, WebSearchMode, wants_web


LOGGER = logging.getLogger("test-web-search")
TOKEN = "t" * 40

GIRIBAILE = "[ruiz.pdf p.511]\nEl oppidum de Giribaile domina el valle del Guadalimar."
OFF_TOPIC = "[ruiz.pdf p.12]\nLa cerámica ibérica de la campiña de Jaén."
COVERED = [(2.0, GIRIBAILE), (-9.0, OFF_TOPIC)]
NOT_COVERED = [(-9.0, OFF_TOPIC)]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def run(coro):
    return asyncio.run(coro)


def service(env=None, provider="fake", clock=None, **budget):
    environ = {"WEB_SEARCH_GATE_SHADOW": "false", "WEB_SEARCH_PROVIDER": provider, **(env or {})}
    config = ws.WebSearchConfig.from_environ(environ)
    b = ws.SearchBudget(budget.get("day", 50), budget.get("month", 1000)) if budget else None
    return ws.WebSearchService(
        config, ws.build_provider(config), LOGGER, clock=clock or Clock(), budget=b
    )


# ---------- configuración ----------

def test_defaults_keep_shadow_and_no_provider():
    config = ws.WebSearchConfig.from_environ({})
    assert config.gate.shadow is True
    assert config.provider == "none"
    assert ws.build_provider(config) is None
    assert (config.max_per_day, config.max_per_month) == (50, 1000)


@pytest.mark.parametrize(
    "environ",
    [
        {"WEB_SEARCH_PROVIDER": "bing"},
        {"WEB_SEARCH_MAX_PER_DAY": "-1"},
        {"WEB_SEARCH_MAX_RESULTS": "50"},
        {"WEB_SEARCH_ADMIN_TOKEN": "corto"},
        {"WEB_SEARCH_FAKE_FAIL_STATUS": "200"},
    ],
)
def test_rejects_invalid_configuration(environ):
    with pytest.raises(WebSearchConfigError):
        ws.WebSearchConfig.from_environ(environ)


# ---------- caché, presupuesto y disyuntor ----------

def test_cache_expires_and_evicts():
    clock = Clock()
    cache = ws.ResultCache(ttl_seconds=10, max_entries=2, clock=clock)
    result = ws.WebSearchResult(items=())
    cache.put("a", result)
    cache.put("b", result)
    cache.put("c", result)
    assert cache.get("a") is None and cache.get("c") is result
    clock.now += 11
    assert cache.get("c") is None


def test_cache_key_ignores_case_accents_and_spaces():
    assert ws.ResultCache.key("fake", "  Qué es  Giribaile") == ws.ResultCache.key("fake", "que es giribaile")


def test_budget_caps_and_rolls_over(tmp_path):
    day = [dt.date(2026, 12, 9)]
    path = tmp_path / "budget.json"
    budget = ws.SearchBudget(2, 3, str(path), today=lambda: day[0])
    assert budget.try_reserve() and budget.try_reserve()
    assert not budget.try_reserve()  # tope diario
    day[0] = dt.date(2026, 12, 10)
    assert budget.try_reserve()
    assert not budget.try_reserve()  # tope mensual (3)
    assert json.loads(path.read_text())["month_count"] == 3
    # Un reinicio conserva el mes.
    again = ws.SearchBudget(2, 3, str(path), today=lambda: day[0])
    assert not again.try_reserve()
    day[0] = dt.date(2027, 1, 1)
    assert again.try_reserve()


def test_budget_survives_corrupt_file(tmp_path):
    path = tmp_path / "budget.json"
    path.write_text("{no es json")
    assert ws.SearchBudget(1, 1, str(path)).try_reserve()


def test_breaker_soft_and_hard():
    clock = Clock()
    breaker = ws.CircuitBreaker(60, clock)
    breaker.record_failure("límite", 429)
    assert not breaker.allows()
    clock.now += 61
    assert breaker.allows()
    breaker.record_failure("sin saldo", 402)
    clock.now += 10_000
    assert not breaker.allows()
    assert breaker.snapshot()["estado"] == "abierto_hasta_reinicio"
    breaker.reset()
    assert breaker.allows()


# ---------- servicio ----------

def test_shadow_never_changes_the_turn():
    svc = service({"WEB_SEARCH_GATE_SHADOW": "true"})
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert outcome.web_items == () and outcome.abstain_message is None
    assert svc.provider.calls == 0


def test_internal_when_corpus_is_enough():
    svc = service()
    outcome = run(svc.resolve("¿Qué es Giribaile?", COVERED))
    assert outcome.web_items == () and outcome.abstain_message is None
    assert svc.provider.calls == 0


def test_fallback_searches_when_corpus_is_not_enough():
    svc = service()
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert len(outcome.web_items) == 2
    assert all(item.url.startswith("https://example.invalid/") for item in outcome.web_items)
    assert svc.budget.snapshot()["day_count"] == 1


def test_off_abstains_without_calling_the_provider():
    svc = service({"WEB_SEARCH_MODE": "off"})
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert outcome.abstain_message == ws.ABSTAIN_WEB_OFF
    assert svc.provider.calls == 0


def test_always_searches_even_when_covered():
    svc = service({"WEB_SEARCH_MODE": "always"})
    outcome = run(svc.resolve("¿Qué es Giribaile?", COVERED))
    assert outcome.web_items


def test_cache_hit_spends_no_budget():
    svc = service()
    run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    run(svc.resolve("¿qué es la torre  eiffel?", NOT_COVERED))
    assert svc.provider.calls == 1
    assert svc.budget.snapshot()["day_count"] == 1
    assert svc.stats["cache"] == 1


def test_exhausted_budget_abstains_or_degrades():
    svc = service(day=0, month=0)
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert outcome.abstain_message == ws.ABSTAIN_WEB_UNAVAILABLE
    always = service({"WEB_SEARCH_MODE": "always"}, day=0, month=0)
    degraded = run(always.resolve("¿Qué es Giribaile?", COVERED))
    assert degraded.abstain_message is None and degraded.web_items == ()
    assert always.stats["degradadas"] == 1


def test_no_provider_abstains_when_corpus_is_not_enough():
    svc = service(provider="none")
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert outcome.abstain_message == ws.ABSTAIN_WEB_UNAVAILABLE


def test_rate_limit_opens_breaker_and_skips_provider():
    clock = Clock()
    svc = service({"WEB_SEARCH_FAKE_FAIL_STATUS": "429"}, clock=clock)
    run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    run(svc.resolve("¿Qué es Machu Picchu?", NOT_COVERED))
    assert svc.provider.calls == 1
    clock.now += 301
    run(svc.resolve("¿Qué es Machu Picchu?", NOT_COVERED))
    assert svc.provider.calls == 2


def test_timeout_is_handled():
    class Slow:
        name = "slow"

        async def search(self, query, max_results):
            await asyncio.sleep(5)

    config = ws.WebSearchConfig.from_environ(
        {"WEB_SEARCH_GATE_SHADOW": "false", "WEB_SEARCH_TIMEOUT_SECONDS": "1"}
    )
    svc = ws.WebSearchService(config, Slow(), LOGGER)
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert outcome.abstain_message == ws.ABSTAIN_WEB_UNAVAILABLE
    assert not svc.breaker.allows()


def test_provider_items_are_sanitised():
    class Dirty:
        name = "dirty"

        async def search(self, query, max_results):
            return ws.WebSearchResult(
                items=(
                    ws.WebItem("ok", "https://a.example", "x" * 5000),
                    ws.WebItem("js", "javascript:alert(1)", "malo"),
                ),
                searches_used=3,
            )

    config = ws.WebSearchConfig.from_environ({"WEB_SEARCH_GATE_SHADOW": "false"})
    svc = ws.WebSearchService(config, Dirty(), LOGGER)
    outcome = run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED))
    assert [item.url for item in outcome.web_items] == ["https://a.example"]
    assert len(outcome.web_items[0].snippet) == 1200
    assert svc.budget.snapshot()["day_count"] == 3


def test_user_can_force_the_web_unless_off():
    svc = service()
    outcome = run(svc.resolve("busca en internet qué es Giribaile", COVERED))
    assert outcome.web_items
    off = service({"WEB_SEARCH_MODE": "off"})
    assert run(off.resolve("busca en internet qué es Giribaile", COVERED)).web_items == ()


@pytest.mark.parametrize(
    "query, expected",
    [("busca en internet Giribaile", True), ("¿Qué dice la web sobre Cástulo?", False),
     ("búscalo en la red", True), ("información online", True), ("¿Qué es Giribaile?", False)],
)
def test_wants_web(query, expected):
    assert wants_web(query) is expected


def test_small_talk_and_tasks_pass_through():
    svc = service()
    assert run(svc.resolve("hola", [])).abstain_message is None
    assert run(svc.resolve("### Task: título", [])).abstain_message is None
    assert svc.provider.calls == 0


def test_runtime_switch():
    svc = service()
    svc.set_mode(mode=WebSearchMode.OFF)
    assert run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED)).abstain_message
    svc.set_mode(shadow=True)
    assert run(svc.resolve("¿Qué es la Torre Eiffel?", NOT_COVERED)).abstain_message is None


# ---------- endpoints de administración ----------

def admin_client(env):
    svc = service(env)
    app = FastAPI()
    app.include_router(ws.create_admin_router(svc))
    return TestClient(app), svc


def test_admin_hidden_without_token():
    client, _ = admin_client({})
    assert client.get("/admin/web-search").status_code == 404


def test_admin_requires_valid_token_and_switches_mode():
    client, svc = admin_client({"WEB_SEARCH_ADMIN_TOKEN": TOKEN})
    assert client.get("/admin/web-search").status_code == 401
    assert client.get("/admin/web-search", headers={"Authorization": "Bearer " + "x" * 40}).status_code == 401
    auth = {"Authorization": f"Bearer {TOKEN}"}
    status = client.get("/admin/web-search", headers=auth).json()
    assert status["modo"] == "fallback" and status["proveedor"] == "fake"
    changed = client.post("/admin/web-search", headers=auth, json={"mode": "OFF", "shadow": True}).json()
    assert (changed["modo"], changed["sombra"]) == ("off", True)
    assert svc.mode is WebSearchMode.OFF
    assert client.post("/admin/web-search", headers=auth, json={"mode": "nunca"}).status_code == 422


# ---------- persistencia del interruptor ----------

STATUS_KEYS = {"modo", "sombra", "proveedor", "presupuesto", "disyuntor", "cache_entradas", "contadores"}
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def persistent_client(tmp_path, env=None, db="settings.db"):
    """A fresh app over the given settings DB: calling it twice simulates a restart."""
    environ = {
        "WEB_SEARCH_GATE_SHADOW": "false",
        "WEB_SEARCH_PROVIDER": "fake",
        "WEB_SEARCH_ADMIN_TOKEN": TOKEN,
        "SETTINGS_DB_PATH": str(tmp_path / db),
        **(env or {}),
    }
    svc = ws.build_service(environ, LOGGER)
    app = FastAPI()
    app.include_router(ws.create_admin_router(svc))
    return TestClient(app), svc


def test_switch_survives_restart(tmp_path):
    from backend import settings_store as ss

    client, svc = persistent_client(tmp_path)
    changed = client.post("/admin/web-search", headers=AUTH, json={"mode": "off", "shadow": True})
    assert changed.status_code == 200
    body = changed.json()
    assert set(body) == STATUS_KEYS
    assert (body["modo"], body["sombra"]) == ("off", True)

    restarted, again = persistent_client(tmp_path)
    assert (again.mode, again.shadow) == (WebSearchMode.OFF, True)
    status = restarted.get("/admin/web-search", headers=AUTH).json()
    assert (status["modo"], status["sombra"]) == ("off", True)

    audit = ss.SettingsStore(str(tmp_path / "settings.db")).list_audit(10)
    assert {(row["key"], row["new_value"], row["actor"]) for row in audit} == {
        ("web_search.mode", "off", "admin-token"),
        ("web_search.shadow", True, "admin-token"),
    }


def test_reset_breaker_is_not_persisted(tmp_path):
    from backend import settings_store as ss

    client, svc = persistent_client(tmp_path)
    svc.breaker.record_failure("sin saldo", 402)
    body = client.post("/admin/web-search", headers=AUTH, json={"reset_breaker": True}).json()
    assert set(body) == STATUS_KEYS
    assert svc.breaker.allows()
    assert ss.SettingsStore(str(tmp_path / "settings.db")).list_audit(10) == []


def test_invalid_mode_persists_nothing(tmp_path):
    from backend import settings_store as ss

    client, svc = persistent_client(tmp_path)
    assert client.post("/admin/web-search", headers=AUTH, json={"mode": "nunca", "shadow": True}).status_code == 422
    assert svc.shadow is False
    assert ss.SettingsStore(str(tmp_path / "settings.db")).list_audit(10) == []


def test_env_is_used_when_db_is_empty(tmp_path):
    _, svc = persistent_client(tmp_path, {"WEB_SEARCH_MODE": "always", "WEB_SEARCH_GATE_SHADOW": "true"})
    assert (svc.mode, svc.shadow) == (WebSearchMode.ALWAYS, True)


def test_db_value_overrides_env(tmp_path):
    from backend import settings_store as ss

    s = ss.SettingsStore(str(tmp_path / "settings.db"))
    s.set("web_search.mode", "off", actor="admin-token")
    s.set("web_search.shadow", False, actor="admin-token")
    _, svc = persistent_client(tmp_path, {"WEB_SEARCH_MODE": "always", "WEB_SEARCH_GATE_SHADOW": "true"})
    assert (svc.mode, svc.shadow) == (WebSearchMode.OFF, False)


def test_partial_db_keeps_env_for_the_other_setting(tmp_path):
    from backend import settings_store as ss

    ss.SettingsStore(str(tmp_path / "settings.db")).set("web_search.shadow", True, actor="admin-token")
    _, svc = persistent_client(tmp_path, {"WEB_SEARCH_MODE": "off"})
    assert (svc.mode, svc.shadow) == (WebSearchMode.OFF, True)


def test_unopenable_db_falls_back_to_env_and_runtime_only(tmp_path, caplog):
    blocker = tmp_path / "archivo"
    blocker.write_text("x")
    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        client, svc = persistent_client(tmp_path, {"WEB_SEARCH_MODE": "always"}, db="archivo/settings.db")
    assert "settings" in caplog.text.lower()
    assert (svc.mode, svc.shadow) == (WebSearchMode.ALWAYS, False)
    body = client.post("/admin/web-search", headers=AUTH, json={"mode": "off"}).json()
    assert body["modo"] == "off" and body["persistido"] is False
    assert STATUS_KEYS <= set(body)
    assert svc.mode is WebSearchMode.OFF
    # Nothing persisted: a restart goes back to the environment.
    _, again = persistent_client(tmp_path, {"WEB_SEARCH_MODE": "always"}, db="archivo/settings.db")
    assert again.mode is WebSearchMode.ALWAYS


# ---------- ruta de chat ----------

def chat_client(env, scored, sources_display="list"):
    svc = service(env)
    prompts = []

    async def no_models():
        return []

    async def gemini(model, prompt, temperature):
        prompts.append(prompt)
        return "respuesta"

    deps = ChatDependencies(
        get_gemini_models=lambda: [],
        get_ollama_models=no_models,
        retrieve_blocks=lambda query, top_k: pytest.fail("debe usar la recuperación con puntajes"),
        is_ollama_model=lambda model: False,
        call_ollama_chat=gemini,
        call_gemini_chat=gemini,
        logger=LOGGER,
        retrieve_scored_blocks=lambda query, top_k: scored,
        web_search=svc,
        sources_display=sources_display,
    )
    app = FastAPI()
    app.include_router(create_chat_router(deps, default_model="m", default_top_k=6).router)
    return TestClient(app), prompts


def ask(client, text, stream=False):
    return client.post(
        "/v1/chat/completions",
        json={"model": "m", "stream": stream, "messages": [{"role": "user", "content": text}]},
    )


def test_chat_adds_unverified_web_section_and_sources():
    client, prompts = chat_client({}, NOT_COVERED)
    body = ask(client, "¿Qué es la Torre Eiffel?").json()
    content = body["choices"][0]["message"]["content"]
    assert "FUENTES WEB (NO VERIFICADAS)" in prompts[0]
    assert "**Fuentes web (no verificadas)**" in content
    assert "https://example.invalid/" in content


def test_chat_abstains_without_calling_the_llm():
    client, prompts = chat_client({"WEB_SEARCH_MODE": "off"}, NOT_COVERED)
    body = ask(client, "¿Qué es la Torre Eiffel?").json()
    assert body["choices"][0]["message"]["content"] == ws.ABSTAIN_WEB_OFF
    assert prompts == []


def test_chat_abstention_streams():
    client, prompts = chat_client({"WEB_SEARCH_MODE": "off"}, NOT_COVERED)
    response = ask(client, "¿Qué es la Torre Eiffel?", stream=True)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "corpus documental" in response.text and "[DONE]" in response.text
    assert prompts == []


def test_chat_internal_answer_has_no_web_section():
    client, prompts = chat_client({}, COVERED)
    content = ask(client, "¿Qué es Giribaile?").json()["choices"][0]["message"]["content"]
    assert "FUENTES WEB" not in prompts[0]
    assert "Fuentes web" not in content
    assert "[ruiz.pdf p.511]" in content


def test_internal_tasks_skip_corpus_web_and_sources():
    client, prompts = chat_client({"WEB_SEARCH_MODE": "always"}, COVERED)
    task = "### Task:\nGenerate a title.\n<chat_history>\nUSER: ¿Qué es Giribaile?\n</chat_history>"
    content = ask(client, task).json()["choices"][0]["message"]["content"]
    assert content == "respuesta"
    assert "CONTEXTO" not in prompts[0] and "FUENTES WEB" not in prompts[0]



# ---------- visualización de las fuentes ----------

@pytest.mark.parametrize("display", ["list", "collapsed", "hidden"])
def test_sources_display(display):
    client, _ = chat_client({}, NOT_COVERED, sources_display=display)
    content = ask(client, "¿Qué es la Torre Eiffel?").json()["choices"][0]["message"]["content"]
    if display == "list":
        assert "**Fuentes**\n- [ruiz.pdf p.12]" in content
        assert "**Fuentes web (no verificadas)**" in content
    elif display == "collapsed":
        assert "<details><summary>Fuentes (1)</summary>" in content
        assert "<details><summary>Fuentes web (no verificadas) (2)</summary>" in content
        assert "**Fuentes**" not in content
    else:
        assert content == "respuesta"


def test_sources_display_is_validated():
    from backend.api.chat import parse_sources_display

    assert parse_sources_display(None) == "hidden"
    assert parse_sources_display("") == "hidden"
    assert parse_sources_display(" Collapsed ") == "collapsed"
    with pytest.raises(ValueError):
        parse_sources_display("siempre")
