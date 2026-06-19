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
    assert "Networking I" in resp.text
    assert "Standard 7" in resp.text
    assert "ip addressing" in resp.text


def test_coverage_unknown_framework_404(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db"); init_schema(conn); conn.commit()
    client = TestClient(create_app())
    assert client.get("/coverage?framework_id=9999").status_code == 404


def test_exports_download(tmp_path, monkeypatch):
    fid, cid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    csv_resp = client.get(f"/export/csv?framework_id={fid}")
    assert csv_resp.status_code == 200 and b"course" in csv_resp.content[:20]
    xlsx_resp = client.get(f"/export/xlsx?framework_id={fid}")
    assert xlsx_resp.status_code == 200 and xlsx_resp.content[:2] == b"PK"
    pdf_resp = client.get(f"/export/pdf?framework_id={fid}")
    assert pdf_resp.status_code == 200 and pdf_resp.content[:4] == b"%PDF"
    assert client.get("/export/bogus?framework_id=1").status_code == 404
