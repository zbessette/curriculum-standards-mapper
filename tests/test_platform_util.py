"""Windows behaviour has to be provable from a Mac, so every branch is reachable
by flipping app.platform_util.IS_WINDOWS rather than by running on Windows."""
import app.platform_util as pu
from app.platform_util import safe_filename


def test_commands_name_the_script_that_exists_on_each_os(monkeypatch):
    monkeypatch.setattr(pu, "IS_WINDOWS", False)
    assert pu.start_command() == "./run"
    assert pu.setup_command() == "./setup"
    assert pu.update_command() == "./update"

    monkeypatch.setattr(pu, "IS_WINDOWS", True)
    assert pu.start_command() == "run.cmd"
    assert pu.setup_command() == "setup.cmd"
    assert pu.update_command() == "update.cmd"


def test_ollama_install_hint_is_per_os(monkeypatch):
    monkeypatch.setattr(pu, "IS_WINDOWS", True)
    assert "OllamaSetup.exe" in pu.ollama_install_hint()
    monkeypatch.setattr(pu, "IS_WINDOWS", False)
    assert "ollama.com" in pu.ollama_install_hint()


class TestSafeFilename:
    def test_keeps_an_ordinary_name(self):
        assert safe_filename("Unit 3 — Lesson Plans.docx") == "Unit 3 — Lesson Plans.docx"

    def test_strips_posix_directories(self):
        assert safe_filename("../../etc/passwd") == "passwd"

    def test_strips_windows_directories_even_on_posix(self):
        """A backslash is not a separator on POSIX, so pathlib.Path would keep the
        whole string and the upload would land outside uploads_dir."""
        assert safe_filename(r"C:\Users\me\Desktop\syllabus.pdf") == "syllabus.pdf"
        assert safe_filename(r"..\..\windows\system32\evil.docx") == "evil.docx"

    def test_replaces_characters_windows_cannot_write(self):
        assert safe_filename('re:port<v2>.pdf') == "re_port_v2_.pdf"

    def test_drops_trailing_dots_and_spaces_windows_silently_eats(self):
        assert safe_filename("plan.docx. ") == "plan.docx"

    def test_reserved_device_names_are_defused_but_keep_their_suffix(self):
        # Opening "CON.pdf" on Windows talks to the console device, not a file.
        assert safe_filename("CON.pdf") == "_CON.pdf"
        assert safe_filename("lpt1.docx") == "_lpt1.docx"

    def test_empty_and_dot_names_fall_back(self):
        assert safe_filename("") == "upload"
        assert safe_filename("..") == "upload"
        assert safe_filename("   ") == "upload"
