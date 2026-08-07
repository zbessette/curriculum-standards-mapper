"""Windows-only defects that are invisible on macOS/Linux.

Each of these is a real failure mode on Windows that the rest of the suite can't
see, so they're pinned here where the reason is written down.
"""
import json
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import platform_util as pu
from app.config import get_settings, load_settings_file, save_settings_file
from app.ingest.service import UnsupportedUpload, save_and_ingest
from app.main import create_app
from app.web import routes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestSettingsFileEncoding:
    def test_a_byte_order_mark_does_not_silently_reset_settings(self, monkeypatch, tmp_path):
        """Notepad — the editor a Windows user reaches for — writes UTF-8 with a
        BOM. json.loads chokes on it, and the old code swallowed that as 'no
        settings file', quietly discarding the provider and API key."""
        monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
        (tmp_path / "settings.json").write_bytes(
            b"\xef\xbb\xbf" + json.dumps({"provider": "gemini"}).encode()
        )
        assert load_settings_file()["provider"] == "gemini"
        assert get_settings().provider == "gemini"

    def test_non_ascii_content_does_not_crash_on_a_legacy_code_page(
            self, monkeypatch, tmp_path):
        """read_text() with no encoding uses the locale code page on Windows, and
        UnicodeDecodeError isn't a JSONDecodeError — so it escaped the handler."""
        monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
        (tmp_path / "settings.json").write_bytes(
            json.dumps({"provider": "gemini", "chat_model": "modèle"},
                       ensure_ascii=False).encode("utf-8")
        )
        assert get_settings().chat_model == "modèle"

    def test_unparseable_content_still_falls_back_to_defaults(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
        (tmp_path / "settings.json").write_bytes(b"\xff\xfe not json at all")
        assert load_settings_file() == {}

    def test_saving_round_trips_non_ascii(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
        save_settings_file({"chat_model": "modèle—x"})
        assert load_settings_file()["chat_model"] == "modèle—x"


class TestUploadNaming:
    """Uploads are named by the browser. A name that is merely awkward on macOS
    can be unwritable on Windows, which would fail the whole ingest."""

    def _ingest(self, tmp_path, filename):
        conn = sqlite3.connect(":memory:")
        calls = {}

        def fake_ingest(conn, client, *, course_id, path, max_chars, overlap):
            calls["path"] = path
            return 1

        return calls, fake_ingest, conn

    def test_a_reserved_device_name_is_written_as_a_real_file(self, tmp_path, monkeypatch):
        calls, fake_ingest, conn = self._ingest(tmp_path, "CON.pdf")
        monkeypatch.setattr("app.ingest.service.ingest_document", fake_ingest)
        save_and_ingest(conn, None, course_id=1, filename="CON.pdf", data=b"%PDF-1.4",
                        uploads_dir=tmp_path)
        assert calls["path"].name == "_CON.pdf"
        assert calls["path"].read_bytes() == b"%PDF-1.4"

    def test_a_windows_path_cannot_escape_the_uploads_directory(self, tmp_path, monkeypatch):
        """A backslash is a legal filename character on POSIX, so pathlib.Path
        kept the whole string and this landed outside uploads_dir."""
        calls, fake_ingest, conn = self._ingest(tmp_path, "x")
        monkeypatch.setattr("app.ingest.service.ingest_document", fake_ingest)
        save_and_ingest(conn, None, course_id=1,
                        filename=r"..\..\..\Users\me\evil.pdf", data=b"%PDF-1.4",
                        uploads_dir=tmp_path)
        assert calls["path"].parent == tmp_path
        assert calls["path"].name == "evil.pdf"

    def test_characters_windows_rejects_are_replaced(self, tmp_path, monkeypatch):
        calls, fake_ingest, conn = self._ingest(tmp_path, "x")
        monkeypatch.setattr("app.ingest.service.ingest_document", fake_ingest)
        save_and_ingest(conn, None, course_id=1, filename='Unit 2: "final"?.pdf',
                        data=b"%PDF-1.4", uploads_dir=tmp_path)
        assert calls["path"].name == 'Unit 2_ _final__.pdf'

    def test_an_unsupported_type_still_names_the_file_the_user_chose(self, tmp_path):
        conn = sqlite3.connect(":memory:")
        with pytest.raises(UnsupportedUpload) as excinfo:
            save_and_ingest(conn, None, course_id=1, filename="notes.txt", data=b"x",
                            uploads_dir=tmp_path)
        assert "notes.txt" in str(excinfo.value)


class TestGitAttributes:
    """Without these, Git for Windows' core.autocrlf rewrites every checked-out
    file, `git status --porcelain` reports the whole tree as modified, and the
    updater refuses to run forever because it thinks there are local edits."""

    def test_a_gitattributes_normalises_line_endings(self):
        text = open(os.path.join(ROOT, ".gitattributes"), encoding="utf-8").read()
        assert "* text=auto eol=lf" in text

    def test_batch_files_keep_crlf(self):
        text = open(os.path.join(ROOT, ".gitattributes"), encoding="utf-8").read()
        assert "*.cmd text eol=crlf" in text

    def test_binary_assets_are_never_line_ending_converted(self):
        text = open(os.path.join(ROOT, ".gitattributes"), encoding="utf-8").read()
        for pattern in ("*.docx binary", "*.pdf binary", "*.xlsx binary"):
            assert pattern in text, f"{pattern} missing — Git would corrupt these"


class TestReadinessBanner:
    """The yellow banner is the main in-app troubleshooting text, so it must not
    tell a Windows user to run a command that isn't how they'd start Ollama."""

    def _problem(self, monkeypatch, windows):
        from app.config import Settings
        from app.environment import check_readiness
        monkeypatch.setattr(pu, "IS_WINDOWS", windows)
        monkeypatch.setattr("app.environment.ollama_models", lambda host, http=None: None)
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE frameworks (id INTEGER)")
        report = check_readiness(conn, Settings(provider="ollama"))
        return next(p for p in report.problems if "Ollama" in p)

    def test_windows_is_pointed_at_the_start_menu_and_the_exe(self, monkeypatch):
        problem = self._problem(monkeypatch, windows=True)
        assert "Start menu" in problem
        assert "ollamasetup.exe" in problem.lower()
        assert "ollama serve" not in problem

    def test_mac_is_pointed_at_ollama_serve(self, monkeypatch):
        problem = self._problem(monkeypatch, windows=False)
        assert "ollama serve" in problem
        assert "Start menu" not in problem


class TestRestartHint:
    @pytest.fixture
    def client(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
        return TestClient(create_app())

    def _stub_a_successful_update(self, monkeypatch):
        monkeypatch.setattr(routes, "apply_update", lambda: "Updated 1 version(s).")
        monkeypatch.setattr(routes, "request_restart", lambda: None)
        monkeypatch.setattr(routes, "_schedule_exit", lambda *a, **k: None)

    def test_windows_users_are_told_to_run_the_batch_file(self, client, monkeypatch):
        self._stub_a_successful_update(monkeypatch)
        monkeypatch.setattr(pu, "IS_WINDOWS", True)
        text = client.post("/update/apply").text
        assert "run.cmd" in text
        assert "./run" not in text

    def test_mac_users_are_told_to_run_the_shell_script(self, client, monkeypatch):
        self._stub_a_successful_update(monkeypatch)
        monkeypatch.setattr(pu, "IS_WINDOWS", False)
        assert "./run" in client.post("/update/apply").text
