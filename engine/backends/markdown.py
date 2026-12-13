"""Markdown backend (D6): plain-text blocks with a small stdlib parser.

No new dependency and no OCR: a line-based parser recognizes ATX headings,
list items, fenced code blocks, blockquotes and paragraphs, emits one
``(text, order)`` block each, and strips the structural markers (``#``,
``-``, ``1.``, ``>``, fence lines). Inline markup is kept verbatim so
identifiers such as ``HOT_COIL_0011`` keep their underscores.

HTML embedded in Markdown goes through the same sanitizer as
:mod:`engine.backends.html`, so script/iframe/object content is dropped.
"""

from __future__ import annotations

import re
from pathlib import Path

from engine.backends.base import TextDocument, UnsupportedInputError
from engine.backends.html import decode_text, parse_html_blocks
from engine.preprocessing.errors import SourceNotFoundError
from engine.preprocessing.io import LoadedImage

MARKDOWN_EXTENSIONS = frozenset({".md", ".markdown"})
MARKDOWN_MIME = "text/markdown"

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_LIST_ITEM = re.compile(r"^\s{0,3}(?:[-*+]|\d{1,9}[.)])\s+(.*)$")
_RULE = re.compile(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")


def _inline_text(text: str) -> str:
    """Join embedded HTML blocks into one line of plain text."""
    if "<" not in text:
        return text
    parts = [block for block, _ in parse_html_blocks(text)]
    return " ".join(" ".join(parts).split())


def parse_markdown_blocks(source: str) -> list[tuple[str, int]]:
    """Turn a Markdown string into ``(text, order)`` blocks (no OCR)."""
    blocks: list[tuple[str, int]] = []
    lines = source.splitlines()
    paragraph: list[str] = []

    def add(text: str) -> None:
        text = " ".join(text.split())
        if text:
            blocks.append((text, len(blocks)))

    def flush_paragraph() -> None:
        if paragraph:
            add(_inline_text(" ".join(paragraph)))
            paragraph.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            flush_paragraph()
            index += 1
            continue

        fence = _FENCE.match(line)
        if fence:
            flush_paragraph()
            marker = fence.group(1)[0]
            body: list[str] = []
            index += 1
            while index < len(lines):
                close = _FENCE.match(lines[index])
                if close and close.group(1)[0] == marker:
                    index += 1
                    break
                body.append(lines[index])
                index += 1
            code = "\n".join(body).strip("\n")
            if code.strip():
                blocks.append((code, len(blocks)))
            continue

        heading = _HEADING.match(line)
        if heading:
            flush_paragraph()
            add(_inline_text(heading.group(1)))
            index += 1
            continue

        item = _LIST_ITEM.match(line)
        if item:
            flush_paragraph()
            add(_inline_text(item.group(1)))
            index += 1
            continue

        if _RULE.match(line):
            flush_paragraph()
            index += 1
            continue

        if stripped.startswith(">"):
            paragraph.append(stripped.lstrip(">").strip())
            index += 1
            continue

        paragraph.append(stripped)
        index += 1

    flush_paragraph()
    return blocks


class MarkdownBackend:
    """Read ``.md``/``.markdown`` files as text blocks; rasterization is unsupported."""

    name = "markdown"

    def supported_formats(self) -> frozenset[str]:
        return MARKDOWN_EXTENSIONS | {MARKDOWN_MIME}

    def is_valid(self, path: Path) -> bool:
        return path.suffix.lower() in MARKDOWN_EXTENSIONS

    def supports_pagination(self) -> bool:
        return False

    def page_count(self, path: Path) -> int:
        return 1

    def load(self, path: Path, *, dpi: int) -> list[LoadedImage]:
        raise UnsupportedInputError(
            f"{path.name}: Markdown is a text input; use load_text() instead of load()",
            format=path.suffix.lower(),
            mime=MARKDOWN_MIME,
            supported=self.supported_formats(),
        )

    def load_text(self, path: Path) -> TextDocument | None:
        if not path.exists():
            raise SourceNotFoundError(str(path))
        return TextDocument(blocks=parse_markdown_blocks(decode_text(path.read_bytes())))
