"""Input backend package: interface, registry and built-in backends."""

from __future__ import annotations

from engine.backends.base import (
    InputBackend,
    TextDocument,
    UnsupportedInputError,
    clear_registry,
    get_backend,
    register_backend,
    registered_backends,
    unregister_backend,
)
from engine.backends.html import HtmlBackend
from engine.backends.image import PillowImageBackend
from engine.backends.markdown import MarkdownBackend
from engine.backends.pdf_pypdfium2 import PypdfiumPdfBackend

__all__ = [
    "HtmlBackend",
    "InputBackend",
    "MarkdownBackend",
    "PillowImageBackend",
    "PypdfiumPdfBackend",
    "TextDocument",
    "UnsupportedInputError",
    "clear_registry",
    "get_backend",
    "register_backend",
    "registered_backends",
    "unregister_backend",
]
