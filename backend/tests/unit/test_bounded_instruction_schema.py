import pytest

from backend.grounding.builder import (
    MAX_FACTS,
    MAX_LIST_ITEMS,
    GroundedInstructionBuilder,
    _INSTRUCTION_SCHEMA,
    bounded_instruction_schema,
)
from backend.grounding.evidence import build_evidence_packet
from backend.providers.base import MalformedProviderResponse

from backend.tests.unit.test_grounding_instruction import _items
from backend.tests.unit.test_ollama_native_adapter import FORCE, TOOL, Recorder, _adapter, _events, _reply, _request


def _packet():
    return build_evidence_packet("Genera una imagen del oppidum", _items())


def _schema_of(builder):
    [tool] = builder.build_request(_packet()).tools
    return tool.function.parameters


def _packet_ids():
    return [reference.reference_id for reference in _packet().references]


def test_bounded_schema_limits_every_list_and_text():
    schema = bounded_instruction_schema()
    props = schema["properties"]
    facts = props["documented_facts"]
    assert facts["maxItems"] == MAX_FACTS
    for field in ("text", "text_en"):
        assert facts["items"]["properties"][field]["maxLength"] > 0
    assert facts["items"]["properties"]["reference_ids"]["maxItems"] > 0
    for name in ("inferred_elements", "uncertainties", "forbidden_additions"):
        assert props[name]["maxItems"] == MAX_LIST_ITEMS
        assert props[name]["items"]["maxLength"] > 0
    assert props["style"]["maxLength"] > 0 and props["view"]["maxLength"] > 0
    # The shared schema is left untouched.
    assert "maxItems" not in _INSTRUCTION_SCHEMA["properties"]["documented_facts"]


def test_builder_uses_bounds_only_when_requested():
    assert _schema_of(GroundedInstructionBuilder(object(), model="m")) == _INSTRUCTION_SCHEMA
    bounded = GroundedInstructionBuilder(object(), model="m", bounded_output=True)
    assert _schema_of(bounded) == bounded_instruction_schema(_packet_ids())


def test_bounded_schema_restricts_citations_to_the_packet_ids():
    ids = _packet_ids()
    assert ids
    bounded = GroundedInstructionBuilder(object(), model="m", bounded_output=True)
    facts = _schema_of(bounded)["properties"]["documented_facts"]
    citations = facts["items"]["properties"]["reference_ids"]
    assert citations["items"]["enum"] == ids
    assert citations["minItems"] == 1 and facts["minItems"] == 1
    # Without IDs the schema falls back to a length bound only.
    assert "enum" not in bounded_instruction_schema()["properties"]["documented_facts"]["items"][
        "properties"
    ]["reference_ids"]["items"]
    # The shared, unbounded schema never carries the enum.
    assert "enum" not in _INSTRUCTION_SCHEMA["properties"]["documented_facts"]["items"]["properties"][
        "reference_ids"
    ]["items"]


@pytest.mark.asyncio
async def test_truncated_structured_output_reports_the_token_cap():
    adapter = _adapter(Recorder(_reply('{"documented_facts": [{"text": "mur', done_reason="length")))
    with pytest.raises(MalformedProviderResponse, match="OLLAMA_MAX_OUTPUT_TOKENS"):
        await _events(adapter, _request(tools=[TOOL], tool_choice=FORCE))


# ---------- prohibidos que repiten un hecho documentado ----------

from backend.grounding.builder import INSTRUCTION_TOOL_NAME, drop_documented_from_forbidden
from backend.grounding.validation import InvalidGroundingError
from backend.providers.base import (
    FinishCategory,
    FinishEvent,
    FunctionCallEvent,
    ProviderMetadata,
)


def test_drop_documented_from_forbidden_only_removes_exact_copies(caplog):
    with caplog.at_level("WARNING", logger="rag-pro.grounded-image"):
        kept = drop_documented_from_forbidden(
            ["Muralla de piedra", "Entrada al sur"],
            ["  muralla   de PIEDRA ", "Vehículos modernos", "Muralla de piedra y torres"],
        )
    assert kept == ["Vehículos modernos", "Muralla de piedra y torres"]
    assert "1 prohibido(s)" in caplog.text
    assert drop_documented_from_forbidden(["a"], ["b"]) == ["b"]


class _OneCall:
    def __init__(self, arguments):
        self.arguments = arguments

    async def complete(self, request):
        yield FunctionCallEvent(index=0, tool_call_id="c1", name=INSTRUCTION_TOOL_NAME, arguments=self.arguments)
        yield FinishEvent(
            category=FinishCategory.TOOL_CALLS,
            native_reason="tool_calls",
            metadata=ProviderMetadata(provider="test", candidate_count=1),
        )


def _arguments(forbidden):
    ids = _packet_ids()
    return {
        "documented_facts": [
            {"text": "The western wall used large stone blocks.", "reference_ids": [ids[0]], "text_en": "stone wall"},
            {"text": "The entrance opened toward the south.", "reference_ids": [ids[1]], "text_en": "south gate"},
        ],
        "inferred_elements": ["roof material"],
        "uncertainties": ["building height"],
        "forbidden_additions": forbidden,
        "style": "",
        "view": "",
    }


@pytest.mark.asyncio
async def test_build_survives_a_fact_copied_into_forbidden_additions():
    builder = GroundedInstructionBuilder(
        _OneCall(_arguments(["The western wall used large stone blocks.", "modern vehicles"])), model="m"
    )
    grounding = await builder.build(_packet())
    assert "modern vehicles" in grounding.canonical_json
    assert grounding.canonical_json.count("The western wall used large stone blocks.") == 1


@pytest.mark.asyncio
async def test_build_still_rejects_other_invalid_instructions():
    arguments = _arguments(["modern vehicles"])
    arguments["documented_facts"][0]["reference_ids"] = ["ref-invented"]
    with pytest.raises(InvalidGroundingError):
        await GroundedInstructionBuilder(_OneCall(arguments), model="m").build(_packet())
