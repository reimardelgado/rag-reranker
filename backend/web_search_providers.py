"""Real web search providers for :mod:`web_search` (phase 2, adapters).

Two adapters, chosen with ``WEB_SEARCH_PROVIDER``:

* ``searxng``: a self-hosted SearXNG metasearch instance (Docker service
  ``searxng``, compose profile ``searxng``).  Free and keyless; it returns the
  raw results of public engines, whose quality varies and which may throttle it.
* ``gemini``: the Gemini API (AI Studio) with *Grounding with Google Search*.
  Needs a paid ``GEMINI_API_KEY``.  Gemini 3+ bills every search query the
  model decides to run (5,000 free a month, then $14 per 1,000; checked
  2026-12-14), so one chat turn may cost more than one search.

Both turn the provider's answer into :class:`WebItem` (title, url, snippet) and
raise :class:`WebSearchError` with the HTTP status on failure, so the cache,
budget and circuit breaker of :class:`web_search.WebSearchService` apply as is.
Credentials never reach the logs or error messages.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

try:
    from backend.web_search import WebItem, WebSearchError, WebSearchResult
except ImportError:  # Docker runs the backend modules as top-level imports.
    from web_search import WebItem, WebSearchError, WebSearchResult


def _error_detail(response: httpx.Response) -> str:
    """Short, credential-free description of a provider error response."""
    try:
        body = response.json()
    except ValueError:
        return response.reason_phrase or "error"
    if isinstance(body, Mapping):
        error = body.get("error")
        if isinstance(error, Mapping):
            message = str(error.get("message") or error.get("status") or "error")
            return message[:300]
    return response.reason_phrase or "error"


# ================== SearXNG ==================


class SearxngWebSearchProvider:
    """Queries ``<base_url>/search?format=json`` of a SearXNG instance.

    The instance must allow the ``json`` output format (``searxng/settings.yml``
    in this repository does).
    """

    name = "searxng"

    def __init__(
        self,
        base_url: str,
        language: str = "es",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.language = language
        self._transport = transport

    async def search(self, query: str, max_results: int) -> WebSearchResult:
        params = {
            "q": query,
            "format": "json",
            "language": self.language,
            "safesearch": "1",
            "categories": "general",
        }
        async with httpx.AsyncClient(transport=self._transport, timeout=None) as client:
            try:
                response = await client.get(f"{self.base_url}/search", params=params)
            except httpx.HTTPError as exc:
                raise WebSearchError(f"SearXNG no responde: {type(exc).__name__}") from None
        if response.status_code == 403:
            raise WebSearchError(
                "SearXNG rechaza el formato JSON (habilitar 'json' en search.formats de settings.yml)",
                status_code=403,
            )
        if response.status_code != 200:
            raise WebSearchError(f"SearXNG: {_error_detail(response)}", status_code=response.status_code)
        try:
            body = response.json()
        except ValueError:
            raise WebSearchError("SearXNG devolvió una respuesta que no es JSON", status_code=502) from None

        items: list[WebItem] = []
        seen: set[str] = set()
        for raw in body.get("results") or []:
            if not isinstance(raw, Mapping):
                continue
            url = str(raw.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            title = str(raw.get("title") or "").strip()
            snippet = str(raw.get("content") or "").strip() or title
            items.append(WebItem(title=title or url, url=url, snippet=snippet))
            if len(items) >= max_results:
                break

        if not items and body.get("unresponsive_engines"):
            # Every engine failed (blocked, CAPTCHA, timeout): treat it as an
            # outage so the breaker backs off instead of hammering them.
            engines = ", ".join(
                str(entry[0]) if isinstance(entry, (list, tuple)) and entry else str(entry)
                for entry in body["unresponsive_engines"]
            )
            raise WebSearchError(f"buscadores sin respuesta en SearXNG: {engines}"[:300], status_code=503)
        return WebSearchResult(items=tuple(items), searches_used=1)


# ================== Gemini API (Grounding with Google Search) ==================

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"

_GEMINI_PROMPT = (
    "Busca en internet información fiable y actual para responder a la consulta "
    "siguiente. Responde en español con un resumen breve y factual (máximo 8 "
    "frases) que solo contenga datos respaldados por las fuentes encontradas; "
    "si no encuentras nada fiable, dilo.\n\nConsulta: {query}"
)


class GeminiWebSearchProvider:
    """Gemini ``generateContent`` with the ``google_search`` tool.

    The grounded answer is split back into sources: every grounding chunk
    (``groundingChunks[i].web``: Google redirect ``uri`` and site ``title``)
    becomes one :class:`WebItem` whose snippet is the text of the answer
    segments that cite it (``groundingSupports``).  Chunks that no segment
    cites are dropped, so a snippet is always text the model attributed to
    that source.  ``searches_used`` is the number of ``webSearchQueries``
    (at least 1): an estimate, since the API does not return the billed count.
    """

    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = GEMINI_API_BASE,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._transport = transport

    def __repr__(self) -> str:  # never show the key
        return f"GeminiWebSearchProvider(model={self.model!r})"

    async def search(self, query: str, max_results: int) -> WebSearchResult:
        payload = {
            "contents": [{"role": "user", "parts": [{"text": _GEMINI_PROMPT.format(query=query)}]}],
            "tools": [{"google_search": {}}],
        }
        url = f"{self.base_url}/models/{self.model}:generateContent"
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}
        async with httpx.AsyncClient(transport=self._transport, timeout=None) as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                raise WebSearchError(f"Gemini no responde: {type(exc).__name__}") from None
        if response.status_code != 200:
            detail = _error_detail(response)
            status = response.status_code
            # An invalid key comes back as 400 INVALID_ARGUMENT: treat it as a
            # credentials error so the breaker stays open until a manual reset.
            if status == 400 and "api key" in detail.lower():
                status = 401
            raise WebSearchError(f"Gemini: {detail}", status_code=status)
        try:
            body = response.json()
        except ValueError:
            raise WebSearchError("Gemini devolvió una respuesta que no es JSON", status_code=502) from None
        return parse_gemini_grounding(body, max_results)


def parse_gemini_grounding(body: Mapping[str, Any], max_results: int) -> WebSearchResult:
    candidates = body.get("candidates") or []
    if not candidates or not isinstance(candidates[0], Mapping):
        reason = (body.get("promptFeedback") or {}).get("blockReason")
        if reason:
            raise WebSearchError(f"Gemini bloqueó la consulta ({reason})", status_code=422)
        return WebSearchResult(items=(), searches_used=1)

    metadata = candidates[0].get("groundingMetadata") or {}
    queries = [q for q in metadata.get("webSearchQueries") or [] if isinstance(q, str) and q.strip()]
    searches_used = max(1, len(queries))
    chunks = metadata.get("groundingChunks") or []

    cited_text: dict[int, list[str]] = {}
    for support in metadata.get("groundingSupports") or []:
        if not isinstance(support, Mapping):
            continue
        text = str((support.get("segment") or {}).get("text") or "").strip()
        if not text:
            continue
        for index in support.get("groundingChunkIndices") or []:
            if isinstance(index, int) and 0 <= index < len(chunks):
                texts = cited_text.setdefault(index, [])
                if text not in texts:
                    texts.append(text)

    items: list[WebItem] = []
    seen: set[str] = set()
    for index in sorted(cited_text):
        web = chunks[index].get("web") if isinstance(chunks[index], Mapping) else None
        if not isinstance(web, Mapping):
            continue
        uri = str(web.get("uri") or "").strip()
        if not uri or uri in seen:
            continue
        seen.add(uri)
        title = str(web.get("title") or "").strip() or uri
        items.append(WebItem(title=title, url=uri, snippet=" ".join(cited_text[index])))
        if len(items) >= max_results:
            break
    return WebSearchResult(items=tuple(items), searches_used=searches_used)
