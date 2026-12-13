"""D6 tests: HTML and Markdown text backends (no OCR for text-native inputs)."""

from __future__ import annotations

import socket
import unicodedata
from pathlib import Path

import pytest

from engine.backends import HtmlBackend, MarkdownBackend, TextDocument, get_backend
from engine.backends.html import parse_html_blocks
from engine.backends.markdown import parse_markdown_blocks
from engine.schema.models import Provenance


def _texts(blocks: list[tuple[str, int]]) -> list[str]:
    return [text for text, _ in blocks]


# ------------------------------------------------------------- resolution


def test_text_formats_resolve_to_text_backends():
    assert isinstance(get_backend(Path("page.html")), HtmlBackend)
    assert isinstance(get_backend(Path("page.htm")), HtmlBackend)
    assert isinstance(get_backend(Path("notes.md")), MarkdownBackend)
    assert isinstance(get_backend(Path("notes.markdown")), MarkdownBackend)
    assert get_backend(Path("noext"), mime="text/html").name == "html"


# ------------------------------------------------------- 1. UTF-8 NFC text


@pytest.mark.parametrize(
    "name, body",
    [
        ("cuon.html", "<html><body><h1>Cuộn cán nóng</h1></body></html>"),
        ("cuon.md", "# Cuộn cán nóng\n"),
    ],
)
def test_vietnamese_diacritics_kept_in_nfc(tmp_path: Path, name: str, body: str):
    path = tmp_path / name
    path.write_bytes(body.encode("utf-8"))

    document = get_backend(path).load_text(path)

    assert document is not None
    assert "Cuộn cán nóng" in document.blocks[0][0]
    for text, _ in document.blocks:
        assert unicodedata.is_normalized("NFC", text)


# -------------------------------------------------------- 2. empty inputs


@pytest.mark.parametrize("name", ["empty.html", "empty.htm", "empty.md", "empty.markdown"])
def test_empty_text_input_gives_zero_blocks(tmp_path: Path, name: str):
    path = tmp_path / name
    path.write_text("", encoding="utf-8")

    document = get_backend(path).load_text(path)

    assert document is not None
    assert document.blocks == []
    assert document.plain_text == ""


# -------------------------------------------------- 3. malicious HTML safe


def test_script_and_handlers_never_become_text(tmp_path: Path, monkeypatch):
    def _no_network(*args, **kwargs):
        raise AssertionError("text backends must not open sockets")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)

    path = tmp_path / "evil.html"
    path.write_text(
        "<html><head><title>t</title><script>alert(1)</script></head>"
        '<body><p>ok</p><img src="http://127.0.0.1:9/x" onerror="alert(2)">'
        "<iframe src=\"http://127.0.0.1:9/f\">framed</iframe>"
        "<object data=\"http://127.0.0.1:9/o\">objected</object>"
        "<style>body{color:red}</style></body></html>",
        encoding="utf-8",
    )

    document = get_backend(path).load_text(path)

    assert document is not None
    text = "\n".join(_texts(document.blocks))
    assert document.blocks == [("ok", 0)]
    for leaked in ("alert", "framed", "objected", "color:red", "onerror", "127.0.0.1"):
        assert leaked not in text


# ------------------------------------------------ 4. markdown keeps order


def test_markdown_headings_lists_and_fences_keep_order():
    source = (
        "# Cuộn thép\n"
        "\n"
        "Đoạn mở đầu.\n"
        "\n"
        "- mục một\n"
        "- mục hai\n"
        "\n"
        "```\n"
        "WIDTH: 900 mm\n"
        "GRADE: SPHC\n"
        "```\n"
        "\n"
        "## Kết luận\n"
    )

    blocks = parse_markdown_blocks(source)

    assert _texts(blocks) == [
        "Cuộn thép",
        "Đoạn mở đầu.",
        "mục một",
        "mục hai",
        "WIDTH: 900 mm\nGRADE: SPHC",
        "Kết luận",
    ]
    assert [order for _, order in blocks] == [0, 1, 2, 3, 4, 5]


# ---------------------------------------------------- text provenance shape


def test_char_spans_index_plain_text():
    document = TextDocument(blocks=[("Phiếu cuộn thép", 0), ("HOT_COIL_0011", 1)])

    spans = document.char_spans()

    assert spans == [(0, 15), (17, 30)]
    assert document.plain_text == "Phiếu cuộn thép\n\nHOT_COIL_0011"
    assert document.plain_text[spans[1][0] : spans[1][1]] == "HOT_COIL_0011"


def test_text_provenance_forbids_pixel_bbox():
    prov = Provenance(page=0, coord_space="text", unit="char", char_span=(0, 15))
    assert prov.bbox is None

    with pytest.raises(ValueError):
        Provenance(page=0, coord_space="text", unit="char")


# --------------------------------------------------- HTML table row joining


def test_html_table_rows_are_row_joined(tmp_path: Path):
    path = tmp_path / "table.html"
    path.write_text(
        "<table><tr><th>COIL</th><th>WIDTH</th></tr>"
        "<tr><td>HOT_COIL_0001</td><td>900</td></tr></table>",
        encoding="utf-8",
    )

    document = get_backend(path).load_text(path)

    assert document is not None
    assert _texts(document.blocks) == ["COIL WIDTH", "HOT_COIL_0001 900"]


def test_markdown_embedded_html_is_sanitized():
    blocks = parse_markdown_blocks(
        "Trước\n\n<script>alert(1)</script><p>Sau</p>\n"
    )
    assert _texts(blocks) == ["Trước", "Sau"]


def test_parse_html_blocks_handles_unclosed_markup():
    assert parse_html_blocks("<p>a<p>b") == [("a", 0), ("b", 1)]
