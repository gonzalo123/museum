"""Canonical bytes and hashes for revision artifacts."""

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

from virtual_museum.planning.revisions.models import RevisionHistoryManifest

ZERO_SHA256 = "0" * 64


def canonical_json_bytes(value: BaseModel | Mapping[str, Any]) -> bytes:
    """Serialize a model or mapping with the repository-wide canonical policy."""
    payload = (
        value.model_dump(mode="json", by_alias=True)
        if isinstance(value, BaseModel)
        else dict(value)
    )
    return (json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def sha256_bytes(value: bytes) -> str:
    """Return the lowercase SHA-256 of exact bytes."""
    return hashlib.sha256(value).hexdigest()


def manifest_payload_bytes(manifest: RevisionHistoryManifest) -> bytes:
    """Serialize the manifest payload with its self-hash field omitted."""
    payload = manifest.model_dump(mode="json", by_alias=True)
    del payload["manifest_sha256"]
    return canonical_json_bytes(payload)


def finalize_manifest(manifest: RevisionHistoryManifest) -> RevisionHistoryManifest:
    """Return a manifest carrying the hash of its canonical hashless payload."""
    return manifest.model_copy(
        update={"manifest_sha256": sha256_bytes(manifest_payload_bytes(manifest))}
    )
