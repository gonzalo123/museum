"""Central application settings with optional ``.env`` overrides."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ValidationError, model_validator

_ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class SettingsError(ValueError):
    """A settings source contains an invalid value."""


class Settings(BaseModel, frozen=True):
    """Runtime configuration shared by the CLI and infrastructure adapters."""

    aws_profile: str = "sandbox"
    aws_region: str = "eu-central-1"
    llm_model: str = "eu.anthropic.claude-sonnet-5"

    import_output_path: Path = Path("output")
    catalog_path: Path = Path("output/catalog.json")
    plan_path: Path = Path("output/museum-plan.v1.json")
    history_path: Path = Path("output/plans/nymphs")
    history_id: str = "nymphs"
    initial_revision_message: str = "Initial accepted plan"

    blender_bin: Path | None = None
    blender_timeout_seconds: int = 300
    blender_slice_output_path: Path = Path("output/blender-slice")
    blender_complete_output_path: Path = Path("output/generated")

    exhibition_registry_path: Path = Path("exhibitions/index.json")
    exhibition_output_root: Path = Path("output/exhibitions")
    exhibition_public_root: Path = Path("web/public/generated/exhibitions")
    proposal_output_root: Path = Path("output/proposals/exhibitions")

    llm_max_attempts: int = 3
    llm_timeout_seconds: int = 120
    curation_max_output_tokens: int = 8000
    discovery_max_output_tokens: int = 12000
    discovery_century: str = "XIX"
    discovery_artwork_count: int = 8
    discovery_room_count: int = 2
    discovery_candidate_count: int = 24

    @model_validator(mode="after")
    def _validate(self) -> Settings:
        _require_text("AWS_PROFILE", self.aws_profile, maximum=200)
        _require_text("AWS_REGION", self.aws_region, maximum=100)
        _require_text("MUSEUM_LLM_MODEL", self.llm_model, maximum=200)
        _require_text("MUSEUM_HISTORY_ID", self.history_id, maximum=100)
        _require_text("MUSEUM_INITIAL_REVISION_MESSAGE", self.initial_revision_message, maximum=500)
        _require_text("MUSEUM_DISCOVERY_CENTURY", self.discovery_century, maximum=20)
        _require_range("MUSEUM_BLENDER_TIMEOUT_SECONDS", self.blender_timeout_seconds, 1, 3600)
        _require_range("MUSEUM_LLM_MAX_ATTEMPTS", self.llm_max_attempts, 1, 5)
        _require_range("MUSEUM_LLM_TIMEOUT_SECONDS", self.llm_timeout_seconds, 1, 600)
        _require_range(
            "MUSEUM_CURATION_MAX_OUTPUT_TOKENS", self.curation_max_output_tokens, 1000, 32000
        )
        _require_range(
            "MUSEUM_DISCOVERY_MAX_OUTPUT_TOKENS",
            self.discovery_max_output_tokens,
            1000,
            32000,
        )
        _require_range("MUSEUM_DISCOVERY_ARTWORK_COUNT", self.discovery_artwork_count, 1, 24)
        _require_range("MUSEUM_DISCOVERY_ROOM_COUNT", self.discovery_room_count, 1, 2)
        _require_range("MUSEUM_DISCOVERY_CANDIDATE_COUNT", self.discovery_candidate_count, 1, 40)
        if self.discovery_candidate_count < self.discovery_artwork_count:
            raise SettingsError(
                "MUSEUM_DISCOVERY_CANDIDATE_COUNT must be greater than or equal to "
                "MUSEUM_DISCOVERY_ARTWORK_COUNT"
            )
        return self


_PATH_FIELDS = {
    "MUSEUM_IMPORT_OUTPUT_PATH": "import_output_path",
    "MUSEUM_CATALOG_PATH": "catalog_path",
    "MUSEUM_PLAN_PATH": "plan_path",
    "MUSEUM_HISTORY_PATH": "history_path",
    "MUSEUM_EXHIBITION_REGISTRY_PATH": "exhibition_registry_path",
    "MUSEUM_EXHIBITION_OUTPUT_ROOT": "exhibition_output_root",
    "MUSEUM_EXHIBITION_PUBLIC_ROOT": "exhibition_public_root",
    "MUSEUM_PROPOSAL_OUTPUT_ROOT": "proposal_output_root",
    "MUSEUM_BLENDER_SLICE_OUTPUT_PATH": "blender_slice_output_path",
    "MUSEUM_BLENDER_COMPLETE_OUTPUT_PATH": "blender_complete_output_path",
}
_TEXT_FIELDS = {
    "AWS_PROFILE": "aws_profile",
    "MUSEUM_LLM_MODEL": "llm_model",
    "MUSEUM_HISTORY_ID": "history_id",
    "MUSEUM_INITIAL_REVISION_MESSAGE": "initial_revision_message",
    "MUSEUM_DISCOVERY_CENTURY": "discovery_century",
}
_INT_FIELDS = {
    "MUSEUM_BLENDER_TIMEOUT_SECONDS": "blender_timeout_seconds",
    "MUSEUM_LLM_MAX_ATTEMPTS": "llm_max_attempts",
    "MUSEUM_LLM_TIMEOUT_SECONDS": "llm_timeout_seconds",
    "MUSEUM_CURATION_MAX_OUTPUT_TOKENS": "curation_max_output_tokens",
    "MUSEUM_DISCOVERY_MAX_OUTPUT_TOKENS": "discovery_max_output_tokens",
    "MUSEUM_DISCOVERY_ARTWORK_COUNT": "discovery_artwork_count",
    "MUSEUM_DISCOVERY_ROOM_COUNT": "discovery_room_count",
    "MUSEUM_DISCOVERY_CANDIDATE_COUNT": "discovery_candidate_count",
}


def load_settings(
    env_file: Path | None = Path(".env"),
    *,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Load defaults, then ``.env``, then process-environment overrides."""
    file_values = _read_dotenv(env_file) if env_file is not None else {}
    process_values = os.environ if environ is None else environ
    values: dict[str, object] = {}

    for env_name, field_name in _TEXT_FIELDS.items():
        raw = _select(env_name, process_values, file_values)
        if raw is not None:
            values[field_name] = raw.strip()
    region = _select_region(process_values, file_values)
    if region is not None:
        values["aws_region"] = region.strip()
    blender_bin = _select("BLENDER_BIN", process_values, file_values)
    if blender_bin is not None:
        normalized_bin = blender_bin.strip()
        values["blender_bin"] = Path(normalized_bin) if normalized_bin else None
    for env_name, field_name in _PATH_FIELDS.items():
        raw = _select(env_name, process_values, file_values)
        if raw is not None:
            normalized = raw.strip()
            if not normalized:
                raise SettingsError(f"{env_name} must not be empty")
            values[field_name] = Path(normalized)
    for env_name, field_name in _INT_FIELDS.items():
        raw = _select(env_name, process_values, file_values)
        if raw is not None:
            values[field_name] = _parse_int(env_name, raw)
    try:
        return Settings(**values)  # type: ignore[arg-type]
    except ValidationError as error:
        raise _unwrap(error) from error


def _read_dotenv(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as error:
        raise SettingsError(f"could not read settings file {path}") from error

    result: dict[str, str] = {}
    for line_number, source_line in enumerate(text.splitlines(), start=1):
        line = source_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise SettingsError(f"invalid .env assignment at line {line_number}")
        key, raw_value = line.split("=", maxsplit=1)
        key = key.strip()
        if _ENV_KEY.fullmatch(key) is None:
            raise SettingsError(f"invalid .env key at line {line_number}")
        result[key] = _parse_dotenv_value(raw_value.strip(), line_number)
    return result


def _parse_dotenv_value(raw: str, line_number: int) -> str:
    if not raw:
        return ""
    if raw[0] in {'"', "'"}:
        quote = raw[0]
        closing = raw.find(quote, 1)
        remainder = raw[closing + 1 :].strip() if closing >= 0 else ""
        if closing < 0 or (remainder and not remainder.startswith("#")):
            raise SettingsError(f"invalid quoted .env value at line {line_number}")
        value = raw[1:closing]
        if quote == '"':
            value = value.replace(r"\n", "\n").replace(r"\t", "\t").replace(r"\"", '"')
        return value
    comment = re.search(r"\s+#", raw)
    return raw[: comment.start()].rstrip() if comment is not None else raw


def _select(
    name: str, process_values: Mapping[str, str], file_values: Mapping[str, str]
) -> str | None:
    if name in process_values:
        return process_values[name]
    return file_values.get(name)


def _select_region(process_values: Mapping[str, str], file_values: Mapping[str, str]) -> str | None:
    for values in (process_values, file_values):
        if "AWS_REGION" in values:
            return values["AWS_REGION"]
        if "AWS_DEFAULT_REGION" in values:
            return values["AWS_DEFAULT_REGION"]
    return None


def _parse_int(name: str, raw: str) -> int:
    try:
        return int(raw.strip())
    except ValueError as error:
        raise SettingsError(f"{name} must be an integer") from error


def _require_text(name: str, value: str, *, maximum: int) -> None:
    if not value or len(value) > maximum or any(ord(character) < 32 for character in value):
        raise SettingsError(f"{name} is invalid")


def _require_range(name: str, value: int, minimum: int, maximum: int) -> None:
    if not minimum <= value <= maximum:
        raise SettingsError(f"{name} must be between {minimum} and {maximum}")


def _unwrap(error: ValidationError) -> SettingsError:
    """Surface the original SettingsError message, hiding pydantic's wrapper."""
    ctx = error.errors()[0].get("ctx", {})
    cause = ctx.get("error")
    return cause if isinstance(cause, SettingsError) else SettingsError(str(error))


DEFAULT_SETTINGS = Settings()
