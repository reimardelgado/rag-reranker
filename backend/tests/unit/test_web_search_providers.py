import asyncio
import json
import logging

import httpx
import pytest

from backend import web_search as ws
from backend import web_search_providers as providers
from backend.web_search_gate import WebSearchConfigError


KEY = "AIza-clave-de-prueba-0123456789"


def run(coro):
    return asyncio.run(coro)


def transport(handler):
    return httpx.MockTransport(handler)


def json_response(status, body):
    return lambda request: httpx.Response(status, json=body)


# ---------- configuración ----------

def test_provider_settings_defaults():
    config = ws.WebSearchConfig.from_environ({})
    assert config.searxng_url == "http://searxng:8080"
    assert config.searxng_language == "es"
    assert config.gemini_model == "gemini-3.1-flash-lite"
    assert config.gemini_api_key is None


@pytest.mark.parametrize(
    "environ",
    [
        {"WEB_SEARCH_PROVIDER": "gemini"},  # sin clave
        {"WEB_SEARCH_SEARXNG_URL": "searxng:8080"},
        {"WEB_SEARCH_SEARXNG_LANGUAGE": "español"},
        {"WEB_SEARCH_GEMINI_MODEL": "modelo raro"},
        {"GEMINI_API_KEY": "con espacio"},
    ],
)
def test_rejects_invalid_provider_settings(environ):
    with pytest.raises(WebSearchConfigError):
        ws.WebSearchConfig.from_environ(environ)


def test_build_provider_creates_real_adapters():
    searx = ws.build_provider(ws.WebSearchConfig.from_environ(
        {"WEB_SEARCH_PROVIDER": "searxng", "WEB_SEARCH_SEARXNG_URL": "http://localhost:8089/"}
    ))
    assert isinstance(searx, providers.SearxngWebSearchProvider)
    assert searx.base_url == "http://localhost:8089"

    gemini = ws.build_provider(ws.WebSearchConfig.from_environ(
        {"WEB_SEARCH_PROVIDER": "gemini", "GEMINI_API_KEY": KEY, "WEB_SEARCH_GEMINI_MODEL": "gemini-3.5-flash-lite"}
    ))
    assert isinstance(gemini, providers.GeminiWebSearchProvider)
    assert gemini.model == "gemini-3.5-flash-lite"


def test_api_key_never_shown():
    config = ws.WebSearchConfig.from_environ({"WEB_SEARCH_PROVIDER": "gemini", "GEMINI_API_KEY": KEY})
    assert KEY not in repr(config)
    assert KEY not in repr(ws.build_provider(config))


# ---------- SearXNG ----------

SEARX_BODY = {
    "results": [
        {"title": "Giribaile", "url": "https://es.wikipedia.org/wiki/Giribaile", "content": "Oppidum ibérico."},
        {"title": "Duplicado", "url": "https://es.wikipedia.org/wiki/Giribaile", "content": "otra vez"},
        {"title": "Sin texto", "url": "https://example.org/b", "content": ""},
        {"title": "Sin url", "url": "", "content": "x"},
        {"title": "Tercero", "url": "https://example.org/c", "content": "c"},
    ],
    "unresponsive_engines": [],
}


def test_searxng_maps_results_and_sends_json_query():
    seen = {}

    def handler(request):
        seen["url"] = request.url
        return httpx.Response(200, json=SEARX_BODY)

    provider = providers.SearxngWebSearchProvider("http://searxng:8080", "es", transport(handler))
    result = run(provider.search("oppidum de Giribaile", 2))
    assert seen["url"].path == "/search"
    assert seen["url"].params["format"] == "json"
    assert seen["url"].params["q"] == "oppidum de Giribaile"
    assert seen["url"].params["language"] == "es"
    assert [i.url for i in result.items] == ["https://es.wikipedia.org/wiki/Giribaile", "https://example.org/b"]
    assert result.items[1].snippet == "Sin texto"  # sin contenido: usa el título
    assert result.searches_used == 1


def test_searxng_json_disabled_is_a_hard_error():
    provider = providers.SearxngWebSearchProvider("http://s", transport=transport(lambda r: httpx.Response(403)))
    with pytest.raises(ws.WebSearchError) as error:
        run(provider.search("q", 5))
    assert error.value.status_code == 403
    assert "json" in str(error.value)


def test_searxng_all_engines_down_is_an_outage():
    body = {"results": [], "unresponsive_engines": [["google", "CAPTCHA"], ["duckduckgo", "timeout"]]}
    provider = providers.SearxngWebSearchProvider("http://s", transport=transport(json_response(200, body)))
    with pytest.raises(ws.WebSearchError) as error:
        run(provider.search("q", 5))
    assert error.value.status_code == 503
    assert "google" in str(error.value)


def test_searxng_no_results_is_empty_not_error():
    body = {"results": [], "unresponsive_engines": []}
    provider = providers.SearxngWebSearchProvider("http://s", transport=transport(json_response(200, body)))
    assert run(provider.search("q", 5)).items == ()


def test_searxng_network_error():
    def handler(request):
        raise httpx.ConnectError("refused")

    provider = providers.SearxngWebSearchProvider("http://s", transport=transport(handler))
    with pytest.raises(ws.WebSearchError) as error:
        run(provider.search("q", 5))
    assert error.value.status_code is None


# ---------- Gemini ----------

GEMINI_BODY = {
    "candidates": [{
        "content": {"parts": [{"text": "Giribaile es un oppidum ibérico. Está en Vilches."}]},
        "groundingMetadata": {
            "webSearchQueries": ["oppidum Giribaile", "Giribaile Vilches"],
            "searchEntryPoint": {"renderedContent": "<div></div>"},
            "groundingChunks": [
                {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/A", "title": "wikipedia.org"}},
                {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/B", "title": "jaenhoy.es"}},
                {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/C", "title": "sin-citar.com"}},
            ],
            "groundingSupports": [
                {"segment": {"startIndex": 0, "endIndex": 32, "text": "Giribaile es un oppidum ibérico."},
                 "groundingChunkIndices": [0, 1]},
                {"segment": {"startIndex": 33, "endIndex": 50, "text": "Está en Vilches."},
                 "groundingChunkIndices": [1, 7]},
            ],
        },
    }]
}


def test_gemini_request_shape_and_grounded_items():
    seen = {}

    def handler(request):
        seen["request"] = request
        return httpx.Response(200, json=GEMINI_BODY)

    provider = providers.GeminiWebSearchProvider(KEY, "gemini-3.1-flash-lite", transport=transport(handler))
    result = run(provider.search("¿Dónde está Giribaile?", 5))

    request = seen["request"]
    assert request.url.path.endswith("/models/gemini-3.1-flash-lite:generateContent")
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)
    payload = json.loads(request.content)
    assert payload["tools"] == [{"google_search": {}}]
    assert "¿Dónde está Giribaile?" in payload["contents"][0]["parts"][0]["text"]

    assert [i.title for i in result.items] == ["wikipedia.org", "jaenhoy.es"]  # el chunk sin citar se descarta
    assert result.items[0].snippet == "Giribaile es un oppidum ibérico."
    assert result.items[1].snippet == "Giribaile es un oppidum ibérico. Está en Vilches."
    assert result.searches_used == 2


def test_gemini_respects_max_results():
    result = providers.parse_gemini_grounding(GEMINI_BODY, 1)
    assert len(result.items) == 1


def test_gemini_without_grounding_returns_nothing():
    body = {"candidates": [{"content": {"parts": [{"text": "No sé."}]}}]}
    result = providers.parse_gemini_grounding(body, 5)
    assert result.items == () and result.searches_used == 1


def test_gemini_blocked_prompt():
    with pytest.raises(ws.WebSearchError) as error:
        providers.parse_gemini_grounding({"promptFeedback": {"blockReason": "SAFETY"}}, 5)
    assert error.value.status_code == 422


@pytest.mark.parametrize(
    "status, message, expected",
    [
        (400, "API key not valid. Please pass a valid API key.", 401),
        (429, "Resource has been exhausted", 429),
        (403, "Permission denied", 403),
        (500, "Internal error", 500),
    ],
)
def test_gemini_errors_keep_status_and_hide_key(status, message, expected):
    body = {"error": {"code": status, "message": message, "status": "X"}}
    provider = providers.GeminiWebSearchProvider(KEY, "m1", transport=transport(json_response(status, body)))
    with pytest.raises(ws.WebSearchError) as error:
        run(provider.search("q", 5))
    assert error.value.status_code == expected
    assert KEY not in str(error.value)


# ---------- integración con el servicio ----------

def test_service_with_searxng_counts_and_caches():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json=SEARX_BODY)

    config = ws.WebSearchConfig.from_environ({"WEB_SEARCH_GATE_SHADOW": "false", "WEB_SEARCH_PROVIDER": "searxng"})
    provider = providers.SearxngWebSearchProvider(config.searxng_url, transport=transport(handler))
    service = ws.WebSearchService(config, provider, logging.getLogger("t"))
    not_covered = [(-9.0, "[x.pdf p.1]\nLa cerámica ibérica de la campiña de Jaén.")]

    first = run(service.resolve("¿Quién fundó Cartago Nova?", not_covered))
    second = run(service.resolve("¿quién fundó cartago nova?", not_covered))
    assert first.web_items and second.web_items == first.web_items
    assert calls["n"] == 1
    assert service.status()["proveedor"] == "searxng"


def test_service_bad_gemini_key_opens_breaker_until_reset():
    body = {"error": {"code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT"}}
    config = ws.WebSearchConfig.from_environ(
        {"WEB_SEARCH_GATE_SHADOW": "false", "WEB_SEARCH_PROVIDER": "gemini", "GEMINI_API_KEY": KEY}
    )
    provider = providers.GeminiWebSearchProvider(KEY, "m1", transport=transport(json_response(400, body)))
    service = ws.WebSearchService(config, provider, logging.getLogger("t"))
    outcome = run(service.resolve("¿Quién fundó Cartago Nova?", [(-9.0, "[x.pdf p.1]\nOtra cosa.")]))
    assert outcome.abstain_message == ws.ABSTAIN_WEB_UNAVAILABLE
    assert service.status()["disyuntor"]["estado"] == "abierto_hasta_reinicio"
