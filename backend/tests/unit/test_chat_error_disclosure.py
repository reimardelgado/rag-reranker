"""The chat bridge must not echo internal exception text to clients (S10)."""

import logging

import httpx
import pytest
from fastapi import FastAPI

from backend.api.chat import ChatDependencies, create_chat_router

LEAK = "secret-internal-detail-42"


def _app():
    async def no_models():
        return []

    async def failing_chat(model, prompt, temperature):
        raise RuntimeError(LEAK)

    dependencies = ChatDependencies(
        get_gemini_models=lambda: [],
        get_ollama_models=no_models,
        retrieve_blocks=lambda query, top_k: [],
        is_ollama_model=lambda model: False,
        call_ollama_chat=lambda model, messages, temperature: failing_chat(
            model, "", temperature
        ),
        call_gemini_chat=failing_chat,
        logger=logging.getLogger("test-chat-error-disclosure"),
        provider_adapter=None,
    )
    app = FastAPI()
    routes = create_chat_router(dependencies, default_model="offline-model", default_top_k=6)
    app.include_router(routes.router)
    return app


@pytest.mark.asyncio
async def test_llm_failure_returns_opaque_502_with_error_id(caplog):
    transport = httpx.ASGITransport(app=_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        with caplog.at_level(logging.ERROR):
            response = await client.post(
                "/v1/chat/completions",
                json={"model": "offline-model", "messages": [{"role": "user", "content": "hola"}]},
            )
    assert response.status_code == 502
    assert LEAK not in response.text
    assert "RuntimeError" not in response.text
    detail = response.json()["detail"]
    assert len(detail["error_id"]) == 32
    assert detail["error_id"] in caplog.text
    assert LEAK in caplog.text
