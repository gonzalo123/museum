"""Deterministic, atomic JSON artifact persistence."""

import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel


def write_json_atomic(model: BaseModel, destination: Path) -> None:
    """Serialize a Pydantic model and atomically replace the destination file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    )
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(f"{content}\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
