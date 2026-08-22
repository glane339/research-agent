import pytest

from research_agent.ollama import (
    build_chat_payload,
    build_model_identity,
    detect_tool_shaped_content,
    parse_model_reply,
)


@pytest.mark.parametrize(
    "content",
    [
        # The exact failure shape the audit found persisted as a "report".
        (
            '{\n  "arguments": {\n    "query": "onset detection"\n  },\n'
            '  "name": "search_technical"\n}'
        ),
        '{"name": "retrieve_source", "arguments": {"url": "https://x"}}',
        '```json\n{"name": "search_technical", "arguments": {"query": "q"}}\n```',
        'I will search now.\n{"name": "search_technical", "arguments": {"query": "q"}}',
    ],
)
def test_tool_shaped_prose_is_detected(content: str) -> None:
    """Would catch a malformed tool call being accepted as a final report."""
    assert detect_tool_shaped_content(content)


@pytest.mark.parametrize(
    "content",
    [
        "### SOURCE-SUPPORTED FINDINGS\nA real finding with prose.",
        "",
        "Plain prose mentioning search_technical in passing.",
        '{"name": "search_technical", "arguments": broken json',
        '{"unrelated": "json", "shape": true}',
        '{"name": "not_a_known_tool", "arguments": {}}',
        (
            "### SOURCE-SUPPORTED FINDINGS\nLong report discussing the "
            '`{"name": "search_technical"}` schema in detail across many '
            "paragraphs of substantive analysis.\n\n### SOURCES\n- https://x"
        ),
    ],
)
def test_ordinary_prose_and_invalid_json_are_not_tool_shaped(content: str) -> None:
    assert not detect_tool_shaped_content(content)


def test_chat_payload_carries_explicit_generation_options() -> None:
    """Would catch the audit finding: requests with no recorded options."""
    payload = build_chat_payload(
        model="hermes3:8b",
        messages=[{"role": "user", "content": "q"}],
        tools=[],
        options={"temperature": 0.0, "seed": 0},
    )

    assert payload["model"] == "hermes3:8b"
    assert payload["stream"] is False
    assert payload["options"] == {"temperature": 0.0, "seed": 0}


def test_chat_payload_omits_options_when_none_are_configured() -> None:
    payload = build_chat_payload("m", [], [], options=None)

    assert "options" not in payload


def test_model_identity_extracts_digest_and_provider_version() -> None:
    """Would catch persisted runs losing the model digest/version identity."""
    identity = build_model_identity(
        model="hermes3:8b",
        options={"temperature": 0.0, "seed": 0},
        tags_payload={
            "models": [
                {"name": "other:latest", "digest": "aaa"},
                {"name": "hermes3:8b", "digest": "sha256:bbb"},
            ]
        },
        version_payload={"version": "0.5.7"},
    )

    assert identity == {
        "provider": "ollama",
        "name": "hermes3:8b",
        "digest": "sha256:bbb",
        "provider_version": "0.5.7",
        "options": {"temperature": 0.0, "seed": 0},
    }


def test_model_identity_degrades_to_none_fields_when_lookups_fail() -> None:
    """Would catch identity capture crashing a run when Ollama is unreachable."""
    identity = build_model_identity(
        model="hermes3:8b", options=None, tags_payload=None, version_payload=None
    )

    assert identity["name"] == "hermes3:8b"
    assert identity["digest"] is None
    assert identity["provider_version"] is None


def test_parse_model_reply_converts_ollama_tool_call_arguments() -> None:
    """Would catch loss of structured tool arguments from Ollama responses."""
    reply = parse_model_reply(
        {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "search_technical",
                            "arguments": '{"query":"onsets"}',
                        }
                    }
                ],
            }
        }
    )

    assert reply.tool_calls[0].name == "search_technical"
    assert reply.tool_calls[0].arguments == {"query": "onsets"}
