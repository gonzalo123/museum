"""Provider-neutral completion protocol."""

from typing import Protocol

from virtual_museum.curator.llm.models import CompletionRequest, CompletionResponse


class CompletionProvider(Protocol):
    """Return one structured completion without owning retries."""

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Return provider content or raise a safe CurationError."""
        ...
