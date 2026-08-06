from fastapi.testclient import TestClient

from app.config import get_settings, save_settings_file
from app.main import create_app


def test_settings_page_renders_and_masks_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "supersecret1234"})
    client = TestClient(create_app())
    resp = client.get("/settings")
    assert resp.status_code == 200
    assert "supersecret1234" not in resp.text
    assert "1234" in resp.text
    assert "Gemini" in resp.text


def test_saving_settings_persists(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    resp = client.post("/settings", data={
        "provider": "gemini", "gemini_api_key": "newkey", "top_k": "7",
        "sim_floor": "0.5", "chat_model": "qwen2.5:7b",
        "embedding_model": "mxbai-embed-large",
        "gemini_embedding_model": "gemini-embedding-001",
        "gemini_chat_model": "gemini-3.5-flash-lite",
    }, follow_redirects=False)
    assert resp.status_code in (200, 303)
    s = get_settings()
    assert s.provider == "gemini" and s.gemini_api_key == "newkey" and s.top_k == 7


def test_blank_key_field_keeps_existing_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "keepme"})
    client = TestClient(create_app())
    client.post("/settings", data={"provider": "gemini", "gemini_api_key": ""},
                follow_redirects=False)
    assert get_settings().gemini_api_key == "keepme"


def test_test_connection_reports_failure_clearly(tmp_path, monkeypatch):
    # Hermetic: point the Gemini host at a closed local port so this never touches
    # the real network — the request fails fast and the page must say so.
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({
        "provider": "gemini", "gemini_api_key": "bad",
        "gemini_host": "http://127.0.0.1:9",
    })
    client = TestClient(create_app())
    resp = client.post("/settings/test")
    assert resp.status_code == 200
    assert "failed" in resp.text.lower()


def test_settings_page_does_not_leak_key_after_failed_test(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({
        "provider": "gemini", "gemini_api_key": "supersecret1234",
        "gemini_host": "http://127.0.0.1:9",
    })
    client = TestClient(create_app())
    resp = client.post("/settings/test")
    assert "supersecret1234" not in resp.text
