from fastapi.testclient import TestClient

from app.store.db import connect, init_schema
from app.store import dao
from app.main import create_app


def _seed(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="7.1", text="net",
                              strand="Technical", level=1)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="passage", location="p.1",
                          embedding=[0.1] * 4)
    suid = dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=ch,
                                 similarity=0.7, verdict="yes", rationale="r",
                                 confidence_band="med", status="pending", engine_mode="thorough")
    conn.commit()
    return conn, cid, sid, suid


def test_accept_updates_status_and_returns_fragment(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.post(f"/suggestions/{suid}/accept?course_id={cid}")
    assert resp.status_code == 200
    assert "Accepted" in resp.text
    assert dao.get_suggestion(conn, suid).status == "accepted"


def test_reject_updates_status(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.post(f"/suggestions/{suid}/reject?course_id={cid}")
    assert resp.status_code == 200
    assert dao.get_suggestion(conn, suid).status == "rejected"


def test_standard_fragment_route(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.get(f"/review/standard/{sid}?course_id={cid}")
    assert resp.status_code == 200
    assert "passage" in resp.text


def test_accept_missing_suggestion_404(tmp_path, monkeypatch):
    conn, cid, sid, suid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.post(f"/suggestions/99999/accept?course_id={cid}").status_code == 404
