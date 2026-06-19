# Document Ingestion Implementation Plan (Plan 3 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ingest uploaded curricula (PDF + Word) into the database: extract text with source locations, chunk it, embed each chunk, and store it — idempotently.

**Architecture:** An `ingest` package with a clean pipeline: **extractor** (PDF/Word → `Segment`s with locations) → **chunker** (`Segment`s → bounded chunks) → **ingest_document** (hash for idempotency → extract → chunk → embed before the write transaction → store document + chunks). Scanned PDFs (no text layer) are detected and flagged `extract_quality="needs_ocr"` (an OCR engine can be added later behind the extractor seam). Chunks are stored in the Plan-1 `chunks` table and embedded via the Plan-1 `EmbeddingClient`.

**Tech Stack:** Python 3.11 (`uv`), PyMuPDF (`pymupdf`, verified 1.27.2 — `import pymupdf`; per-page `get_text()`; blank pages return `""`), python-docx (already a dep), the Plan-1 store/embed modules, pytest.

**Conventions:** TDD; `uv run pytest`; every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Settings chunk config + Course/Document/Chunk models & DAO

**Files:**
- Modify: `app/config.py`, `app/store/models.py`, `app/store/dao.py`
- Test: `tests/store/test_dao_ingest.py`, `tests/test_config.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/test_config.py`:
```python
def test_chunk_settings_defaults_and_overrides(monkeypatch):
    from app.config import get_settings
    s = get_settings()
    assert s.chunk_max_chars == 800
    assert s.chunk_overlap == 100
    monkeypatch.setenv("SMT_CHUNK_MAX_CHARS", "500")
    monkeypatch.setenv("SMT_CHUNK_OVERLAP", "50")
    s2 = get_settings()
    assert s2.chunk_max_chars == 500
    assert s2.chunk_overlap == 50
```

Create `tests/store/test_dao_ingest.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def test_course_create_find_list(tmp_path):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="Networking I")
    conn.commit()
    assert dao.find_course_by_name(conn, "Networking I").id == cid
    assert dao.find_course_by_name(conn, "Nope") is None
    assert [c.name for c in dao.list_courses(conn)] == ["Networking I"]


def test_document_insert_and_find_by_hash(tmp_path):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(
        conn, course_id=cid, filename="u4.pdf", doc_type="pdf",
        path="/x/u4.pdf", file_hash="abc", extract_quality="ok",
    )
    conn.commit()
    found = dao.find_document_by_hash(conn, cid, "abc")
    assert found.id == did and found.filename == "u4.pdf"
    assert dao.find_document_by_hash(conn, cid, "other") is None


def test_chunk_insert_and_list_roundtrip(tmp_path):
    conn = _conn(tmp_path)
    emb = FakeEmbeddingClient(dim=8)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(
        conn, course_id=cid, filename="f", doc_type="pdf",
        path="/f", file_hash="h", extract_quality="ok",
    )
    dao.insert_chunk(conn, document_id=did, text="alpha", location="p.1",
                     embedding=emb.embed("alpha"))
    conn.commit()
    chunks = dao.list_chunks(conn, did)
    assert len(chunks) == 1
    assert chunks[0].text == "alpha" and chunks[0].location == "p.1"
    assert chunks[0].embedding is not None and len(chunks[0].embedding) == 8
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/store/test_dao_ingest.py tests/test_config.py::test_chunk_settings_defaults_and_overrides -v`
Expected: FAIL (AttributeError / missing functions).

- [ ] **Step 3: Add chunk settings to `app/config.py`**

In the `Settings` dataclass add two fields (after `top_k`):
```python
    chunk_max_chars: int = 800
    chunk_overlap: int = 100
```
In `get_settings()` add (before the closing `return Settings(**kwargs)` — i.e. inside the kwargs-building block):
```python
    if v := os.environ.get("SMT_CHUNK_MAX_CHARS"):
        kwargs["chunk_max_chars"] = int(v)
    if v := os.environ.get("SMT_CHUNK_OVERLAP"):
        kwargs["chunk_overlap"] = int(v)
```

- [ ] **Step 4: Add models to `app/store/models.py`**

Append:
```python
@dataclass
class Course:
    id: int
    name: str
    created_at: str | None = None


@dataclass
class Document:
    id: int
    course_id: int
    filename: str
    type: str | None = None
    path: str | None = None
    file_hash: str | None = None
    extract_quality: str | None = None


@dataclass
class Chunk:
    id: int
    document_id: int
    text: str
    location: str | None = None
    embedding: list[float] | None = None
```

- [ ] **Step 5: Add DAO functions to `app/store/dao.py`**

Update the import line to include the new models:
```python
from app.store.models import Framework, Standard, Course, Document, Chunk
```
Append these functions:
```python
def insert_course(conn: sqlite3.Connection, name: str,
                  created_at: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO courses (name, created_at) VALUES (?, ?)", (name, created_at)
    )
    return int(cur.lastrowid)


def find_course_by_name(conn: sqlite3.Connection, name: str) -> Course | None:
    row = conn.execute("SELECT * FROM courses WHERE name = ?", (name,)).fetchone()
    return Course(id=row["id"], name=row["name"], created_at=row["created_at"]) if row else None


def list_courses(conn: sqlite3.Connection) -> list[Course]:
    rows = conn.execute("SELECT * FROM courses ORDER BY id").fetchall()
    return [Course(id=r["id"], name=r["name"], created_at=r["created_at"]) for r in rows]


def _row_to_document(row: sqlite3.Row) -> Document:
    return Document(
        id=row["id"], course_id=row["course_id"], filename=row["filename"],
        type=row["type"], path=row["path"], file_hash=row["file_hash"],
        extract_quality=row["extract_quality"],
    )


def insert_document(conn: sqlite3.Connection, *, course_id: int, filename: str,
                    doc_type: str | None, path: str | None, file_hash: str | None,
                    extract_quality: str | None) -> int:
    cur = conn.execute(
        "INSERT INTO documents (course_id, filename, type, path, file_hash, extract_quality) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, filename, doc_type, path, file_hash, extract_quality),
    )
    return int(cur.lastrowid)


def find_document_by_hash(conn: sqlite3.Connection, course_id: int,
                          file_hash: str) -> Document | None:
    row = conn.execute(
        "SELECT * FROM documents WHERE course_id = ? AND file_hash = ?",
        (course_id, file_hash),
    ).fetchone()
    return _row_to_document(row) if row else None


def insert_chunk(conn: sqlite3.Connection, *, document_id: int, text: str,
                 location: str | None, embedding: list[float] | None) -> int:
    blob = serialize_vector(embedding) if embedding is not None else None
    cur = conn.execute(
        "INSERT INTO chunks (document_id, text, location, embedding) VALUES (?, ?, ?, ?)",
        (document_id, text, location, blob),
    )
    return int(cur.lastrowid)


def list_chunks(conn: sqlite3.Connection, document_id: int) -> list[Chunk]:
    rows = conn.execute(
        "SELECT * FROM chunks WHERE document_id = ? ORDER BY id", (document_id,)
    ).fetchall()
    out = []
    for r in rows:
        emb = deserialize_vector(r["embedding"]).tolist() if r["embedding"] else None
        out.append(Chunk(id=r["id"], document_id=r["document_id"], text=r["text"],
                         location=r["location"], embedding=emb))
    return out
```

- [ ] **Step 6: Run — PASS**

Run: `uv run pytest tests/store/test_dao_ingest.py tests/test_config.py -v`
Expected: PASS (config 4 + dao_ingest 3).

- [ ] **Step 7: Commit**

```bash
git add app/config.py app/store/models.py app/store/dao.py tests/store/test_dao_ingest.py tests/test_config.py
git commit -m "feat: add course/document/chunk models, DAO, and chunk settings"
```

---

### Task 2: Extractors (PDF, Word incl. tables, dispatcher)

**Files:**
- Create: `app/ingest/__init__.py`, `app/ingest/models.py`, `app/ingest/pdf_extractor.py`, `app/ingest/docx_extractor.py`, `app/ingest/extractor.py`
- Test: `tests/ingest/__init__.py`, `tests/ingest/conftest.py`, `tests/ingest/test_extractor.py`
- Modify: `pyproject.toml` (add pymupdf)

- [ ] **Step 1: Add PyMuPDF**

Run: `uv add pymupdf` → resolves; `import pymupdf` works under `uv run`.

- [ ] **Step 2: Write fixtures + failing tests**

Create `tests/ingest/__init__.py` (empty), then `tests/ingest/conftest.py`:
```python
import docx
import pymupdf
import pytest


@pytest.fixture
def text_pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Lesson 4.2: configure a small office network.")
    doc.new_page().insert_text((72, 72), "Lesson 4.3: firewalls and incident response.")
    path = tmp_path / "unit4.pdf"
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def scanned_pdf(tmp_path):
    """A PDF with a page but no text layer (simulates a scan)."""
    doc = pymupdf.open()
    doc.new_page()  # blank page, no text
    path = tmp_path / "scan.pdf"
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def lesson_docx(tmp_path):
    doc = docx.Document()
    doc.add_paragraph("Unit 4: Networking", style="Heading 1")
    doc.add_paragraph("Students configure IP addressing.", style="Normal")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Objective"
    table.rows[0].cells[1].text = "Diagram a small network topology."
    path = tmp_path / "lesson.docx"
    doc.save(str(path))
    return path
```

Create `tests/ingest/test_extractor.py`:
```python
import pytest
from app.ingest.extractor import extract
from app.ingest.pdf_extractor import extract_pdf
from app.ingest.docx_extractor import extract_docx


def test_pdf_extracts_per_page_with_locations(text_pdf):
    result = extract_pdf(text_pdf)
    assert result.quality == "ok"
    assert [s.location for s in result.segments] == ["p.1", "p.2"]
    assert "configure a small office network" in result.segments[0].text


def test_scanned_pdf_flagged_needs_ocr(scanned_pdf):
    result = extract_pdf(scanned_pdf)
    assert result.quality == "needs_ocr"
    assert result.segments == []


def test_docx_extracts_paragraphs_and_tables(lesson_docx):
    result = extract_docx(lesson_docx)
    assert result.quality == "ok"
    texts = [s.text for s in result.segments]
    assert "Students configure IP addressing." in texts
    # table cell content is captured
    assert any("Diagram a small network topology." in t for t in texts)
    # heading is used as the location for the body paragraph
    para = next(s for s in result.segments if "IP addressing" in s.text)
    assert para.location == "Unit 4: Networking"


def test_dispatch_by_extension(text_pdf, lesson_docx):
    assert extract(text_pdf).quality == "ok"
    assert extract(lesson_docx).quality == "ok"
    with pytest.raises(ValueError):
        extract("notes.txt")
```

- [ ] **Step 3: Run — FAIL**

Run: `uv run pytest tests/ingest/test_extractor.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 4: Implement models + extractors**

Create `app/ingest/__init__.py` (empty), then `app/ingest/models.py`:
```python
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Segment:
    text: str
    location: str


@dataclass
class ExtractResult:
    segments: list[Segment] = field(default_factory=list)
    quality: str = "ok"  # "ok" | "needs_ocr" | "empty"
```

Create `app/ingest/pdf_extractor.py`:
```python
from __future__ import annotations

from pathlib import Path

import pymupdf

from app.ingest.models import ExtractResult, Segment


def extract_pdf(path: str | Path) -> ExtractResult:
    doc = pymupdf.open(str(path))
    try:
        segments: list[Segment] = []
        for page in doc:
            text = page.get_text().strip()
            if text:
                segments.append(Segment(text=text, location=f"p.{page.number + 1}"))
    finally:
        doc.close()
    # A PDF with pages but no extractable text is almost certainly scanned.
    quality = "ok" if segments else "needs_ocr"
    return ExtractResult(segments=segments, quality=quality)
```

Create `app/ingest/docx_extractor.py`:
```python
from __future__ import annotations

from pathlib import Path

import docx

from app.ingest.models import ExtractResult, Segment


def extract_docx(path: str | Path) -> ExtractResult:
    document = docx.Document(str(path))
    segments: list[Segment] = []

    current_heading = "Document"
    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if para.style.name.startswith("Heading"):
            current_heading = text
            continue
        segments.append(Segment(text=text, location=current_heading))

    for index, table in enumerate(document.tables, start=1):
        for row in table.rows:
            for cell in row.cells:
                text = cell.text.strip()
                if text:
                    segments.append(Segment(text=text, location=f"Table {index}"))

    quality = "ok" if segments else "empty"
    return ExtractResult(segments=segments, quality=quality)
```

Create `app/ingest/extractor.py`:
```python
from __future__ import annotations

from pathlib import Path

from app.ingest.docx_extractor import extract_docx
from app.ingest.models import ExtractResult
from app.ingest.pdf_extractor import extract_pdf


def extract(path: str | Path) -> ExtractResult:
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path)
    if suffix == ".docx":
        return extract_docx(path)
    raise ValueError(f"Unsupported file type: {suffix!r} (supported: .pdf, .docx)")
```

- [ ] **Step 5: Run — PASS**

Run: `uv run pytest tests/ingest/test_extractor.py -v` → PASS (4 passed).

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock app/ingest/ tests/ingest/
git commit -m "feat: add PDF/Word extractors with locations and scanned-PDF detection"
```

---

### Task 3: Chunker

**Files:**
- Create: `app/ingest/chunker.py`
- Test: `tests/ingest/test_chunker.py`

- [ ] **Step 1: Write failing tests**

Create `tests/ingest/test_chunker.py`:
```python
from app.ingest.models import Segment
from app.ingest.chunker import chunk_segments


def test_short_segments_pass_through_grouped_by_location():
    segs = [Segment("alpha", "p.1"), Segment("beta", "p.1"), Segment("gamma", "p.2")]
    out = chunk_segments(segs, max_chars=800, overlap=100)
    assert [(c.text, c.location) for c in out] == [
        ("alpha\nbeta", "p.1"),
        ("gamma", "p.2"),
    ]


def test_long_text_is_windowed_with_overlap():
    text = "x" * 1000
    out = chunk_segments([Segment(text, "p.1")], max_chars=400, overlap=100)
    # step = 400 - 100 = 300 -> windows at 0, 300, 600 (last covers to end)
    assert len(out) == 3
    assert all(len(c.text) <= 400 for c in out)
    assert all(c.location == "p.1" for c in out)
    # windows overlap (consecutive starts differ by step=300 < 400)
    assert out[0].text[-50:] == out[1].text[200:250]


def test_empty_input_returns_empty():
    assert chunk_segments([], max_chars=400, overlap=100) == []
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/ingest/test_chunker.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement**

Create `app/ingest/chunker.py`:
```python
from __future__ import annotations

from itertools import groupby

from app.ingest.models import Segment


def chunk_segments(segments: list[Segment], max_chars: int = 800,
                   overlap: int = 100) -> list[Segment]:
    """Group consecutive segments by location, then window long text with overlap."""
    chunks: list[Segment] = []
    for location, group in groupby(segments, key=lambda s: s.location):
        text = "\n".join(s.text for s in group).strip()
        for piece in _window(text, max_chars, overlap):
            chunks.append(Segment(text=piece, location=location))
    return chunks


def _window(text: str, max_chars: int, overlap: int) -> list[str]:
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    step = max(1, max_chars - overlap)
    pieces: list[str] = []
    for start in range(0, len(text), step):
        piece = text[start:start + max_chars].strip()
        if piece:
            pieces.append(piece)
        if start + max_chars >= len(text):
            break
    return pieces
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/ingest/test_chunker.py -v` → PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/ingest/chunker.py tests/ingest/test_chunker.py
git commit -m "feat: add location-aware chunker with overlap windowing"
```

---

### Task 4: Ingestion orchestration

**Files:**
- Create: `app/ingest/ingest.py`
- Test: `tests/ingest/test_ingest.py`

- [ ] **Step 1: Write failing tests**

Create `tests/ingest/test_ingest.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.ingest.ingest import ingest_document


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def test_ingest_stores_document_and_embedded_chunks(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="Networking I")
    conn.commit()

    did = ingest_document(conn, FakeEmbeddingClient(dim=8),
                          course_id=cid, path=text_pdf)

    doc = dao.find_document_by_hash(
        conn, cid, dao._row_to_document(
            conn.execute("SELECT * FROM documents WHERE id=?", (did,)).fetchone()
        ).file_hash,
    )
    assert doc.extract_quality == "ok"
    chunks = dao.list_chunks(conn, did)
    assert len(chunks) == 2                       # one per page
    assert {c.location for c in chunks} == {"p.1", "p.2"}
    assert all(c.embedding is not None for c in chunks)


def test_ingest_is_idempotent_on_same_file(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="C")
    conn.commit()
    first = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=text_pdf)
    second = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=text_pdf)
    assert first == second                        # same document id returned
    assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 1
    assert len(dao.list_chunks(conn, first)) == 2  # not duplicated


def test_scanned_pdf_is_stored_flagged_with_no_chunks(tmp_path, scanned_pdf):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="C")
    conn.commit()
    did = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=scanned_pdf)
    row = conn.execute("SELECT extract_quality FROM documents WHERE id=?", (did,)).fetchone()
    assert row["extract_quality"] == "needs_ocr"
    assert dao.list_chunks(conn, did) == []
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/ingest/test_ingest.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement**

Create `app/ingest/ingest.py`:
```python
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from app.embed.client import EmbeddingClient
from app.ingest.chunker import chunk_segments
from app.ingest.extractor import extract
from app.store import dao


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_document(
    conn: sqlite3.Connection,
    embed_client: EmbeddingClient,
    *,
    course_id: int,
    path: str | Path,
    max_chars: int = 800,
    overlap: int = 100,
) -> int:
    """Extract, chunk, embed, and store a curriculum file. Idempotent per (course, file hash)."""
    path = Path(path)
    file_hash = _file_hash(path)

    existing = dao.find_document_by_hash(conn, course_id, file_hash)
    if existing is not None:
        return existing.id  # unchanged file already ingested — skip

    result = extract(path)
    chunks = chunk_segments(result.segments, max_chars=max_chars, overlap=overlap)
    # Embed before opening the write transaction (keeps the DB lock brief; stays atomic).
    vectors = [embed_client.embed(chunk.text) for chunk in chunks]

    with conn:
        document_id = dao.insert_document(
            conn, course_id=course_id, filename=path.name,
            doc_type=path.suffix.lower().lstrip("."), path=str(path),
            file_hash=file_hash, extract_quality=result.quality,
        )
        for chunk, vector in zip(chunks, vectors):
            dao.insert_chunk(conn, document_id=document_id, text=chunk.text,
                             location=chunk.location, embedding=vector)
    return document_id
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/ingest/test_ingest.py -v` → PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/ingest/ingest.py tests/ingest/test_ingest.py
git commit -m "feat: add idempotent document ingestion (extract -> chunk -> embed -> store)"
```

---

### Task 5: Ingest CLI + verification

**Files:**
- Create: `app/ingest/ingest_cli.py`
- Test: `tests/ingest/test_ingest_cli.py`

- [ ] **Step 1: Write failing test (pure helper)**

Create `tests/ingest/test_ingest_cli.py`:
```python
from app.ingest.ingest_cli import build_report_line


def test_build_report_line():
    line = build_report_line(filename="u4.pdf", quality="ok", n_chunks=12)
    assert "u4.pdf" in line
    assert "ok" in line
    assert "12" in line
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/ingest/test_ingest_cli.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement**

Create `app/ingest/ingest_cli.py`:
```python
from __future__ import annotations

import sys

from app.config import get_settings
from app.embed.client import OllamaEmbeddingClient
from app.ingest.ingest import ingest_document
from app.store import dao
from app.store.db import connect, init_schema


def build_report_line(*, filename: str, quality: str, n_chunks: int) -> str:
    return f"  {filename}: quality={quality}, {n_chunks} chunks"


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python -m app.ingest.ingest_cli <course name> <file> [<file> ...]")
        return 2

    course_name, file_paths = argv[0], argv[1:]
    settings = get_settings()
    conn = connect(settings.db_path)
    init_schema(conn)

    course = dao.find_course_by_name(conn, course_name)
    if course is None:
        course_id = dao.insert_course(conn, name=course_name)
        conn.commit()
    else:
        course_id = course.id

    print(f"Ingesting into course '{course_name}' (#{course_id}):")
    with OllamaEmbeddingClient(
        model=settings.embedding_model, host=settings.ollama_host
    ) as embed_client:
        for file_path in file_paths:
            document_id = ingest_document(
                conn, embed_client, course_id=course_id, path=file_path,
                max_chars=settings.chunk_max_chars, overlap=settings.chunk_overlap,
            )
            row = conn.execute(
                "SELECT filename, extract_quality FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            n_chunks = len(dao.list_chunks(conn, document_id))
            print(build_report_line(
                filename=row["filename"], quality=row["extract_quality"],
                n_chunks=n_chunks,
            ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/ingest/test_ingest_cli.py -v` → PASS (1 passed).

- [ ] **Step 5: Run the FULL suite**

Run: `uv run pytest -q` → expected **0 failures** (~45 passed; report the actual number).

- [ ] **Step 6: Manual end-to-end (requires Ollama + embedding model)**

```bash
# Make a quick text PDF to ingest:
uv run --with pymupdf python -c "
import pymupdf
d=pymupdf.open(); d.new_page().insert_text((72,72),'Lesson 4.2: configure a small office network, assign static IP addresses.')
d.save('/tmp/sample_lesson.pdf')
"
SMT_DATA_DIR=/tmp/smt-ingest uv run python -m app.ingest.ingest_cli "Networking I" /tmp/sample_lesson.pdf
```
Expected: prints `Ingesting into course 'Networking I' (#1):` then a line like `sample_lesson.pdf: quality=ok, 1 chunks`. Re-running the same command prints the same line but does NOT duplicate the document (idempotent).
> If Ollama/model is unavailable, note this step pending and proceed — the automated suite covers the logic with the fake embedder.

- [ ] **Step 7: Commit**

```bash
git add app/ingest/ingest_cli.py tests/ingest/test_ingest_cli.py
git commit -m "feat: add ingest CLI for loading curricula into a course"
```

---

## Self-Review (completed)

- **Spec coverage:** PDF + Word ingestion (incl. tables) → located chunks → embedded → stored (Tasks 2–4); idempotent re-ingest via file hash (Task 4); scanned-PDF detection flagged `needs_ocr` (the spec's OCR fallback, minus the OCR engine — deferred behind the extractor seam); chunk size/overlap configurable (Task 1); a CLI to drive it + manual verification (Task 5). Course/Document/Chunk persistence completes the Plan-1 schema's DAO.
- **Placeholder scan:** none — all code/commands complete.
- **Type consistency:** `Segment`/`ExtractResult` produced by extractors, consumed by the chunker and `ingest_document`; `dao.insert_document(doc_type=...)` avoids shadowing `type`; embeddings stored via the Plan-1 `serialize_vector`; `EmbeddingClient` fake in tests / Ollama in the CLI; chunk settings flow config → CLI → `ingest_document`.
- **Deferred:** an OCR engine for `needs_ocr` docs; the matching of these chunks against standards is Plan 4; the web upload UI is Plan 5.
