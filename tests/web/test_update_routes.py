"""The update UI must degrade gracefully — a copy with no remote, or no network,
should explain itself rather than error."""
from fastapi.testclient import TestClient

from app.main import create_app


def test_settings_shows_an_updates_section(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    text = TestClient(create_app()).get("/settings").text
    assert "Software updates" in text
    assert 'id="updatebox"' in text
    assert "Check for updates" in text


def test_update_check_route_returns_a_readable_status(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    resp = TestClient(create_app()).post("/update/check")
    assert resp.status_code == 200
    # Either an update state or a clear explanation — never a traceback.
    assert any(s in resp.text for s in
               ("up to date", "update is available", "Updates unavailable"))
    assert "Traceback" not in resp.text
