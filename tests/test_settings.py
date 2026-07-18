"""Central settings loading and CLI integration tests."""

from pathlib import Path

import pytest

from cli import build_parser, main
from settings import Settings, SettingsError, load_settings


def test_defaults_include_aws_and_sonnet_configuration(tmp_path: Path) -> None:
    configured = load_settings(tmp_path / "missing.env", environ={})

    assert configured.aws_profile == "sandbox"
    assert configured.aws_region == "eu-central-1"
    assert configured.llm_model == "eu.anthropic.claude-sonnet-5"
    assert configured.catalog_path == Path("output/catalog.json")
    assert configured.discovery_room_count == 2


def test_dotenv_is_loaded_and_process_environment_has_precedence(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "# Local configuration",
                "export AWS_PROFILE=from-file",
                "AWS_REGION=eu-west-1",
                'MUSEUM_LLM_MODEL="file-model" # selected model',
                "MUSEUM_DISCOVERY_ARTWORK_COUNT=6",
                "MUSEUM_DISCOVERY_CANDIDATE_COUNT=20",
                "BLENDER_BIN='/opt/blender custom'",
            )
        ),
        encoding="utf-8",
    )

    configured = load_settings(
        env_file,
        environ={"AWS_PROFILE": "from-process", "AWS_DEFAULT_REGION": "eu-north-1"},
    )

    assert configured.aws_profile == "from-process"
    assert configured.aws_region == "eu-north-1"
    assert configured.llm_model == "file-model"
    assert configured.discovery_artwork_count == 6
    assert configured.discovery_candidate_count == 20
    assert configured.blender_bin == Path("/opt/blender custom")


def test_invalid_settings_fail_without_exposing_the_value(tmp_path: Path) -> None:
    secret_value = "not-an-integer-secret"
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"MUSEUM_LLM_TIMEOUT_SECONDS={secret_value}\n",
        encoding="utf-8",
    )

    with pytest.raises(SettingsError) as captured:
        load_settings(env_file, environ={})

    assert "MUSEUM_LLM_TIMEOUT_SECONDS must be an integer" in str(captured.value)
    assert secret_value not in str(captured.value)


def test_cli_defaults_come_from_injected_settings() -> None:
    configured = Settings(
        llm_model="custom-sonnet-profile",
        catalog_path=Path("data/catalog.json"),
        discovery_artwork_count=6,
        discovery_candidate_count=18,
    )

    arguments = build_parser(configured).parse_args(
        ["exhibitions", "discover", "--theme", "Ariadna"]
    )

    assert arguments.model == "custom-sonnet-profile"
    assert arguments.catalog == Path("data/catalog.json")
    assert arguments.artwork_count == 6
    assert arguments.candidate_count == 18


def test_main_reports_an_invalid_dotenv_as_configuration_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / ".env").write_text("MUSEUM_LLM_MAX_ATTEMPTS=99\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Invalid application settings" in captured.err
    assert "MUSEUM_LLM_MAX_ATTEMPTS must be between 1 and 5" in captured.err
