"""Stable multi-exhibition application failures."""


class ExhibitionError(RuntimeError):
    """A registry, bundle or publication operation failed safely."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")
