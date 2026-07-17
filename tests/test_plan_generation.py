"""Application-service tests for deterministic plan generation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from virtual_museum.curator.nymphs import ARETUSA, CANONICAL_REQUEST, NymphExhibitionError
from virtual_museum.planning.generate import generate_nymph_exhibition
from virtual_museum.planning.models import MuseumPlan

from .nymph_fixture import build_nymph_artwork, build_nymph_catalog


def test_generation_writes_deterministic_valid_json(tmp_path: Path) -> None:
    destination = tmp_path / "nested" / "museum-plan.v1.json"
    catalog = build_nymph_catalog()

    first = generate_nymph_exhibition(catalog, output_path=destination)
    first_bytes = destination.read_bytes()
    second = generate_nymph_exhibition(catalog, output_path=destination)

    assert first.request.prompt == CANONICAL_REQUEST
    assert first == second
    assert destination.read_bytes() == first_bytes
    assert first_bytes.endswith(b"\n")
    assert b"Ninfas: cuerpo, paisaje y deseo" in first_bytes
    assert MuseumPlan.model_validate_json(first_bytes) == first


def test_dry_run_never_creates_or_replaces_output(tmp_path: Path) -> None:
    absent = tmp_path / "absent.json"
    catalog = build_nymph_catalog()

    generate_nymph_exhibition(catalog, output_path=absent, dry_run=True)

    assert not absent.exists()
    existing = tmp_path / "existing.json"
    existing.write_bytes(b"existing valid artifact")
    generate_nymph_exhibition(catalog, output_path=existing, dry_run=True)
    assert existing.read_bytes() == b"existing valid artifact"


def test_failed_generation_preserves_existing_output(tmp_path: Path) -> None:
    destination = tmp_path / "museum-plan.v1.json"
    destination.write_bytes(b"previous valid bytes")
    incomplete = build_nymph_catalog(*(build_nymph_artwork(artwork_id) for artwork_id in [ARETUSA]))

    with pytest.raises(NymphExhibitionError):
        generate_nymph_exhibition(incomplete, output_path=destination)

    assert destination.read_bytes() == b"previous valid bytes"


def test_blank_prompt_fails_before_writing(tmp_path: Path) -> None:
    destination = tmp_path / "museum-plan.v1.json"

    with pytest.raises(ValidationError, match="prompt must not be blank"):
        generate_nymph_exhibition(build_nymph_catalog(), prompt="  ", output_path=destination)

    assert not destination.exists()
