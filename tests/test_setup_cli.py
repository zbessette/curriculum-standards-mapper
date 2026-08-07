"""Setup is the first thing a user ever sees, so its messages are part of the
product. These pin the Windows-specific ones without needing Windows."""
import pytest

from app import platform_util as pu, setup_cli


@pytest.fixture(autouse=True)
def never_touch_the_real_ollama(monkeypatch):
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: None)
    monkeypatch.setattr(setup_cli, "ollama_models", lambda host: None)
    monkeypatch.setattr(setup_cli, "start_ollama", lambda: False)
    monkeypatch.setattr(setup_cli, "pull_model", lambda model: True)


def run(argv, capsys, monkeypatch=None, windows=False):
    if monkeypatch is not None:
        monkeypatch.setattr(pu, "IS_WINDOWS", windows)
    code = setup_cli.main(argv)
    return code, capsys.readouterr().out


def test_gemini_path_needs_no_local_install(capsys):
    code, out = run(["--provider", "gemini"], capsys)
    assert code == 0
    assert "aistudio.google.com" in out
    assert "ollama" not in out.lower()


def test_missing_ollama_gives_the_windows_installer_name(capsys, monkeypatch):
    code, out = run(["--provider", "ollama"], capsys, monkeypatch, windows=True)
    assert "OllamaSetup.exe" in out
    assert "setup.cmd" in out          # how to try again
    assert "./setup" not in out        # never a POSIX-only instruction


def test_missing_ollama_gives_the_mac_instructions(capsys, monkeypatch):
    _, out = run(["--provider", "ollama"], capsys, monkeypatch, windows=False)
    assert "ollama.com" in out
    assert "./setup" in out


def test_it_does_not_claim_success_while_something_is_missing(capsys):
    _, out = run(["--provider", "ollama"], capsys)
    assert "Setup complete" not in out
    assert "needs your attention" in out


def test_it_reports_success_when_the_model_is_already_there(capsys, monkeypatch):
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: "/usr/bin/ollama")
    monkeypatch.setattr(setup_cli, "ollama_models", lambda host: ["mxbai-embed-large:latest"])
    _, out = run(["--provider", "ollama"], capsys)
    assert "Setup complete" in out
    assert "needs your attention" not in out


def test_it_pulls_the_embedding_model_when_it_is_absent(capsys, monkeypatch):
    pulled = []
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: "/usr/bin/ollama")
    monkeypatch.setattr(setup_cli, "ollama_models", lambda host: ["some-other-model"])
    monkeypatch.setattr(setup_cli, "pull_model", lambda model: pulled.append(model) or True)
    _, out = run(["--provider", "ollama"], capsys)
    assert pulled == ["mxbai-embed-large"]
    assert "Setup complete" in out


def test_it_starts_ollama_when_installed_but_not_answering(capsys, monkeypatch):
    started = []
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: "/usr/bin/ollama")
    replies = iter([None, ["mxbai-embed-large"]])   # down, then up after starting
    monkeypatch.setattr(setup_cli, "ollama_models", lambda host: next(replies, None))
    monkeypatch.setattr(setup_cli, "start_ollama", lambda: started.append(1) or True)
    _, out = run(["--provider", "ollama"], capsys)
    assert started == [1]
    assert "Setup complete" in out


def test_the_closing_line_names_the_script_for_this_os(capsys, monkeypatch):
    _, out = run(["--provider", "gemini"], capsys, monkeypatch, windows=True)
    assert "run.cmd" in out
    _, out = run(["--provider", "gemini"], capsys, monkeypatch, windows=False)
    assert "./run" in out


def test_a_non_tty_never_blocks_waiting_for_an_answer(capsys, monkeypatch):
    """setup.cmd may be double-clicked or piped; a blocked prompt looks like a hang."""
    monkeypatch.setattr(setup_cli.sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(setup_cli, "input", lambda prompt: pytest.fail("prompted anyway"),
                        raising=False)
    code, out = run([], capsys)
    assert code == 0


@pytest.mark.parametrize("argv", [["--provider", "gemini"], ["--provider", "ollama"]])
def test_output_survives_a_legacy_windows_console(capsys, argv):
    """cmd.exe often runs a non-UTF-8 code page. Anything we print must be plain
    ASCII or it turns into mojibake on the very first screen a user sees."""
    _, out = run(argv, capsys)
    out.encode("ascii")
