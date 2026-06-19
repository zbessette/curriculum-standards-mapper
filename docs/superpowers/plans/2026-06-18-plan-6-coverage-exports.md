# Coverage Dashboard + Exports Implementation Plan (Plan 6 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The payoff view — a coverage dashboard (matrix · gaps · by-course) over **accepted** mappings, plus **CSV / Excel / PDF** exports. This completes the tool against the spec.

**Architecture:** A pure `build_coverage(conn, framework_id)` computes everything from accepted/pending suggestions: overall + per-strand + per-course coverage of leaf skills, a parent-standard × course matrix, and the gap list. The web layer renders a dashboard template; export functions turn the same `Coverage` object into CSV (accepted mappings), an Excel workbook (Summary/Matrix/Mappings/Gaps), and a PDF summary report. Exports use pure-Python `openpyxl` + `fpdf2` (no system deps); the dashboard reuses the local CSS/HTMX setup from Plan 5.

**Coverage semantics:** a **leaf skill** (level 1) is *covered* if it has ≥1 `accepted` suggestion in any course. Stats and gaps are leaf-level; the **matrix** is parent-standard (level 0) × course, where a cell is `covered` (any child leaf accepted in that course), else `suggested` (any child leaf pending), else `none`.

**Tech Stack:** the Plan-1..5 modules, `openpyxl`, `fpdf2`, FastAPI, pytest.

**Conventions:** TDD; `uv run pytest`; every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Coverage computation

**Files:**
- Modify: `app/store/dao.py`
- Create: `app/coverage/__init__.py`, `app/coverage/compute.py`
- Test: `tests/store/test_dao_all_suggestions.py`, `tests/coverage/__init__.py`, `tests/coverage/test_compute.py`

- [ ] **Step 1: Write failing tests**

Create `tests/store/test_dao_all_suggestions.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao


def test_list_all_suggestions_spans_courses(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="1.1", text="s", level=1)
    c1 = dao.insert_course(conn, name="A")
    c2 = dao.insert_course(conn, name="B")
    dao.insert_suggestion(conn, course_id=c1, standard_id=sid, chunk_id=None, similarity=0.7,
                          verdict=None, rationale=None, confidence_band="med",
                          status="accepted", engine_mode="fast")
    dao.insert_suggestion(conn, course_id=c2, standard_id=sid, chunk_id=None, similarity=0.6,
                          verdict=None, rationale=None, confidence_band="low",
                          status="pending", engine_mode="fast")
    conn.commit()
    alls = dao.list_all_suggestions(conn)
    assert len(alls) == 2
    assert {s.course_id for s in alls} == {c1, c2}
```

Create `tests/coverage/__init__.py` (empty), then `tests/coverage/test_compute.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao
from app.coverage.compute import build_coverage


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    # Strand "Technical": parent 7 with leaves 7.1, 7.2; parent 8 with leaf 8.1
    p7 = dao.insert_standard(conn, framework_id=fid, code="Standard 7", text="Networking",
                             strand="Technical", level=0)
    l71 = dao.insert_standard(conn, framework_id=fid, code="7.1", text="topology",
                              strand="Technical", parent_id=p7, level=1)
    l72 = dao.insert_standard(conn, framework_id=fid, code="7.2", text="ip",
                              strand="Technical", parent_id=p7, level=1)
    p8 = dao.insert_standard(conn, framework_id=fid, code="Standard 8", text="Security",
                             strand="Technical", level=0)
    l81 = dao.insert_standard(conn, framework_id=fid, code="8.1", text="incident",
                              strand="Technical", parent_id=p8, level=1)
    c1 = dao.insert_course(conn, name="Networking I")
    c2 = dao.insert_course(conn, name="Cyber")
    # 7.1 accepted in course1; 7.2 pending in course1; 8.1 has nothing -> gap
    dao.insert_suggestion(conn, course_id=c1, standard_id=l71, chunk_id=None, similarity=0.8,
                          verdict=None, rationale=None, confidence_band="high",
                          status="accepted", engine_mode="fast")
    dao.insert_suggestion(conn, course_id=c1, standard_id=l72, chunk_id=None, similarity=0.7,
                          verdict=None, rationale=None, confidence_band="med",
                          status="pending", engine_mode="fast")
    conn.commit()
    return conn, fid, c1, c2, p7, p8, l71, l72, l81


def test_overall_and_strand_stats(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    assert cov.total_leaves == 3
    assert cov.covered_leaves == 1          # only 7.1 accepted
    assert cov.gap_count == 2               # 7.2 (pending only) and 8.1 (nothing)
    assert len(cov.courses) == 2
    strand = cov.strands[0]
    assert strand.strand == "Technical" and strand.total == 3 and strand.covered == 1


def test_matrix_cell_statuses(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    rows = {r.standard.code: r for r in cov.matrix}
    # parent 7: course1 has an accepted leaf -> covered; course2 nothing -> none
    assert rows["Standard 7"].cells[0].status == "covered"
    assert rows["Standard 7"].cells[1].status == "none"
    # parent 8: nothing anywhere -> none in both
    assert rows["Standard 8"].cells[0].status == "none"


def test_gaps_flag_pending_near_miss(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    gaps = {g.standard.code: g for g in cov.gaps}
    assert set(gaps) == {"7.2", "8.1"}
    assert gaps["7.2"].has_pending is True    # pending suggestion exists -> near miss
    assert gaps["8.1"].has_pending is False   # truly nothing


def test_per_course_coverage(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    by_course = {cc.course.name: cc for cc in cov.course_coverage}
    assert by_course["Networking I"].covered == 1
    assert by_course["Cyber"].covered == 0
    assert by_course["Networking I"].total == 3
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/store/test_dao_all_suggestions.py tests/coverage/test_compute.py -v` → FAIL.

- [ ] **Step 3: Add DAO** — append to `app/store/dao.py`:
```python
def list_all_suggestions(conn: sqlite3.Connection) -> list[Suggestion]:
    rows = conn.execute("SELECT * FROM suggestions ORDER BY id").fetchall()
    return [_row_to_suggestion(r) for r in rows]
```

- [ ] **Step 4: Implement coverage** — create `app/coverage/__init__.py` (empty), then `app/coverage/compute.py`:
```python
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from app.store import dao
from app.store.models import Course, Framework, Standard


@dataclass
class MatrixCell:
    status: str  # "covered" | "suggested" | "none"


@dataclass
class MatrixRow:
    standard: Standard          # parent (level 0)
    strand: str
    cells: list[MatrixCell]     # aligned to Coverage.courses
    covered_any: bool


@dataclass
class StrandCoverage:
    strand: str
    covered: int
    total: int
    pct: float


@dataclass
class CourseCoverage:
    course: Course
    covered: int
    total: int
    pct: float


@dataclass
class GapItem:
    standard: Standard          # leaf (level 1)
    strand: str
    has_pending: bool


@dataclass
class Coverage:
    framework: Framework
    courses: list[Course]
    total_leaves: int
    covered_leaves: int
    gap_count: int
    overall_pct: float
    strands: list[StrandCoverage]
    matrix: list[MatrixRow]
    gaps: list[GapItem]
    course_coverage: list[CourseCoverage]


def _code_key(code: str) -> tuple:
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"(\d+)", code) if p)


def _pct(covered: int, total: int) -> float:
    return round(100.0 * covered / total, 1) if total else 0.0


def build_coverage(conn: sqlite3.Connection, *, framework_id: int) -> Coverage:
    framework = dao.get_framework(conn, framework_id)
    courses = dao.list_courses(conn)
    standards = dao.list_standards(conn, framework_id)
    parents = [s for s in standards if s.level == 0]
    leaves = [s for s in standards if s.level == 1]
    leaf_ids = {s.id for s in leaves}
    leaves_by_parent: dict[int | None, list[Standard]] = {}
    for leaf in leaves:
        leaves_by_parent.setdefault(leaf.parent_id, []).append(leaf)

    suggestions = dao.list_all_suggestions(conn)
    accepted = {(s.course_id, s.standard_id) for s in suggestions if s.status == "accepted"}
    pending = {(s.course_id, s.standard_id) for s in suggestions if s.status == "pending"}
    accepted_leaf_ids = {sid for (_cid, sid) in accepted if sid in leaf_ids}
    pending_leaf_ids = {sid for (_cid, sid) in pending if sid in leaf_ids}

    total_leaves = len(leaves)
    covered_leaves = len(accepted_leaf_ids)

    # Per-strand (leaf-level)
    strand_totals: dict[str, int] = {}
    strand_covered: dict[str, int] = {}
    for leaf in leaves:
        strand = leaf.strand or "Other"
        strand_totals[strand] = strand_totals.get(strand, 0) + 1
        if leaf.id in accepted_leaf_ids:
            strand_covered[strand] = strand_covered.get(strand, 0) + 1
    strands = [
        StrandCoverage(strand=s, covered=strand_covered.get(s, 0), total=strand_totals[s],
                       pct=_pct(strand_covered.get(s, 0), strand_totals[s]))
        for s in sorted(strand_totals)
    ]

    # Per-course (leaf-level)
    course_coverage = []
    for course in courses:
        covered = len({sid for (cid, sid) in accepted if cid == course.id and sid in leaf_ids})
        course_coverage.append(CourseCoverage(course=course, covered=covered,
                                              total=total_leaves, pct=_pct(covered, total_leaves)))

    # Matrix: parent x course
    matrix = []
    for parent in sorted(parents, key=lambda p: (p.strand or "Other", _code_key(p.code))):
        child_ids = {leaf.id for leaf in leaves_by_parent.get(parent.id, [])}
        cells = []
        for course in courses:
            if any((course.id, cid) in accepted for cid in child_ids):
                cells.append(MatrixCell("covered"))
            elif any((course.id, cid) in pending for cid in child_ids):
                cells.append(MatrixCell("suggested"))
            else:
                cells.append(MatrixCell("none"))
        matrix.append(MatrixRow(standard=parent, strand=parent.strand or "Other",
                                cells=cells, covered_any=any(c.status == "covered" for c in cells)))

    # Gaps: leaves not covered anywhere (flag near-misses with pending)
    gaps = [
        GapItem(standard=leaf, strand=leaf.strand or "Other",
                has_pending=leaf.id in pending_leaf_ids)
        for leaf in sorted(leaves, key=lambda s: (s.strand or "Other", _code_key(s.code)))
        if leaf.id not in accepted_leaf_ids
    ]

    return Coverage(
        framework=framework, courses=courses, total_leaves=total_leaves,
        covered_leaves=covered_leaves, gap_count=len(gaps),
        overall_pct=_pct(covered_leaves, total_leaves), strands=strands,
        matrix=matrix, gaps=gaps, course_coverage=course_coverage,
    )
```

- [ ] **Step 5: Run — PASS**

Run: `uv run pytest tests/store/test_dao_all_suggestions.py tests/coverage/test_compute.py -v` → PASS (1 + 4). Then `uv run pytest -q` → 0 failures (~97).

- [ ] **Step 6: Commit**

```bash
git add app/store/dao.py app/coverage/ tests/store/test_dao_all_suggestions.py tests/coverage/
git commit -m "feat: add coverage computation (overall/strand/course stats, matrix, gaps)"
```

---

### Task 2: Coverage dashboard page

**Files:**
- Create: `app/web/templates/coverage.html`
- Modify: `app/web/routes.py`, `app/web/templates/home.html`, `app/web/static/app.css`
- Test: `tests/web/test_coverage_routes.py`

- [ ] **Step 1: Write failing test**

Create `tests/web/test_coverage_routes.py`:
```python
from fastapi.testclient import TestClient

from app.store.db import connect, init_schema
from app.store import dao
from app.main import create_app


def _seed(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    p7 = dao.insert_standard(conn, framework_id=fid, code="Standard 7", text="Networking",
                             strand="Technical", level=0)
    l71 = dao.insert_standard(conn, framework_id=fid, code="7.1", text="topology",
                              strand="Technical", parent_id=p7, level=1)
    dao.insert_standard(conn, framework_id=fid, code="7.2", text="ip addressing",
                        strand="Technical", parent_id=p7, level=1)
    cid = dao.insert_course(conn, name="Networking I")
    dao.insert_suggestion(conn, course_id=cid, standard_id=l71, chunk_id=None, similarity=0.8,
                          verdict=None, rationale=None, confidence_band="high",
                          status="accepted", engine_mode="fast")
    conn.commit()
    return fid, cid


def test_coverage_page_renders(tmp_path, monkeypatch):
    fid, cid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.get(f"/coverage?framework_id={fid}")
    assert resp.status_code == 200
    assert "Coverage" in resp.text
    assert "Networking I" in resp.text       # course column
    assert "Standard 7" in resp.text         # matrix row
    assert "ip addressing" in resp.text      # a gap (7.2 not accepted)


def test_coverage_unknown_framework_404(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db"); init_schema(conn); conn.commit()
    client = TestClient(create_app())
    assert client.get("/coverage?framework_id=9999").status_code == 404
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/web/test_coverage_routes.py -v` → FAIL.

- [ ] **Step 3: Add CSS** — append to `app/web/static/app.css`:
```css
.stats { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin:16px 0; }
.stat { border:1px solid var(--line); border-radius:12px; padding:12px 14px; background:var(--panel); }
.stat .n { font-size:24px; font-weight:700; }
.stat.gap { border-color:#fecdd3; background:#fff1f2; } .stat.gap .n { color:var(--rej); }
.bars { display:grid; grid-template-columns:repeat(2,1fr); gap:8px 20px; margin:8px 0 16px; }
.bar .lbl { display:flex; justify-content:space-between; font-size:12px; margin-bottom:3px; }
.bar .track { height:7px; border-radius:99px; background:var(--lo-bg); overflow:hidden; }
.bar .fill { height:100%; background:var(--hi); }
.tabs { display:flex; gap:6px; border-bottom:1px solid var(--line); margin:8px 0 14px; }
.tab { padding:8px 12px; cursor:pointer; font-weight:600; color:var(--muted); border-bottom:2px solid transparent; }
.tab.active { color:var(--brand); border-bottom-color:var(--brand); }
.tabpane { display:none; } .tabpane.active { display:block; }
table.matrix { border-collapse:collapse; width:100%; font-size:13px; }
table.matrix th, table.matrix td { border-bottom:1px solid var(--line); padding:7px 8px; text-align:left; }
table.matrix td.cell { text-align:center; }
.dot.covered { color:var(--hi); } .dot.suggested { color:var(--med); } .dot.none { color:#cbd5e1; }
.gaprow { display:flex; justify-content:space-between; padding:7px 10px; border-bottom:1px solid var(--line); }
.btn.export { background:var(--brand); border-color:var(--brand); color:#fff; }
.exports { display:flex; gap:8px; margin-left:auto; }
```

- [ ] **Step 4: Create `app/web/templates/coverage.html`:**
```html
{% extends "base.html" %}
{% block subtitle %}· Coverage — {{ cov.framework.name }}{% endblock %}
{% block body %}
<div class="main">
  <div style="display:flex;align-items:center;gap:12px">
    <h2 style="margin:0">Coverage</h2>
    <div class="exports">
      <a class="btn export" href="/export/pdf?framework_id={{ cov.framework.id }}">PDF</a>
      <a class="btn export" href="/export/xlsx?framework_id={{ cov.framework.id }}">Excel</a>
      <a class="btn export" href="/export/csv?framework_id={{ cov.framework.id }}">CSV</a>
    </div>
  </div>

  <div class="stats">
    <div class="stat"><div class="muted">Overall coverage</div><div class="n">{{ cov.overall_pct }}%</div></div>
    <div class="stat"><div class="muted">Standards covered</div><div class="n">{{ cov.covered_leaves }} <span class="muted" style="font-size:14px">/ {{ cov.total_leaves }}</span></div></div>
    <div class="stat gap"><div class="muted">Gaps (uncovered)</div><div class="n">{{ cov.gap_count }}</div></div>
    <div class="stat"><div class="muted">Courses</div><div class="n">{{ cov.courses|length }}</div></div>
  </div>

  <div class="bars">
    {% for s in cov.strands %}
      <div class="bar"><div class="lbl"><span class="muted">{{ s.strand }}</span><b>{{ s.pct }}%</b></div>
        <div class="track"><div class="fill" style="width:{{ s.pct }}%"></div></div></div>
    {% endfor %}
  </div>

  <div class="tabs">
    <div class="tab active" data-pane="matrix">Coverage matrix</div>
    <div class="tab" data-pane="gaps">Gaps ({{ cov.gap_count }})</div>
    <div class="tab" data-pane="bycourse">By course</div>
  </div>

  <div class="tabpane active" id="pane-matrix">
    <table class="matrix">
      <thead><tr><th>Standard</th>{% for c in cov.courses %}<th>{{ c.name }}</th>{% endfor %}</tr></thead>
      <tbody>
        {% for row in cov.matrix %}
          <tr><td><b>{{ row.standard.code }}</b> <span class="muted">{{ row.standard.text|truncate(40) }}</span></td>
            {% for cell in row.cells %}<td class="cell"><span class="dot {{ cell.status }}" title="{{ cell.status }}">{{ '●' if cell.status != 'none' else '—' }}</span></td>{% endfor %}
          </tr>
        {% endfor %}
      </tbody>
    </table>
    <p class="muted" style="font-size:12px;margin-top:8px">● green = covered · ● amber = suggested (pending) · — none</p>
  </div>

  <div class="tabpane" id="pane-gaps">
    {% if not cov.gaps %}<p class="muted">No gaps — every standard is covered.</p>{% endif %}
    {% for g in cov.gaps %}
      <div class="gaprow"><span><b>{{ g.standard.code }}</b> {{ g.standard.text|truncate(60) }} <span class="muted">· {{ g.strand }}</span></span>
        <span class="muted" style="font-size:12px">{{ 'pending — review' if g.has_pending else 'no evidence' }}</span></div>
    {% endfor %}
  </div>

  <div class="tabpane" id="pane-bycourse">
    {% for cc in cov.course_coverage %}
      <div class="bar" style="margin:10px 0"><div class="lbl"><span><b>{{ cc.course.name }}</b></span><b>{{ cc.pct }}% ({{ cc.covered }}/{{ cc.total }})</b></div>
        <div class="track"><div class="fill" style="width:{{ cc.pct }}%"></div></div></div>
    {% endfor %}
  </div>

  <script>
    document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
      document.querySelectorAll('.tabpane').forEach(x => x.classList.remove('active'));
      t.classList.add('active');
      document.getElementById('pane-' + t.dataset.pane).classList.add('active');
    }));
  </script>
</div>
{% endblock %}
```

- [ ] **Step 5: Add the route** — in `app/web/routes.py`, add `from app.coverage.compute import build_coverage` and:
```python
@router.get("/coverage", response_class=HTMLResponse)
def coverage(request: Request, framework_id: int):
    with _db() as conn:
        try:
            cov = build_coverage(conn, framework_id=framework_id)
        except KeyError:
            return HTMLResponse("Framework not found", status_code=404)
        return _TEMPLATES.TemplateResponse(request, "coverage.html", {"cov": cov})
```

- [ ] **Step 6: Link from home** — in `app/web/templates/home.html`, add after the `<h2>Courses</h2>` line:
```html
  {% if framework_id %}<p><a class="btn export" style="display:inline-block" href="/coverage?framework_id={{ framework_id }}">📊 Coverage dashboard</a></p>{% endif %}
```

- [ ] **Step 7: Run — PASS**

Run: `uv run pytest tests/web/test_coverage_routes.py -v` → PASS (2). Then `uv run pytest -q` → 0 failures (~99).

- [ ] **Step 8: Commit**

```bash
git add app/web/routes.py app/web/templates/coverage.html app/web/templates/home.html app/web/static/app.css tests/web/test_coverage_routes.py
git commit -m "feat: add coverage dashboard (matrix, gaps, by-course)"
```

---

### Task 3: Exports (CSV, Excel, PDF)

**Files:**
- Modify: `pyproject.toml` (add openpyxl, fpdf2), `app/web/routes.py`
- Create: `app/coverage/exports.py`
- Test: `tests/coverage/test_exports.py`

- [ ] **Step 1: Add deps**

Run: `uv add openpyxl fpdf2`

- [ ] **Step 2: Write failing tests**

Create `tests/coverage/test_exports.py`:
```python
import io

from openpyxl import load_workbook

from app.store.db import connect, init_schema
from app.store import dao
from app.coverage.compute import build_coverage
from app.coverage.exports import coverage_to_csv, coverage_to_xlsx, coverage_to_pdf


def _cov(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    p7 = dao.insert_standard(conn, framework_id=fid, code="Standard 7", text="Networking",
                             strand="Technical", level=0)
    l71 = dao.insert_standard(conn, framework_id=fid, code="7.1", text="topology",
                              strand="Technical", parent_id=p7, level=1)
    dao.insert_standard(conn, framework_id=fid, code="7.2", text="ip", strand="Technical",
                        parent_id=p7, level=1)
    cid = dao.insert_course(conn, name="Networking I")
    did = dao.insert_document(conn, course_id=cid, filename="u.pdf", doc_type="pdf",
                              path="/u", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="configure network", location="p.1",
                          embedding=[0.1] * 4)
    dao.insert_suggestion(conn, course_id=cid, standard_id=l71, chunk_id=ch, similarity=0.8,
                          verdict="yes", rationale="r", confidence_band="high",
                          status="accepted", engine_mode="thorough")
    conn.commit()
    return conn, build_coverage(conn, framework_id=fid)


def test_csv_lists_accepted_mappings(tmp_path):
    conn, cov = _cov(tmp_path)
    data = coverage_to_csv(conn, cov).decode()
    assert "Networking I" in data and "7.1" in data
    assert "7.2" not in data            # only accepted mappings
    assert "configure network" in data  # evidence


def test_xlsx_has_expected_sheets(tmp_path):
    conn, cov = _cov(tmp_path)
    wb = load_workbook(io.BytesIO(coverage_to_xlsx(conn, cov)))
    assert {"Summary", "Matrix", "Mappings", "Gaps"} <= set(wb.sheetnames)


def test_pdf_is_nonempty_pdf(tmp_path):
    conn, cov = _cov(tmp_path)
    data = coverage_to_pdf(cov)
    assert data[:4] == b"%PDF"
    assert len(data) > 500
```

- [ ] **Step 3: Run — FAIL**

Run: `uv run pytest tests/coverage/test_exports.py -v` → FAIL.

- [ ] **Step 4: Implement** — create `app/coverage/exports.py`:
```python
from __future__ import annotations

import csv
import io
import sqlite3

from fpdf import FPDF
from openpyxl import Workbook

from app.coverage.compute import Coverage
from app.store import dao


def coverage_to_csv(conn: sqlite3.Connection, cov: Coverage) -> bytes:
    """CSV of accepted mappings: course, standard code/text, evidence location, similarity."""
    courses = {c.id: c.name for c in cov.courses}
    standards = {s.id: s for s in dao.list_standards(conn, cov.framework.id)}
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["course", "standard_code", "standard_text", "evidence_location",
                     "similarity", "confidence", "rationale"])
    for s in dao.list_all_suggestions(conn):
        if s.status != "accepted":
            continue
        standard = standards.get(s.standard_id)
        if standard is None:
            continue
        chunk = dao.get_chunk(conn, s.chunk_id) if s.chunk_id else None
        writer.writerow([
            courses.get(s.course_id, ""), standard.code, standard.text,
            chunk.location if chunk else "", s.similarity or "", s.confidence_band or "",
            s.rationale or "",
        ])
    return buf.getvalue().encode("utf-8")


def coverage_to_xlsx(conn: sqlite3.Connection, cov: Coverage) -> bytes:
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary.append(["Framework", cov.framework.name])
    summary.append(["Overall coverage %", cov.overall_pct])
    summary.append(["Standards covered", cov.covered_leaves])
    summary.append(["Total standards", cov.total_leaves])
    summary.append(["Gaps", cov.gap_count])
    summary.append([])
    summary.append(["Strand", "Covered", "Total", "%"])
    for s in cov.strands:
        summary.append([s.strand, s.covered, s.total, s.pct])

    matrix = wb.create_sheet("Matrix")
    matrix.append(["Standard", *[c.name for c in cov.courses]])
    for row in cov.matrix:
        matrix.append([f"{row.standard.code} {row.standard.text}",
                       *[cell.status for cell in row.cells]])

    mappings = wb.create_sheet("Mappings")
    mappings.append(["Course", "Standard", "Text", "Evidence", "Confidence", "Rationale"])
    courses = {c.id: c.name for c in cov.courses}
    standards = {s.id: s for s in dao.list_standards(conn, cov.framework.id)}
    for s in dao.list_all_suggestions(conn):
        if s.status != "accepted":
            continue
        standard = standards.get(s.standard_id)
        if standard is None:
            continue
        chunk = dao.get_chunk(conn, s.chunk_id) if s.chunk_id else None
        mappings.append([courses.get(s.course_id, ""), standard.code, standard.text,
                         chunk.text if chunk else "", s.confidence_band or "",
                         s.rationale or ""])

    gaps = wb.create_sheet("Gaps")
    gaps.append(["Standard", "Text", "Strand", "Status"])
    for g in cov.gaps:
        gaps.append([g.standard.code, g.standard.text, g.strand,
                     "pending review" if g.has_pending else "no evidence"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def coverage_to_pdf(cov: Coverage) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(text="Standards Coverage Report")
    pdf.ln(10)
    pdf.set_font("Helvetica", size=11)
    pdf.cell(text=f"Framework: {cov.framework.name}")
    pdf.ln(7)
    pdf.cell(text=f"Overall coverage: {cov.overall_pct}%  "
                  f"({cov.covered_leaves}/{cov.total_leaves} standards)   Gaps: {cov.gap_count}")
    pdf.ln(10)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(text="Coverage by strand")
    pdf.ln(7)
    pdf.set_font("Helvetica", size=10)
    for s in cov.strands:
        pdf.cell(text=f"  {s.strand}: {s.pct}%  ({s.covered}/{s.total})")
        pdf.ln(6)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(text="By course")
    pdf.ln(7)
    pdf.set_font("Helvetica", size=10)
    for cc in cov.course_coverage:
        pdf.cell(text=f"  {cc.course.name}: {cc.pct}%  ({cc.covered}/{cc.total})")
        pdf.ln(6)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(text=f"Gaps ({cov.gap_count})")
    pdf.ln(7)
    pdf.set_font("Helvetica", size=9)
    for g in cov.gaps:
        note = "pending review" if g.has_pending else "no evidence"
        text = f"  {g.standard.code}  {g.standard.text}  [{note}]"
        pdf.cell(text=text[:110])
        pdf.ln(5)

    return bytes(pdf.output())
```

- [ ] **Step 5: Add export routes** — in `app/web/routes.py` add `from fastapi import Response` (extend the existing fastapi import) and `from app.coverage.exports import coverage_to_csv, coverage_to_pdf, coverage_to_xlsx`, then:
```python
_EXPORTS = {
    "csv": ("text/csv", "coverage.csv"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
             "coverage.xlsx"),
    "pdf": ("application/pdf", "coverage.pdf"),
}


@router.get("/export/{fmt}")
def export(fmt: str, framework_id: int):
    if fmt not in _EXPORTS:
        return Response("unknown format", status_code=404)
    media_type, filename = _EXPORTS[fmt]
    with _db() as conn:
        try:
            cov = build_coverage(conn, framework_id=framework_id)
        except KeyError:
            return Response("Framework not found", status_code=404)
        if fmt == "csv":
            data = coverage_to_csv(conn, cov)
        elif fmt == "xlsx":
            data = coverage_to_xlsx(conn, cov)
        else:
            data = coverage_to_pdf(cov)
    return Response(content=data, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
```

- [ ] **Step 6: Add a route test** — append to `tests/web/test_coverage_routes.py`:
```python
def test_exports_download(tmp_path, monkeypatch):
    fid, cid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    for fmt, sig in [("csv", b"course"), ("xlsx", b"PK"), ("pdf", b"%PDF")]:
        resp = client.get(f"/export/{fmt}?framework_id={fid}")
        assert resp.status_code == 200
        assert resp.content[:4].startswith(sig[:4]) or sig in resp.content[:8]
    assert client.get("/export/bogus?framework_id=1").status_code == 404
```

- [ ] **Step 7: Run — PASS**

Run: `uv run pytest tests/coverage/test_exports.py tests/web/test_coverage_routes.py -v` → PASS. Then full suite `uv run pytest -q` → 0 failures (~103). Report counts.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml uv.lock app/coverage/exports.py app/web/routes.py tests/coverage/test_exports.py tests/web/test_coverage_routes.py
git commit -m "feat: add CSV/Excel/PDF coverage exports"
```

---

### Task 4: Live verification (controller)

- [ ] **Step 1: Full suite green** — `uv run pytest -q` → 0 failures.

- [ ] **Step 2: Manual** (controller): against a populated DB (`/tmp/smt-match` from earlier, with some accepted suggestions), launch the app and open `/coverage?framework_id=1`. Confirm: stat cards, per-strand bars, the matrix (parent standards × courses with dots), the Gaps tab, the By-course tab. Click each export and confirm a file downloads (`coverage.csv` opens as rows; `coverage.xlsx` opens with 4 sheets; `coverage.pdf` opens as a report). Capture a screenshot of the dashboard.
> The automated suite covers compute + render + export bytes; this step confirms the real visual + downloads.

---

## Self-Review (completed)

- **Spec coverage:** the coverage dashboard (matrix · gaps · by-course) + overall/per-strand/per-course stats over accepted mappings (Tasks 1–2), and PDF + Excel + CSV exports (Task 3) — completing the spec's coverage view + exports. Computation is pure + fully unit-tested; rendering + export bytes are tested via `TestClient`/`openpyxl`; visuals are live-verified.
- **Placeholder scan:** none — all code/templates/tests complete.
- **Type consistency:** `Coverage`/`MatrixRow`/`MatrixCell`/`StrandCoverage`/`CourseCoverage`/`GapItem` flow compute → template + exports; `build_coverage` uses `dao.list_all_suggestions`/`list_standards`/`list_courses`/`get_framework`; exports consume `Coverage` (+ `conn` for mapping detail). Leaf = level 1, parent = level 0, consistent with the importer.
- **Deferred (post-spec, optional future):** multi-framework dashboard selection; clickable matrix cells → jump to review; threshold calibration UI; the OCR engine and "change standard" reassign from earlier plans.
