"""Start StandardsMap and keep it running.

This is everything the old bash `run` loop did, in Python so that Windows gets
identical behaviour instead of a second script that drifts. `./run` and `run.cmd`
only locate uv and hand over to `main()` here.

The restart loop is what makes "Update now" in the browser work: the app writes a
.restart marker and exits, and we bring the new version straight back up.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import httpx

from app import platform_util as pu
from app.platform_util import use_utf8_console

REPO_ROOT = Path(__file__).resolve().parent.parent
RESTART_SENTINEL = REPO_ROOT / ".restart"
DEFAULT_PORT = 8000
OLLAMA_HOST = "http://localhost:11434"

# Defined even off Windows so the Windows branch stays testable from any machine.
# Note this must NOT be OR-ed with CREATE_NO_WINDOW: Windows treats the console
# creation flags as mutually exclusive and CreateProcess fails outright.
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)


def server_command(port: int) -> list[str]:
    """Run uvicorn with the interpreter we are already in — that is the project's
    virtualenv, so no PATH lookup and no 'python' vs 'py' difference on Windows."""
    return [sys.executable, "-m", "uvicorn", "app.main:app",
            "--host", "127.0.0.1", "--port", str(port)]


def _detached_kwargs() -> dict:
    """Spawn something that outlives us, without popping up a console window."""
    if pu.IS_WINDOWS:
        return {"creationflags": DETACHED_PROCESS}
    return {"start_new_session": True}


def ollama_is_up(host: str = OLLAMA_HOST, *, timeout: float = 2.0) -> bool:
    try:
        return httpx.get(f"{host.rstrip('/')}/api/tags", timeout=timeout).is_success
    except httpx.HTTPError:
        return False


def start_ollama() -> bool:
    """Launch `ollama serve` in the background. False if it isn't installed.

    On Windows the installer usually registers Ollama to run at login, so this is
    normally a no-op there — but it costs nothing and covers a manual install.
    """
    if not shutil.which("ollama"):
        return False
    try:
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **_detached_kwargs())
    except OSError:
        return False
    return True


def wait_for(predicate, *, timeout: float = 15.0, interval: float = 0.5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def _open_browser_when_ready(port: int) -> None:
    url = f"http://localhost:{port}"

    def watch() -> None:
        def healthy() -> bool:
            try:
                return httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0).is_success
            except httpx.HTTPError:
                return False

        if wait_for(healthy, timeout=40.0, interval=0.5):
            try:
                webbrowser.open(url)
            except Exception:          # a headless box has no browser; not fatal
                pass

    threading.Thread(target=watch, daemon=True).start()


def _exit_status(returncode: int) -> int:
    """Turn a subprocess return code into something a shell can report.

    POSIX reports a killed child as a negative signal number, and Python's
    SystemExit truncates that to a byte — SIGTERM surfaced as a baffling 241.
    128+signal is the convention every shell already understands.
    """
    return 128 + abs(returncode) if returncode < 0 else returncode


def serve_loop(*, port: int = DEFAULT_PORT, sentinel: Path = RESTART_SENTINEL,
               open_browser: bool = True, runner=subprocess.run,
               restart_delay: float = 1.0) -> int:
    """Run the server, restarting it for as long as it asks to be restarted."""
    if open_browser:
        _open_browser_when_ready(port)

    while True:
        # Clear first: a crash mid-update can strand the marker, and a stale one
        # would otherwise send us round the loop forever.
        sentinel.unlink(missing_ok=True)
        try:
            result = runner(server_command(port))
        except KeyboardInterrupt:
            return 0

        if not sentinel.exists():
            return _exit_status(getattr(result, "returncode", 0) or 0)

        sentinel.unlink(missing_ok=True)
        print("\nRestarting with the updated version...", flush=True)
        if restart_delay:
            time.sleep(restart_delay)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run", description="Start StandardsMap.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true",
                        help="don't open a browser window")
    args = parser.parse_args(argv)

    use_utf8_console()

    if shutil.which("ollama") and not ollama_is_up():
        print("Starting Ollama...", flush=True)
        if start_ollama():
            wait_for(ollama_is_up, timeout=15.0)

    # flush: redirected output is block-buffered, and the URL is the one thing the
    # user needs to see before uvicorn's own logging starts scrolling past.
    print(f"StandardsMap -> http://localhost:{args.port}", flush=True)
    print("(press Ctrl-C to stop)", flush=True)
    return serve_loop(port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
