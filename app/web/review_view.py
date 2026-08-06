from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from app.store import dao
from app.store.models import Chunk, Course, Framework, Standard, Suggestion

_BAND_ORDER = {"high": 0, "med": 1, "low": 2}


def _code_sort_key(code: str) -> tuple:
    """Natural sort: '1.2' < '1.10' < '2.1' (numeric segments compared as ints)."""
    return tuple(int(part) if part.isdigit() else part
                 for part in re.split(r"(\d+)", code) if part)


@dataclass
class EvidenceItem:
    suggestion: Suggestion
    chunk: Chunk | None


@dataclass
class StandardRow:
    standard: Standard
    status: str
    count: int


@dataclass
class ReviewView:
    course: Course
    framework: Framework
    strands: list[tuple[str, list[StandardRow]]]
    selected: Standard | None
    evidence: list[EvidenceItem]
    # Progress always reflects ALL standards with suggestions, even when the
    # visible list is filtered — otherwise the progress bar would read 0%.
    total_count: int = 0
    decided_count: int = 0


def _status_summary(statuses: list[str]) -> str:
    if "pending" in statuses:
        return "pending"
    if "accepted" in statuses:
        return "accepted"
    return "rejected"


def _evidence_sort_key(item: EvidenceItem) -> tuple[int, float]:
    band = _BAND_ORDER.get(item.suggestion.confidence_band or "low", 3)
    return (band, -(item.suggestion.similarity or 0.0))


def build_evidence(conn: sqlite3.Connection, *, course_id: int, standard_id: int) -> tuple[Standard | None, list[EvidenceItem]]:
    standard = dao.get_standard(conn, standard_id)
    chunks = {c.id: c for c in dao.list_course_chunks(conn, course_id)}
    items = [
        EvidenceItem(suggestion=s, chunk=chunks.get(s.chunk_id))
        for s in dao.list_suggestions_for_course(conn, course_id)
        if s.standard_id == standard_id
    ]
    items.sort(key=_evidence_sort_key)
    return standard, items


def build_review_view(conn: sqlite3.Connection, *, course_id: int, framework_id: int,
                      selected_standard_id: int | None = None,
                      only_pending: bool = False) -> ReviewView:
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

    # Count progress across everything before any filtering is applied.
    all_rows = [row for rows in strand_map.values() for row in rows]
    total_count = len(all_rows)
    decided_count = sum(1 for row in all_rows if row.status != "pending")

    if only_pending:
        strand_map = {
            strand: [row for row in rows if row.status == "pending"]
            for strand, rows in strand_map.items()
        }
        strand_map = {s: rows for s, rows in strand_map.items() if rows}

    for rows in strand_map.values():
        rows.sort(key=lambda r: _code_sort_key(r.standard.code))
    strands = sorted(strand_map.items(), key=lambda kv: kv[0])

    if selected_standard_id is None:
        selected_standard_id = strands[0][1][0].standard.id if strands else None

    selected, evidence = (None, [])
    if selected_standard_id is not None:
        selected, evidence = build_evidence(conn, course_id=course_id,
                                            standard_id=selected_standard_id)

    return ReviewView(course=course, framework=framework, strands=strands,
                      selected=selected, evidence=evidence,
                      total_count=total_count, decided_count=decided_count)
