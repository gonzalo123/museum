"""Lazy direct AWS Bedrock Runtime completion adapter."""

import importlib
import json
import logging
import time
from typing import Any

from curator.llm.errors import CurationError, curation_error
from curator.llm.models import CompletionRequest, CompletionResponse, TokenUsage
from settings import load_settings

logger = logging.getLogger("museum.bedrock")


class BedrockCompletionProvider:
    """Translate one project request to Bedrock Converse without SDK retries."""

    def __init__(
        self,
        client: Any | None = None,
        *,
        profile_name: str | None = None,
        region_name: str | None = None,
    ) -> None:
        self._client = client
        self._profile_name = profile_name
        self._region_name = region_name

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Execute one non-streaming Converse request with an explicit schema prompt."""
        try:
            client = self._client or self._build_client(request.timeout_seconds)
            schema = json.dumps(
                request.response_schema,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            logger.info(
                "-> Bedrock model=%s max_output_tokens=%d timeout=%ds",
                request.model,
                request.max_output_tokens,
                request.timeout_seconds,
            )
            started = time.monotonic()
            response = client.converse(
                modelId=request.model,
                system=[
                    {"text": message.content}
                    for message in request.messages
                    if message.role == "system"
                ]
                + [
                    {
                        "text": (
                            "Return exactly one JSON object matching this JSON Schema. "
                            "Do not wrap it in Markdown or add prose.\n"
                            f"{schema}"
                        )
                    }
                ],
                messages=[
                    {"role": message.role, "content": [{"text": message.content}]}
                    for message in request.messages
                    if message.role != "system"
                ],
                inferenceConfig={"maxTokens": request.max_output_tokens},
            )
            elapsed = time.monotonic() - started
            normalized = _normalize_response(response)
            logger.info(
                "<- Bedrock (%.1fs) tokens=%s",
                elapsed,
                normalized.usage.total_tokens,
            )
            return normalized
        except CurationError:
            raise
        except Exception as error:
            logger.warning("Bedrock request failed: %s", error)
            raise curation_error("CURATION_PROVIDER_ERROR", "Bedrock request failed") from error

    def _build_client(self, timeout_seconds: int) -> Any:
        try:
            boto3 = importlib.import_module("boto3")
            config_module = importlib.import_module("botocore.config")
        except ImportError as error:
            raise curation_error(
                "CURATION_PROVIDER_UNAVAILABLE",
                "boto3 is not installed; install the llm optional dependency",
            ) from error

        configured = load_settings()
        profile_name = self._profile_name or configured.aws_profile
        region_name = self._region_name or configured.aws_region
        session = boto3.Session(profile_name=profile_name) if profile_name else boto3.Session()
        config = config_module.Config(
            connect_timeout=timeout_seconds,
            read_timeout=timeout_seconds,
            retries={"total_max_attempts": 1, "mode": "standard"},
        )
        return session.client("bedrock-runtime", region_name=region_name, config=config)


def _normalize_response(response: Any) -> CompletionResponse:
    if not isinstance(response, dict):
        raise curation_error("CURATION_PROVIDER_ERROR", "Bedrock returned an invalid response")
    stop_reason = response.get("stopReason")
    if stop_reason == "max_tokens":
        raise curation_error("CURATION_PROVIDER_ERROR", "provider response was truncated")
    if stop_reason not in {"end_turn", "stop_sequence"}:
        raise curation_error(
            "CURATION_PROVIDER_ERROR",
            f"Bedrock stopped without a complete response ({stop_reason or 'unknown'})",
        )

    output = response.get("output")
    message = output.get("message") if isinstance(output, dict) else None
    blocks = message.get("content") if isinstance(message, dict) else None
    texts = [
        block["text"]
        for block in blocks or []
        if isinstance(block, dict) and isinstance(block.get("text"), str) and block["text"]
    ]
    if len(texts) != 1:
        raise curation_error(
            "CURATION_PROVIDER_ERROR", "Bedrock returned no single structured text output"
        )

    usage_value = response.get("usage")
    usage = usage_value if isinstance(usage_value, dict) else {}
    return CompletionResponse(
        content=texts[0],
        usage=TokenUsage(
            prompt_tokens=_optional_int(usage, "inputTokens"),
            completion_tokens=_optional_int(usage, "outputTokens"),
            total_tokens=_optional_int(usage, "totalTokens"),
        ),
    )


def _optional_int(value: dict[str, Any], field: str) -> int | None:
    result = value.get(field)
    return result if isinstance(result, int) and not isinstance(result, bool) else None
