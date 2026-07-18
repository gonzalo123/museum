"""Deterministic JSON and artifact descriptors for exhibition publication."""

import json
from pathlib import Path

from pydantic import BaseModel

from blender.prepare import sha256_file
from exhibitions.models import ArtifactDescriptor, PublicPathDescriptor


def write_model(model: BaseModel, path: Path) -> None:
    content = json.dumps(
        model.model_dump(mode="json"), ensure_ascii=False, indent=2, allow_nan=False
    )
    path.write_text(content + "\n", encoding="utf-8", newline="\n")


def describe(path: Path) -> ArtifactDescriptor:
    return ArtifactDescriptor(path=path.name, size=path.stat().st_size, sha256=sha256_file(path))


def describe_public(path: Path, slug: str) -> PublicPathDescriptor:
    return PublicPathDescriptor(
        path=f"{slug}/{path.name}",
        size=path.stat().st_size,
        sha256=sha256_file(path),
    )
