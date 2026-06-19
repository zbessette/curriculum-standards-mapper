# Standards Importer Implementation Plan (Plan 2 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Parse the MA *Information Support Services & Networking* framework `.docx` into structured standards and load them (with embeddings) into the database.

**Architecture:** A `corpus` package with a clean seam: a **parser** turns a source document into `ParsedStandard` records, and an **importer** loads any list of `ParsedStandard` into the DB (framework + parent standards + leaf skills, embedded) inside one transaction. The `.docx` parser is the first concrete source; an HTML parser can be added later behind the same `ParsedStandard` contract. To support batch import atomically, the DAO is refactored to caller-managed transactions (resolves a Plan-1 carry-forward).

**Tech Stack:** Python 3.11 (`uv`), python-docx, the Plan-1 store/embed/match modules, pytest.

**Ground truth (verified against the real file):**
- The `.docx` is heading-based (no tables). `Heading 2` = sections; `Heading 3` = `Standard N: Title`.
- **Real standards live only under sections whose name ends in "Standards"** (Health & Safety Standards; Technical & Integrated Academic Standards; Employability Standards; Entrepreneurship Standards; Digital Literacy & Computer Science Standards) → **14 standards total**.
- Sections `Introduction`, `Credentials of Value`, and `Sample Performance Tasks` also contain `Heading 3`s (including duplicate `Standard N` titles) and **must be excluded**.
- Within a standard: one or more `Normal` paragraphs form the objective ("Students will be able to…"), an optional `Aligned Credentials: …` line, a `Skills:` label, then the skill bullets (`Normal`/`List Paragraph`). Skills are the granular, mappable leaf items.

**Data model mapping:** each framework standard → a parent `Standard` row (`level=0`, `code="Standard N"`, `text=title`, `strand=section name`, `embedding=NULL`); each skill → a leaf `Standard` row (`level=1`, `parent_id=parent`, `code="N.k"`, `text=skill`, `embedding=embed(skill)`).

**Conventions:** TDD; `uv run pytest`; every commit message ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Dependency + real fixture

**Files:**
- Modify: `pyproject.toml` (add python-docx)
- Add: `tests/fixtures/dese-issn.docx` (already present in the working tree — the real DESE framework document, 515 KB)

- [ ] **Step 1: Add python-docx**

Run: `uv add python-docx`
Expected: resolves and updates `uv.lock`; `import docx` becomes available under `uv run`.

- [ ] **Step 2: Confirm the fixture is present**

Run: `file tests/fixtures/dese-issn.docx`
Expected: `Microsoft Word 2007+`. (If missing, download it: `curl -sL -A "Mozilla/5.0" -o tests/fixtures/dese-issn.docx "https://www.doe.mass.edu/ccte/frameworks/program/infosupport-services-networking/infosupport-services-networking-standards-skills.docx"`)

- [ ] **Step 3: Commit**

```bash
git add pyproject.toml uv.lock tests/fixtures/dese-issn.docx
git commit -m "chore: add python-docx and the DESE ISSN framework test fixture"
```

---

### Task 2: DAO → caller-managed transactions

Resolves the Plan-1 carry-forward: `insert_framework`/`insert_standard` currently `commit()` per call, preventing atomic batch import. Remove the per-call commit; callers own the transaction (the importer uses `with conn:`).

**Files:**
- Modify: `app/store/dao.py`
- Test: `tests/store/test_dao.py`

- [ ] **Step 1: Write the failing contract test**

Add to `tests/store/test_dao.py`:
```python
def test_inserts_require_caller_commit(tmp_path):
    db = tmp_path / "t.db"
    conn = connect(db)
    init_schema(conn)
    dao.insert_framework(conn, name="X")
    # Not committed yet: a separate connection must not see it.
    other = connect(db)
    assert other.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 0
    conn.commit()
    after = connect(db)
    assert after.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 1
```
(`tests/store/test_dao.py` already imports `from app.store.db import connect, init_schema` and `from app.store import dao`.)

- [ ] **Step 2: Run it — it FAILS now**

Run: `uv run pytest tests/store/test_dao.py::test_inserts_require_caller_commit -v`
Expected: FAIL — currently the data is auto-committed, so `other` sees count 1, not 0.

- [ ] **Step 3: Remove the per-call commits**

In `app/store/dao.py`, delete the `conn.commit()` line from BOTH `insert_framework` and `insert_standard` (keep `return int(cur.lastrowid)` — `lastrowid` is valid pre-commit). Leave `get_framework` and `list_standards` unchanged.

- [ ] **Step 4: Run the full suite**

Run: `uv run pytest -v`
Expected: ALL pass (the new contract test passes; the existing same-connection DAO tests still pass because uncommitted writes are visible on the same connection). Count: **19 passed** (18 prior + 1 new).

- [ ] **Step 5: Commit**

```bash
git add app/store/dao.py tests/store/test_dao.py
git commit -m "refactor: DAO inserts use caller-managed transactions (no auto-commit)"
```

---

### Task 3: Corpus package + ParsedStandard model

**Files:**
- Create: `app/corpus/__init__.py` (empty)
- Create: `app/corpus/models.py`
- Test: `tests/corpus/__init__.py` (empty), `tests/corpus/test_models.py`

- [ ] **Step 1: Write the failing test**

Create `tests/corpus/__init__.py` (empty), then `tests/corpus/test_models.py`:
```python
from app.corpus.models import ParsedStandard


def test_parsed_standard_defaults():
    s = ParsedStandard(number=7, title="Networking", strand="Tech")
    assert s.number == 7
    assert s.title == "Networking"
    assert s.strand == "Tech"
    assert s.objective == ""
    assert s.skills == []


def test_parsed_standard_skills_are_independent():
    a = ParsedStandard(number=1, title="A", strand="S")
    b = ParsedStandard(number=2, title="B", strand="S")
    a.skills.append("x")
    assert b.skills == []   # no shared mutable default
```

- [ ] **Step 2: Run it — FAIL**

Run: `uv run pytest tests/corpus/test_models.py -v`
Expected: FAIL (ModuleNotFoundError: app.corpus.models).

- [ ] **Step 3: Implement**

Create empty `app/corpus/__init__.py`, then `app/corpus/models.py`:
```python
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ParsedStandard:
    """One framework standard parsed from a source document, with its skills."""

    number: int
    title: str
    strand: str
    objective: str = ""
    skills: list[str] = field(default_factory=list)
```

- [ ] **Step 4: Run it — PASS**

Run: `uv run pytest tests/corpus/test_models.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/corpus/__init__.py app/corpus/models.py tests/corpus/
git commit -m "feat: add corpus package and ParsedStandard model"
```

---

### Task 4: The .docx parser

**Files:**
- Create: `app/corpus/docx_parser.py`
- Test: `tests/corpus/conftest.py`, `tests/corpus/test_docx_parser.py`

- [ ] **Step 1: Write the synthetic fixture + failing tests**

Create `tests/corpus/conftest.py`:
```python
import docx
import pytest


@pytest.fixture
def sample_docx(tmp_path):
    """A tiny doc mirroring the real structure, including a decoy section."""
    doc = docx.Document()

    doc.add_paragraph("Introduction", style="Heading 2")
    doc.add_paragraph("Intro text — not a standard.", style="Normal")

    doc.add_paragraph("Technical & Integrated Academic Standards", style="Heading 2")
    doc.add_paragraph("Standard 7: Fundamentals of Networking", style="Heading 3")
    doc.add_paragraph("Students will be able to configure small", style="Normal")
    doc.add_paragraph("office networks.", style="Normal")
    doc.add_paragraph("Aligned Credentials: CompTIA Network+", style="Normal")
    doc.add_paragraph("Skills:", style="Normal")
    doc.add_paragraph("Configure IP addressing and subnetting.", style="Normal")
    doc.add_paragraph("Diagram a small network topology.", style="List Paragraph")

    doc.add_paragraph("Standard 8: Fundamentals of Cybersecurity", style="Heading 3")
    doc.add_paragraph("Students will be able to apply security basics.", style="Normal")
    doc.add_paragraph("Skills:", style="Normal")
    doc.add_paragraph("Explain incident response procedures.", style="Normal")

    # Decoy: a non-"Standards" section that repeats a Standard heading.
    doc.add_paragraph("Sample Performance Tasks", style="Heading 2")
    doc.add_paragraph("Standard 7: Fundamentals of Networking", style="Heading 3")
    doc.add_paragraph("Build a sample network (a task, not a standard).", style="Normal")

    path = tmp_path / "sample.docx"
    doc.save(str(path))
    return path
```

Create `tests/corpus/test_docx_parser.py`:
```python
from app.corpus.docx_parser import parse_docx


def test_only_standards_sections_are_parsed(sample_docx):
    out = parse_docx(sample_docx)
    assert [s.title for s in out] == [
        "Fundamentals of Networking",
        "Fundamentals of Cybersecurity",
    ]
    # The "Sample Performance Tasks" duplicate of Standard 7 is excluded.
    assert len(out) == 2


def test_captures_number_strand_objective_and_skills(sample_docx):
    net = parse_docx(sample_docx)[0]
    assert net.number == 7
    assert net.strand == "Technical & Integrated Academic Standards"
    assert net.objective == "Students will be able to configure small office networks."
    assert net.skills == [
        "Configure IP addressing and subnetting.",
        "Diagram a small network topology.",
    ]  # "Aligned Credentials:" and the "Skills:" label are excluded


def test_parses_real_dese_framework():
    out = parse_docx("tests/fixtures/dese-issn.docx")
    assert len(out) == 14   # 14 real standards (decoy sections excluded)
    strands = {s.strand for s in out}
    assert {
        "Health & Safety Standards",
        "Technical & Integrated Academic Standards",
        "Employability Standards",
        "Entrepreneurship Standards",
        "Digital Literacy & Computer Science Standards",
    } <= strands
    assert all("Sample Performance" not in s.strand for s in out)
    assert sum(len(s.skills) for s in out) > 100   # many skills overall
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/corpus/test_docx_parser.py -v`
Expected: FAIL (ModuleNotFoundError: app.corpus.docx_parser).

- [ ] **Step 3: Implement the parser**

Create `app/corpus/docx_parser.py`:
```python
from __future__ import annotations

import re
from pathlib import Path

import docx

from app.corpus.models import ParsedStandard

_STANDARD_RE = re.compile(r"^Standard\s+(\d+)\s*:\s*(.+)$")


def parse_docx(path: str | Path) -> list[ParsedStandard]:
    """Parse a MA CVTE framework .docx into ParsedStandard records.

    Only Heading-3 "Standard N: Title" entries under a Heading-2 section whose
    name ends in "Standards" are treated as standards; other sections
    (Introduction, Credentials of Value, Sample Performance Tasks) are skipped.
    """
    doc = docx.Document(str(path))
    standards: list[ParsedStandard] = []
    in_standards_section = False
    current_strand = ""
    current: ParsedStandard | None = None
    collecting_skills = False

    for para in doc.paragraphs:
        style = para.style.name
        text = para.text.strip()
        if not text:
            continue

        if style == "Heading 2":
            current_strand = text
            in_standards_section = text.endswith("Standards")
            current = None
            collecting_skills = False
            continue

        if not in_standards_section:
            continue

        if style == "Heading 3":
            match = _STANDARD_RE.match(text)
            if match:
                current = ParsedStandard(
                    number=int(match.group(1)),
                    title=match.group(2).strip(),
                    strand=current_strand,
                )
                standards.append(current)
            else:
                current = None
            collecting_skills = False
            continue

        if current is None:
            continue

        if text.lower().startswith("skills:"):
            collecting_skills = True
            continue
        if text.startswith("Aligned Credentials"):
            continue

        if collecting_skills:
            current.skills.append(text)
        else:
            current.objective = (
                f"{current.objective} {text}".strip() if current.objective else text
            )

    return standards
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/corpus/test_docx_parser.py -v`
Expected: PASS (3 passed), including the real-framework test asserting exactly 14 standards.

- [ ] **Step 5: Commit**

```bash
git add app/corpus/docx_parser.py tests/corpus/conftest.py tests/corpus/test_docx_parser.py
git commit -m "feat: add section-aware .docx framework parser"
```

---

### Task 5: The importer (load into DB with embeddings, atomically)

**Files:**
- Create: `app/corpus/importer.py`
- Test: `tests/corpus/test_importer.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/corpus/test_importer.py`:
```python
import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.corpus.models import ParsedStandard
from app.corpus.importer import load_framework


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def _parsed():
    return [
        ParsedStandard(number=7, title="Networking", strand="Tech",
                       objective="o1", skills=["alpha", "beta"]),
        ParsedStandard(number=8, title="Cyber", strand="Tech",
                       objective="o2", skills=["gamma"]),
    ]


def test_load_inserts_parents_and_embedded_leaves(tmp_path):
    conn = _conn(tmp_path)
    fid = load_framework(
        conn, FakeEmbeddingClient(dim=8),
        name="MA ISSN", source_url="http://x", version="NG", parsed=_parsed(),
    )
    standards = dao.list_standards(conn, fid)
    parents = [s for s in standards if s.level == 0]
    leaves = [s for s in standards if s.level == 1]

    assert len(parents) == 2 and len(leaves) == 3
    assert all(leaf.embedding is not None for leaf in leaves)
    assert all(parent.embedding is None for parent in parents)

    net = next(p for p in parents if p.code == "Standard 7")
    net_leaves = [s for s in leaves if s.parent_id == net.id]
    assert [s.code for s in net_leaves] == ["7.1", "7.2"]
    assert [s.text for s in net_leaves] == ["alpha", "beta"]
    assert net.text == "Networking" and net.strand == "Tech"


class _BoomEmbed:
    def embed(self, text: str) -> list[float]:
        if text == "beta":
            raise RuntimeError("boom")
        return [0.1] * 8


def test_load_is_atomic_on_embed_failure(tmp_path):
    conn = _conn(tmp_path)
    with pytest.raises(RuntimeError):
        load_framework(
            conn, _BoomEmbed(),
            name="MA ISSN", source_url=None, version=None, parsed=_parsed(),
        )
    # Whole import rolled back — no framework, no standards.
    assert conn.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM standards").fetchone()[0] == 0
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/corpus/test_importer.py -v`
Expected: FAIL (ModuleNotFoundError: app.corpus.importer).

- [ ] **Step 3: Implement the importer**

Create `app/corpus/importer.py`:
```python
from __future__ import annotations

import sqlite3

from app.corpus.models import ParsedStandard
from app.embed.client import EmbeddingClient
from app.store import dao


def load_framework(
    conn: sqlite3.Connection,
    embed_client: EmbeddingClient,
    *,
    name: str,
    source_url: str | None,
    version: str | None,
    parsed: list[ParsedStandard],
    imported_at: str | None = None,
) -> int:
    """Insert a framework, its standards (parents) and skills (embedded leaves).

    Runs in a single transaction: if any embedding or insert fails, nothing is
    persisted.
    """
    with conn:  # commit on success, roll back on exception
        framework_id = dao.insert_framework(
            conn, name=name, source_url=source_url,
            version=version, imported_at=imported_at,
        )
        for standard in parsed:
            parent_id = dao.insert_standard(
                conn, framework_id=framework_id,
                code=f"Standard {standard.number}", text=standard.title,
                strand=standard.strand, level=0, embedding=None,
            )
            for index, skill in enumerate(standard.skills, start=1):
                dao.insert_standard(
                    conn, framework_id=framework_id,
                    code=f"{standard.number}.{index}", text=skill,
                    strand=standard.strand, parent_id=parent_id, level=1,
                    embedding=embed_client.embed(skill),
                )
    return framework_id
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/corpus/test_importer.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/corpus/importer.py tests/corpus/test_importer.py
git commit -m "feat: add atomic framework importer (parents + embedded leaf skills)"
```

---

### Task 6: Import entrypoint + verification summary

**Files:**
- Create: `app/corpus/import_dese.py`
- Test: `tests/corpus/test_import_dese.py`

- [ ] **Step 1: Write the failing test (for the pure summary function)**

Create `tests/corpus/test_import_dese.py`:
```python
from app.corpus.models import ParsedStandard
from app.corpus.import_dese import summarize


def test_summarize_counts_by_strand():
    parsed = [
        ParsedStandard(number=1, title="A", strand="Health & Safety Standards",
                       skills=["x"]),
        ParsedStandard(number=7, title="B", strand="Technical & Integrated Academic Standards",
                       skills=["y", "z"]),
        ParsedStandard(number=8, title="C", strand="Technical & Integrated Academic Standards",
                       skills=["w"]),
    ]
    s = summarize(parsed)
    assert s["standards"] == 3
    assert s["skills"] == 4
    assert s["by_strand"]["Technical & Integrated Academic Standards"] == 2
    assert s["by_strand"]["Health & Safety Standards"] == 1
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/corpus/test_import_dese.py -v`
Expected: FAIL (ModuleNotFoundError: app.corpus.import_dese).

- [ ] **Step 3: Implement the entrypoint**

Create `app/corpus/import_dese.py`:
```python
from __future__ import annotations

import datetime as _dt
import sys
from collections import Counter

from app.config import get_settings
from app.corpus.docx_parser import parse_docx
from app.corpus.importer import load_framework
from app.corpus.models import ParsedStandard
from app.embed.client import OllamaEmbeddingClient
from app.store.db import connect, init_schema

FRAMEWORK_NAME = "MA Information Support Services & Networking"
SOURCE_URL = (
    "https://www.doe.mass.edu/ccte/frameworks/program/"
    "infosupport-services-networking/"
)
VERSION = "Next Generation"
DEFAULT_DOCX = "tests/fixtures/dese-issn.docx"


def summarize(parsed: list[ParsedStandard]) -> dict:
    by_strand = Counter(s.strand for s in parsed)
    return {
        "standards": len(parsed),
        "skills": sum(len(s.skills) for s in parsed),
        "by_strand": dict(by_strand),
    }


def main(argv: list[str]) -> int:
    docx_path = argv[0] if argv else DEFAULT_DOCX
    settings = get_settings()

    parsed = parse_docx(docx_path)
    summary = summarize(parsed)
    print(f"Parsed {summary['standards']} standards, {summary['skills']} skills:")
    for strand, count in summary["by_strand"].items():
        print(f"  - {strand}: {count} standards")

    conn = connect(settings.db_path)
    init_schema(conn)
    embed_client = OllamaEmbeddingClient(
        model=settings.embedding_model, host=settings.ollama_host
    )
    try:
        framework_id = load_framework(
            conn, embed_client,
            name=FRAMEWORK_NAME, source_url=SOURCE_URL, version=VERSION,
            parsed=parsed, imported_at=_dt.datetime.now().isoformat(timespec="seconds"),
        )
    finally:
        embed_client.close()
    print(f"Imported framework #{framework_id} into {settings.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/corpus/test_import_dese.py -v`
Expected: PASS (1 passed).

- [ ] **Step 5: Run the FULL suite**

Run: `uv run pytest -v`
Expected: all pass — **25 passed** (19 after Task 2 + models 2 + parser 3 [incl. real-framework] + importer 2 + import_dese summarize 1 = 27... count may differ slightly; the bar is: zero failures).
> Note: report the actual total; the exact number isn't important, but there must be **0 failures**.

- [ ] **Step 6: Manual end-to-end verification (requires Ollama + the embedding model)**

This is the one-time human check that real embeddings load. It needs Ollama running and the model pulled.
```bash
ollama pull mxbai-embed-large          # one-time (a few hundred MB)
SMT_DATA_DIR=/tmp/smt-import uv run python -m app.corpus.import_dese
```
Expected output: a per-strand summary listing the 5 strands and 14 standards, then `Imported framework #1 into /tmp/smt-import/standards.db`. Then confirm the leaves were embedded:
```bash
SMT_DATA_DIR=/tmp/smt-import uv run python -c "
from app.store.db import connect
c = connect('/tmp/smt-import/standards.db')
print('standards rows:', c.execute('SELECT count(*) FROM standards').fetchone()[0])
print('embedded leaves:', c.execute('SELECT count(*) FROM standards WHERE embedding IS NOT NULL').fetchone()[0])
print('parents:', c.execute('SELECT count(*) FROM standards WHERE level=0').fetchone()[0])
"
```
Expected: `parents: 14`, and `embedded leaves` equal to the total skill count (>100), all non-null.
> If Ollama or the model is unavailable, note that this manual step is pending and proceed — the automated suite already covers the logic with the fake embedder.

- [ ] **Step 7: Commit**

```bash
git add app/corpus/import_dese.py tests/corpus/test_import_dese.py
git commit -m "feat: add DESE framework import entrypoint with verification summary"
```

---

## Self-Review (completed)

- **Spec coverage:** parses the real framework (Task 4, verified == 14 standards, decoys excluded), structures it into the Plan-1 schema (parent standards + leaf skills), embeds leaves via the injected `EmbeddingClient` (fake in tests, Ollama in the entrypoint), loads atomically (Task 5), and provides a runnable verifier (Task 6). Source-agnostic seam = the `ParsedStandard` contract (an HTML parser can be added later producing the same records). Resolves the Plan-1 DAO-transaction carry-forward (Task 2).
- **Placeholder scan:** none — all code/commands complete.
- **Type consistency:** `ParsedStandard(number,title,strand,objective,skills)` is produced by `parse_docx` and consumed by `load_framework`/`summarize`; `load_framework` uses `dao.insert_framework`/`insert_standard` (now commit-free) inside `with conn:`; `OllamaEmbeddingClient(model, host)` + `.close()` match Plan 1; codes are `"Standard N"` (parent) and `"N.k"` (leaf) consistently.
- **Deferred (later plans):** ingestion of curricula (Plan 3), matching (Plan 4) — out of scope here.
