"""Flat-module facade for the Virtual Museum application."""

from collections.abc import Sequence
from importlib.metadata import version

__version__ = version("virtual-museum")

__all__ = ["__version__", "main"]


def main(argv: Sequence[str] | None = None) -> int:
    """Load the flat CLI module lazily and run it."""
    from cli import main as run_cli

    return run_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
