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
    framework = conn.execute("SELECT id FROM frameworks ORDER BY id LIMIT 1").fetchone()
    framework_id = framework["id"] if framework else 0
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
