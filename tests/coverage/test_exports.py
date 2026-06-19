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
    assert "7.2" not in data
    assert "configure network" in data


def test_xlsx_has_expected_sheets(tmp_path):
    conn, cov = _cov(tmp_path)
    wb = load_workbook(io.BytesIO(coverage_to_xlsx(conn, cov)))
    assert {"Summary", "Matrix", "Mappings", "Gaps"} <= set(wb.sheetnames)


def test_pdf_is_nonempty_pdf(tmp_path):
    conn, cov = _cov(tmp_path)
    data = coverage_to_pdf(cov)
    assert data[:4] == b"%PDF"
    assert len(data) > 500


def test_pdf_handles_unicode_text(tmp_path):
    conn = connect(tmp_path / "u.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA — ISSN")  # em-dash in name
    p = dao.insert_standard(conn, framework_id=fid, code="Standard 1", text="Parent",
                            strand="Tech", level=0)
    dao.insert_standard(conn, framework_id=fid, code="1.1",
                        text="Use “smart quotes” and an em—dash",
                        strand="Tech", parent_id=p, level=1)  # uncovered gap w/ unicode
    conn.commit()
    cov = build_coverage(conn, framework_id=fid)
    data = coverage_to_pdf(cov)  # must NOT raise
    assert data[:4] == b"%PDF" and len(data) > 500
