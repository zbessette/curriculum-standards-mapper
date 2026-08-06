from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import apply_overrides, get_settings, load_settings_file, save_settings_file
from app.corpus.docx_parser import parse_docx
from app.corpus.import_dese import DEFAULT_DOCX, FRAMEWORK_NAME, SOURCE_URL, VERSION
from app.corpus.importer import load_framework
from app.coverage.compute import build_coverage
from app.coverage.exports import coverage_to_csv, coverage_to_pdf, coverage_to_xlsx
from app.providers import (
    embedding_signature, ensure_embedding_compatible, make_chat_client,
    make_embedding_client, record_embedding_signature,
)
from app.store import dao
from app.store.db import connect, init_schema
from app.web.jobs import get_job, start_job
from app.web.review_view import build_evidence, build_review_view

_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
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


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    with _db() as conn:
        framework = conn.execute("SELECT id FROM frameworks ORDER BY id LIMIT 1").fetchone()
        framework_id = framework["id"] if framework else 0
        courses = dao.list_courses(conn)
        return _TEMPLATES.TemplateResponse(
            request, "home.html", {"courses": courses, "framework_id": framework_id}
        )


@router.get("/review", response_class=HTMLResponse)
def review(request: Request, course_id: int, framework_id: int,
           standard_id: int | None = None):
    with _db() as conn:
        try:
            view = build_review_view(conn, course_id=course_id, framework_id=framework_id,
                                     selected_standard_id=standard_id)
        except KeyError:
            return HTMLResponse("Framework not found", status_code=404)
        if view.course is None:
            return HTMLResponse("Course not found", status_code=404)
        return _TEMPLATES.TemplateResponse(request, "review.html", {"view": view})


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
