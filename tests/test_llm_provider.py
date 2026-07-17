"""Bedrock adapter tests without importing or contacting boto3."""

import json

import pytest

from virtual_museum.curator.llm.bedrock_provider import BedrockCompletionProvider
from virtual_museum.curator.llm.errors import CurationError
from virtual_museum.curator.llm.models import CompletionMessage, CompletionRequest


def _request() -> CompletionRequest:
    return CompletionRequest(
        model="eu.anthropic.claude-sonnet-5",
        messages=[
            CompletionMessage(role="system", content="system"),
            CompletionMessage(role="user", content="user"),
        ],
        response_schema={"type": "object"},
        timeout_seconds=120,
        max_output_tokens=8000,
    )


def test_bedrock_adapter_translates_strict_request() -> None:
    captured: dict[str, object] = {}

    class Client:
        def converse(self, **kwargs: object) -> object:
            captured.update(kwargs)
            return {
                "output": {"message": {"content": [{"text": '{"ok":true}'}]}},
                "stopReason": "end_turn",
                "usage": {"inputTokens": 10, "outputTokens": 4, "totalTokens": 14},
            }

    result = BedrockCompletionProvider(Client()).complete(_request())

    assert result.content == '{"ok":true}'
    assert result.returned_model is None
    assert result.usage.total_tokens == 14
    assert captured["modelId"] == "eu.anthropic.claude-sonnet-5"
    system = captured["system"]
    assert isinstance(system, list)
    assert system[0] == {"text": "system"}
    schema_instruction = system[1]["text"]
    assert isinstance(schema_instruction, str)
    assert json.loads(schema_instruction.split("\n", maxsplit=1)[1]) == {"type": "object"}
    assert captured["messages"] == [{"role": "user", "content": [{"text": "user"}]}]
    assert "outputConfig" not in captured


def test_bedrock_adapter_rejects_truncated_or_filtered_response() -> None:
    class Client:
        def __init__(self, stop_reason: str) -> None:
            self.stop_reason = stop_reason

        def converse(self, **kwargs: object) -> object:
            return {"stopReason": self.stop_reason}

    with pytest.raises(CurationError, match="truncated"):
        BedrockCompletionProvider(Client("max_tokens")).complete(_request())
    with pytest.raises(CurationError, match="content_filtered"):
        BedrockCompletionProvider(Client("content_filtered")).complete(_request())


def test_bedrock_adapter_reports_missing_optional_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(name: str) -> object:
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", missing)
    with pytest.raises(CurationError, match="CURATION_PROVIDER_UNAVAILABLE"):
        BedrockCompletionProvider().complete(_request())
