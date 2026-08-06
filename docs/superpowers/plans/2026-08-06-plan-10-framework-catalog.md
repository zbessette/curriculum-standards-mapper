# Framework Catalog Implementation Plan (Plan 10)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the single hardcoded "Import framework" button with a browsable catalog of **46 Massachusetts frameworks** (45 CVTE programs + Digital Literacy & Computer Science), plus CSV import for anything else — and make re-importing safe by preserving the user's accepted mappings.

**Why:** "Import framework" is currently opaque (which framework? what standards?) and MA-CVTE-locked, even though the original spec called for expanding to other standards sets.

**Architecture:** A static `catalog.py` lists what's available (no network to browse). Three *source parsers* all produce the existing `ParsedStandard`, so nothing downstream changes:
- `docx_parser.parse_docx` — MA CVTE (already exists, verified on 6 programs)
- `academic_parser.parse_academic_pdf` — MA DLCS-style bracketed-code PDFs (**new**)
- `csv_parser.parse_csv` — a documented column format for anything else (**new**)

A new `sync_framework` replaces blind insertion: it matches existing standards **by code**, updates changed text (re-embedding only those), inserts new ones, and never deletes a standard that has user decisions attached.

**Verified before writing this plan:**
- All 45 CVTE `.docx` files exist at `https://www.doe.mass.edu/ccte/frameworks/program/<slug>/<slug>-standards-skills.docx` (spot-checked 6, all HTTP 200, all parsed).
- DLCS PDF parses to 58 standards / 246 skills / 4 strands with a bracketed-code grammar (`Abstraction [K-2.CT.a]` followed by numbered skills).
- MA Health/PE and Arts `.docx` do **not** match the CVTE structure (0 standards) — deliberately out of scope; CSV import covers them.

**Tech Stack:** existing modules + `httpx` (already a dep) for downloads. **No new dependencies.**

**Conventions:** TDD; `.venv/bin/python -m pytest`; commits carry **no** `Co-Authored-By` trailer (this repo's history was deliberately stripped of them).

---

### Task 1: The catalog

**Files:**
- Create: `app/corpus/catalog.py`
- Test: `tests/corpus/test_catalog.py`

- [ ] **Step 1: Write failing tests**

Create `tests/corpus/test_catalog.py`:
```python
from app.corpus.catalog import CVTE_URL_TEMPLATE, FrameworkSource, find_source, list_sources


def test_catalog_covers_the_ma_cvte_programs_plus_dlcs():
    sources = list_sources()
    assert len(sources) >= 46
    slugs = {s.slug for s in sources}
    assert "infosupport-services-networking" in slugs
    assert "plumbing" in slugs
    assert "dlcs" in slugs


def test_every_source_is_usable():
    for s in list_sources():
        assert s.slug and s.name and s.url, s.slug
        assert s.kind in ("cvte_docx", "academic_pdf"), s.kind
        assert s.url.startswith("https://"), s.url
        assert s.category in ("Career & Technical", "Academic"), s.category


def test_cvte_urls_follow_the_published_pattern():
    s = find_source("plumbing")
    assert s.url == CVTE_URL_TEMPLATE.format(slug="plumbing")
    assert s.url.endswith("plumbing-standards-skills.docx")


def test_find_source_is_none_for_unknown():
    assert find_source("not-a-real-program") is None


def test_names_are_human_readable():
    s = find_source("infosupport-services-networking")
    assert "Information Support" in s.name
    assert find_source("dlcs").category == "Academic"
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/corpus/test_catalog.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement** — create `app/corpus/catalog.py`:
```python
"""What standards frameworks this app can import.

Static on purpose: browsing the catalog needs no network. Only importing does.
URLs verified against doe.mass.edu — the CVTE ones follow one published pattern.
"""
from __future__ import annotations

from dataclasses import dataclass

CVTE_URL_TEMPLATE = (
    "https://www.doe.mass.edu/ccte/frameworks/program/{slug}/{slug}-standards-skills.docx"
)


@dataclass(frozen=True)
class FrameworkSource:
    slug: str
    name: str
    kind: str        # cvte_docx | academic_pdf
    url: str
    category: str    # "Career & Technical" | "Academic"
    note: str = ""


# (slug, display name) for every MA CVTE program framework.
_CVTE: tuple[tuple[str, str], ...] = (
    ("advanced-manufacturing", "Advanced Manufacturing"),
    ("agricultural-mechanics", "Agricultural Mechanics"),
    ("animal-science", "Animal Science"),
    ("auto-collision", "Auto Collision Repair & Refinishing"),
    ("automotive-technician", "Automotive Technology"),
    ("aviation-maintenance", "Aviation Maintenance"),
    ("biotechnology", "Biotechnology"),
    ("business-technology", "Business Technology"),
    ("cabinetmaking", "Cabinetmaking"),
    ("carpentry", "Carpentry"),
    ("construction-craft-laborer", "Construction Craft Laborer"),
    ("cosmetology", "Cosmetology"),
    ("culinary-arts", "Culinary Arts"),
    ("dental-assisting", "Dental Assisting"),
    ("diesel-tech", "Diesel Technology"),
    ("drafting", "Drafting"),
    ("early-education-care", "Early Education & Care"),
    ("electricity", "Electricity"),
    ("electronics", "Electronics"),
    ("engineering-tech", "Engineering Technology"),
    ("environmental-sci-tech", "Environmental Science & Technology"),
    ("facilities-management", "Facilities Management"),
    ("fashion-tech", "Fashion Technology"),
    ("graphic-design-visual", "Graphic Design & Visual Communication"),
    ("health-assisting", "Health Assisting"),
    ("horticulture", "Horticulture"),
    ("hospitality-management", "Hospitality Management"),
    ("hvac", "HVAC & Refrigeration"),
    ("infosupport-services-networking", "Information Support Services & Networking"),
    ("marine-service-tech", "Marine Service Technology"),
    ("marketing", "Marketing"),
    ("mason-tile-setting", "Masonry & Tile Setting"),
    ("medical-assisting", "Medical Assisting"),
    ("metal-fabrication-joining", "Metal Fabrication & Joining"),
    ("multimedia-prod-broadcast", "Multimedia & Broadcast Production"),
    ("painting-design-tech", "Painting & Design Technology"),
    ("plumbing", "Plumbing"),
    ("power-equipment-tech", "Power Equipment Technology"),
    ("public-safety", "Public Safety"),
    ("robotics-automation-tech", "Robotics & Automation Technology"),
    ("sheet-metalworking", "Sheet Metalworking"),
    ("stationary-engineering", "Stationary Engineering"),
    ("telecom-fiber-optics", "Telecommunications & Fiber Optics"),
    ("veterinary-science", "Veterinary Science"),
    ("web-development", "Web Development"),
)

_ACADEMIC: tuple[FrameworkSource, ...] = (
    FrameworkSource(
        slug="dlcs",
        name="Digital Literacy & Computer Science (K-12)",
        kind="academic_pdf",
        url="https://www.doe.mass.edu/frameworks/dlcs.pdf",
        category="Academic",
        note="Pairs well with any computing CVTE program.",
    ),
)


def list_sources() -> list[FrameworkSource]:
    cvte = [
        FrameworkSource(slug=slug, name=name, kind="cvte_docx",
                        url=CVTE_URL_TEMPLATE.format(slug=slug),
                        category="Career & Technical")
        for slug, name in _CVTE
    ]
    return sorted(cvte + list(_ACADEMIC), key=lambda s: (s.category, s.name))


def find_source(slug: str) -> FrameworkSource | None:
    return next((s for s in list_sources() if s.slug == slug), None)
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/corpus/test_catalog.py -v` → PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/corpus/catalog.py tests/corpus/test_catalog.py
git commit -m "feat: add a catalog of 46 importable Massachusetts frameworks"
```

---

### Task 2: Academic (DLCS-style) PDF parser

**Files:**
- Create: `app/corpus/academic_parser.py`
- Test: `tests/corpus/test_academic_parser.py`

- [ ] **Step 1: Write failing tests**

Create `tests/corpus/test_academic_parser.py`:
```python
import pymupdf
import pytest

from app.corpus.academic_parser import parse_academic_pdf


@pytest.fixture
def sample_pdf(tmp_path):
    """Mirrors the MA DLCS layout: band+strand header, [code] standards, numbered skills."""
    text = (
        "Massachusetts Curriculum Framework for Digital Literacy\n"
        "Kindergarten to Grade 2: Computational Thinking [CT]\n"
        "Abstraction [K-2.CT.a]\n"
        "1. List the attributes of a common object, for example a car.\n"
        "2. Describe a object by its parts.\n"
        "Algorithms [K-2.CT.b]\n"
        "1. Define an algorithm as a sequence of defined steps.\n"
        "Grades 3 to 5: Computing Systems [CS]\n"
        "Computing Devices [3-5.CS.a]\n"
        "1. Describe how computing devices work together in a network.\n"
    )
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(40, 40, 550, 780), text, fontsize=10)
    path = tmp_path / "sample.pdf"
    doc.save(str(path))
    doc.close()
    return path


def test_parses_standards_with_codes_and_titles(sample_pdf):
    parsed = parse_academic_pdf(sample_pdf)
    codes = [p.code for p in parsed]
    assert codes == ["K-2.CT.a", "K-2.CT.b", "3-5.CS.a"]
    assert parsed[0].title == "Abstraction"


def test_groups_skills_under_their_standard(sample_pdf):
    parsed = parse_academic_pdf(sample_pdf)
    assert len(parsed[0].skills) == 2
    assert "attributes of a common object" in parsed[0].skills[0]
    assert len(parsed[1].skills) == 1


def test_tracks_the_strand_from_the_section_header(sample_pdf):
    parsed = parse_academic_pdf(sample_pdf)
    assert "Computational Thinking" in parsed[0].strand
    assert "Computing Systems" in parsed[2].strand


def test_empty_document_yields_nothing(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    path = tmp_path / "blank.pdf"
    doc.save(str(path))
    doc.close()
    assert parse_academic_pdf(path) == []
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/corpus/test_academic_parser.py -v` → FAIL.

- [ ] **Step 3: Implement** — create `app/corpus/academic_parser.py`:
```python
"""Parser for MA academic frameworks that use bracketed standard codes.

Grammar (as published in the Digital Literacy & Computer Science framework):

    Kindergarten to Grade 2: Computational Thinking [CT]   <- grade band : strand
    Abstraction [K-2.CT.a]                                 <- a standard
    1. List the attributes of a common object...           <- a skill
    2. ...

Skills wrap across lines in the PDF, so continuation lines are joined back on.
"""
from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from app.corpus.models import ParsedStandard

_SECTION = re.compile(r"^(.{3,60}?):\s*(.{3,60}?)\s*\[([A-Z]{2,4})\]\s*$")
_STANDARD = re.compile(
    r"^(.{2,70}?)\s*\[((?:K-2|3-5|6-8|9-12|\d{1,2})\.[A-Z]{2,4}\.[a-z])\]\s*$"
)
_SKILL = re.compile(r"^(\d{1,2})\.\s+(.+)$")
_NOISE = ("Massachusetts Curriculum Framework", "Page ")


def parse_academic_pdf(path: str | Path) -> list[ParsedStandard]:
    doc = pymupdf.open(str(path))
    try:
        lines = [ln.strip() for page in doc for ln in page.get_text().splitlines()]
    finally:
        doc.close()

    parsed: list[ParsedStandard] = []
    strand = ""
    current: ParsedStandard | None = None
    pending: str | None = None

    def flush() -> None:
        nonlocal pending
        if current is not None and pending:
            text = re.sub(r"\s+", " ", pending).strip()
            if len(text) > 12:          # ignore stray numbering fragments
                current.skills.append(text)
        pending = None

    for line in lines:
        if not line or line.startswith(_NOISE):
            continue

        match = _STANDARD.match(line)
        if match:
            flush()
            current = ParsedStandard(number=len(parsed) + 1,
                                     title=match.group(1).strip(),
                                     strand=strand or "Other",
                                     code=match.group(2))
            parsed.append(current)
            continue

        match = _SECTION.match(line)
        if match:
            flush()
            strand = f"{match.group(2)} [{match.group(3)}]"
            continue

        match = _SKILL.match(line)
        if match and current is not None:
            flush()
            pending = match.group(2)
            continue

        if pending is not None and not re.fullmatch(r"\d+", line):
            pending += " " + line

    flush()
    return parsed
```

This needs `ParsedStandard` to carry an explicit code. In `app/corpus/models.py`, add a field (defaulting to empty so every existing caller is unaffected):
```python
    code: str = ""
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/corpus/test_academic_parser.py -v` → PASS (4 passed).

- [ ] **Step 5: Verify against the real published framework**

```bash
curl -sL -A "Mozilla/5.0" https://www.doe.mass.edu/frameworks/dlcs.pdf -o /tmp/dlcs.pdf
.venv/bin/python -c "
from app.corpus.academic_parser import parse_academic_pdf
p = parse_academic_pdf('/tmp/dlcs.pdf')
print(len(p), 'standards,', sum(len(s.skills) for s in p), 'skills,', len({s.strand for s in p}), 'strands')
"
```
Expected: **58 standards, ~246 skills, 4 strands**. Report the actual numbers.

- [ ] **Step 6: Commit**

```bash
git add app/corpus/academic_parser.py app/corpus/models.py tests/corpus/test_academic_parser.py
git commit -m "feat: parse MA academic frameworks that use bracketed standard codes"
```

---

### Task 3: CSV import (the universal escape hatch)

**Files:**
- Create: `app/corpus/csv_parser.py`
- Test: `tests/corpus/test_csv_parser.py`

- [ ] **Step 1: Write failing tests**

Create `tests/corpus/test_csv_parser.py`:
```python
import pytest

from app.corpus.csv_parser import CsvFormatError, parse_csv


def _write(tmp_path, text):
    path = tmp_path / "standards.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_groups_skills_under_their_standard(tmp_path):
    path = _write(tmp_path, (
        "standard_code,standard,skill,strand\n"
        "7.1,Networking basics,Configure IP addressing,Technical\n"
        "7.1,Networking basics,Diagram a topology,Technical\n"
        "8.1,Security basics,Explain incident response,Technical\n"
    ))
    parsed = parse_csv(path)
    assert [p.code for p in parsed] == ["7.1", "8.1"]
    assert parsed[0].title == "Networking basics"
    assert parsed[0].skills == ["Configure IP addressing", "Diagram a topology"]
    assert parsed[0].strand == "Technical"


def test_strand_is_optional(tmp_path):
    path = _write(tmp_path, "standard_code,standard,skill\n1.1,A,do a thing\n")
    assert parse_csv(path)[0].strand == "Other"


def test_accepts_common_header_spellings(tmp_path):
    path = _write(tmp_path, "Code,Standard,Skill,Strand\n1.1,A,do a thing,S\n")
    assert parse_csv(path)[0].code == "1.1"


def test_missing_required_columns_is_a_clear_error(tmp_path):
    path = _write(tmp_path, "foo,bar\n1,2\n")
    with pytest.raises(CsvFormatError, match="standard_code"):
        parse_csv(path)


def test_blank_rows_are_skipped(tmp_path):
    path = _write(tmp_path, (
        "standard_code,standard,skill\n"
        "1.1,A,first\n"
        ",,\n"
        "1.1,A,second\n"
    ))
    assert parse_csv(path)[0].skills == ["first", "second"]
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/corpus/test_csv_parser.py -v` → FAIL.

- [ ] **Step 3: Implement** — create `app/corpus/csv_parser.py`:
```python
"""Import standards from a spreadsheet.

This is how frameworks we don't parse natively get in — another state's standards,
a district's own list, or a CASE Network export saved as CSV.

Required columns: standard_code, standard, skill.  Optional: strand.
One row per skill; repeat the standard columns for each of its skills.
"""
from __future__ import annotations

import csv
from pathlib import Path

from app.corpus.models import ParsedStandard

REQUIRED = ("standard_code", "standard", "skill")

_ALIASES = {
    "standard_code": {"standard_code", "code", "standard code", "id"},
    "standard": {"standard", "standard_text", "standard title", "title", "standard name"},
    "skill": {"skill", "skill_text", "objective", "indicator", "descriptor"},
    "strand": {"strand", "domain", "category", "cluster", "section"},
}


class CsvFormatError(ValueError):
    pass


def _map_headers(fieldnames: list[str] | None) -> dict[str, str]:
    found: dict[str, str] = {}
    for raw in fieldnames or []:
        key = (raw or "").strip().lower()
        for canonical, spellings in _ALIASES.items():
            if key in spellings:
                found.setdefault(canonical, raw)
    missing = [c for c in REQUIRED if c not in found]
    if missing:
        raise CsvFormatError(
            "This file is missing required column(s): " + ", ".join(missing)
            + ". Expected at least: standard_code, standard, skill."
        )
    return found


def parse_csv(path: str | Path) -> list[ParsedStandard]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = _map_headers(reader.fieldnames)
        order: list[str] = []
        by_code: dict[str, ParsedStandard] = {}

        for row in reader:
            code = (row.get(columns["standard_code"]) or "").strip()
            title = (row.get(columns["standard"]) or "").strip()
            skill = (row.get(columns["skill"]) or "").strip()
            if not code or not skill:
                continue
            strand = "Other"
            if "strand" in columns:
                strand = (row.get(columns["strand"]) or "").strip() or "Other"

            if code not in by_code:
                by_code[code] = ParsedStandard(
                    number=len(order) + 1, title=title or code,
                    strand=strand, code=code,
                )
                order.append(code)
            by_code[code].skills.append(skill)

    return [by_code[c] for c in order]
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/corpus/test_csv_parser.py -v` → PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/corpus/csv_parser.py tests/corpus/test_csv_parser.py
git commit -m "feat: import standards from CSV for frameworks without a native parser"
```

---

### Task 4: Code-matching sync (preserve the user's decisions)

**Files:**
- Modify: `app/store/dao.py`
- Create: `app/corpus/sync.py`
- Test: `tests/corpus/test_sync.py`

- [ ] **Step 1: Write failing tests**

Create `tests/corpus/test_sync.py`:
```python
from app.corpus.models import ParsedStandard
from app.corpus.sync import sync_framework
from app.embed.fake import FakeEmbeddingClient
from app.store import dao
from app.store.db import connect, init_schema


def _conn(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    return conn


def _parsed(skills=("alpha", "beta")):
    return [ParsedStandard(number=7, title="Networking", strand="Tech",
                           code="Standard 7", skills=list(skills))]


def test_first_sync_creates_the_framework(tmp_path):
    conn = _conn(tmp_path)
    result = sync_framework(conn, FakeEmbeddingClient(dim=8), name="MA ISSN",
                            source_url="u", version="v", parsed=_parsed())
    assert result.added_standards == 1
    assert result.added_skills == 2
    standards = dao.list_standards(conn, result.framework_id)
    assert len([s for s in standards if s.level == 1]) == 2


def test_resync_with_no_changes_touches_nothing(tmp_path):
    conn = _conn(tmp_path)
    first = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed())
    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed())
    assert again.framework_id == first.framework_id
    assert again.added_skills == 0 and again.updated_skills == 0
    assert len(dao.list_standards(conn, first.framework_id)) == 3  # 1 parent + 2 leaves


def test_resync_preserves_accepted_decisions(tmp_path):
    conn = _conn(tmp_path)
    result = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                            source_url="u", version="v", parsed=_parsed())
    leaf = [s for s in dao.list_standards(conn, result.framework_id) if s.level == 1][0]
    course = dao.insert_course(conn, name="C")
    dao.insert_suggestion(conn, course_id=course, standard_id=leaf.id, chunk_id=None,
                          similarity=0.9, verdict=None, rationale=None,
                          confidence_band="high", status="accepted", engine_mode="fast")
    conn.commit()

    sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                   version="v2", parsed=_parsed(("alpha", "beta", "gamma")))

    kept = dao.list_suggestions_for_course(conn, course)
    assert len(kept) == 1 and kept[0].status == "accepted"
    assert kept[0].standard_id == leaf.id, "the standard's identity must survive a resync"


def test_new_skills_are_added_on_resync(tmp_path):
    conn = _conn(tmp_path)
    first = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed())
    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                           version="v2", parsed=_parsed(("alpha", "beta", "gamma")))
    assert again.added_skills == 1
    texts = {s.text for s in dao.list_standards(conn, first.framework_id) if s.level == 1}
    assert "gamma" in texts


def test_changed_wording_is_updated_and_reembedded(tmp_path):
    conn = _conn(tmp_path)
    first = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed(("alpha", "beta")))
    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                           version="v2", parsed=_parsed(("alpha REVISED", "beta")))
    assert again.updated_skills == 1
    texts = {s.text for s in dao.list_standards(conn, first.framework_id) if s.level == 1}
    assert "alpha REVISED" in texts and "alpha" not in texts


def test_skills_dropped_upstream_are_retired_not_deleted_when_in_use(tmp_path):
    conn = _conn(tmp_path)
    result = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                            source_url="u", version="v", parsed=_parsed(("alpha", "beta")))
    leaves = [s for s in dao.list_standards(conn, result.framework_id) if s.level == 1]
    used = [s for s in leaves if s.text == "beta"][0]
    course = dao.insert_course(conn, name="C")
    dao.insert_suggestion(conn, course_id=course, standard_id=used.id, chunk_id=None,
                          similarity=0.9, verdict=None, rationale=None,
                          confidence_band="high", status="accepted", engine_mode="fast")
    conn.commit()

    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                           version="v2", parsed=_parsed(("alpha",)))
    # 'beta' is gone upstream but the user mapped it — it must survive.
    assert again.retired_skills == 1
    still_there = {s.text for s in dao.list_standards(conn, result.framework_id)}
    assert "beta" in still_there
    assert dao.list_suggestions_for_course(conn, course)[0].status == "accepted"
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/corpus/test_sync.py -v` → FAIL.

- [ ] **Step 3: Add DAO support** — append to `app/store/dao.py`:
```python
def find_framework_by_name(conn: sqlite3.Connection, name: str) -> Framework | None:
    row = conn.execute("SELECT * FROM frameworks WHERE name = ?", (name,)).fetchone()
    return Framework(
        id=row["id"], name=row["name"], source_url=row["source_url"],
        version=row["version"], imported_at=row["imported_at"],
    ) if row else None


def update_framework_version(conn: sqlite3.Connection, framework_id: int,
                             version: str | None, imported_at: str | None) -> None:
    conn.execute(
        "UPDATE frameworks SET version = ?, imported_at = ? WHERE id = ?",
        (version, imported_at, framework_id),
    )


def update_standard_text(conn: sqlite3.Connection, standard_id: int, text: str,
                         embedding: list[float] | None) -> None:
    blob = serialize_vector(embedding) if embedding is not None else None
    conn.execute("UPDATE standards SET text = ?, embedding = ? WHERE id = ?",
                 (text, blob, standard_id))


def standard_is_referenced(conn: sqlite3.Connection, standard_id: int) -> bool:
    row = conn.execute(
        "SELECT EXISTS(SELECT 1 FROM suggestions WHERE standard_id = ?)", (standard_id,)
    ).fetchone()
    return bool(row[0])


def delete_standard(conn: sqlite3.Connection, standard_id: int) -> None:
    conn.execute("DELETE FROM standards WHERE id = ?", (standard_id,))
```

- [ ] **Step 4: Implement** — create `app/corpus/sync.py`:
```python
"""Import or re-import a framework without destroying the user's work.

Standards are matched by code. Re-importing therefore keeps the same row ids, so
every accepted or rejected suggestion still points at the right standard. Only
genuinely changed text is re-embedded, so a resync is cheap.
"""
from __future__ import annotations

import datetime as _dt
import sqlite3
from dataclasses import dataclass

from app.corpus.models import ParsedStandard
from app.embed.client import EmbeddingClient
from app.store import dao

RETIRED_PREFIX = "[retired] "


@dataclass
class SyncResult:
    framework_id: int
    created: bool = False
    added_standards: int = 0
    added_skills: int = 0
    updated_skills: int = 0
    retired_skills: int = 0

    @property
    def summary(self) -> str:
        if self.created:
            return f"Imported {self.added_standards} standards and {self.added_skills} skills."
        parts = []
        if self.added_skills:
            parts.append(f"{self.added_skills} new")
        if self.updated_skills:
            parts.append(f"{self.updated_skills} updated")
        if self.retired_skills:
            parts.append(f"{self.retired_skills} retired")
        return "Refreshed — " + (", ".join(parts) if parts else "no changes") + "."


def _parent_code(standard: ParsedStandard) -> str:
    return standard.code or f"Standard {standard.number}"


def _skill_code(standard: ParsedStandard, index: int) -> str:
    base = standard.code or str(standard.number)
    return f"{base}.{index}"


def sync_framework(conn: sqlite3.Connection, embed_client: EmbeddingClient, *,
                   name: str, source_url: str | None, version: str | None,
                   parsed: list[ParsedStandard]) -> SyncResult:
    existing = dao.find_framework_by_name(conn, name)
    stamp = _dt.datetime.now().isoformat(timespec="seconds")

    # Embed before opening the write transaction (network work stays out of the lock).
    wanted: dict[str, tuple[ParsedStandard, int | None, str]] = {}
    for standard in parsed:
        wanted[_parent_code(standard)] = (standard, None, standard.title)
        for index, skill in enumerate(standard.skills, start=1):
            wanted[_skill_code(standard, index)] = (standard, index, skill)

    if existing is None:
        with conn:
            framework_id = dao.insert_framework(conn, name=name, source_url=source_url,
                                                version=version, imported_at=stamp)
        result = SyncResult(framework_id=framework_id, created=True)
        vectors = {
            code: embed_client.embed(text)
            for code, (_s, idx, text) in wanted.items() if idx is not None
        }
        with conn:
            for standard in parsed:
                parent_id = dao.insert_standard(
                    conn, framework_id=framework_id, code=_parent_code(standard),
                    text=standard.title, strand=standard.strand, level=0, embedding=None)
                result.added_standards += 1
                for index, skill in enumerate(standard.skills, start=1):
                    dao.insert_standard(
                        conn, framework_id=framework_id,
                        code=_skill_code(standard, index), text=skill,
                        strand=standard.strand, parent_id=parent_id, level=1,
                        embedding=vectors[_skill_code(standard, index)])
                    result.added_skills += 1
        return result

    framework_id = existing.id
    result = SyncResult(framework_id=framework_id)
    current = {s.code: s for s in dao.list_standards(conn, framework_id)}

    # Only embed what is new or actually reworded.
    to_embed = {
        code: text for code, (_s, idx, text) in wanted.items()
        if idx is not None and (code not in current or current[code].text != text)
    }
    vectors = {code: embed_client.embed(text) for code, text in to_embed.items()}

    with conn:
        parent_ids: dict[str, int] = {}
        for standard in parsed:
            code = _parent_code(standard)
            row = current.get(code)
            if row is None:
                parent_ids[code] = dao.insert_standard(
                    conn, framework_id=framework_id, code=code, text=standard.title,
                    strand=standard.strand, level=0, embedding=None)
                result.added_standards += 1
            else:
                parent_ids[code] = row.id
                if row.text != standard.title:
                    dao.update_standard_text(conn, row.id, standard.title, None)

            for index, skill in enumerate(standard.skills, start=1):
                skill_code = _skill_code(standard, index)
                row = current.get(skill_code)
                if row is None:
                    dao.insert_standard(
                        conn, framework_id=framework_id, code=skill_code, text=skill,
                        strand=standard.strand, parent_id=parent_ids[code], level=1,
                        embedding=vectors[skill_code])
                    result.added_skills += 1
                elif row.text != skill:
                    dao.update_standard_text(conn, row.id, skill, vectors[skill_code])
                    result.updated_skills += 1

        # Anything no longer published upstream.
        for code, row in current.items():
            if code in wanted or row.level != 1:
                continue
            if dao.standard_is_referenced(conn, row.id):
                if not row.text.startswith(RETIRED_PREFIX):
                    dao.update_standard_text(conn, row.id,
                                             RETIRED_PREFIX + row.text, None)
                result.retired_skills += 1
            else:
                dao.delete_standard(conn, row.id)

        dao.update_framework_version(conn, framework_id, version, stamp)
    return result
```

- [ ] **Step 5: Run — PASS**

Run: `.venv/bin/python -m pytest tests/corpus/test_sync.py -v` → PASS (6 passed). Then the full suite → 0 failures.

- [ ] **Step 6: Commit**

```bash
git add app/store/dao.py app/corpus/sync.py tests/corpus/test_sync.py
git commit -m "feat: sync frameworks by standard code so re-import preserves decisions"
```

---

### Task 5: Download + import service

**Files:**
- Create: `app/corpus/fetch.py`
- Test: `tests/corpus/test_fetch.py`

- [ ] **Step 1: Write failing tests**

Create `tests/corpus/test_fetch.py`:
```python
import httpx
import pytest

from app.corpus.fetch import DownloadError, download_source, parse_downloaded
from app.corpus.catalog import find_source


def test_downloads_to_a_file(tmp_path):
    def handler(request):
        assert "standards-skills.docx" in str(request.url)
        return httpx.Response(200, content=b"PK-fake-docx")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    path = download_source(find_source("plumbing"), tmp_path, client=client)
    assert path.exists() and path.read_bytes() == b"PK-fake-docx"
    assert path.suffix == ".docx"


def test_http_error_is_reported_readably(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(404, text="nope")))
    with pytest.raises(DownloadError, match="couldn't be downloaded"):
        download_source(find_source("plumbing"), tmp_path, client=client)


def test_network_failure_is_reported_readably(tmp_path):
    def boom(request):
        raise httpx.ConnectError("offline")

    client = httpx.Client(transport=httpx.MockTransport(boom))
    with pytest.raises(DownloadError, match="internet"):
        download_source(find_source("plumbing"), tmp_path, client=client)


def test_parse_downloaded_dispatches_on_kind(tmp_path, monkeypatch):
    calls = {}
    monkeypatch.setattr("app.corpus.fetch.parse_docx", lambda p: calls.setdefault("docx", p) or [])
    monkeypatch.setattr("app.corpus.fetch.parse_academic_pdf", lambda p: calls.setdefault("pdf", p) or [])
    parse_downloaded(find_source("plumbing"), tmp_path / "a.docx")
    parse_downloaded(find_source("dlcs"), tmp_path / "b.pdf")
    assert "docx" in calls and "pdf" in calls
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/corpus/test_fetch.py -v` → FAIL.

- [ ] **Step 3: Implement** — create `app/corpus/fetch.py`:
```python
"""Download a framework document from its publisher and parse it."""
from __future__ import annotations

from pathlib import Path

import httpx

from app.corpus.academic_parser import parse_academic_pdf
from app.corpus.catalog import FrameworkSource
from app.corpus.docx_parser import parse_docx
from app.corpus.models import ParsedStandard

_UA = "StandardsMap (educational standards mapping tool)"


class DownloadError(RuntimeError):
    pass


def download_source(source: FrameworkSource, directory: str | Path, *,
                    client: httpx.Client | None = None) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    suffix = ".pdf" if source.kind == "academic_pdf" else ".docx"
    target = directory / f"{source.slug}{suffix}"

    owned = client is None
    client = client or httpx.Client(timeout=120.0, follow_redirects=True,
                                    headers={"User-Agent": _UA})
    try:
        response = client.get(source.url)
        response.raise_for_status()
        target.write_bytes(response.content)
    except httpx.HTTPStatusError as exc:
        raise DownloadError(
            f"'{source.name}' couldn't be downloaded (the publisher returned "
            f"{exc.response.status_code}). The document may have moved."
        ) from exc
    except httpx.HTTPError as exc:
        raise DownloadError(
            f"Couldn't reach the publisher to download '{source.name}'. "
            f"Check your internet connection."
        ) from exc
    finally:
        if owned:
            client.close()
    return target


def parse_downloaded(source: FrameworkSource, path: str | Path) -> list[ParsedStandard]:
    if source.kind == "academic_pdf":
        return parse_academic_pdf(path)
    return parse_docx(path)
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/corpus/test_fetch.py -v` → PASS (4 passed). Then the full suite → 0 failures.

- [ ] **Step 5: Commit**

```bash
git add app/corpus/fetch.py tests/corpus/test_fetch.py
git commit -m "feat: download framework documents from their publisher"
```

---

### Task 6: Catalog UI (browse, preview, import, refresh)

Covered in a follow-up pass once Tasks 1–5 are merged, so the UI is built against
working parsers rather than in parallel with them. It will provide:

- `/frameworks` — browse all 46 grouped by category, search box, "Imported ✓" badges
  with standard/skill counts and last-refresh date.
- **Preview before importing** — download + parse, then show strand breakdown and
  sample skills *before* anything is written.
- **Import** / **Refresh** buttons running as background jobs.
- `/frameworks/{id}` — browse the standards actually in the database.
- **Upload CSV** for frameworks without a native parser.
- Replace the home page's single "Import framework" card with a link to the catalog.

---

## Self-Review (completed)

- **Spec coverage:** users choose from 46 MA frameworks instead of one hardcoded import (Tasks 1, 5); non-CVTE is supported via the DLCS-style academic parser (Task 2) and anything else via CSV (Task 3); re-import refreshes to the latest published version while preserving accepted/rejected decisions by matching on code (Task 4).
- **Honest scope:** MA Math/Science/ELA/History and the Health/Arts `.docx` frameworks are **not** natively parsed — verified they use different structures. CSV import is their documented path in.
- **Placeholder scan:** none — all code and tests are complete.
- **Type consistency:** all three parsers return `list[ParsedStandard]`; `ParsedStandard` gains an optional `code` (defaulted, so `import_dese` and existing tests are unaffected); `sync_framework` supersedes `load_framework` for catalog imports but leaves it in place for the existing entrypoint.
- **Data safety:** re-import never deletes a standard that has suggestions attached — it marks it retired; embeddings are only recomputed for text that actually changed.
