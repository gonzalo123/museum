"""Bedrock adapter tests without importing or contacting boto3."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from curator.llm.bedrock_provider import BedrockCompletionProvider
from curator.llm.errors import CurationError
from curator.llm.models import CompletionMessage, CompletionRequest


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
                "output": {
                    "message": {
                        "content": [{"toolUse": {"name": "emit_result", "input": {"ok": True}}}]
                    }
                },
                "stopReason": "tool_use",
                "usage": {"inputTokens": 10, "outputTokens": 4, "totalTokens": 14},
            }

    result = BedrockCompletionProvider(Client()).complete(_request())

    assert json.loads(result.content) == {"ok": True}
    assert result.returned_model is None
    assert result.usage.total_tokens == 14
    assert captured["modelId"] == "eu.anthropic.claude-sonnet-5"
    assert captured["system"] == [{"text": "system"}]
    assert captured["messages"] == [{"role": "user", "content": [{"text": "user"}]}]
    tool_config = captured["toolConfig"]
    assert isinstance(tool_config, dict)
    tool_spec = tool_config["tools"][0]["toolSpec"]
    assert tool_spec["name"] == "emit_result"
    assert tool_spec["inputSchema"] == {"json": {"type": "object"}}
    assert tool_config["toolChoice"] == {"tool": {"name": "emit_result"}}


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


def test_bedrock_client_uses_central_aws_defaults(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class Session:
        def __init__(self, *, profile_name: str) -> None:
            captured["profile_name"] = profile_name

        def client(self, service: str, **kwargs: object) -> object:
            captured["service"] = service
            captured.update(kwargs)
            return object()

    boto3 = SimpleNamespace(Session=Session)

    class ConfigModule:
        @staticmethod
        def Config(**kwargs: object) -> object:
            captured["config"] = kwargs
            return kwargs

    def import_module(name: str) -> object:
        return boto3 if name == "boto3" else ConfigModule

    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("curator.llm.bedrock_provider.importlib.import_module", import_module)

    BedrockCompletionProvider()._build_client(120)

    assert captured["profile_name"] == "sandbox"
    assert captured["region_name"] == "eu-central-1"
    assert captured["service"] == "bedrock-runtime"
