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


def test_review_unknown_course_404(tmp_path, monkeypatch):
    fid, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.get(f"/review?course_id=9999&framework_id={fid}").status_code == 404


def test_standard_fragment_unknown_404(tmp_path, monkeypatch):
    fid, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.get(f"/review/standard/9999?course_id={cid}").status_code == 404


def test_review_unknown_framework_404(tmp_path, monkeypatch):
    fid, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.get(f"/review?course_id={cid}&framework_id=9999").status_code == 404
