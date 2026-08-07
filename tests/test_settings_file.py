import json
import os

import pytest

from app.config import get_settings, load_settings_file, save_settings_file


def test_defaults_are_local(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    s = get_settings()
    assert s.provider == "ollama"
    assert s.gemini_api_key == ""
    assert s.gemini_embedding_model == "gemini-embedding-001"
    assert s.gemini_chat_model == "gemini-3.5-flash-lite"


def test_settings_file_is_read(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "k123", "top_k": 9})
    s = get_settings()
    assert s.provider == "gemini"
    assert s.gemini_api_key == "k123"
    assert s.top_k == 9


def test_env_overrides_file(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini"})
    monkeypatch.setenv("SMT_PROVIDER", "ollama")
    assert get_settings().provider == "ollama"


def test_save_roundtrips(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "gemini_api_key": "secret"})
    path = tmp_path / "settings.json"
    assert json.loads(path.read_text())["gemini_api_key"] == "secret"
    assert load_settings_file()["provider"] == "gemini"


@pytest.mark.skipif(os.name == "nt",
                    reason="Windows has no POSIX mode bits; the file is protected "
                           "by living in the user's own profile instead")
def test_the_api_key_file_is_owner_only(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"gemini_api_key": "secret"})
    assert oct((tmp_path / "settings.json").stat().st_mode)[-3:] == "600"


def test_unknown_keys_in_file_are_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    save_settings_file({"provider": "gemini", "bogus_key": "x"})
    s = get_settings()
    assert s.provider == "gemini"
    assert not hasattr(s, "bogus_key")


def test_corrupt_settings_file_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text("{not json")
    assert get_settings().provider == "ollama"


def test_non_object_settings_file_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text("[1, 2, 3]")
    assert get_settings().provider == "ollama"      # must not raise


def test_api_key_not_in_repr():
    from app.config import Settings
    assert "sk-secret" not in repr(Settings(gemini_api_key="sk-secret"))
