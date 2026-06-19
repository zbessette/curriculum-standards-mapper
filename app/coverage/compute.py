from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from typing import Literal

from app.store import dao
from app.store.models import Course, Framework, Standard


@dataclass
class MatrixCell:
    status: Literal["covered", "suggested", "none"]


@dataclass
class MatrixRow:
    standard: Standard
    strand: str
    cells: list[MatrixCell]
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
    standard: Standard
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
    """Compute coverage of a framework's leaf skills from accepted/pending suggestions.

    A leaf (level 1) is 'covered' if it has an accepted suggestion in ANY course.
    Raises KeyError if framework_id does not exist.
    """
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
    # NOTE: pending/accepted leaf sets collapse across courses, so GapItem.has_pending
    # reflects a pending suggestion in ANY course (correct for the all-courses dashboard).
    pending_leaf_ids = {sid for (_cid, sid) in pending if sid in leaf_ids}

    total_leaves = len(leaves)
    covered_leaves = len(accepted_leaf_ids)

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

    course_coverage = []
    for course in courses:
        covered = len({sid for (cid, sid) in accepted if cid == course.id and sid in leaf_ids})
        course_coverage.append(CourseCoverage(course=course, covered=covered,
                                              total=total_leaves, pct=_pct(covered, total_leaves)))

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
