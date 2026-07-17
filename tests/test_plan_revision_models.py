"""Contract and canonical serialization tests for plan histories."""

import pytest
from pydantic import ValidationError

from virtual_museum.planning.revisions.models import (
    ArtifactDescriptor,
    RevisionEntry,
    normalize_revision_message,
)


@pytest.mark.parametrize(
    "path",
    (
        "/absolute.json",
        "../escape.json",
        "revisions//double.json",
        "revisions\\windows.json",
        "revisions/%2e%2e/escape.json",
        "revisions/./alias.json",
    ),
)
def test_artifact_descriptor_rejects_unsafe_paths(path: str) -> None:
    with pytest.raises(ValidationError):
        ArtifactDescriptor(path=path, size=0, sha256="0" * 64)


def test_revision_message_is_trimmed_and_rejects_controls() -> None:
    assert normalize_revision_message("  Curatorial adjustment  ") == "Curatorial adjustment"
    with pytest.raises(ValueError, match="single line"):
        normalize_revision_message("first\nsecond")
    with pytest.raises(ValueError, match="160"):
        normalize_revision_message("x" * 161)


def test_revision_contracts_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        RevisionEntry.model_validate(
            {
                "version": 1,
                "message": "Initial",
                "plan": {
                    "path": "revisions/museum-plan.v0001.json",
                    "size": 1,
                    "sha256": "0" * 64,
                },
                "invented": True,
            }
        )


def test_revision_contracts_do_not_coerce_input_types() -> None:
    with pytest.raises(ValidationError, match="valid integer"):
        ArtifactDescriptor(
            path="revisions/museum-plan.v0001.json",
            size="1",  # type: ignore[arg-type]
            sha256="0" * 64,
        )
