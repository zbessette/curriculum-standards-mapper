# Browser-Native Workflow Implementation Plan (Plan 8)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Do the whole workflow in the browser — import the framework, create a course, upload curricula, run matching — so the CLI is no longer required.

**Architecture:** Import/ingest/match take minutes, so they cannot run inside a request. A tiny in-process **job runner** (`app/web/jobs.py`) runs one background thread per job and exposes status; the page polls a job fragment with HTMX until it finishes, then reloads. **Each job opens its own SQLite connection** — `sqlite3` connections are bound to their creating thread — and builds its own AI client from current settings. An `app/ingest/service.py` helper saves an uploaded file into `uploads_dir` and reuses the existing `ingest_document`, so upload is a thin shell over tested code.

**Tech Stack:** the Plan-1..7 modules, `python-multipart` (already a dep from Plan 7), stdlib `threading`/`uuid`. **No new dependencies.**

**Scope:** the operator workflow. Deliberately out of scope: authentication (single-user, localhost), job persistence across restarts (in-memory is fine), and cancelling a running job.

**Conventions:** TDD; `.venv/bin/python -m pytest -q` (note: `uv run pytest` swallows the summary line in this environment); every commit ends with a blank line then `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

### Task 1: Job runner

**Files:**
- Create: `app/web/jobs.py`
- Test: `tests/web/test_jobs.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_jobs.py`:
```python
import time

from app.web.jobs import get_job, list_jobs, start_job


def _wait(job_id, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = get_job(job_id)
        if job.status != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish in time")


def test_successful_job_reports_done_and_result():
    job_id = start_job("import", lambda progress: "42 things")
    job = _wait(job_id)
    assert job.status == "done"
    assert job.result == "42 things"
    assert job.error is None
    assert job.label == "import"


def test_failing_job_captures_the_error_message():
    def boom(progress):
        raise RuntimeError("ollama is not running")

    job = _wait(start_job("match", boom))
    assert job.status == "error"
    assert "ollama is not running" in job.error
    assert job.result is None


def test_progress_messages_are_visible_while_running():
    started = []

    def slow(progress):
        progress("step one")
        started.append(True)
        time.sleep(0.1)
        progress("step two")
        return "ok"

    job_id = start_job("ingest", slow)
    while not started:
        time.sleep(0.01)
    assert "step one" in get_job(job_id).message
    job = _wait(job_id)
    assert job.message == "step two"


def test_unknown_job_id_returns_none():
    assert get_job("nope") is None


def test_jobs_are_listed_most_recent_first():
    a = start_job("a", lambda progress: 1)
    b = start_job("b", lambda progress: 2)
    _wait(a); _wait(b)
    ids = [job.id for job in list_jobs()]
    assert ids.index(b) < ids.index(a)
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/web/test_jobs.py -v` → FAIL (ModuleNotFoundError).

- [ ] **Step 3: Implement** — create `app/web/jobs.py`:
```python
from __future__ import annotations

import threading
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Callable

_LOCK = threading.Lock()
_JOBS: dict[str, "Job"] = {}
_ORDER: list[str] = []


@dataclass
class Job:
    id: str
    label: str
    status: str = "running"          # running | done | error
    message: str = ""
    result: object | None = None
    error: str | None = None


def start_job(label: str, work: Callable[[Callable[[str], None]], object]) -> str:
    """Run `work` on a background thread.

    `work` receives a `progress(message)` callback. Its return value becomes
    `job.result`; any exception is captured as `job.error` (the app must never die
    because a background job failed).
    """
    job = Job(id=uuid.uuid4().hex, label=label)
    with _LOCK:
        _JOBS[job.id] = job
        _ORDER.append(job.id)

    def progress(message: str) -> None:
        with _LOCK:
            job.message = message

    def runner() -> None:
        try:
            result = work(progress)
        except Exception as exc:  # noqa: BLE001 - surfaced to the user, never raised
            with _LOCK:
                job.status = "error"
                job.error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
        else:
            with _LOCK:
                job.status = "done"
                job.result = result

    threading.Thread(target=runner, name=f"job-{label}", daemon=True).start()
    return job.id


def get_job(job_id: str) -> Job | None:
    with _LOCK:
        return _JOBS.get(job_id)


def list_jobs() -> list[Job]:
    """Most recent first."""
    with _LOCK:
        return [_JOBS[i] for i in reversed(_ORDER)]
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/web/test_jobs.py -v` → PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add app/web/jobs.py tests/web/test_jobs.py
git commit -m "feat: add in-process background job runner with progress and error capture"
```

---

### Task 2: Upload ingestion service

**Files:**
- Create: `app/ingest/service.py`
- Test: `tests/ingest/test_service.py`

- [ ] **Step 1: Write failing tests**

Create `tests/ingest/test_service.py`:
```python
import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.ingest.service import UnsupportedUpload, save_and_ingest


def _conn(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    return conn


def test_saves_file_and_ingests_it(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    uploads = tmp_path / "uploads"

    document_id = save_and_ingest(
        conn, FakeEmbeddingClient(dim=8), course_id=course_id,
        filename="unit4.pdf", data=text_pdf.read_bytes(), uploads_dir=uploads,
    )

    assert (uploads / "unit4.pdf").exists()          # original preserved on disk
    assert len(dao.list_chunks(conn, document_id)) == 2
    assert dao.get_document(conn, document_id).filename == "unit4.pdf"


def test_rejects_unsupported_extension(tmp_path):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    with pytest.raises(UnsupportedUpload):
        save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                        filename="notes.txt", data=b"hello",
                        uploads_dir=tmp_path / "uploads")


def test_duplicate_filenames_do_not_overwrite(tmp_path, text_pdf, lesson_docx):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    uploads = tmp_path / "uploads"
    save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                    filename="same.pdf", data=text_pdf.read_bytes(), uploads_dir=uploads)
    save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                    filename="same.pdf", data=lesson_docx.read_bytes(), uploads_dir=uploads)
    # Different content under the same name must both survive on disk.
    assert len(list(uploads.glob("same*"))) == 2


def test_sanitizes_path_traversal_in_filename(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    course_id = dao.insert_course(conn, name="C")
    conn.commit()
    uploads = tmp_path / "uploads"
    save_and_ingest(conn, FakeEmbeddingClient(dim=8), course_id=course_id,
                    filename="../../evil.pdf", data=text_pdf.read_bytes(),
                    uploads_dir=uploads)
    assert not (tmp_path.parent / "evil.pdf").exists()   # never escaped uploads_dir
    assert list(uploads.glob("*.pdf"))
```

Note: `text_pdf` and `lesson_docx` fixtures already exist in `tests/ingest/conftest.py`.

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/ingest/test_service.py -v` → FAIL.

- [ ] **Step 3: Implement** — create `app/ingest/service.py`:
```python
from __future__ import annotations

import sqlite3
from pathlib import Path

from app.embed.client import EmbeddingClient
from app.ingest.ingest import ingest_document

SUPPORTED_SUFFIXES = (".pdf", ".docx")


class UnsupportedUpload(ValueError):
    def __init__(self, filename: str) -> None:
        super().__init__(
            f"{filename!r} is not a supported file type "
            f"(supported: {', '.join(SUPPORTED_SUFFIXES)})."
        )


def _safe_name(filename: str) -> str:
    """Strip any directory component so an upload can't escape uploads_dir."""
    return Path(filename).name or "upload"


def _unique_path(uploads_dir: Path, name: str) -> Path:
    candidate = uploads_dir / name
    if not candidate.exists():
        return candidate
    stem, suffix = Path(name).stem, Path(name).suffix
    counter = 2
    while (uploads_dir / f"{stem}-{counter}{suffix}").exists():
        counter += 1
    return uploads_dir / f"{stem}-{counter}{suffix}"


def save_and_ingest(conn: sqlite3.Connection, embed_client: EmbeddingClient, *,
                    course_id: int, filename: str, data: bytes,
                    uploads_dir: Path, max_chars: int = 800,
                    overlap: int = 100) -> int:
    """Persist an uploaded file, then ingest it. Returns the document id."""
    name = _safe_name(filename)
    if Path(name).suffix.lower() not in SUPPORTED_SUFFIXES:
        raise UnsupportedUpload(filename)

    uploads_dir = Path(uploads_dir)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    path = _unique_path(uploads_dir, name)
    path.write_bytes(data)

    return ingest_document(conn, embed_client, course_id=course_id, path=path,
                           max_chars=max_chars, overlap=overlap)
```

- [ ] **Step 4: Run — PASS**

Run: `.venv/bin/python -m pytest tests/ingest/test_service.py -v` → PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add app/ingest/service.py tests/ingest/test_service.py
git commit -m "feat: add upload ingestion service (safe filenames, no overwrite)"
```

---

### Task 3: Job status fragment + framework import from the browser

**Files:**
- Create: `app/web/templates/_job.html`
- Modify: `app/web/routes.py`, `app/web/templates/home.html`, `app/web/static/app.css`
- Test: `tests/web/test_job_routes.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_job_routes.py`:
```python
import time

from fastapi.testclient import TestClient

from app.main import create_app
from app.web.jobs import get_job, start_job


def _wait(job_id, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if get_job(job_id).status != "running":
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_job_fragment_shows_running_then_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    job_id = start_job("demo", lambda progress: "finished-ok")
    _wait(job_id)
    resp = client.get(f"/jobs/{job_id}")
    assert resp.status_code == 200
    assert "finished-ok" in resp.text or "done" in resp.text.lower()


def test_job_fragment_shows_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())

    def boom(progress):
        raise RuntimeError("no model installed")

    job_id = start_job("demo", boom)
    _wait(job_id)
    resp = client.get(f"/jobs/{job_id}")
    assert "no model installed" in resp.text


def test_unknown_job_404(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    assert client.get("/jobs/deadbeef").status_code == 404


def test_home_offers_framework_import_when_none_loaded(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Import" in resp.text          # the first-run call to action
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/web/test_job_routes.py -v` → FAIL.

- [ ] **Step 3: Add CSS** — append to `app/web/static/app.css`:
```css
.job { border:1px solid var(--line); border-radius:12px; padding:12px 14px;
  margin:12px 0; background:var(--panel); }
.job.running { border-color:#c7d2fe; background:var(--brand-50); }
.job.error { border-color:#fecdd3; background:#fff1f2; }
.job .lbl { font-weight:600; }
.job .msg { font-size:13px; color:var(--muted); margin-top:4px; }
.spinner { display:inline-block; width:12px; height:12px; margin-right:8px;
  border:2px solid #c7d2fe; border-top-color:var(--brand); border-radius:50%;
  animation:spin .7s linear infinite; vertical-align:-1px; }
@keyframes spin { to { transform:rotate(360deg); } }
.card-row { display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.doclist { margin:10px 0; }
.doclist .doc { display:flex; justify-content:space-between; padding:7px 10px;
  border-bottom:1px solid var(--line); font-size:13px; }
.warn { font-size:12px; color:var(--med); }
```

- [ ] **Step 4: Create the job fragment** `app/web/templates/_job.html`:
```html
{% if job.status == 'running' %}
<div class="job running" hx-get="/jobs/{{ job.id }}" hx-trigger="load delay:1s"
     hx-target="this" hx-swap="outerHTML">
  <div class="lbl"><span class="spinner"></span>{{ job.label }} — working…</div>
  {% if job.message %}<div class="msg">{{ job.message }}</div>{% endif %}
</div>
{% elif job.status == 'error' %}
<div class="job error">
  <div class="lbl">{{ job.label }} failed</div>
  <div class="msg">{{ job.error }}</div>
</div>
{% else %}
<div class="job" hx-get="{{ done_url or '/' }}" hx-trigger="load delay:600ms"
     hx-target="body" hx-swap="innerHTML" hx-push-url="true">
  <div class="lbl">{{ job.label }} complete</div>
  <div class="msg">{{ job.result }}</div>
</div>
{% endif %}
```

- [ ] **Step 5: Add routes** — in `app/web/routes.py` add imports:
```python
from app.corpus.docx_parser import parse_docx
from app.corpus.import_dese import DEFAULT_DOCX, FRAMEWORK_NAME, SOURCE_URL, VERSION
from app.corpus.importer import load_framework
from app.providers import (
    ensure_embedding_compatible, make_embedding_client, record_embedding_signature,
)
from app.web.jobs import get_job, start_job
```
and append:
```python
@router.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_status(request: Request, job_id: str, done_url: str | None = None):
    job = get_job(job_id)
    if job is None:
        return HTMLResponse("Unknown job", status_code=404)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html", {"job": job, "done_url": done_url}
    )


@router.post("/framework/import", response_class=HTMLResponse)
def import_framework(request: Request):
    settings = get_settings()

    def work(progress):
        # Own connection: sqlite3 connections belong to the thread that made them.
        conn = connect(settings.db_path)
        try:
            init_schema(conn)
            ensure_embedding_compatible(conn, settings)
            with conn:
                record_embedding_signature(conn, settings)
            progress("Parsing the standards document…")
            parsed = parse_docx(DEFAULT_DOCX)
            total = sum(len(s.skills) for s in parsed)
            progress(f"Embedding {total} skills — this can take a minute…")
            with make_embedding_client(settings) as embed_client:
                load_framework(conn, embed_client, name=FRAMEWORK_NAME,
                               source_url=SOURCE_URL, version=VERSION, parsed=parsed)
            return f"Imported {len(parsed)} standards and {total} skills."
        finally:
            conn.close()

    job_id = start_job("Framework import", work)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html", {"job": get_job(job_id), "done_url": "/"}
    )
```

- [ ] **Step 6: Update `home.html`** — replace its whole `{% block body %}` with:
```html
{% block body %}
<div class="main">
  <h2>Courses</h2>

  {% if not framework_id %}
    <div class="job">
      <div class="lbl">No standards framework loaded yet</div>
      <div class="msg">Import the MA Information Support Services &amp; Networking
        framework to get started. This embeds ~339 skills and takes a minute.</div>
      <div class="actions" style="margin-top:10px">
        <button class="btn accept" hx-post="/framework/import"
                hx-target="this" hx-swap="outerHTML">Import framework</button>
      </div>
    </div>
  {% else %}
    <p><a class="btn export" style="display:inline-block"
          href="/coverage?framework_id={{ framework_id }}">Coverage dashboard</a></p>
  {% endif %}

  <form method="post" action="/courses" class="card-row" style="margin:16px 0">
    <input class="mock-input" name="name" placeholder="New course name"
           style="flex:1;padding:8px 10px;border:1px solid var(--line);border-radius:9px">
    <button class="btn accept" type="submit">Add course</button>
  </form>

  {% if not courses %}<p class="muted">No courses yet — add one above, then upload its curricula.</p>{% endif %}
  <div class="courselist">
    {% for c in courses %}
      <a href="/courses/{{ c.id }}">{{ c.name }}</a>
    {% endfor %}
  </div>
</div>
{% endblock %}
```

- [ ] **Step 7: Run — PASS**

Run: `.venv/bin/python -m pytest tests/web/test_job_routes.py -v` → PASS (4 passed). Then the full suite → 0 failures.

- [ ] **Step 8: Commit**

```bash
git add app/web/routes.py app/web/templates/_job.html app/web/templates/home.html app/web/static/app.css tests/web/test_job_routes.py
git commit -m "feat: add job status fragment and browser framework import"
```

---

### Task 4: Course page — create, upload, match

**Files:**
- Create: `app/web/templates/course.html`
- Modify: `app/web/routes.py`
- Test: `tests/web/test_course_routes.py`

- [ ] **Step 1: Write failing tests**

Create `tests/web/test_course_routes.py`:
```python
import time

from fastapi.testclient import TestClient

from app.store.db import connect, init_schema
from app.store import dao
from app.main import create_app
from app.web.jobs import get_job


def _seed(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    conn.commit()
    return conn, fid


def _wait_for_latest_job(timeout=15.0):
    from app.web.jobs import list_jobs
    deadline = time.time() + timeout
    job = list_jobs()[0]
    while time.time() < deadline:
        if get_job(job.id).status != "running":
            return get_job(job.id)
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_create_course_then_view_it(tmp_path, monkeypatch):
    conn, fid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.post("/courses", data={"name": "Networking I"}, follow_redirects=True)
    assert resp.status_code == 200
    assert "Networking I" in resp.text
    course = dao.find_course_by_name(conn, "Networking I")
    assert course is not None
    detail = client.get(f"/courses/{course.id}")
    assert detail.status_code == 200
    assert "Upload" in detail.text


def test_blank_course_name_is_rejected(tmp_path, monkeypatch):
    conn, fid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    client.post("/courses", data={"name": "  "}, follow_redirects=True)
    assert dao.list_courses(conn) == []


def test_unknown_course_404(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.get("/courses/999").status_code == 404


def test_upload_rejects_unsupported_type(tmp_path, monkeypatch):
    conn, fid = _seed(tmp_path, monkeypatch)
    cid = dao.insert_course(conn, name="C")
    conn.commit()
    client = TestClient(create_app())
    resp = client.post(f"/courses/{cid}/upload",
                       files={"files": ("notes.txt", b"hello", "text/plain")})
    assert resp.status_code == 200
    job = _wait_for_latest_job()
    assert job.status == "error" or "not a supported file type" in str(job.result)
```

- [ ] **Step 2: Run — FAIL**

Run: `.venv/bin/python -m pytest tests/web/test_course_routes.py -v` → FAIL.

- [ ] **Step 3: Create `app/web/templates/course.html`:**
```html
{% extends "base.html" %}
{% block subtitle %}· {{ course.name }}{% endblock %}
{% block body %}
<div class="main">
  <h2>{{ course.name }}</h2>

  <div class="section-title">Curriculum documents</div>
  {% if not documents %}<p class="muted">Nothing uploaded yet.</p>{% endif %}
  <div class="doclist">
    {% for d in documents %}
      <div class="doc">
        <span>{{ d.filename }}</span>
        <span class="muted">{{ chunk_counts.get(d.id, 0) }} passages
          {% if d.extract_quality == 'needs_ocr' %}
            <span class="warn">· scanned PDF, no text found</span>
          {% endif %}
        </span>
      </div>
    {% endfor %}
  </div>

  <form hx-post="/courses/{{ course.id }}/upload" hx-target="#work" hx-swap="innerHTML"
        hx-encoding="multipart/form-data" class="card-row" style="margin:14px 0">
    <input type="file" name="files" multiple accept=".pdf,.docx">
    <button class="btn accept" type="submit">Upload &amp; ingest</button>
  </form>

  <div class="section-title">Find standards</div>
  {% if not framework_id %}
    <p class="muted">Import a framework first.</p>
  {% else %}
    <div class="card-row">
      <button class="btn accept" hx-post="/courses/{{ course.id }}/match?mode=fast"
              hx-target="#work" hx-swap="innerHTML">⚡ Fast match</button>
      <button class="btn" hx-post="/courses/{{ course.id }}/match?mode=thorough"
              hx-target="#work" hx-swap="innerHTML">🧠 Thorough match (AI verified)</button>
      <a class="btn" href="/review?course_id={{ course.id }}&amp;framework_id={{ framework_id }}">Review suggestions</a>
    </div>
    <p class="muted" style="font-size:12px;margin-top:6px">Fast uses embeddings only.
      Thorough also asks the AI to confirm each match and explain why — slower.</p>
  {% endif %}

  <div id="work"></div>
</div>
{% endblock %}
```

- [ ] **Step 4: Add routes** — in `app/web/routes.py` add imports:
```python
from fastapi import File, UploadFile
from app.ingest.service import save_and_ingest
from app.match.matcher import match_course
```
and append:
```python
def _first_framework_id(conn) -> int | None:
    row = conn.execute("SELECT id FROM frameworks ORDER BY id LIMIT 1").fetchone()
    return row["id"] if row else None


@router.post("/courses")
async def create_course(request: Request):
    form = await request.form()
    name = (form.get("name") or "").strip()
    if name:
        with _db() as conn:
            if dao.find_course_by_name(conn, name) is None:
                with conn:
                    dao.insert_course(conn, name=name)
    return RedirectResponse("/", status_code=303)


@router.get("/courses/{course_id}", response_class=HTMLResponse)
def course_page(request: Request, course_id: int):
    with _db() as conn:
        course = dao.get_course(conn, course_id)
        if course is None:
            return HTMLResponse("Course not found", status_code=404)
        documents = [
            dao._row_to_document(row)
            for row in conn.execute(
                "SELECT * FROM documents WHERE course_id = ? ORDER BY id", (course_id,)
            ).fetchall()
        ]
        chunk_counts = {d.id: dao.count_chunks(conn, d.id) for d in documents}
        return _TEMPLATES.TemplateResponse(request, "course.html", {
            "course": course, "documents": documents, "chunk_counts": chunk_counts,
            "framework_id": _first_framework_id(conn),
        })


@router.post("/courses/{course_id}/upload", response_class=HTMLResponse)
async def upload_documents(request: Request, course_id: int,
                           files: list[UploadFile] = File(default=[])):
    settings = get_settings()
    payloads = [(f.filename or "upload", await f.read()) for f in files]

    def work(progress):
        conn = connect(settings.db_path)
        try:
            init_schema(conn)
            ensure_embedding_compatible(conn, settings)
            with conn:
                record_embedding_signature(conn, settings)
            done, skipped = 0, []
            with make_embedding_client(settings) as embed_client:
                for index, (filename, data) in enumerate(payloads, start=1):
                    progress(f"({index}/{len(payloads)}) {filename}")
                    try:
                        save_and_ingest(
                            conn, embed_client, course_id=course_id, filename=filename,
                            data=data, uploads_dir=settings.uploads_dir,
                            max_chars=settings.chunk_max_chars,
                            overlap=settings.chunk_overlap,
                        )
                        done += 1
                    except UnsupportedUpload as exc:
                        skipped.append(str(exc))
            summary = f"Ingested {done} file(s)."
            return summary + (" Skipped: " + "; ".join(skipped) if skipped else "")
        finally:
            conn.close()

    job_id = start_job("Upload", work)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html",
        {"job": get_job(job_id), "done_url": f"/courses/{course_id}"},
    )


@router.post("/courses/{course_id}/match", response_class=HTMLResponse)
def run_match(request: Request, course_id: int, mode: str = "fast"):
    settings = get_settings()
    mode = mode if mode in ("fast", "thorough") else "fast"

    def work(progress):
        conn = connect(settings.db_path)
        try:
            init_schema(conn)
            framework_id = _first_framework_id(conn)
            if framework_id is None:
                return "No framework imported yet."
            progress(f"Comparing passages against the framework ({mode})…")
            chat_client = make_chat_client(settings) if mode == "thorough" else None
            try:
                written = match_course(conn, course_id=course_id,
                                       framework_id=framework_id, engine_mode=mode,
                                       settings=settings, chat_client=chat_client)
            finally:
                if chat_client is not None:
                    chat_client.close()
            return f"Wrote {written} new suggestions."
        finally:
            conn.close()

    job_id = start_job(f"{mode.title()} match", work)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html",
        {"job": get_job(job_id), "done_url": f"/courses/{course_id}"},
    )
```
Also add to the imports at the top of `routes.py`: `from fastapi.responses import HTMLResponse, RedirectResponse`, `from app.ingest.service import UnsupportedUpload`, `from app.providers import make_chat_client`, and `from app.store.db import connect, init_schema` (some may already be present — do not duplicate).

- [ ] **Step 5: Run — PASS**

Run: `.venv/bin/python -m pytest tests/web/test_course_routes.py -v` → PASS (4 passed). Then the full suite → 0 failures.

- [ ] **Step 6: Commit**

```bash
git add app/web/routes.py app/web/templates/course.html tests/web/test_course_routes.py
git commit -m "feat: add course page with browser upload, ingest, and matching"
```

---

### Task 5: Live verification (controller)

- [ ] **Step 1:** Full suite green.
- [ ] **Step 2:** Against a FRESH data dir, drive the whole flow in the browser: import the framework (watch the job spinner), add a course, upload a real PDF, run a Fast match, then open Review and Coverage. Confirm no CLI command was needed. Screenshot the course page mid-job and the finished state.

---

## Self-Review (completed)

- **Spec coverage:** framework import, course creation, curriculum upload+ingest, and matching all run from the browser via background jobs with live progress; the review and coverage pages already existed. The CLI entrypoints remain for scripted use but are no longer required.
- **Placeholder scan:** none — all routes, templates, CSS, and tests are complete.
- **Thread-safety:** every job opens its own `sqlite3` connection (connections are thread-bound) and closes it in a `finally`; the job registry is guarded by a lock; job failures are captured, never raised into the server.
- **Upload safety:** filenames are stripped to a basename (no path traversal — tested), unsupported types rejected, same-name files never overwrite.
- **Type consistency:** `save_and_ingest` wraps the tested `ingest_document`; `match_course`/`make_chat_client`/`ensure_embedding_compatible` are used exactly as in the CLIs; `_job.html` is rendered both as an initial response and as an HTMX poll target.
- **Deferred:** job cancellation, job persistence across restarts, multi-framework selection, and the `setup` script + first-run wizard + README (Plan 9).
