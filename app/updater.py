"""Self-update support.

The app is distributed as a git checkout, so "update" means: fetch the remote,
see whether it is ahead, and if the user asks, fast-forward and reinstall
dependencies. Everything here is defensive — a missing git, missing remote, or
absent network must produce a readable message, never a traceback.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RESTART_SENTINEL = REPO_ROOT / ".restart"


@dataclass
class UpdateStatus:
    is_git_checkout: bool = False
    has_remote: bool = False
    current: str = ""
    current_date: str = ""
    behind: int = 0
    dirty: bool = False
    error: str | None = None

    @property
    def available(self) -> bool:
        return self.behind > 0

    @property
    def can_update(self) -> bool:
        """Safe to fast-forward: an update exists and no local edits are at risk."""
        return self.available and not self.dirty


def _git(*args: str, cwd: Path | None = None, timeout: int = 60) -> tuple[int, str]:
    """Run a git command. Returns (returncode, combined output)."""
    try:
        proc = subprocess.run(
            ["git", *args], cwd=str(cwd or REPO_ROOT),
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return 127, "git is not installed"
    except subprocess.TimeoutExpired:
        return 124, "git timed out — check your network connection"
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def check_for_update(*, fetch: bool = True, cwd: Path | None = None) -> UpdateStatus:
    """Compare this checkout against its remote. Never raises."""
    status = UpdateStatus()

    code, _ = _git("rev-parse", "--git-dir", cwd=cwd)
    if code != 0:
        status.error = (
            "This copy wasn't installed with git, so it can't update itself. "
            "Download the latest version manually."
        )
        return status
    status.is_git_checkout = True

    code, out = _git("rev-parse", "--short", "HEAD", cwd=cwd)
    status.current = out if code == 0 else "unknown"
    code, out = _git("log", "-1", "--format=%cd", "--date=short", cwd=cwd)
    status.current_date = out if code == 0 else ""

    code, out = _git("status", "--porcelain", cwd=cwd)
    status.dirty = bool(code == 0 and out.strip())

    code, out = _git("remote", cwd=cwd)
    if code != 0 or not out.strip():
        status.error = "No update source is configured for this copy."
        return status
    status.has_remote = True

    if fetch:
        code, out = _git("fetch", "--quiet", cwd=cwd)
        if code != 0:
            status.error = f"Couldn't reach the update server. {out}".strip()
            return status

    # How many commits the tracked upstream is ahead of us.
    code, out = _git("rev-list", "--count", "HEAD..@{upstream}", cwd=cwd)
    if code != 0:
        status.error = "This branch isn't tracking a remote branch."
        return status
    try:
        status.behind = int(out.strip() or 0)
    except ValueError:
        status.behind = 0
    return status


def apply_update(*, cwd: Path | None = None, sync: bool = True) -> str:
    """Fast-forward to the latest version and reinstall dependencies.

    Returns a human-readable summary. Raises RuntimeError with a readable
    message if anything fails, so the caller can show it verbatim.
    """
    status = check_for_update(fetch=True, cwd=cwd)
    if status.error:
        raise RuntimeError(status.error)
    if status.dirty:
        raise RuntimeError(
            "This copy has local changes, so updating could overwrite them. "
            "Commit or discard them first."
        )
    if not status.available:
        return "Already up to date."

    code, out = _git("merge", "--ff-only", "@{upstream}", cwd=cwd)
    if code != 0:
        raise RuntimeError(f"Update failed: {out}")

    summary = f"Updated {status.behind} version(s)."
    if sync:
        try:
            proc = subprocess.run(
                ["uv", "sync", "--quiet"], cwd=str(cwd or REPO_ROOT),
                capture_output=True, text=True, timeout=600,
            )
            if proc.returncode != 0:
                summary += " Dependencies may need updating — run ./setup."
        except (FileNotFoundError, subprocess.TimeoutExpired):
            summary += " Dependencies may need updating — run ./setup."

    code, out = _git("rev-parse", "--short", "HEAD", cwd=cwd)
    if code == 0:
        summary += f" Now at {out}."
    return summary


def request_restart() -> None:
    """Leave a marker the ./run loop watches for, then the process can exit."""
    RESTART_SENTINEL.write_text("restart\n")
