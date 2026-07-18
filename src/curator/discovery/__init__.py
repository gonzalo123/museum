"""AI-assisted discovery and acceptance of new exhibitions."""

from curator.discovery.service import (
    accept_exhibition_proposal,
    discover_exhibition,
    prepare_exhibition_discovery,
    refine_exhibition,
)

__all__ = [
    "accept_exhibition_proposal",
    "discover_exhibition",
    "prepare_exhibition_discovery",
    "refine_exhibition",
]
