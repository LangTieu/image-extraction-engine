# D6 REPORT — HTML and Markdown backends (branch d6-html-markdown)

Branch: `d6-html-markdown`, cut from `main` (0396cf2, "Merge D5: chunks_jsonl
RAG chunk exporter + typing").

## What changed

| File | Change |
|---|---|
| `engine/backends/base.py` | Added `TextDocument` (`blocks: list[tuple[str, int]]`, `page: int = 0`, plus derived `plain_text` and `char_spans()`); extended the `InputBackend` protocol with `load_text(path) -> TextDocument \| None`; registered `HtmlBackend` and `MarkdownBackend` as defaults. |
| `engine/backends/html.py` | New `HtmlBackend` (`.html`, `.htm`, `text/html`) built on stdlib `html.parser.HTMLParser`. Drops `script`, `style`, `iframe`, `object`, `noscript`, `template`, `title` contents; never reads attributes (`src`, `onerror`, ...), so parsing fetches and runs nothing. Emits one block per `p`, `h1`–`h6`, `li`, `pre` (whitespace preserved) and one row-joined block per `tr` (`td`/`th` cells joined by a space). UTF-8 first (BOM stripped), then `<meta charset>` fallback, then UTF-8 with replacement — no decode crash. |
| `engine/backends/markdown.py` | New `MarkdownBackend` (`.md`, `.markdown`, `text/markdown`) with a line-based stdlib parser: ATX headings, paragraphs, list items, fenced code blocks, blockquotes, rules. Structural markers (`#`, `-`, `1.`, `>`, fences) are stripped; inline markup is left verbatim so identifiers such as `HOT_COIL_0011` keep their underscores. Embedded HTML goes through the same HTML sanitizer. |
| `engine/backends/image.py`, `pdf_pypdfium2.py` | `load_text()` returns `None`: raster images and PDFs have no pre-existing text, OCR runs downstream as before. |
| `engine/schema/models.py` | `Provenance.bbox` is now `BBox \| None`; added `char_span: tuple[int, int] \| None`, extended `coord_space` to `Literal["original", "text"]` and `unit` to `Literal["px", "char"]`. A model validator keeps the pair honest: `original` requires a bbox and `unit="px"`; `text` requires `char_span`, forbids a bbox, and requires `unit="char"`. (D1 provenance semantics are otherwise untouched.) |
| `service/worker/runner.py` | `_process_file` asks the backend for `load_text()` first; when it returns a document the text path runs and the OCR/vision block (preprocessing, Tesseract, `IndustrialVision`) is skipped. `_build_text_result` (new) emits `ExtractionResult(document_type="document_scan", extraction_status=completed, pages=[Page(0)], text_blocks=[...])` with `Provenance(page=0, coord_space="text", unit="char", char_span=...)` and never a bbox. Text uploads over the limit raise the typed `InputLimitError` (job/file ends failed, not crashed). |
| `service/core/settings.py` | `allowed_upload_types` now also allows `text/html,text/markdown`; new `max_text_upload_mb: int = 5`. |
| `service/api/app.py` | `POST /v1/jobs` rejects text uploads over `max_text_upload_mb` with HTTP 413; other MIME types are still rejected with 415. |
| `pyproject.toml` | `addopts = "-q"` → `"--tb=short"`. The project default duplicated the standard `pytest -q` gate into `-qq`, which hides pytest's final `N passed` line (the gate then looks inconclusive even on a green run). Short tracebacks are kept as the default. |

### Where `char_span` points

Text provenance offsets index the document's plain text:
`TextDocument.plain_text` — block texts in reading order joined by a blank line
(`"\n\n"`). `TextDocument.char_spans()` computes them, and the worker writes the
same pairs into each `TextBlock.prov[0].char_span`. Example from the live smoke:
block `"Phiếu cuộn thép"` (15 chars) has `char_span [0, 15]`, the next block
starts at 17. No pixel box is ever synthesized for text input.

`document_type` uses `document_scan`, the closest existing registered category
in `engine/schema/taxonomy.py`; no new taxonomy entry was added.

## Gates (run in this phase, exit codes)

`pytest`, `ruff` and `mypy` are not on PATH here; the project virtualenv
binaries are used, same tools.

| Command | Result |
|---|---|
| `.venv/bin/pytest` | exit 0 — **254 passed**, 2 warnings, 34.5 s (240 before `tests/test_text_backends.py` was added) |
| `.venv/bin/pytest -q` | exit 0 — **254 passed**, 2 warnings, 35.1 s |
| `.venv/bin/pytest --collect-only -q` | exit 0 — **254 tests collected** |
| `.venv/bin/ruff check .` | exit 0 — All checks passed |
| `.venv/bin/mypy --num-workers 1 engine benchmark service tests` | exit 0 — Success: no issues found in 111 source files |
| `.venv/bin/python -m benchmark.validate benchmark/seed` | exit 0 — **35 passed, 0 failed** |

`tests/test_text_backends.py` adds 14 cases over the 240 existing ones:
format→backend resolution, Vietnamese NFC text kept for `.html`/`.md`, empty
inputs giving zero blocks, a malicious HTML fixture (script/iframe/object/style,
`onerror`, remote `src`) with `socket.socket`/`create_connection` monkeypatched
to fail, Markdown heading/list/fence ordering, char spans re-slicing to their
block text, `Provenance` rejecting a missing `char_span` and a text-space bbox,
HTML table row joining, embedded HTML in Markdown, and unclosed markup.

## Live smoke (0.0.0.0:3011)

Uvicorn on `0.0.0.0:3011` with the repo API key, temp
SQLite/uploads/artifacts under `/tmp/d6-s2` (never `service/data/`). Uploads
and polls went through `curl --proxy http://hatch-egress-proxy:3130 --fail`
(real HTTP request, non-2xx would have failed the command):

| Upload | Job | Result |
|---|---|---|
| `sample.html` (`h1 Phiếu cuộn thép`, `p Cuộn cán nóng`, a 2-column coil table, `<script>`, `<style>`, `<img onerror>` and `<iframe>` pointing at 127.0.0.1:9) | `job_61e0558613a9` | completed, `pipeline_path=["backend","text"]`, 4 blocks; table row joined `HOT_COIL_0001 900 mm`; no script/iframe/attribute text |
| `sample.md` (ATX heading, paragraph, list, fenced code) with `export_formats=json,chunks_jsonl` | `job_d4209e63f2bd` | completed, 5 blocks; `Cuộn cán nóng`, `HOT_COIL_0002`, `THICK = 1.25` kept; JSON export 5 `text_blocks`, `chunks_jsonl` export 5 lines |
| `variant_comparison.png` (1120×560, real image) | `job_050598858b25` | completed, `document_type=industrial_hmi`, `pipeline_path=["industrial"]`, 11 OCR `text_blocks` — the OCR path is untouched |
| `benchmark/seed/coil_table/images/coil_table_001.png` (a 1×1 placeholder in the seed set) | `job_f013f45cebc9` | completed, `industrial_hmi`, 0 fields / 0 blocks — expected for a 1×1 pixel, not a regression |

Both text results were fetched with `curl --proxy http://hatch-egress-proxy:3130
--fail` and checked by `python -c` (auth header read from
`~/.image_engine_api_key`, never printed): the result loads through
`engine.schema.models.ExtractionResult.model_validate`, the expected sentence
is present in `text_blocks`, `document_type` is `document_scan`,
`processing.pipeline_path == ["backend", "text"]`, and for every block
`prov[0]` is `{bbox: null, coord_space: "text", unit: "char",
char_span: [start, end]}` with no pixel bbox and no page pixel size. Both
`python -c` checks exited 0. The image path was A/B'd against `0396cf2` in a
temporary worktree on the same PNG: `document_type`, field count (0), block
count and page shape are identical; the only JSON difference is the
`processing` wall-clock total.

## Notes / open items

- Inline Markdown markup (`**`, backticks, links) is deliberately preserved;
  stripping it risks mangling identifiers with underscores. Convert downstream
  if a client needs rendered text.
- `service/web/src/views/UploadView.tsx` still has `accept="image/*"`, so the
  browser file picker does not offer `.html`/`.md` yet. The brief made the web
  build conditional on touching it; it was left untouched. Opening the picker
  to text files is the follow-up if the UI should expose the feature.
- `docs/spec/inputs.md` still documents only image/PDF limits; not updated here
  to keep this phase's scope.
- No new dependency was added: HTML and Markdown parsing use the standard
  library only.
