from pathlib import Path
from app.config import Settings, get_settings


def test_defaults_are_sensible():
    s = Settings()
    assert s.ollama_host == "http://localhost:11434"
    assert s.embedding_model == "mxbai-embed-large"
    assert s.chat_model == "qwen2.5:7b"
    assert s.default_engine_mode == "auto"
    assert s.sim_floor < s.sim_med < s.sim_high <= 1.0
    assert s.top_k >= 1
    assert isinstance(s.db_path, Path)


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("SMT_EMBEDDING_MODEL", "nomic-embed-text")
    monkeypatch.setenv("SMT_TOP_K", "8")
    s = get_settings()
    assert s.embedding_model == "nomic-embed-text"
    assert s.top_k == 8


def test_data_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    s = get_settings()
    assert s.db_path == tmp_path / "standards.db"
    assert s.uploads_dir == tmp_path / "uploads"


def test_chunk_settings_defaults_and_overrides(monkeypatch):
    from app.config import get_settings
    s = get_settings()
    assert s.chunk_max_chars == 800
    assert s.chunk_overlap == 100
    monkeypatch.setenv("SMT_CHUNK_MAX_CHARS", "500")
    monkeypatch.setenv("SMT_CHUNK_OVERLAP", "50")
    s2 = get_settings()
    assert s2.chunk_max_chars == 500
    assert s2.chunk_overlap == 50


def test_evidence_per_standard_setting(monkeypatch):
    from app.config import get_settings
    assert get_settings().evidence_per_standard == 3
    monkeypatch.setenv("SMT_EVIDENCE_PER_STANDARD", "5")
    assert get_settings().evidence_per_standard == 5
