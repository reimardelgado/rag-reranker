"""Internal-sufficiency gate for the text route ("internal first, web conditioned").

The internal corpus is the verified source.  Before any external search is
considered, this gate decides whether the reranked internal evidence is
enough to answer the question:

* ``WEB_SEARCH_MODE=off``: internal only; insufficient evidence means the
  assistant abstains.
* ``WEB_SEARCH_MODE=fallback`` (default): search the web only when the
  internal evidence is insufficient.
* ``WEB_SEARCH_MODE=always``: always add the web as a secondary source, still
  after the internal evidence.

In shadow mode (``WEB_SEARCH_GATE_SHADOW=true``, the default) the gate never
changes the response: it only logs what it would have done ("habría buscado
fuera" / "me habría abstenido").  With shadow off, ``web_search.py`` enforces
the decision.

Sufficiency combines two signals:

1. Reranker scores (cross-encoder logits): blocks scoring at or above
   ``WEB_SEARCH_MIN_RERANK_SCORE`` are *supporting*; at least
   ``WEB_SEARCH_MIN_SUPPORTING_BLOCKS`` are required.
2. Lexical subject coverage: the supporting blocks together must mention at
   least ``WEB_SEARCH_SUBJECT_COVERAGE`` of the question's content words.
   This catches the case where retrieval returns plausible but off-subject
   chunks (e.g. a place that is not in the corpus).

Without reranker scores (reranker disabled or failing) only the lexical
signal is available; the decision is still made, and the reason says so.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import enum
import math
import re

try:
    from backend.grounding.retrieval_evidence import _STOPWORDS, _fold
except ImportError:  # Docker runs the backend modules as top-level imports.
    from grounding.retrieval_evidence import _STOPWORDS, _fold


class WebSearchMode(str, enum.Enum):
    OFF = "off"
    FALLBACK = "fallback"
    ALWAYS = "always"


def restricted_mode(mode: WebSearchMode, *, allow_web: bool) -> WebSearchMode:
    """Per-request restriction (e.g. a widget site with web search disabled).

    It can only narrow the global mode, never widen it: ``allow_web=False``
    forces ``off``; ``allow_web=True`` keeps the global mode, so a global
    ``off`` stays authoritative.
    """

    return mode if allow_web else WebSearchMode.OFF


class GateAction(str, enum.Enum):
    INTERNAL = "internal"  # answer from the corpus only
    WEB = "web"  # internal first, plus web as a secondary, unverified source
    ABSTAIN = "abstain"  # not enough internal evidence and web is off


class WebSearchConfigError(ValueError):
    """Invalid ``WEB_SEARCH_*`` configuration (raised at startup)."""


@dataclass(frozen=True)
class WebSearchGateConfig:
    mode: WebSearchMode = WebSearchMode.FALLBACK
    shadow: bool = True
    # Defaults calibrated on 2026-12-09 against the 2476-chunk corpus with
    # BAAI/bge-reranker-base, whose logits run low for Spanish text: relevant
    # chunks often score between -6 and 0 (see calibrate_web_gate.py).
    min_rerank_score: float = -6.0
    min_supporting_blocks: int = 1
    subject_coverage: float = 0.8

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> "WebSearchGateConfig":
        def raw(name: str) -> str | None:
            value = environ.get(name)
            if value is None or not value.strip():
                return None
            return value.strip()

        mode_raw = (raw("WEB_SEARCH_MODE") or cls.mode.value).lower()
        try:
            mode = WebSearchMode(mode_raw)
        except ValueError:
            raise WebSearchConfigError(
                f"WEB_SEARCH_MODE inválido: {mode_raw!r} (usa off, fallback o always)"
            ) from None

        shadow_raw = (raw("WEB_SEARCH_GATE_SHADOW") or "true").lower()
        if shadow_raw not in {"true", "false"}:
            raise WebSearchConfigError(
                f"WEB_SEARCH_GATE_SHADOW debe ser true o false, no {shadow_raw!r}"
            )

        def number(name: str, default: float, cast, low: float, high: float):
            value = raw(name)
            if value is None:
                return default
            try:
                parsed = cast(value)
            except ValueError:
                raise WebSearchConfigError(f"{name} no es un número: {value!r}") from None
            if not math.isfinite(parsed) or not low <= parsed <= high:
                raise WebSearchConfigError(f"{name} debe estar en [{low}, {high}], no {value!r}")
            return parsed

        return cls(
            mode=mode,
            shadow=shadow_raw == "true",
            min_rerank_score=number(
                "WEB_SEARCH_MIN_RERANK_SCORE", cls.min_rerank_score, float, -20.0, 20.0
            ),
            min_supporting_blocks=number(
                "WEB_SEARCH_MIN_SUPPORTING_BLOCKS", cls.min_supporting_blocks, int, 1, 32
            ),
            subject_coverage=number(
                "WEB_SEARCH_SUBJECT_COVERAGE", cls.subject_coverage, float, 0.0, 1.0
            ),
        )


@dataclass(frozen=True)
class ScoredBlock:
    block: str
    score: float | None  # reranker logit; None when no reranker score exists


@dataclass(frozen=True)
class SufficiencyDecision:
    action: GateAction
    sufficient: bool
    reason: str
    top_score: float | None
    supporting_blocks: int
    terms: tuple[str, ...]
    missing_terms: tuple[str, ...]

    def as_log_fields(self) -> dict[str, object]:
        return {
            "accion": self.action.value,
            "suficiente": self.sufficient,
            "motivo": self.reason,
            "puntaje_max": None if self.top_score is None else round(self.top_score, 3),
            "bloques_apoyo": self.supporting_blocks,
            "terminos": list(self.terms),
            "faltan": list(self.missing_terms),
        }


# Question framing and auxiliary verbs: they never name the subject.
_QUESTION_WORDS = frozenset(
    {
        "cual", "cuales", "cuando", "cuanto", "cuanta", "cuantos", "cuantas",
        "donde", "adonde", "quien", "quienes", "como", "porque", "por", "que",
        "es", "son", "era", "eran", "fue", "fueron", "ser", "estaba", "estaban",
        "esta", "estan", "hay", "habia", "tiene", "tenia", "tuvo", "puede",
        "explica", "explicame", "dime", "describe", "describeme", "resume",
        "resumeme", "cuentame", "habla", "hablame", "sabes", "conoces",
        "informacion", "datos", "acerca", "respecto", "segun", "corpus",
        "documento", "documentos", "the", "what", "where", "when", "who", "which",
        "how", "why", "is", "are", "was", "were", "does", "did", "tell",
        "el", "la", "los", "las", "lo", "un", "una", "unos", "unas", "de", "del",
        "a", "y", "o", "e", "u", "ni", "me", "nos", "te", "le", "les", "mi",
        "tu", "of", "an", "and", "or", "dice", "dicen", "decir", "trata",
        "tratan", "sabe", "saber", "conocer", "quiero", "please",
        # "busca en internet ..." asks for the web; it is not the subject.
        "busca", "buscar", "buscame", "busques", "internet", "web", "google",
        "online", "linea", "search", "red",
    }
)
# Greeting and courtesy words: they can precede a real question ("hola, ¿qué
# es Giribaile?") but never name its subject.
_COURTESY_WORDS = frozenset(
    {
        "hola", "holi", "buenas", "buenos", "saludos", "hey", "ey", "hi",
        "hello", "gracias", "thanks", "thank", "ok", "okay", "vale", "perfecto",
        "genial", "adios", "chao", "bye", "porfa", "porfavor", "favor",
    }
)
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def _stem(token: str) -> str:
    """Plural/gender folding for matching question words against chunks.

    Drops one trailing ``s`` and then one trailing ``a``/``e``/``o`` (or the
    Latin ``um``), so ``fase``/``fases`` -> ``fas``, ``ciudad``/``ciudades``
    -> ``ciudad`` and ``oppidum``/``oppida`` -> ``oppid``.
    """

    if len(token) > 3 and token.endswith("s"):
        token = token[:-1]
    if len(token) > 5 and token.endswith("um"):
        return token[:-2]
    if len(token) > 3 and token[-1] in "aeo":
        token = token[:-1]
    return token


def question_terms(query: str) -> tuple[str, ...]:
    """Stemmed content words of a text question, in order, without duplicates."""

    terms: list[str] = []
    for token in _TOKEN.findall(_fold(query)):
        if token in _QUESTION_WORDS or token in _STOPWORDS or token in _COURTESY_WORDS:
            continue
        if len(token) < 3 and not token.isdigit():
            continue
        stem = _stem(token)
        if stem not in terms:
            terms.append(stem)
    return tuple(terms)


def _block_stems(blocks: Sequence[str]) -> set[str]:
    stems: set[str] = set()
    for block in blocks:
        stems |= {_stem(token) for token in _TOKEN.findall(_fold(block))}
    return stems


def assess_sufficiency(
    query: str, scored_blocks: Sequence[ScoredBlock], config: WebSearchGateConfig
) -> SufficiencyDecision:
    terms = question_terms(query)
    scores = [item.score for item in scored_blocks if item.score is not None]
    top_score = max(scores) if scores else None

    if scores:
        supporting = [
            item.block
            for item in scored_blocks
            if item.score is not None and item.score >= config.min_rerank_score
        ]
    else:
        supporting = [item.block for item in scored_blocks]

    present = _block_stems(supporting)
    missing = tuple(term for term in terms if term not in present)
    required = max(1, math.ceil(config.subject_coverage * len(terms) - 1e-9)) if terms else 0
    covered = len(terms) - len(missing) >= required

    if not scored_blocks:
        sufficient, reason = False, "sin_bloques"
    elif scores and len(supporting) < config.min_supporting_blocks:
        sufficient, reason = False, "puntaje_bajo"
    elif not scores and len(supporting) < config.min_supporting_blocks:
        sufficient, reason = False, "pocos_bloques_sin_puntaje"
    elif terms and not covered:
        sufficient, reason = False, "tema_no_cubierto"
    else:
        sufficient = True
        reason = "suficiente" if scores else "suficiente_sin_puntaje"
        if not terms:
            reason += "_sin_terminos"

    if config.mode is WebSearchMode.ALWAYS:
        action = GateAction.WEB
    elif sufficient:
        action = GateAction.INTERNAL
    elif config.mode is WebSearchMode.FALLBACK:
        action = GateAction.WEB
    else:
        action = GateAction.ABSTAIN

    return SufficiencyDecision(
        action=action,
        sufficient=sufficient,
        reason=reason,
        top_score=top_score,
        supporting_blocks=len(supporting),
        terms=terms,
        missing_terms=missing,
    )


_SHADOW_MESSAGES = {
    GateAction.INTERNAL: "solo corpus interno",
    GateAction.WEB: "habría buscado fuera",
    GateAction.ABSTAIN: "me habría abstenido",
}


_FORCE_WEB = re.compile(
    r"\b(?:en|por|de) internet\b|\ben la (?:web|red)\b|\ben google\b"
    r"|\bonline\b|\bsearch the web\b|\bon the internet\b"
)


def wants_web(query: str) -> bool:
    """The user explicitly asks to search the internet ("busca en internet ...")."""

    return _FORCE_WEB.search(_fold(query)) is not None


def is_internal_task(query: str) -> bool:
    """Open WebUI background tasks (title, tags, follow-ups) are not questions."""

    return query.lstrip().startswith("### Task:")


# Words that make up greetings, thanks and acknowledgements.  A message made
# only of these words is small talk: it never needs evidence, so it must not
# trigger a (paid) web search.
_SMALL_TALK_WORDS = frozenset(
    {
        "hola", "holi", "buenas", "buenos", "buen", "dia", "dias", "tarde",
        "tardes", "noche", "noches", "saludos", "hey", "ey", "hi", "hello",
        "gracias", "muchas", "mil", "thanks", "thank", "you", "ok", "okay",
        "vale", "perfecto", "genial", "estupendo", "excelente", "bien", "muy",
        "si", "no", "claro", "entendido", "de", "acuerdo", "nada", "adios",
        "chao", "hasta", "luego", "pronto", "manana", "bye", "que", "tal",
        "como", "estas", "esta", "va", "todo", "usted", "y", "tu", "a",
    }
)
_SMALL_TALK_MAX_WORDS = 6


def is_small_talk(query: str) -> bool:
    """Greetings, thanks or acknowledgements with no question content."""

    tokens = _TOKEN.findall(_fold(query))
    return (
        0 < len(tokens) <= _SMALL_TALK_MAX_WORDS
        and all(token in _SMALL_TALK_WORDS for token in tokens)
    )


def observe_in_shadow(
    query: str,
    scored_blocks: Sequence[ScoredBlock],
    config: WebSearchGateConfig,
    logger,
) -> SufficiencyDecision | None:
    """Assess and log the decision without affecting the response."""

    if is_internal_task(query):
        return None
    if is_small_talk(query):
        logger.info("[web-gate] sombra modo=%s: conversacional, no se evalúa", config.mode.value)
        return None
    try:
        decision = assess_sufficiency(query, scored_blocks, config)
    except Exception as exc:  # shadow mode must never break the text route
        logger.warning("[web-gate] error evaluando suficiencia: %s", exc)
        return None
    logger.info(
        "[web-gate] sombra modo=%s: %s %s",
        config.mode.value,
        _SHADOW_MESSAGES[decision.action],
        decision.as_log_fields(),
    )
    return decision
