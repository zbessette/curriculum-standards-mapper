# Review UI Implementation Plan (Plan 5 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local browser UI — the approved **By-Standard worklist** — to review the matcher's suggestions and **accept / reject** them fast.

**Architecture:** Extend the existing FastAPI app. A pure `build_review_view` assembles a view model (standards-with-suggestions grouped by strand + the selected standard's evidence) from the DB. Jinja2 templates render it; **HTMX** does accept/reject and standard-switching without full reloads (server returns HTML fragments). Everything is vendored locally — hand-written CSS, a vendored `htmx.min.js`, and a tiny vanilla `app.js` for keyboard shortcuts — so the UI needs no CDN, no Node, no build step.

**Tech Stack:** FastAPI + Jinja2 (`fastapi.templating.Jinja2Templates`) + `StaticFiles`, vendored HTMX 2, hand-written CSS/JS, the Plan-1..4 modules, pytest (route tests via `TestClient`).

**Scope:** the review action loop (accept/reject) over the By-Standard worklist of standards that have suggestions. Coverage/gaps view and exports are Plan 6. "Change standard" (reassign) is deferred — accept/reject is the core loop.

**Conventions:** TDD for Python logic; `uv run pytest`; every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Review DAO

**Files:**
- Modify: `app/store/dao.py`
- Test: `tests/store/test_dao_review.py`

- [ ] **Step 1: Write failing tests**

Create `tests/store/test_dao_review.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="1.1", text="skill", level=1)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    chid = dao.insert_chunk(conn, document_id=did, text="passage", location="p.1",
                            embedding=[0.1] * 4)
    suid = dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=chid,
                                 similarity=0.8, verdict="yes", rationale="r",
                                 confidence_band="high", status="pending", engine_mode="thorough")
    conn.commit()
    return conn, fid, sid, cid, chid, suid


def test_get_standard_and_chunk(tmp_path):
    conn, fid, sid, cid, chid, suid = _seed(tmp_path)
    assert dao.get_standard(conn, sid).code == "1.1"
    assert dao.get_standard(conn, 999) is None
    assert dao.get_chunk(conn, chid).text == "passage"
    assert dao.get_chunk(conn, 999) is None


def test_get_and_update_suggestion_status(tmp_path):
    conn, fid, sid, cid, chid, suid = _seed(tmp_path)
    assert dao.get_suggestion(conn, suid).status == "pending"
    dao.update_suggestion_status(conn, suid, "accepted")
    conn.commit()
    assert dao.get_suggestion(conn, suid).status == "accepted"
    assert dao.get_suggestion(conn, 999) is None
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/store/test_dao_review.py -v` → FAIL.

- [ ] **Step 3: Implement** — append to `app/store/dao.py`:
```python
def get_standard(conn: sqlite3.Connection, standard_id: int) -> Standard | None:
    row = conn.execute("SELECT * FROM standards WHERE id = ?", (standard_id,)).fetchone()
    return _row_to_standard(row) if row else None


def get_chunk(conn: sqlite3.Connection, chunk_id: int) -> Chunk | None:
    row = conn.execute("SELECT * FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
    return _row_to_chunk(row) if row else None


def get_suggestion(conn: sqlite3.Connection, suggestion_id: int) -> Suggestion | None:
    row = conn.execute("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)).fetchone()
    return _row_to_suggestion(row) if row else None


def update_suggestion_status(conn: sqlite3.Connection, suggestion_id: int, status: str) -> None:
    conn.execute("UPDATE suggestions SET status = ? WHERE id = ?", (status, suggestion_id))
```
(`_row_to_standard`, `_row_to_chunk`, `_row_to_suggestion` already exist.)

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/store/test_dao_review.py -v` → PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/store/dao.py tests/store/test_dao_review.py
git commit -m "feat: add get_standard/get_chunk/get_suggestion and update_suggestion_status DAO"
```

---

### Task 2: Review view model

**Files:**
- Create: `app/web/__init__.py`, `app/web/review_view.py`
- Test: `tests/web/test_review_view.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_review_view.py`:
```python
from app.store.db import connect, init_schema
from app.store import dao
from app.web.review_view import build_review_view, build_evidence


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    net = dao.insert_standard(conn, framework_id=fid, code="7.1",
                              text="network topology", strand="Technical", level=1)
    sec = dao.insert_standard(conn, framework_id=fid, code="8.1",
                              text="incident response", strand="Technical", level=1)
    dao.insert_standard(conn, framework_id=fid, code="9.1",
                        text="uncovered", strand="Technical", level=1)  # no suggestion
    cid = dao.insert_course(conn, name="Networking I")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="configure a network",
                          location="p.1", embedding=[0.1] * 4)
    dao.insert_suggestion(conn, course_id=cid, standard_id=net, chunk_id=ch,
                          similarity=0.74, verdict="yes", rationale="why",
                          confidence_band="med", status="pending", engine_mode="thorough")
    dao.insert_suggestion(conn, course_id=cid, standard_id=sec, chunk_id=ch,
                          similarity=0.6, verdict="partial", rationale="meh",
                          confidence_band="low", status="accepted", engine_mode="thorough")
    conn.commit()
    return conn, fid, cid, net, sec


def test_view_lists_only_standards_with_suggestions(tmp_path):
    conn, fid, cid, net, sec = _seed(tmp_path)
    view = build_review_view(conn, course_id=cid, framework_id=fid)
    codes = {row.standard.code for _, rows in view.strands for row in rows}
    assert codes == {"7.1", "8.1"}          # "9.1" has no suggestion, excluded
    # default selection is the first standard with suggestions; its evidence is loaded
    assert view.selected is not None
    assert len(view.evidence) >= 1
    assert view.evidence[0].chunk.text == "configure a network"


def test_status_summary_per_standard(tmp_path):
    conn, fid, cid, net, sec = _seed(tmp_path)
    view = build_review_view(conn, course_id=cid, framework_id=fid)
    by_code = {row.standard.code: row for _, rows in view.strands for row in rows}
    assert by_code["7.1"].status == "pending"
    assert by_code["8.1"].status == "accepted"


def test_build_evidence_for_specific_standard(tmp_path):
    conn, fid, cid, net, sec = _seed(tmp_path)
    standard, evidence = build_evidence(conn, course_id=cid, standard_id=net)
    assert standard.code == "7.1"
    assert len(evidence) == 1
    assert evidence[0].suggestion.confidence_band == "med"
    assert evidence[0].chunk.location == "p.1"
```

- [ ] **Step 2: Run — FAIL**

Run: `uv run pytest tests/web/test_review_view.py -v` → FAIL.

- [ ] **Step 3: Implement**

Create `app/web/__init__.py` (empty), then `app/web/review_view.py`:
```python
from __future__ import annotations

from dataclasses import dataclass

from app.store import dao
from app.store.models import Chunk, Course, Framework, Standard, Suggestion

_BAND_ORDER = {"high": 0, "med": 1, "low": 2}


@dataclass
class EvidenceItem:
    suggestion: Suggestion
    chunk: Chunk | None


@dataclass
class StandardRow:
    standard: Standard
    status: str   # "pending" | "accepted" | "rejected"
    count: int


@dataclass
class ReviewView:
    course: Course
    framework: Framework
    strands: list[tuple[str, list[StandardRow]]]
    selected: Standard | None
    evidence: list[EvidenceItem]


def _status_summary(statuses: list[str]) -> str:
    if "pending" in statuses:
        return "pending"
    if "accepted" in statuses:
        return "accepted"
    return "rejected"


def _evidence_sort_key(item: EvidenceItem) -> tuple[int, float]:
    band = _BAND_ORDER.get(item.suggestion.confidence_band or "low", 3)
    return (band, -(item.suggestion.similarity or 0.0))


def build_evidence(conn, *, course_id: int, standard_id: int) -> tuple[Standard | None, list[EvidenceItem]]:
    standard = dao.get_standard(conn, standard_id)
    chunks = {c.id: c for c in dao.list_course_chunks(conn, course_id)}
    items = [
        EvidenceItem(suggestion=s, chunk=chunks.get(s.chunk_id))
        for s in dao.list_suggestions_for_course(conn, course_id)
        if s.standard_id == standard_id
    ]
    items.sort(key=_evidence_sort_key)
    return standard, items


def build_review_view(conn, *, course_id: int, framework_id: int,
                      selected_standard_id: int | None = None) -> ReviewView:
    course = dao.get_course(conn, course_id)
    framework = dao.get_framework(conn, framework_id)
    suggestions = dao.list_suggestions_for_course(conn, course_id)
    standards = {s.id: s for s in dao.list_standards(conn, framework_id)}

    by_standard: dict[int, list[Suggestion]] = {}
    for s in suggestions:
        by_standard.setdefault(s.standard_id, []).append(s)

    strand_map: dict[str, list[StandardRow]] = {}
    for standard_id, group in by_standard.items():
        standard = standards.get(standard_id)
        if standard is None:
            continue
        row = StandardRow(standard=standard,
                          status=_status_summary([s.status for s in group]),
                          count=len(group))
        strand_map.setdefault(standard.strand or "Other", []).append(row)

    for rows in strand_map.values():
        rows.sort(key=lambda r: r.standard.code)
    strands = sorted(strand_map.items(), key=lambda kv: kv[0])

    if selected_standard_id is None:
        first = strands[0][1][0].standard.id if strands else None
        selected_standard_id = first

    selected, evidence = (None, [])
    if selected_standard_id is not None:
        selected, evidence = build_evidence(conn, course_id=course_id,
                                            standard_id=selected_standard_id)

    return ReviewView(course=course, framework=framework, strands=strands,
                      selected=selected, evidence=evidence)
```

This calls `dao.get_course` — add it to `app/store/dao.py` (next to `find_course_by_name`):
```python
def get_course(conn: sqlite3.Connection, course_id: int) -> Course | None:
    row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    return Course(id=row["id"], name=row["name"], created_at=row["created_at"]) if row else None
```

- [ ] **Step 4: Run — PASS**

Run: `uv run pytest tests/web/test_review_view.py -v` → PASS (3 passed). (If `get_course` is missing it will error — add it.)

- [ ] **Step 5: Commit**

```bash
git add app/web/__init__.py app/web/review_view.py app/store/dao.py tests/web/test_review_view.py
git commit -m "feat: add review view-model builder (strand worklist + evidence)"
```

---

### Task 3: Static assets + templates + render routes

**Files:**
- Modify: `pyproject.toml` (add jinja2), `app/main.py`
- Create: `app/web/static/htmx.min.js` (downloaded), `app/web/static/app.css`, `app/web/static/app.js`
- Create: `app/web/templates/base.html`, `app/web/templates/home.html`, `app/web/templates/review.html`, `app/web/templates/_evidence.html`
- Create: `app/web/routes.py`
- Test: `tests/web/test_routes.py`

- [ ] **Step 1: Add jinja2 and vendor HTMX**

```bash
uv add jinja2
mkdir -p app/web/static app/web/templates
curl -sL https://unpkg.com/htmx.org@2.0.3/dist/htmx.min.js -o app/web/static/htmx.min.js
test -s app/web/static/htmx.min.js && echo "htmx vendored"
```

- [ ] **Step 2: Create the stylesheet** `app/web/static/app.css`:
```css
:root { --bg:#f8fafc; --panel:#fff; --line:#e2e8f0; --ink:#1e293b; --muted:#64748b;
  --brand:#4f46e5; --brand-50:#eef2ff; --hi:#059669; --hi-bg:#ecfdf5; --med:#d97706;
  --med-bg:#fffbeb; --lo:#64748b; --lo-bg:#f1f5f9; --rej:#e11d48; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
  font:14px/1.5 Inter,system-ui,-apple-system,sans-serif; }
a { color:inherit; text-decoration:none; }
.topbar { display:flex; align-items:center; gap:10px; padding:10px 16px;
  background:var(--panel); border-bottom:1px solid var(--line); }
.logo { width:26px; height:26px; border-radius:7px; background:var(--brand); color:#fff;
  display:grid; place-items:center; font-weight:700; }
.muted { color:var(--muted); }
.layout { display:grid; grid-template-columns:320px 1fr; height:calc(100vh - 47px); }
.sidebar { border-right:1px solid var(--line); overflow-y:auto; padding:10px; }
.main { overflow-y:auto; padding:20px 24px; }
.strand { font-size:11px; text-transform:uppercase; letter-spacing:.04em;
  color:var(--muted); font-weight:600; margin:12px 6px 4px; }
.srow { display:flex; justify-content:space-between; align-items:center; gap:8px;
  padding:8px 10px; border:1px solid transparent; border-radius:9px; cursor:pointer; }
.srow:hover { background:var(--bg); }
.srow.active { background:var(--brand-50); border-color:#c7d2fe; }
.srow .code { font-weight:600; }
.srow .ttl { font-size:12px; color:var(--muted); }
.pill { font-size:11px; font-weight:600; padding:2px 8px; border-radius:999px; white-space:nowrap; }
.pill.pending { background:var(--med-bg); color:var(--med); }
.pill.accepted { background:var(--hi-bg); color:var(--hi); }
.pill.rejected { background:var(--lo-bg); color:var(--lo); }
.std-head h2 { margin:0 0 2px; font-size:18px; }
.card { border:1px solid var(--line); border-radius:14px; padding:14px 16px; margin:12px 0;
  background:var(--panel); }
.card.is-accepted { border-color:#a7f3d0; background:var(--hi-bg); }
.card.is-rejected { opacity:.55; }
.badge { font-size:11px; font-weight:700; color:#fff; padding:1px 7px; border-radius:6px; }
.badge.high { background:var(--hi); } .badge.med { background:var(--med); }
.badge.low { background:var(--lo); }
.src { font-size:12px; color:var(--muted); margin-left:8px; }
.passage { margin:8px 0; }
.why { font-size:12px; color:var(--muted); }
.actions { display:flex; gap:8px; margin-top:10px; }
.btn { font:inherit; font-weight:600; padding:6px 12px; border-radius:9px; cursor:pointer;
  border:1px solid var(--line); background:var(--panel); color:var(--ink); }
.btn.accept { background:var(--hi); border-color:var(--hi); color:#fff; }
.btn.reject { color:var(--rej); }
.decided { font-size:12px; font-weight:600; }
.decided.accepted { color:var(--hi); } .decided.rejected { color:var(--rej); }
.kbd { font-size:11px; color:var(--muted); margin-top:14px; }
.kbd b { background:var(--lo-bg); border-radius:4px; padding:1px 5px; }
.courselist a { display:block; padding:10px 12px; border:1px solid var(--line);
  border-radius:10px; margin:8px 0; background:var(--panel); }
```

- [ ] **Step 3: Create the keyboard script** `app/web/static/app.js`:
```javascript
// Keyboard shortcuts for the review screen.
// a = accept, r = reject the first pending card; j/k = next/prev standard.
document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
  const key = e.key.toLowerCase();
  if (key === "a" || key === "r") {
    const sel = key === "a" ? ".card .btn.accept" : ".card .btn.reject";
    const btn = document.querySelector("#evidence " + sel);
    if (btn) { btn.click(); e.preventDefault(); }
  } else if (key === "j" || key === "k") {
    const rows = Array.from(document.querySelectorAll(".srow"));
    const i = rows.findIndex((r) => r.classList.contains("active"));
    const next = rows[key === "j" ? i + 1 : i - 1];
    if (next) { next.click(); e.preventDefault(); }
  }
});
```

- [ ] **Step 4: Create templates.**

`app/web/templates/base.html`:
```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>StandardsMap</title>
  <link rel="stylesheet" href="/static/app.css">
  <script src="/static/htmx.min.js"></script>
</head>
<body>
  <div class="topbar">
    <div class="logo">S</div><b>StandardsMap</b>
    <span class="muted">{% block subtitle %}{% endblock %}</span>
  </div>
  {% block body %}{% endblock %}
  <script src="/static/app.js"></script>
</body>
</html>
```

`app/web/templates/home.html`:
```html
{% extends "base.html" %}
{% block subtitle %}· Courses{% endblock %}
{% block body %}
<div class="main">
  <h2>Courses</h2>
  {% if not courses %}<p class="muted">No courses yet. Ingest curricula and run matching first.</p>{% endif %}
  <div class="courselist">
    {% for c in courses %}
      <a href="/review?course_id={{ c.id }}&framework_id={{ framework_id }}">{{ c.name }}</a>
    {% endfor %}
  </div>
</div>
{% endblock %}
```

`app/web/templates/review.html`:
```html
{% extends "base.html" %}
{% block subtitle %}· {{ view.course.name }} → {{ view.framework.name }}{% endblock %}
{% block body %}
<div class="layout">
  <aside class="sidebar">
    {% for strand, rows in view.strands %}
      <div class="strand">{{ strand }}</div>
      {% for row in rows %}
        <div class="srow {% if view.selected and row.standard.id == view.selected.id %}active{% endif %}"
             hx-get="/review/standard/{{ row.standard.id }}?course_id={{ view.course.id }}"
             hx-target="#evidence" hx-swap="innerHTML"
             onclick="document.querySelectorAll('.srow').forEach(e=>e.classList.remove('active'));this.classList.add('active')">
          <div><div class="code">{{ row.standard.code }}</div>
               <div class="ttl">{{ row.standard.text|truncate(40) }}</div></div>
          <span class="pill {{ row.status }}">{{ row.status }}</span>
        </div>
      {% endfor %}
    {% endfor %}
  </aside>
  <section class="main" id="evidence">
    {% include "_evidence.html" %}
  </section>
</div>
{% endblock %}
```

`app/web/templates/_evidence.html`:
```html
{% if selected is not defined %}{% set selected = view.selected %}{% set evidence = view.evidence %}{% endif %}
{% if not selected %}
  <p class="muted">Select a standard to review its suggested evidence.</p>
{% else %}
  <div class="std-head">
    <div class="muted">{{ selected.strand }}</div>
    <h2>{{ selected.code }} — {{ selected.text }}</h2>
  </div>
  {% for item in evidence %}
    <div class="card {% if item.suggestion.status == 'accepted' %}is-accepted{% elif item.suggestion.status == 'rejected' %}is-rejected{% endif %}">
      <div>
        <span class="badge {{ item.suggestion.confidence_band }}">{{ item.suggestion.confidence_band|upper }}</span>
        <span class="src">{% if item.chunk %}{{ item.chunk.location }}{% endif %}</span>
      </div>
      {% if item.chunk %}<p class="passage">"{{ item.chunk.text|truncate(280) }}"</p>{% endif %}
      {% if item.suggestion.rationale %}<p class="why">💡 {{ item.suggestion.rationale }}</p>{% endif %}
      {% if item.suggestion.status == 'pending' %}
        <div class="actions">
          <button class="btn accept" hx-post="/suggestions/{{ item.suggestion.id }}/accept?course_id={{ view.course.id if view is defined else course_id }}"
                  hx-target="#evidence" hx-swap="innerHTML">✓ Accept</button>
          <button class="btn reject" hx-post="/suggestions/{{ item.suggestion.id }}/reject?course_id={{ view.course.id if view is defined else course_id }}"
                  hx-target="#evidence" hx-swap="innerHTML">✗ Reject</button>
        </div>
      {% else %}
        <div class="decided {{ item.suggestion.status }}">
          {{ '✓ Accepted' if item.suggestion.status == 'accepted' else '✗ Rejected' }}
        </div>
      {% endif %}
    </div>
  {% else %}
    <p class="muted">No suggestions for this standard.</p>
  {% endfor %}
  <p class="kbd"><b>A</b> accept · <b>R</b> reject · <b>J</b>/<b>K</b> next/prev standard</p>
{% endif %}
```

- [ ] **Step 5: Create the router** `app/web/routes.py`:
```python
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.store import dao
from app.store.db import connect, init_schema
from app.web.review_view import build_evidence, build_review_view

_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
router = APIRouter()


def _conn():
    settings = get_settings()
    conn = connect(settings.db_path)
    init_schema(conn)
    return conn


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    conn = _conn()
    frameworks = conn.execute("SELECT id FROM frameworks ORDER BY id LIMIT 1").fetchone()
    framework_id = frameworks["id"] if frameworks else 0
    courses = dao.list_courses(conn)
    return _TEMPLATES.TemplateResponse(
        request, "home.html", {"courses": courses, "framework_id": framework_id}
    )


@router.get("/review", response_class=HTMLResponse)
def review(request: Request, course_id: int, framework_id: int,
           standard_id: int | None = None):
    conn = _conn()
    view = build_review_view(conn, course_id=course_id, framework_id=framework_id,
                             selected_standard_id=standard_id)
    return _TEMPLATES.TemplateResponse(request, "review.html", {"view": view})


@router.get("/review/standard/{standard_id}", response_class=HTMLResponse)
def standard_evidence(request: Request, standard_id: int, course_id: int):
    conn = _conn()
    selected, evidence = build_evidence(conn, course_id=course_id, standard_id=standard_id)
    return _TEMPLATES.TemplateResponse(
        request, "_evidence.html",
        {"selected": selected, "evidence": evidence, "course_id": course_id},
    )


def _decide(request: Request, suggestion_id: int, course_id: int, status: str):
    conn = _conn()
    suggestion = dao.get_suggestion(conn, suggestion_id)
    if suggestion is None:
        return HTMLResponse("not found", status_code=404)
    with conn:
        dao.update_suggestion_status(conn, suggestion_id, status)
    selected, evidence = build_evidence(conn, course_id=course_id,
                                        standard_id=suggestion.standard_id)
    return _TEMPLATES.TemplateResponse(
        request, "_evidence.html",
        {"selected": selected, "evidence": evidence, "course_id": course_id},
    )


@router.post("/suggestions/{suggestion_id}/accept", response_class=HTMLResponse)
def accept(request: Request, suggestion_id: int, course_id: int):
    return _decide(request, suggestion_id, course_id, "accepted")


@router.post("/suggestions/{suggestion_id}/reject", response_class=HTMLResponse)
def reject(request: Request, suggestion_id: int, course_id: int):
    return _decide(request, suggestion_id, course_id, "rejected")
```

- [ ] **Step 6: Wire into `app/main.py`** — replace its contents with:
```python
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.web.routes import router as web_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="StandardsMap")
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "web" / "static")),
              name="static")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "engine_mode": settings.default_engine_mode}

    app.include_router(web_router)
    return app


app = create_app()
```

- [ ] **Step 7: Write route tests** `tests/web/test_routes.py`:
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
    sid = dao.insert_standard(conn, framework_id=fid, code="7.1",
                              text="network topology", strand="Technical", level=1)
    cid = dao.insert_course(conn, name="Networking I")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="configure a small network",
                          location="p.1", embedding=[0.1] * 4)
    suid = dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=ch,
                                 similarity=0.74, verdict="yes", rationale="why",
                                 confidence_band="med", status="pending", engine_mode="thorough")
    conn.commit()
    return fid, cid, sid, suid


def test_health_still_ok(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    assert client.get("/health").json()["status"] == "ok"


def test_review_page_renders_standard_and_evidence(tmp_path, monkeypatch):
    fid, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.get(f"/review?course_id={cid}&framework_id={fid}")
    assert resp.status_code == 200
    assert "7.1" in resp.text
    assert "configure a small network" in resp.text


def test_home_lists_courses(tmp_path, monkeypatch):
    fid, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Networking I" in resp.text
```

- [ ] **Step 8: Run** `uv run pytest tests/web/ -v` → PASS (review_view 3 + routes 3 + health from earlier). Then `uv run pytest -q` → 0 failures (~84). Report counts.

- [ ] **Step 9: Commit**

```bash
git add pyproject.toml uv.lock app/main.py app/web/ tests/web/test_routes.py
git commit -m "feat: add review UI (templates, static assets, render routes)"
```

---

### Task 4: Accept/reject interaction tests + live verification

**Files:**
- Test: `tests/web/test_review_actions.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_review_actions.py`:
```python
from fastapi.testclient import TestClient

from app.store.db import connect, init_schema
from app.store import dao
from app.main import create_app


def _seed(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="7.1", text="net",
                              strand="Technical", level=1)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="passage", location="p.1",
                          embedding=[0.1] * 4)
    suid = dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=ch,
                                 similarity=0.7, verdict="yes", rationale="r",
                                 confidence_band="med", status="pending", engine_mode="thorough")
    conn.commit()
    return conn, cid, sid, suid


def test_accept_updates_status_and_returns_fragment(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.post(f"/suggestions/{suid}/accept?course_id={cid}")
    assert resp.status_code == 200
    assert "Accepted" in resp.text
    assert dao.get_suggestion(conn, suid).status == "accepted"


def test_reject_updates_status(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.post(f"/suggestions/{suid}/reject?course_id={cid}")
    assert resp.status_code == 200
    assert dao.get_suggestion(conn, suid).status == "rejected"


def test_standard_fragment_route(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.get(f"/review/standard/{sid}?course_id={cid}")
    assert resp.status_code == 200
    assert "passage" in resp.text


def test_accept_missing_suggestion_404(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.post(f"/suggestions/99999/accept?course_id={cid}").status_code == 404
```

- [ ] **Step 2: Run — PASS** (the routes from Task 3 already implement this)

Run: `uv run pytest tests/web/test_review_actions.py -v` → PASS (4 passed). Then full suite `uv run pytest -q` → 0 failures.

- [ ] **Step 3: Commit**

```bash
git add tests/web/test_review_actions.py
git commit -m "test: cover accept/reject interactions and standard fragment route"
```

- [ ] **Step 4: Manual live verification (requires Ollama + a populated DB)**

Use a DB populated by Plans 2–4, then launch and click through.
```bash
# Reuse or rebuild a populated DB:
rm -rf /tmp/smt-ui && SMT_DATA_DIR=/tmp/smt-ui uv run python -m app.corpus.import_dese >/dev/null
uv run --with pymupdf python -c "import pymupdf;d=pymupdf.open();d.new_page().insert_textbox(pymupdf.Rect(40,40,560,760),'Students configure a small office network, assign static IPs, and diagram the topology. They configure a firewall and discuss incident response.',fontsize=12);d.save('/tmp/ui_lesson.pdf')"
SMT_DATA_DIR=/tmp/smt-ui uv run python -m app.ingest.ingest_cli "Networking I" /tmp/ui_lesson.pdf >/dev/null
SMT_DATA_DIR=/tmp/smt-ui SMT_CHAT_MODEL=qwen2.5:3b uv run python -m app.match.match_cli "Networking I" 1 --mode fast >/dev/null
# Launch the UI against that DB:
SMT_DATA_DIR=/tmp/smt-ui PORT=8000 ./run
```
Expected: open `http://localhost:8000/` → "Networking I" listed → click it → review screen shows a strand worklist with `7.x`/`8.x` standards, evidence cards with passages + confidence badges. Click **Accept** on a card → it re-renders marked "✓ Accepted" and the DB row becomes `accepted`. Press `A`/`R`/`J`/`K` to verify keyboard shortcuts. Ctrl-C to stop.
> The controller will perform this live check (and capture a screenshot). The automated route tests already prove the accept/reject status changes and fragment rendering.

---

## Self-Review (completed)

- **Spec coverage:** the approved By-Standard review screen (sidebar worklist grouped by strand with status pills; evidence cards with confidence badge, source location, passage, rationale; Accept/Reject) served fully locally (vendored HTMX + hand CSS/JS, no CDN/Node/build); accept/reject persist via HTMX fragment swaps; keyboard shortcuts. Route-level behavior is unit-tested with `TestClient`; visuals are live-verified.
- **Placeholder scan:** none — all routes, templates, CSS, JS, and tests are complete.
- **Type consistency:** `build_review_view`/`build_evidence` return `ReviewView`/`EvidenceItem`/`StandardRow`; routes pass these to templates; new DAO (`get_course`, `get_standard`, `get_chunk`, `get_suggestion`, `update_suggestion_status`) matches the model fields; `_evidence.html` is rendered both standalone (fragment, `course_id` passed) and via `{% include %}` in `review.html` (where `view` is defined) — the template guards both cases.
- **Deviations from spec (deliberate, local-first):** hand-written CSS instead of Tailwind; vanilla JS instead of Alpine; HTMX vendored locally. Same approved look, zero runtime CDN. **Deferred:** "change standard" (reassign); coverage/gaps + exports are Plan 6; threshold calibration surfaced here is tunable via `SMT_SIM_*`.
