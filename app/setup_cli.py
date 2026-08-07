"""One-time setup, shared by ./setup and setup.cmd.

Safety rule inherited from the shell version: this never downloads and executes
an installer on the user's behalf. Anything that needs installing is printed as
an exact command for them to run themselves.

Output is deliberately plain ASCII — cmd.exe frequently runs a non-UTF-8 code
page, and mojibake on the very first screen is a bad first impression.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time

from app import platform_util as pu
from app.environment import ollama_models
from app.launcher import OLLAMA_HOST, start_ollama
from app.platform_util import use_utf8_console

EMBEDDING_MODEL = "mxbai-embed-large"
CHAT_MODEL = "qwen2.5:7b"


def _say(heading: str) -> None:
    print(f"\n{heading}")


def _ok(message: str) -> None:
    print(f"  [ok] {message}")


def _warn(message: str) -> None:
    print(f"  [!]  {message}")


def pull_model(model: str) -> bool:
    """Download a model, showing Ollama's own progress output."""
    try:
        return subprocess.run(["ollama", "pull", model]).returncode == 0
    except OSError:
        return False


def _has_model(models: list[str], wanted: str) -> bool:
    # Ollama reports "name:tag"; a bare name in settings should still match.
    return any(m == wanted or m.split(":")[0] == wanted for m in models)


def ensure_ollama(*, host: str = OLLAMA_HOST) -> bool:
    """Get this machine to the point where local matching works. False if not."""
    if not shutil.which("ollama"):
        _warn("Ollama is not installed.")
        print(f"       {pu.ollama_install_hint()}")
        print(f"       Then run {pu.setup_command()} again.")
        print(f"       Or run {pu.setup_command()} and choose [2] to use Google"
              " Gemini instead (nothing to install).")
        return False
    _ok("Ollama is installed")

    models = ollama_models(host)
    if models is None:
        print("  -    Ollama isn't answering yet - starting it in the background")
        start_ollama()
        for _ in range(30):
            models = ollama_models(host)
            if models is not None:
                break
            time.sleep(1)

    if models is None:
        _warn("Ollama is installed but wouldn't start.")
        print("       Open it once from the Start menu / Applications, then run"
              f" {pu.setup_command()} again.")
        return False

    if _has_model(models, EMBEDDING_MODEL):
        _ok("embedding model is present")
    else:
        _say(f"Downloading the embedding model (~700MB, one time)")
        if not pull_model(EMBEDDING_MODEL):
            _warn(f"Download failed - run this yourself: ollama pull {EMBEDDING_MODEL}")
            return False
        _ok("embedding model downloaded")

    print(f"  Optional: for AI-verified matching, also run: ollama pull {CHAT_MODEL}")
    return True


def _choose_provider() -> str:
    print("  StandardsMap can use either:")
    print("    [1] Local models via Ollama - private, offline, free (downloads ~700MB)")
    print("    [2] Google Gemini API       - no downloads, needs an API key")
    try:
        answer = input("  Choose 1 or 2 [1]: ").strip()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    return "gemini" if answer == "2" else "ollama"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="setup", description="Set up StandardsMap.")
    parser.add_argument("--provider", choices=["ollama", "gemini"],
                        help="skip the question and set this up")
    args = parser.parse_args(argv)

    use_utf8_console()
    _say("StandardsMap setup")

    provider = args.provider
    if provider is None:
        # A double-clicked setup.cmd or a piped run has no one to answer; hanging
        # on a prompt would look like a crash.
        provider = _choose_provider() if sys.stdin.isatty() else "ollama"

    if provider == "gemini":
        _say("Google Gemini selected")
        _ok("nothing to install")
        print("       Get a key at https://aistudio.google.com/apikey")
        print("       Then start the app and paste it on the Settings page.")
        ready = True
    else:
        _say("Local AI provider")
        ready = ensure_ollama()

    if ready:
        _say("Setup complete")
    else:
        _say("Setup finished - one thing above still needs your attention")
        print("  The app will also tell you what's missing once it's running.")

    print(f"  Start the app with:   {pu.start_command()}")
    print("  Then open:            http://localhost:8000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
