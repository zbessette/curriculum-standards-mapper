from fastapi.testclient import TestClient

from app.config import save_settings_file
from app.main import create_app


def test_help_page_renders_the_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    resp = client.get("/help")
    assert resp.status_code == 200
    # The five workflow steps, by the labels the user actually clicks.
    for label in ("Import framework", "Add course", "Upload", "Fast match",
                  "Review suggestions", "Coverage"):
        assert label in resp.text, f"help page never mentions {label!r}"


def test_help_page_is_reachable_from_every_page(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    for path in ("/", "/settings", "/help"):
        assert 'href="/help"' in client.get(path).text, f"no Help link on {path}"


def test_help_page_names_the_active_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    assert "Local models (Ollama)" in client.get("/help").text

    save_settings_file({"provider": "gemini", "gemini_api_key": "k"})
    assert "Google Gemini API" in client.get("/help").text


def test_help_page_explains_the_gemini_for_education_caveat(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    client = TestClient(create_app())
    text = client.get("/help").text
    assert "Gemini Developer API key" in text
    assert "Workspace" in text


def test_help_page_never_leaks_the_api_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "supersecret1234"})
    client = TestClient(create_app())
    assert "supersecret1234" not in client.get("/help").text
