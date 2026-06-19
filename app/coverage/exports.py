from __future__ import annotations

import csv
import io
import sqlite3

from fpdf import FPDF
from openpyxl import Workbook

from app.coverage.compute import Coverage
from app.store import dao


def _pdf_safe(text: str) -> str:
    """FPDF's core Helvetica font is latin-1 only; replace common smart punctuation
    and drop anything else outside latin-1 so the PDF never crashes on real text."""
    replacements = {
        "‘": "'", "’": "'", "“": '"', "”": '"',
        "–": "-", "—": "-", "…": "...", " ": " ",
    }
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    return text.encode("latin-1", "replace").decode("latin-1")


def _accepted_mapping_rows(conn: sqlite3.Connection, cov: Coverage):
    courses = {c.id: c.name for c in cov.courses}
    standards = {s.id: s for s in dao.list_standards(conn, cov.framework.id)}
    for s in dao.list_all_suggestions(conn):
        if s.status != "accepted":
            continue
        standard = standards.get(s.standard_id)
        if standard is None:
            continue
        chunk = dao.get_chunk(conn, s.chunk_id) if s.chunk_id else None
        yield {
            "course": courses.get(s.course_id, ""),
            "code": standard.code,
            "text": standard.text,
            "location": chunk.location if chunk else "",
            "evidence": chunk.text if chunk else "",
            "similarity": s.similarity if s.similarity is not None else "",
            "confidence": s.confidence_band or "",
            "rationale": s.rationale or "",
        }


def coverage_to_csv(conn: sqlite3.Connection, cov: Coverage) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["course", "standard_code", "standard_text", "evidence_location",
                     "evidence", "similarity", "confidence", "rationale"])
    for r in _accepted_mapping_rows(conn, cov):
        writer.writerow([r["course"], r["code"], r["text"], r["location"],
                         r["evidence"], r["similarity"], r["confidence"], r["rationale"]])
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
    mappings.append(["Course", "Standard", "Text", "Evidence location", "Evidence",
                     "Similarity", "Confidence", "Rationale"])
    for r in _accepted_mapping_rows(conn, cov):
        mappings.append([r["course"], r["code"], r["text"], r["location"], r["evidence"],
                         r["similarity"], r["confidence"], r["rationale"]])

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
    pdf.cell(text=_pdf_safe(f"Framework: {cov.framework.name}"))
    pdf.ln(7)
    pdf.cell(text=_pdf_safe(f"Overall coverage: {cov.overall_pct}%  "
                            f"({cov.covered_leaves}/{cov.total_leaves} standards)   Gaps: {cov.gap_count}"))
    pdf.ln(10)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(text="Coverage by strand")
    pdf.ln(7)
    pdf.set_font("Helvetica", size=10)
    for s in cov.strands:
        pdf.cell(text=_pdf_safe(f"  {s.strand}: {s.pct}%  ({s.covered}/{s.total})"))
        pdf.ln(6)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(text="By course")
    pdf.ln(7)
    pdf.set_font("Helvetica", size=10)
    for cc in cov.course_coverage:
        pdf.cell(text=_pdf_safe(f"  {cc.course.name}: {cc.pct}%  ({cc.covered}/{cc.total})"))
        pdf.ln(6)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(text=f"Gaps ({cov.gap_count})")
    pdf.ln(7)
    pdf.set_font("Helvetica", size=9)
    for g in cov.gaps:
        note = "pending review" if g.has_pending else "no evidence"
        line = _pdf_safe(f"  {g.standard.code}  {g.standard.text}  [{note}]")
        pdf.cell(text=line[:110])
        pdf.ln(5)

    return bytes(pdf.output())
