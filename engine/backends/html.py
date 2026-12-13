"""HTML backend (D6): plain-text blocks via the stdlib HTML parser.

No OCR and no new dependency: :class:`html.parser.HTMLParser` walks the
document and emits one text block per block-level element, in document order.
Table rows become one block with the cells joined by a space.

Safety: ``<script>``, ``<style>``, ``<iframe>``, ``<object>``, ``<noscript>``,
``<template>`` and ``<head>`` contents are dropped before they can become
text, and attributes (``src``, ``onerror``, ...) are never read, so parsing
fetches nothing and runs nothing.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from engine.backends.base import TextDocument, UnsupportedInputError
from engine.preprocessing.errors import SourceNotFoundError
from engine.preprocessing.io import LoadedImage

HTML_EXTENSIONS = frozenset({".html", ".htm"})
HTML_MIME = "text/html"

_DROP_TAGS = frozenset(
    {"script", "style", "iframe", "object", "noscript", "template", "title"}
)

_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "body",
        "dd",
        "details",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "legend",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "tfoot",
        "thead",
        "tr",
        "ul",
    }
)

_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9._-]+)", re.I)


def decode_text(raw: bytes) -> str:
    """Decode HTML/Markdown bytes: BOM-less UTF-8 first, then the meta charset."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    match = _META_CHARSET.search(raw[:4096])
    if match:
        try:
            return raw.decode(match.group(1).decode("ascii"), errors="replace")
        except LookupError:
            pass
    return raw.decode("utf-8", errors="replace")


class _BlockParser(HTMLParser):
    """Collect block texts, dropping scripting and embedding elements."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, int]] = []
        self._buffer: list[str] = []
        self._skip_depth = 0
        self._pre = False
        self._table_depth = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def _emit(self, text: str) -> None:
        text = text.strip()
        if text:
            self.blocks.append((text, len(self.blocks)))

    def _flush(self) -> None:
        if not self._buffer:
            return
        raw = "".join(self._buffer)
        self._buffer = []
        text = raw.strip() if self._pre else " ".join(raw.split())
        if not text:
            return
        if self._cell is not None:
            self._cell.append(text)
        else:
            self._emit(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _DROP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "br":
            self._buffer.append("\n" if self._pre else " ")
        elif tag == "pre":
            self._flush()
            self._pre = True
        elif tag == "table":
            self._flush()
            self._table_depth += 1
        elif tag == "tr" and self._table_depth:
            self._flush()
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._flush()
            self._cell = []
        elif tag in _BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _DROP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag == "pre":
            self._flush()
            self._pre = False
        elif tag in ("td", "th") and self._cell is not None:
            self._flush()
            cell = " ".join(self._cell).strip()
            if cell and self._row is not None:
                self._row.append(cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self._flush()
            row = " ".join(self._row).strip()
            self._row = None
            if row:
                self._emit(row)
        elif tag == "table":
            self._flush()
            self._table_depth = max(0, self._table_depth - 1)
        elif tag in _BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._buffer.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def parse_html_blocks(source: str) -> list[tuple[str, int]]:
    """Turn an HTML string into ``(text, order)`` blocks (no OCR)."""
    parser = _BlockParser()
    parser.feed(source)
    parser.close()
    return parser.blocks


class HtmlBackend:
    """Read ``.html``/``.htm`` files as text blocks; rasterization is unsupported."""

    name = "html"

    def supported_formats(self) -> frozenset[str]:
        return HTML_EXTENSIONS | {HTML_MIME}

    def is_valid(self, path: Path) -> bool:
        return path.suffix.lower() in HTML_EXTENSIONS

    def supports_pagination(self) -> bool:
        return False

    def page_count(self, path: Path) -> int:
        return 1

    def load(self, path: Path, *, dpi: int) -> list[LoadedImage]:
        raise UnsupportedInputError(
            f"{path.name}: HTML is a text input; use load_text() instead of load()",
            format=path.suffix.lower(),
            mime=HTML_MIME,
            supported=self.supported_formats(),
        )

    def load_text(self, path: Path) -> TextDocument | None:
        if not path.exists():
            raise SourceNotFoundError(str(path))
        return TextDocument(blocks=parse_html_blocks(decode_text(path.read_bytes())))
