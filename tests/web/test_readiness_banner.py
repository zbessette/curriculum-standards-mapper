from fastapi.testclient import TestClient

from app.config import save_settings_file
from app.main import create_app


def test_home_warns_when_gemini_selected_without_a_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini"})
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "API key" in resp.text
    assert "Settings" in resp.text


def test_home_renders_even_if_readiness_cannot_be_determined(tmp_path, monkeypatch):
    # Provider is local Ollama pointed at a closed port — the page must still
    # render a banner, not crash.
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "ollama", "ollama_host": "http://127.0.0.1:9"})
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Ollama" in resp.text
