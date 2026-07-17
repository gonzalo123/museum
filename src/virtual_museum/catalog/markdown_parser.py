"""CommonMark-aware parsing for exported Notion artwork pages."""

import re
import unicodedata

from markdown_it import MarkdownIt
from markdown_it.token import Token

from virtual_museum.catalog.models import ParsedMarkdownPage

_METADATA_LINE = re.compile(r"^([^:\n]+):\s*(.*)$")


class MarkdownPageError(ValueError):
    """Raised when an artwork page does not satisfy the minimum page contract."""


def normalize_text(value: str) -> str:
    """Normalize line endings and Unicode without changing editorial punctuation."""
    return unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))


def parse_markdown_page(raw_text: str) -> ParsedMarkdownPage:
    """Parse title, metadata, review and image references from one page."""
    text = normalize_text(raw_text)
    lines = text.splitlines()
    tokens = MarkdownIt("commonmark").parse(text)

    if not tokens or tokens[0].type != "heading_open" or tokens[0].tag != "h1":
        msg = "first non-empty Markdown block must be a level-one heading"
        raise MarkdownPageError(msg)
    if len(tokens) < 2 or tokens[1].type != "inline":
        msg = "level-one heading has no title content"
        raise MarkdownPageError(msg)

    title = normalize_text(tokens[1].content).strip()
    if not title:
        msg = "level-one heading title must not be empty"
        raise MarkdownPageError(msg)

    heading_map = tokens[0].map
    metadata_start = heading_map[1] if heading_map is not None else 1
    while metadata_start < len(lines) and not lines[metadata_start].strip():
        metadata_start += 1

    metadata: dict[str, str] = {}
    review_start = metadata_start
    while review_start < len(lines):
        match = _METADATA_LINE.match(lines[review_start])
        if match is None:
            break
        key = normalize_text(match.group(1)).strip()
        value = normalize_text(match.group(2)).strip()
        if not key:
            break
        metadata[key] = value
        review_start += 1

    while review_start < len(lines) and not lines[review_start].strip():
        review_start += 1

    image_destinations = _image_destinations(tokens)
    image_only_lines = _image_only_line_indexes(tokens, review_start)
    review_lines = [
        line
        for index, line in enumerate(lines[review_start:], review_start)
        if index not in image_only_lines
    ]
    review = "\n".join(review_lines).strip() or None

    return ParsedMarkdownPage(
        title=title,
        metadata=metadata,
        review_markdown=review,
        image_destinations=image_destinations,
    )


def _image_destinations(tokens: list[Token]) -> list[str]:
    destinations: list[str] = []
    for token in tokens:
        if token.type != "inline" or token.children is None:
            continue
        for child in token.children:
            if child.type != "image":
                continue
            source = child.attrGet("src")
            if isinstance(source, str) and source:
                destinations.append(source)
    return destinations


def _image_only_line_indexes(tokens: list[Token], review_start: int) -> set[int]:
    indexes: set[int] = set()
    for index, token in enumerate(tokens):
        if token.type != "paragraph_open" or token.map is None or index + 1 >= len(tokens):
            continue
        inline = tokens[index + 1]
        if inline.type != "inline" or inline.children is None:
            continue
        meaningful = [child for child in inline.children if child.type not in {"softbreak"}]
        if meaningful and all(child.type == "image" for child in meaningful):
            start, end = token.map
            if start >= review_start:
                indexes.update(range(start, end))
    return indexes
