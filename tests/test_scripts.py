"""The launcher scripts run on a user's machine — a syntax error would be a
first-impression failure, so pin them in CI rather than relying on manual checks."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("name", ["setup", "run"])
def test_script_parses_and_is_executable(name):
    path = ROOT / name
    assert path.exists(), f"{name} is missing"
    assert path.stat().st_mode & 0o111, f"{name} is not executable"
    result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    assert result.returncode == 0, f"{name} has a syntax error: {result.stderr}"


def test_setup_never_pipes_a_downloaded_installer_into_a_shell():
    """It may PRINT such a command, but must never execute one."""
    for line in (ROOT / "setup").read_text().splitlines():
        stripped = line.strip()
        if "curl" in stripped and "|" in stripped and ("sh" in stripped or "bash" in stripped):
            assert stripped.startswith("echo"), f"executable curl-pipe found: {stripped}"
