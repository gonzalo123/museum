"""Tests for CommonMark-aware exported page parsing."""

import pytest

from virtual_museum.catalog.markdown_parser import MarkdownPageError, parse_markdown_page


def test_parser_extracts_metadata_review_and_balanced_parenthesis_image() -> None:
    page = parse_markdown_page(
        """
# Aretusa

Autor: Benjamin West
Siglo: xix

Review with **formatting**.

![Aretusa](Aretusa%20(Estudio)/image.png)
"""
    )

    assert page.title == "Aretusa"
    assert page.metadata == {"Autor": "Benjamin West", "Siglo": "xix"}
    assert page.review_markdown == "Review with **formatting**."
    assert page.image_destinations == ["Aretusa%20(Estudio)/image.png"]


def test_parser_requires_h1_as_first_non_empty_block() -> None:
    with pytest.raises(MarkdownPageError):
        parse_markdown_page("Narrative first.\n\n# Late title")
