import logging

import pytest

from backend import retrieval
from backend.web_search_gate import (
    GateAction,
    is_small_talk,
    ScoredBlock,
    WebSearchConfigError,
    WebSearchGateConfig,
    WebSearchMode,
    assess_sufficiency,
    observe_in_shadow,
    question_terms,
)


GIRIBAILE = "[ruiz.pdf p.511]\nEl oppidum de Giribaile domina el valle del Guadalimar."
GIRIBAILE_2 = "[molinos.pdf p.40]\nGiribaile fue un oppidum ibero fortificado."
OFF_TOPIC = "[ruiz.pdf p.12]\nLa cerámica ibérica de la campiña de Jaén."


def blocks(*pairs):
    return [ScoredBlock(block=b, score=s) for (s, b) in pairs]


# ---------- configuración ----------

def test_defaults_are_fallback_in_shadow():
    config = WebSearchGateConfig.from_environ({})
    assert config.mode is WebSearchMode.FALLBACK
    assert config.shadow is True
    assert config.min_supporting_blocks == 1
    assert config.min_rerank_score == -6.0
    assert config.subject_coverage == 0.8


def test_parses_values():
    config = WebSearchGateConfig.from_environ(
        {
            "WEB_SEARCH_MODE": " OFF ",
            "WEB_SEARCH_MIN_RERANK_SCORE": "-1.5",
            "WEB_SEARCH_MIN_SUPPORTING_BLOCKS": "3",
            "WEB_SEARCH_SUBJECT_COVERAGE": "1",
        }
    )
    assert config.mode is WebSearchMode.OFF
    assert config.min_rerank_score == -1.5
    assert config.min_supporting_blocks == 3
    assert config.subject_coverage == 1.0


@pytest.mark.parametrize(
    "environ",
    [
        {"WEB_SEARCH_MODE": "sometimes"},
        {"WEB_SEARCH_GATE_SHADOW": "quizá"},
        {"WEB_SEARCH_GATE_SHADOW": "false"},
        {"WEB_SEARCH_MIN_RERANK_SCORE": "nan"},
        {"WEB_SEARCH_MIN_RERANK_SCORE": "abc"},
        {"WEB_SEARCH_MIN_SUPPORTING_BLOCKS": "0"},
        {"WEB_SEARCH_MIN_SUPPORTING_BLOCKS": "2.5"},
        {"WEB_SEARCH_SUBJECT_COVERAGE": "1.2"},
    ],
)
def test_rejects_invalid_configuration(environ):
    with pytest.raises(WebSearchConfigError):
        WebSearchGateConfig.from_environ(environ)


# ---------- términos de la pregunta ----------

def test_question_terms_drop_framing_and_fold_accents():
    assert question_terms("¿Dónde estaba Iliturgi y cuándo fue destruida?") == (
        "iliturgi",
        "destruid",
    )
    assert question_terms("¿Qué es un oppidum?") == ("oppid",)
    assert question_terms("¿Qué dice la tesis sobre los oppida?") == ("tesi", "oppid")


@pytest.mark.parametrize(
    "singular, plural",
    [("fase", "fases"), ("ciudad", "ciudades"), ("oppidum", "oppida"), ("ibero", "iberas")],
)
def test_singular_and_plural_share_a_stem(singular, plural):
    assert question_terms(singular) == question_terms(plural)


# ---------- decisión ----------

def test_sufficient_when_two_strong_blocks_cover_subject():
    decision = assess_sufficiency(
        "¿Qué es el oppidum de Giribaile?",
        blocks((3.2, GIRIBAILE), (1.1, GIRIBAILE_2), (-9.0, OFF_TOPIC)),
        WebSearchGateConfig(),
    )
    assert decision.sufficient
    assert decision.action is GateAction.INTERNAL
    assert decision.reason == "suficiente"
    assert decision.supporting_blocks == 2
    assert decision.top_score == 3.2


def test_low_scores_trigger_web_in_fallback_and_abstain_when_off():
    scored = blocks((-7.0, GIRIBAILE), (-8.0, OFF_TOPIC))
    fallback = assess_sufficiency("Giribaile", scored, WebSearchGateConfig())
    off = assess_sufficiency(
        "Giribaile", scored, WebSearchGateConfig(mode=WebSearchMode.OFF)
    )
    assert (fallback.reason, fallback.action) == ("puntaje_bajo", GateAction.WEB)
    assert (off.reason, off.action) == ("puntaje_bajo", GateAction.ABSTAIN)


def test_uncovered_subject_is_insufficient_even_with_high_scores():
    decision = assess_sufficiency(
        "¿Qué es la Torre Eiffel?",
        blocks((2.0, OFF_TOPIC), (1.5, GIRIBAILE)),
        WebSearchGateConfig(),
    )
    assert decision.reason == "tema_no_cubierto"
    assert decision.missing_terms == ("torr", "eiffel")
    assert decision.action is GateAction.WEB


def test_always_mode_searches_even_when_sufficient():
    decision = assess_sufficiency(
        "Giribaile oppidum",
        blocks((3.0, GIRIBAILE), (2.0, GIRIBAILE_2)),
        WebSearchGateConfig(mode=WebSearchMode.ALWAYS),
    )
    assert decision.sufficient
    assert decision.action is GateAction.WEB


def test_no_blocks_is_insufficient():
    decision = assess_sufficiency("Giribaile", [], WebSearchGateConfig())
    assert (decision.sufficient, decision.reason) == (False, "sin_bloques")


def test_without_scores_only_lexical_signal_is_used():
    decision = assess_sufficiency(
        "Giribaile", blocks((None, GIRIBAILE), (None, OFF_TOPIC)), WebSearchGateConfig()
    )
    assert decision.top_score is None
    assert decision.reason == "suficiente_sin_puntaje"


# ---------- sombra ----------

def test_shadow_logs_and_skips_internal_tasks(caplog):
    logger = logging.getLogger("test-web-gate")
    with caplog.at_level(logging.INFO, logger="test-web-gate"):
        assert observe_in_shadow("### Task: genera un título", [], WebSearchGateConfig(), logger) is None
        decision = observe_in_shadow("Giribaile", [], WebSearchGateConfig(), logger)
    assert decision.action is GateAction.WEB
    assert len(caplog.records) == 1
    assert "habría buscado fuera" in caplog.records[0].getMessage()


def test_shadow_never_raises(monkeypatch):
    import backend.web_search_gate as gate

    def boom(*args, **kwargs):
        raise RuntimeError("fallo")

    monkeypatch.setattr(gate, "assess_sufficiency", boom)
    logger = logging.getLogger("test-web-gate")
    assert gate.observe_in_shadow("Giribaile", [], WebSearchGateConfig(), logger) is None


# ---------- recuperación con puntajes ----------

class _Embedder:
    def encode(self, texts, normalize_embeddings=True):
        class _Vec(list):
            def tolist(self):
                return list(self)

        return _Vec([[0.0]])


class _Collection:
    def query(self, **kwargs):
        return {
            "documents": [["Giribaile oppidum", "cerámica ibérica"]],
            "metadatas": [[{"source": "a.pdf", "page": 1}, {"source": "b.pdf", "page": 2}]],
            "distances": [[0.1, 0.2]],
        }


def _retrieval_kwargs():
    return dict(
        get_embedder=_Embedder,
        collection=_Collection(),
        bm25=None,
        lex_corpus=[],
        lex_meta=[],
        logger=logging.getLogger("test-web-gate"),
    )


def test_scored_and_plain_chat_retrieval_return_the_same_blocks():
    def rerank_scored(query, blocks, keep_top_k):
        return [(float(len(b)), b) for b in sorted(blocks, key=len, reverse=True)][:keep_top_k]

    def rerank_blocks(query, blocks, keep_top_k):
        return [b for _, b in rerank_scored(query, blocks, keep_top_k)]

    scored = retrieval.retrieve_chat_blocks_scored(
        "Giribaile", 6, rerank_scored=rerank_scored, **_retrieval_kwargs()
    )
    plain = retrieval.retrieve_chat_blocks(
        "Giribaile", 6, rerank_blocks=rerank_blocks, **_retrieval_kwargs()
    )
    assert [b for _, b in scored] == plain
    assert all(isinstance(s, float) for s, _ in scored)
    assert len(plain) == 2


def test_scored_chat_retrieval_returns_empty_on_failure():
    def rerank_scored(query, blocks, keep_top_k):
        raise RuntimeError("reranker caído")

    assert (
        retrieval.retrieve_chat_blocks_scored(
            "Giribaile", 6, rerank_scored=rerank_scored, **_retrieval_kwargs()
        )
        == []
    )


# ---------- mensajes conversacionales ----------

@pytest.mark.parametrize(
    "query",
    ["hola", "¡Hola!", "Buenos días", "buenas tardes", "¿Qué tal?", "hola, ¿cómo estás?",
     "Muchas gracias", "ok", "Vale, perfecto", "adiós, hasta luego", "thanks"],
)
def test_small_talk_is_recognised(query):
    assert is_small_talk(query)


@pytest.mark.parametrize(
    "query",
    ["hola, ¿qué es Giribaile?", "gracias, ¿y dónde estaba Iltiraka?", "Giribaile",
     "¿Qué es la Torre Eiffel?", "", "?"],
)
def test_questions_are_not_small_talk(query):
    assert not is_small_talk(query)


def test_courtesy_words_are_not_subject_terms():
    assert question_terms("Hola, ¿qué es Giribaile? Gracias") == ("giribail",)


def test_shadow_skips_small_talk(caplog):
    logger = logging.getLogger("test-web-gate")
    with caplog.at_level(logging.INFO, logger="test-web-gate"):
        assert observe_in_shadow("¡Hola!", [], WebSearchGateConfig(), logger) is None
    assert "conversacional" in caplog.records[0].getMessage()
    assert "habría buscado fuera" not in caplog.text
