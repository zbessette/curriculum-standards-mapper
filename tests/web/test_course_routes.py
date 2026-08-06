import time

from fastapi.testclient import TestClient

from app.store.db import connect, init_schema
from app.store import dao
from app.main import create_app
from app.web.jobs import get_job, list_jobs


def _seed(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    conn.commit()
    return conn, fid


def _wait_for_latest_job(timeout=15.0):
    deadline = time.time() + timeout
    job = list_jobs()[0]
    while time.time() < deadline:
        if get_job(job.id).status != "running":
            return get_job(job.id)
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_create_course_then_view_it(tmp_path, monkeypatch):
    conn, fid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    resp = client.post("/courses", data={"name": "Networking I"}, follow_redirects=True)
    assert resp.status_code == 200
    assert "Networking I" in resp.text
    course = dao.find_course_by_name(conn, "Networking I")
    assert course is not None
    detail = client.get(f"/courses/{course.id}")
    assert detail.status_code == 200
    assert "Upload" in detail.text


def test_blank_course_name_is_rejected(tmp_path, monkeypatch):
    conn, fid = _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    client.post("/courses", data={"name": "  "}, follow_redirects=True)
    assert dao.list_courses(conn) == []


def test_unknown_course_404(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    assert client.get("/courses/999").status_code == 404


def test_upload_rejects_unsupported_type(tmp_path, monkeypatch):
    conn, fid = _seed(tmp_path, monkeypatch)
    cid = dao.insert_course(conn, name="C")
    conn.commit()
    client = TestClient(create_app())
    resp = client.post(f"/courses/{cid}/upload",
                       files={"files": ("notes.txt", b"hello", "text/plain")})
    assert resp.status_code == 200
    job = _wait_for_latest_job()
    assert job.status == "error" or "not a supported file type" in str(job.result)
