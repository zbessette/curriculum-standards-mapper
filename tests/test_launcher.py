"""The launcher replaces the bash `run` loop, so its two jobs — surviving an
in-app update and never leaving a stray sentinel behind — are pinned here."""
import subprocess
import sys

import pytest

from app import launcher


class FakeCompleted:
    def __init__(self, returncode=0):
        self.returncode = returncode


def test_server_command_uses_this_interpreter_not_a_global_python():
    cmd = launcher.server_command(port=8123)
    assert cmd[0] == sys.executable
    assert cmd[1:3] == ["-m", "uvicorn"]
    assert "app.main:app" in cmd
    assert "8123" in cmd
    # Bound to loopback: this is a personal tool, not something to expose on a LAN.
    assert "127.0.0.1" in cmd


def test_serve_loop_runs_once_when_nothing_asks_for_a_restart(tmp_path):
    sentinel = tmp_path / ".restart"
    calls = []
    code = launcher.serve_loop(port=8000, sentinel=sentinel, open_browser=False,
                               runner=lambda cmd: calls.append(cmd) or FakeCompleted())
    assert code == 0
    assert len(calls) == 1


def test_serve_loop_restarts_when_the_app_leaves_a_sentinel(tmp_path):
    """This is what makes 'Update now' in the browser work with no terminal steps."""
    sentinel = tmp_path / ".restart"
    calls = []

    def runner(cmd):
        calls.append(cmd)
        if len(calls) == 1:          # first server exits asking to be restarted
            sentinel.write_text("restart\n")
        return FakeCompleted()

    code = launcher.serve_loop(port=8000, sentinel=sentinel, open_browser=False,
                               runner=runner, restart_delay=0)
    assert code == 0
    assert len(calls) == 2
    assert not sentinel.exists(), "a leftover sentinel would restart-loop forever"


def test_serve_loop_clears_a_stale_sentinel_before_starting(tmp_path):
    """A crash mid-update can leave the marker behind; it must not cause a restart."""
    sentinel = tmp_path / ".restart"
    sentinel.write_text("restart\n")
    calls = []
    launcher.serve_loop(port=8000, sentinel=sentinel, open_browser=False,
                        runner=lambda cmd: calls.append(cmd) or FakeCompleted())
    assert len(calls) == 1


def test_ctrl_c_stops_cleanly_rather_than_raising(tmp_path):
    def runner(cmd):
        raise KeyboardInterrupt

    code = launcher.serve_loop(port=8000, sentinel=tmp_path / ".restart",
                               open_browser=False, runner=runner)
    assert code == 0


def test_a_failing_server_reports_its_exit_code(tmp_path):
    code = launcher.serve_loop(port=8000, sentinel=tmp_path / ".restart",
                               open_browser=False,
                               runner=lambda cmd: FakeCompleted(returncode=3))
    assert code == 3


def test_a_server_killed_by_a_signal_reports_a_status_a_shell_understands(tmp_path):
    """POSIX reports a killed child as -N; SystemExit truncates that to a byte, so
    a plain SIGTERM used to surface as an inexplicable exit code 241."""
    code = launcher.serve_loop(port=8000, sentinel=tmp_path / ".restart",
                               open_browser=False,
                               runner=lambda cmd: FakeCompleted(returncode=-15))
    assert code == 143          # 128 + SIGTERM


class TestDetachedProcess:
    """Ollama must outlive the launcher, and must not flash a console window on
    Windows. The flags differ per OS, so check each branch explicitly."""

    def test_posix_uses_a_new_session(self, monkeypatch):
        monkeypatch.setattr(launcher.pu, "IS_WINDOWS", False)
        kwargs = launcher._detached_kwargs()
        assert kwargs == {"start_new_session": True}

    def test_windows_detaches_without_combining_console_flags(self, monkeypatch):
        """CREATE_NO_WINDOW, CREATE_NEW_CONSOLE and DETACHED_PROCESS are mutually
        exclusive — OR-ing them makes CreateProcess fail with 'invalid parameter'."""
        monkeypatch.setattr(launcher.pu, "IS_WINDOWS", True)
        kwargs = launcher._detached_kwargs()
        assert "start_new_session" not in kwargs
        assert kwargs["creationflags"] == launcher.DETACHED_PROCESS != 0


def test_start_ollama_is_a_no_op_when_it_is_not_installed(monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    monkeypatch.setattr(launcher.subprocess, "Popen",
                        lambda *a, **k: pytest.fail("should not spawn anything"))
    assert launcher.start_ollama() is False


def test_start_ollama_spawns_it_detached_when_present(monkeypatch):
    seen = {}
    monkeypatch.setattr(launcher.shutil, "which", lambda name: "/usr/local/bin/ollama")

    def fake_popen(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(launcher.subprocess, "Popen", fake_popen)
    assert launcher.start_ollama() is True
    assert seen["cmd"][1] == "serve"
    assert seen["kwargs"]["stdout"] is subprocess.DEVNULL


def test_start_ollama_survives_a_refused_spawn(monkeypatch):
    """A half-installed Ollama shouldn't stop the app from starting."""
    monkeypatch.setattr(launcher.shutil, "which", lambda name: "ollama")

    def boom(cmd, **kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr(launcher.subprocess, "Popen", boom)
    assert launcher.start_ollama() is False
