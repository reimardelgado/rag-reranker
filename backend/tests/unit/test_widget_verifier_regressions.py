"""Regressions from the independent T4 verification (A1, A2)."""

from backend.api.chat import _openai_error
from backend.providers.base import ProviderUnavailable
from backend.widget_api import _safe_origins

LEAK = "sk-secret-provider-detail"


def test_provider_error_frame_never_echoes_provider_text():
    body = _openai_error(ProviderUnavailable(LEAK), "req-1")
    assert LEAK not in str(body)
    assert body["error"]["code"] == "PROVIDER_UNAVAILABLE"
    assert body["error"]["message"].startswith("No se pudo completar la respuesta")


def test_hand_edited_origins_cannot_inject_csp_directives():
    stored = ["https://a.es", "https://a.es; script-src * *", "javascript:alert(1)", "HTTPS://B.ES:443"]
    assert _safe_origins(stored) == ["https://a.es", "https://b.es"]
