"""The launcher scripts run on a user's machine — a syntax error would be a
first-impression failure, so pin them in CI rather than relying on manual checks.

The Windows ones can't be executed here, so they're checked structurally instead:
every branch reachable, every label defined, and none of the cmd.exe parsing
traps that fail silently rather than loudly.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHELL_SCRIPTS = ["setup", "run", "update"]
BATCH_SCRIPTS = ["setup.cmd", "run.cmd", "update.cmd"]

needs_bash = pytest.mark.skipif(shutil.which("bash") is None,
                                reason="bash isn't available on this platform")


@pytest.mark.parametrize("name", SHELL_SCRIPTS)
@needs_bash
def test_shell_script_parses(name):
    path = ROOT / name
    assert path.exists(), f"{name} is missing"
    result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    assert result.returncode == 0, f"{name} has a syntax error: {result.stderr}"


@pytest.mark.parametrize("name", SHELL_SCRIPTS)
@pytest.mark.skipif(os.name == "nt", reason="Windows has no executable bit")
def test_shell_script_is_executable(name):
    assert (ROOT / name).stat().st_mode & 0o111, f"{name} is not executable"


@pytest.mark.parametrize("name", SHELL_SCRIPTS + BATCH_SCRIPTS)
def test_script_never_pipes_a_downloaded_installer_into_a_shell(name):
    """It may PRINT such a command, but must never execute one. On Windows the
    dangerous shape is `irm <url> | iex` rather than `curl <url> | sh`."""
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        lowered = stripped.lower()
        fetches = any(word in lowered for word in ("curl", "irm", "invoke-webrequest",
                                                   "wget", "iwr"))
        pipes_to_shell = "|" in stripped and any(
            sh in lowered for sh in (" sh", "bash", "iex", "invoke-expression")
        )
        if fetches and pipes_to_shell:
            assert lowered.startswith(("echo", "rem", "#")), \
                f"{name} executes a downloaded installer: {stripped}"


@pytest.mark.parametrize("name", BATCH_SCRIPTS)
class TestBatchScripts:
    """cmd.exe fails these quietly — a mistyped label just runs off the end of the
    file, and an unescaped pipe truncates the line — so check them statically."""

    def test_it_has_crlf_line_endings(self, name):
        """A LF-only batch file mis-parses labels on some Windows versions.
        .gitattributes enforces this on checkout; this catches it at the source."""
        raw = (ROOT / name).read_bytes()
        assert b"\n" in raw
        assert raw.count(b"\r\n") == raw.count(b"\n"), f"{name} has bare LF line endings"

    def test_it_runs_from_its_own_directory(self, name):
        """Double-clicking a .cmd starts in C:\\Windows\\System32 on some setups,
        so a relative 'data' path would be created in the wrong place."""
        assert 'cd /d "%~dp0"' in (ROOT / name).read_text(encoding="utf-8")

    def test_every_goto_target_exists(self, name):
        text = (ROOT / name).read_text(encoding="utf-8")
        labels = set(re.findall(r"^:(\w+)", text, re.MULTILINE))
        targets = set(re.findall(r"^\s*(?:if errorlevel \d+ )?goto (\w+)",
                                 text, re.MULTILINE | re.IGNORECASE))
        assert targets <= labels, f"{name} jumps to undefined label(s): {targets - labels}"

    def test_it_never_uses_a_parenthesised_if_block(self, name):
        """cmd.exe parses a whole ( ... ) block at once; a quote or bracket in an
        echo inside one breaks the script in ways that don't show up until run."""
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            stripped = line.strip().lower()
            if stripped.startswith("if ") and stripped.endswith("("):
                pytest.fail(f"{name} uses a parenthesised if-block: {line.strip()}")

    def test_it_pauses_before_exiting_on_failure(self, name):
        """Double-clicked, the window closes instantly — an error nobody reads."""
        text = (ROOT / name).read_text(encoding="utf-8")
        for block in text.split("\n:")[1:]:
            label = block.split("\n", 1)[0].strip()
            if "exit /b 1" in block:
                assert "pause" in block, \
                    f"{name}:{label} exits with an error without pausing"


def test_both_families_launch_the_same_python_entrypoints():
    """The whole point of the thin scripts: identical behaviour on either OS."""
    for shell, batch, module in [("setup", "setup.cmd", "app.setup_cli"),
                                 ("run", "run.cmd", "app.launcher"),
                                 ("update", "update.cmd", "app.update_cli")]:
        assert f"-m {module}" in (ROOT / shell).read_text(encoding="utf-8")
        assert f"-m {module}" in (ROOT / batch).read_text(encoding="utf-8")
