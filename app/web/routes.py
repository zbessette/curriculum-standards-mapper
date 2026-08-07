from __future__ import annotations

import os
from collections import Counter
import threading
import time

from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, File, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import platform_util as pu
from app.config import apply_overrides, get_settings, load_settings_file, save_settings_file
from app.corpus.docx_parser import parse_docx
from app.corpus.catalog import find_source, list_sources
from app.corpus.csv_parser import CsvFormatError, parse_csv
from app.corpus.fetch import DownloadError, download_source, parse_downloaded
from app.corpus.sync import sync_framework
from app.corpus.import_dese import DEFAULT_DOCX, FRAMEWORK_NAME, SOURCE_URL, VERSION
from app.corpus.importer import load_framework
from app.coverage.compute import build_coverage
from app.coverage.exports import coverage_to_csv, coverage_to_pdf, coverage_to_xlsx
from app.environment import check_readiness
from app.ingest.service import UnsupportedUpload, save_and_ingest
from app.match.matcher import match_course
from app.platform_util import safe_filename
from app.providers import (
    embedding_signature, ensure_embedding_compatible, make_chat_client,
    make_embedding_client, record_embedding_signature,
)
from app.store import dao
from app.store.db import connect, init_schema
from app.web.jobs import get_job, start_job
from app.updater import apply_update, check_for_update, request_restart
from app.web.review_view import build_evidence, build_review_view

_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
# Registered as functions, not values, so a template always reflects the OS it is
# actually running on — and so tests can flip platforms without rebuilding the app.
_TEMPLATES.env.globals.update(
    start_command=pu.start_command,
    setup_command=pu.setup_command,
)
router = APIRouter()


@contextmanager
def _db():
    settings = get_settings()
    conn = connect(settings.db_path)
    try:
        init_schema(conn)
        yield conn
    finally:
        conn.close()


def _course_stats(conn) -> dict[int, dict]:
    """Per-course counts for the course cards — one query, not N+1."""
    rows = conn.execute(
        "SELECT c.id AS id,"
        " (SELECT count(*) FROM documents d WHERE d.course_id = c.id) AS documents,"
        " (SELECT count(*) FROM suggestions s WHERE s.course_id = c.id"
        "   AND s.status = 'pending') AS pending,"
        " (SELECT count(*) FROM suggestions s WHERE s.course_id = c.id"
        "   AND s.status = 'accepted') AS accepted"
        " FROM courses c"
    ).fetchall()
    return {r["id"]: dict(r) for r in rows}


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    with _db() as conn:
        framework_id = _first_framework_id(conn)
        courses = dao.list_courses(conn)
        stats = _course_stats(conn)
        readiness = check_readiness(conn, get_settings())
        totals = {
            "documents": sum(s["documents"] for s in stats.values()),
            "pending": sum(s["pending"] for s in stats.values()),
            "accepted": sum(s["accepted"] for s in stats.values()),
        }
        return _TEMPLATES.TemplateResponse(request, "home.html", {
            "courses": courses, "framework_id": framework_id or 0,
            "readiness": readiness, "stats": stats, "totals": totals,
        })


@router.get("/review", response_class=HTMLResponse)
def review(request: Request, course_id: int, framework_id: int,
           standard_id: int | None = None, only_pending: int = 0):
    with _db() as conn:
        try:
            view = build_review_view(conn, course_id=course_id, framework_id=framework_id,
                                     selected_standard_id=standard_id,
                                     only_pending=bool(only_pending))
        except KeyError:
            return HTMLResponse("Framework not found", status_code=404)
        if view.course is None:
            return HTMLResponse("Course not found", status_code=404)
        return _TEMPLATES.TemplateResponse(
            request, "review.html", {"view": view, "only_pending": bool(only_pending)}
        )


@router.get("/review/standard/{standard_id}", response_class=HTMLResponse)
def standard_evidence(request: Request, standard_id: int, course_id: int):
    with _db() as conn:
        selected, evidence = build_evidence(conn, course_id=course_id, standard_id=standard_id)
        if selected is None:
            return HTMLResponse("Standard not found", status_code=404)
        return _TEMPLATES.TemplateResponse(
            request, "_evidence.html",
            {"selected": selected, "evidence": evidence, "course_id": course_id},
        )


@router.get("/coverage", response_class=HTMLResponse)
def coverage(request: Request, framework_id: int):
    with _db() as conn:
        try:
            cov = build_coverage(conn, framework_id=framework_id)
        except KeyError:
            return HTMLResponse("Framework not found", status_code=404)
        return _TEMPLATES.TemplateResponse(request, "coverage.html", {"cov": cov})


def _decide(request: Request, suggestion_id: int, course_id: int, status: str):
    with _db() as conn:
        suggestion = dao.get_suggestion(conn, suggestion_id)
        if suggestion is None:
            return HTMLResponse("not found", status_code=404)
        with conn:  # commit the status change; conn stays open for the re-read below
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


_SETTING_FIELDS = (
    "provider", "embedding_model", "chat_model", "gemini_host",
    "gemini_embedding_model", "gemini_chat_model", "sim_floor", "top_k",
)

_VALID_PROVIDERS = ("ollama", "gemini")


def _masked_key(key: str) -> str:
    """Never render a key in full — only a tail, and only when it's long enough to hide."""
    if not key:
        return ""
    return f"••••{key[-4:]}" if len(key) > 8 else "••••"


def _render_settings(request: Request, *, settings=None, saved: bool = False,
                     test_result: str | None = None, test_ok: bool = False):
    settings = settings if settings is not None else get_settings()
    if test_result and settings.gemini_api_key:
        # belt-and-braces: an upstream error body must never echo the key
        test_result = test_result.replace(settings.gemini_api_key, "***")
    return _TEMPLATES.TemplateResponse(request, "settings.html", {
        "s": settings,
        # fetch=False: never block rendering Settings on a network round-trip
        "update_status": check_for_update(fetch=False),
        "masked_key": _masked_key(settings.gemini_api_key),
        "signature": embedding_signature(settings),
        "saved": saved, "test_result": test_result, "test_ok": test_ok,
    })


def _settings_from_form(form) -> "object":
    """Overlay the submitted (possibly unsaved) form values on the stored settings."""
    values = {name: form.get(name) for name in _SETTING_FIELDS}
    api_key = form.get("gemini_api_key")
    if api_key:
        values["gemini_api_key"] = api_key
    return apply_overrides(get_settings(), values)


@router.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    """Explains what the app does and how to use it. No database access needed."""
    return _TEMPLATES.TemplateResponse(
        request, "help.html", {"settings": get_settings()}
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return _render_settings(request)


@router.post("/settings", response_class=HTMLResponse)
async def save_settings(request: Request):
    form = await request.form()
    values = load_settings_file()
    for name in _SETTING_FIELDS:
        raw = form.get(name)
        if raw in (None, ""):
            continue
        if name == "provider" and raw not in _VALID_PROVIDERS:
            continue      # ignore an unknown provider rather than persisting it
        values[name] = raw
    api_key = form.get("gemini_api_key")
    if api_key:                       # blank means "keep the existing key"
        values["gemini_api_key"] = api_key
    save_settings_file(values)
    return _render_settings(request, saved=True)


@router.post("/settings/test", response_class=HTMLResponse)
async def test_connection(request: Request):
    form = await request.form()
    settings = _settings_from_form(form)   # test what the user typed, saved or not
    try:
        client = make_embedding_client(settings)
        try:
            vector = client.embed("connection test")
        finally:
            client.close()
    except Exception as exc:
        return _render_settings(
            request, settings=settings,
            test_result=f"{settings.provider} connection failed: {type(exc).__name__}: {exc}",
            test_ok=False,
        )
    return _render_settings(
        request, settings=settings,
        test_result=f"{settings.provider} OK — embedding returned {len(vector)} dimensions.",
        test_ok=True,
    )


def _safe_done_url(done_url: str | None) -> str | None:
    """Only allow same-origin absolute paths (never a protocol-relative //host)."""
    if not done_url:
        return None
    if done_url.startswith("/") and not done_url.startswith("//"):
        return done_url
    return None


@router.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_status(request: Request, job_id: str, done_url: str | None = None):
    job = get_job(job_id)
    if job is None:
        return HTMLResponse("Unknown job", status_code=404)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html", {"job": job, "done_url": _safe_done_url(done_url)}
    )


@router.post("/framework/import", response_class=HTMLResponse)
def import_framework(request: Request):
    settings = get_settings()

    def work(progress):
        # Own connection: sqlite3 connections belong to the thread that made them.
        conn = connect(settings.db_path)
        try:
            init_schema(conn)
            if _first_framework_id(conn) is not None:
                return "A framework is already loaded — nothing to do."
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
        counts = conn.execute(
            "SELECT"
            " sum(status = 'pending')  AS pending,"
            " sum(status = 'accepted') AS accepted,"
            " sum(status = 'rejected') AS rejected"
            " FROM suggestions WHERE course_id = ?", (course_id,)
        ).fetchone()
        return _TEMPLATES.TemplateResponse(request, "course.html", {
            "course": course, "documents": documents, "chunk_counts": chunk_counts,
            "framework_id": _first_framework_id(conn),
            "passages": sum(chunk_counts.values()),
            "pending": counts["pending"] or 0,
            "accepted": counts["accepted"] or 0,
            "rejected": counts["rejected"] or 0,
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
                    except Exception as exc:  # keep going; report per-file failures
                        skipped.append(f"{filename}: {type(exc).__name__}: {exc}")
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


def _schedule_exit(delay: float = 2.5) -> None:
    """Exit shortly after responding, so ./run's loop can start the new version."""
    def bye() -> None:
        time.sleep(delay)
        os._exit(0)
    threading.Thread(target=bye, daemon=True).start()


@router.post("/update/check", response_class=HTMLResponse)
def update_check(request: Request):
    return _TEMPLATES.TemplateResponse(
        request, "_update.html", {"status": check_for_update(fetch=True)}
    )


@router.post("/update/apply", response_class=HTMLResponse)
def update_apply(request: Request):
    try:
        summary = apply_update()
    except RuntimeError as exc:
        return _TEMPLATES.TemplateResponse(
            request, "_update.html",
            {"status": check_for_update(fetch=False), "error": str(exc)},
        )
    request_restart()
    _schedule_exit()
    return _TEMPLATES.TemplateResponse(
        request, "_update.html", {"restarting": True, "summary": summary}
    )


# ----------------------------------------------------------------- frameworks --

def _framework_dir():
    return Path(get_settings().uploads_dir) / "_frameworks"


def _imported_frameworks(conn) -> dict[str, dict]:
    """What's already in the database, keyed by name so catalog rows can match."""
    rows = conn.execute(
        "SELECT f.id, f.name, f.version, f.imported_at,"
        " (SELECT count(*) FROM standards s WHERE s.framework_id = f.id AND s.level = 0)"
        "   AS standards,"
        " (SELECT count(*) FROM standards s WHERE s.framework_id = f.id AND s.level = 1)"
        "   AS skills"
        " FROM frameworks f"
    ).fetchall()
    return {r["name"]: dict(r) for r in rows}


@router.get("/frameworks", response_class=HTMLResponse)
def frameworks_page(request: Request):
    with _db() as conn:
        imported = _imported_frameworks(conn)
    groups: dict[str, list] = {}
    for source in list_sources():
        groups.setdefault(source.category, []).append(source)
    # Anything imported that isn't in the catalog (e.g. a CSV upload) still deserves a row.
    catalog_names = {s.name for s in list_sources()}
    custom = [meta for name, meta in imported.items() if name not in catalog_names]
    return _TEMPLATES.TemplateResponse(request, "frameworks.html", {
        "groups": groups, "imported": imported, "custom": custom,
        "total": sum(len(v) for v in groups.values()),
    })


@router.post("/frameworks/{slug}/preview", response_class=HTMLResponse)
def framework_preview(request: Request, slug: str):
    source = find_source(slug)
    if source is None:
        return HTMLResponse("Unknown framework", status_code=404)
    context: dict = {"source": source}
    try:
        path = download_source(source, _framework_dir())
        parsed = parse_downloaded(source, path)
    except DownloadError as exc:
        context["error"] = str(exc)
        return _TEMPLATES.TemplateResponse(request, "_framework_preview.html", context)
    if not parsed:
        context["error"] = (
            "That document downloaded, but no standards could be read from it. "
            "Its layout may have changed."
        )
        return _TEMPLATES.TemplateResponse(request, "_framework_preview.html", context)

    context.update({
        "parsed": parsed,
        "skills": sum(len(s.skills) for s in parsed),
        "strands": Counter(s.strand for s in parsed).most_common(),
        "samples": [sk for s in parsed[:4] for sk in s.skills[:2]][:5],
    })
    return _TEMPLATES.TemplateResponse(request, "_framework_preview.html", context)


def _run_sync_job(label: str, parsed, *, name: str, source_url: str | None):
    settings = get_settings()

    def work(progress):
        conn = connect(settings.db_path)
        try:
            init_schema(conn)
            ensure_embedding_compatible(conn, settings)
            with conn:
                record_embedding_signature(conn, settings)
            progress(f"Embedding {sum(len(s.skills) for s in parsed)} skills…")
            with make_embedding_client(settings) as embed_client:
                result = sync_framework(conn, embed_client, name=name,
                                        source_url=source_url, version=None,
                                        parsed=parsed)
            return result.summary
        finally:
            conn.close()

    return start_job(label, work)


@router.post("/frameworks/{slug}/import", response_class=HTMLResponse)
def framework_import(request: Request, slug: str):
    source = find_source(slug)
    if source is None:
        return HTMLResponse("Unknown framework", status_code=404)
    try:
        path = download_source(source, _framework_dir())
        parsed = parse_downloaded(source, path)
    except DownloadError as exc:
        return _TEMPLATES.TemplateResponse(
            request, "_framework_preview.html", {"source": source, "error": str(exc)}
        )
    if not parsed:
        return _TEMPLATES.TemplateResponse(
            request, "_framework_preview.html",
            {"source": source, "error": "No standards could be read from that document."},
        )
    job_id = _run_sync_job(f"Import {source.name}", parsed,
                           name=source.name, source_url=source.url)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html", {"job": get_job(job_id), "done_url": "/frameworks"}
    )


@router.post("/frameworks/upload", response_class=HTMLResponse)
async def framework_upload(request: Request):
    form = await request.form()
    upload = form.get("file")
    name = (form.get("name") or "").strip()
    if upload is None or not getattr(upload, "filename", ""):
        return HTMLResponse('<div class="notice bad">Choose a CSV file first.</div>')
    if not name:
        return HTMLResponse('<div class="notice bad">Give the framework a name.</div>')

    directory = _framework_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"custom-{safe_filename(upload.filename, fallback='import.csv')}"
    target.write_bytes(await upload.read())
    try:
        parsed = parse_csv(target)
    except CsvFormatError as exc:
        return HTMLResponse(f'<div class="notice bad">{exc}</div>')
    if not parsed:
        return HTMLResponse(
            '<div class="notice bad">No standards found in that file.</div>'
        )
    job_id = _run_sync_job(f"Import {name}", parsed, name=name, source_url=None)
    return _TEMPLATES.TemplateResponse(
        request, "_job.html", {"job": get_job(job_id), "done_url": "/frameworks"}
    )


@router.get("/frameworks/{framework_id}/standards", response_class=HTMLResponse)
def framework_standards(request: Request, framework_id: int):
    with _db() as conn:
        try:
            framework = dao.get_framework(conn, framework_id)
        except KeyError:
            return HTMLResponse("Framework not found", status_code=404)
        standards = dao.list_standards(conn, framework_id)
    children: dict[int, list] = {}
    for standard in standards:
        if standard.level == 1:
            children.setdefault(standard.parent_id, []).append(standard)
    parents = [s for s in standards if s.level == 0]
    return _TEMPLATES.TemplateResponse(request, "framework_detail.html", {
        "framework": framework, "parents": parents, "children": children,
        "skill_count": sum(len(v) for v in children.values()),
    })
