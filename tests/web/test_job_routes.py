import time

from fastapi.testclient import TestClient

from app.main import create_app
from app.web.jobs import get_job, start_job


def _wait(job_id, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if get_job(job_id).status != "running":
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_job_fragment_shows_running_then_done(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    job_id = start_job("demo", lambda progress: "finished-ok")
    _wait(job_id)
    resp = client.get(f"/jobs/{job_id}")
    assert resp.status_code == 200
    assert "finished-ok" in resp.text or "done" in resp.text.lower()


def test_job_fragment_shows_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())

    def boom(progress):
        raise RuntimeError("no model installed")

    job_id = start_job("demo", boom)
    _wait(job_id)
    resp = client.get(f"/jobs/{job_id}")
    assert "no model installed" in resp.text


def test_unknown_job_404(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    assert client.get("/jobs/deadbeef").status_code == 404


def test_home_offers_framework_import_when_none_loaded(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Import" in resp.text


def test_framework_import_refuses_when_one_exists(tmp_path, monkeypatch):
    from app.store.db import connect, init_schema
    from app.store import dao
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    dao.insert_framework(conn, name="Already here")
    conn.commit()

    client = TestClient(create_app())
    client.post("/framework/import")
    from app.web.jobs import list_jobs
    job_id = list_jobs()[0].id
    _wait(job_id)
    assert "already loaded" in str(get_job(job_id).result).lower()
    assert conn.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 1


def test_done_url_must_be_a_local_path(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    job_id = start_job("demo", lambda progress: "ok")
    _wait(job_id)
    resp = client.get(f"/jobs/{job_id}?done_url=https://evil.example.com")
    assert "evil.example.com" not in resp.text
    resp2 = client.get(f"/jobs/{job_id}?done_url=//evil.example.com")
    assert "evil.example.com" not in resp2.text
