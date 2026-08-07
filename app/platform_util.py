"""The handful of things that genuinely differ between Windows and macOS/Linux.

Keeping them here means the rest of the app never has to branch on the operating
system, and means the Windows behaviour can be tested from any machine by
patching IS_WINDOWS. Every function reads the module global at call time for
exactly that reason — don't inline it into a default argument.
"""
from __future__ import annotations

import os
import sys
from pathlib import PureWindowsPath

IS_WINDOWS = os.name == "nt"

# Names Windows reserves for hardware devices. Opening "CON.pdf" talks to the
# console instead of creating a file, whatever directory you are in.
_RESERVED = {"CON", "PRN", "AUX", "NUL",
             *(f"COM{n}" for n in range(1, 10)),
             *(f"LPT{n}" for n in range(1, 10))}
_ILLEGAL = '<>:"|?*'


def start_command() -> str:
    return "run.cmd" if IS_WINDOWS else "./run"


def setup_command() -> str:
    return "setup.cmd" if IS_WINDOWS else "./setup"


def update_command() -> str:
    return "update.cmd" if IS_WINDOWS else "./update"


def uv_install_hint() -> str:
    if IS_WINDOWS:
        return ('powershell -ExecutionPolicy ByPass -c '
                '"irm https://astral.sh/uv/install.ps1 | iex"')
    return "curl -LsSf https://astral.sh/uv/install.sh | sh"


def ollama_install_hint() -> str:
    if IS_WINDOWS:
        return "Download OllamaSetup.exe from https://ollama.com/download/windows"
    return "Install it from https://ollama.com/download"


def use_utf8_console() -> None:
    """Stop a legacy Windows code page from crashing us on a non-ASCII character.

    Framework and course names contain em dashes and curly quotes. When output is
    redirected to a file on Windows, Python encodes with the locale code page and
    raises UnicodeEncodeError. Replacing the character is always better than
    taking down the launcher over a dash.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):     # already detached, or not a real stream
            pass


def safe_filename(filename: str, *, fallback: str = "upload") -> str:
    """Reduce an uploaded filename to a leaf name that is safe to write anywhere.

    PureWindowsPath understands both separators, so a Windows-style path is
    stripped even when this code runs on macOS — which plain Path does not do,
    because a backslash is a legal character in a POSIX filename.
    """
    name = PureWindowsPath(filename.strip()).name
    name = "".join("_" if ch in _ILLEGAL or ord(ch) < 32 else ch for ch in name)
    # Windows silently discards these, so two uploads could collide invisibly.
    name = name.rstrip(". ")
    if not name or name in (".", ".."):
        return fallback
    if name.split(".")[0].upper() in _RESERVED:
        return f"_{name}"             # keep the suffix; the type check needs it
    return name
