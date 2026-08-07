from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

SETTINGS_FILENAME = "settings.json"


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: Path("data") / "standards.db")
    uploads_dir: Path = field(default_factory=lambda: Path("data") / "uploads")
    # --- AI provider ---
    provider: str = "ollama"  # ollama | gemini
    ollama_host: str = "http://localhost:11434"
    embedding_model: str = "mxbai-embed-large"
    chat_model: str = "qwen2.5:7b"
    gemini_host: str = "https://generativelanguage.googleapis.com"
    gemini_api_key: str = field(default="", repr=False)
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_output_dimensionality: int = 768
    # --- matching ---
    default_engine_mode: str = "auto"  # auto | fast | thorough
    sim_high: float = 0.80
    sim_med: float = 0.68
    sim_floor: float = 0.55
    top_k: int = 5
    evidence_per_standard: int = 3
    # --- ingestion ---
    chunk_max_chars: int = 800
    chunk_overlap: int = 100


def data_dir() -> Path:
    return Path(os.environ.get("SMT_DATA_DIR", "data"))


def settings_path() -> Path:
    return data_dir() / SETTINGS_FILENAME


def load_settings_file() -> dict:
    """Read data/settings.json. Returns {} if absent, unreadable, or not a JSON object.

    utf-8-sig, not utf-8: Notepad is the editor a Windows user reaches for and it
    writes a byte-order mark, which json.loads rejects. Without an explicit
    encoding this also fell back to the locale code page on Windows, where a
    UnicodeDecodeError would escape the handler below and crash startup.
    """
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings_file(values: dict) -> None:
    """Write data/settings.json owner-only (it may hold an API key).

    Created with 0600 from the start so the key is never briefly world-readable.
    Windows ignores POSIX mode bits — there the file's protection comes from
    living inside the user's own profile directory, so don't pretend otherwise
    by calling chmod for an effect it won't have.
    """
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = settings_path()
    payload = json.dumps(values, indent=2, sort_keys=True)
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(payload)
    if os.name != "nt":
        os.chmod(path, 0o600)   # tighten a file created before this change


def _coerce(default, raw):
    if isinstance(default, bool):
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, Path):
        return Path(raw)
    if isinstance(default, int):
        return int(raw)
    if isinstance(default, float):
        return float(raw)
    return str(raw)


_ENV_KEYS = {
    "SMT_PROVIDER": "provider",
    "SMT_OLLAMA_HOST": "ollama_host",
    "SMT_EMBEDDING_MODEL": "embedding_model",
    "SMT_CHAT_MODEL": "chat_model",
    "SMT_GEMINI_HOST": "gemini_host",
    "GEMINI_API_KEY": "gemini_api_key",
    "SMT_GEMINI_API_KEY": "gemini_api_key",  # more specific: wins over bare GEMINI_API_KEY
    "SMT_GEMINI_EMBEDDING_MODEL": "gemini_embedding_model",
    "SMT_GEMINI_CHAT_MODEL": "gemini_chat_model",
    "SMT_GEMINI_DIM": "gemini_output_dimensionality",
    "SMT_ENGINE_MODE": "default_engine_mode",
    "SMT_SIM_HIGH": "sim_high",
    "SMT_SIM_MED": "sim_med",
    "SMT_SIM_FLOOR": "sim_floor",
    "SMT_TOP_K": "top_k",
    "SMT_EVIDENCE_PER_STANDARD": "evidence_per_standard",
    "SMT_CHUNK_MAX_CHARS": "chunk_max_chars",
    "SMT_CHUNK_OVERLAP": "chunk_overlap",
}


def get_settings() -> Settings:
    """Build Settings: dataclass defaults -> data/settings.json -> SMT_* env vars."""
    defaults = {f.name: getattr(Settings(), f.name) for f in fields(Settings)}
    kwargs: dict = {}

    for key, raw in load_settings_file().items():
        if key in defaults:
            try:
                kwargs[key] = _coerce(defaults[key], raw)
            except (TypeError, ValueError):
                continue

    for env_name, attr in _ENV_KEYS.items():
        raw = os.environ.get(env_name)
        if raw:
            try:
                kwargs[attr] = _coerce(defaults[attr], raw)
            except (TypeError, ValueError):
                continue

    directory = os.environ.get("SMT_DATA_DIR")
    if directory:
        kwargs["db_path"] = Path(directory) / "standards.db"
        kwargs["uploads_dir"] = Path(directory) / "uploads"

    return Settings(**kwargs)


def apply_overrides(base: Settings, values: dict) -> Settings:
    """Return a copy of `base` with known, coerced values applied.

    Unknown keys, blank strings, and malformed values are ignored. Used to preview a
    configuration (e.g. an unsaved Settings form) without persisting it.
    """
    defaults = {f.name: getattr(Settings(), f.name) for f in fields(Settings)}
    kwargs: dict = {}
    for key, raw in values.items():
        if key in defaults and raw not in (None, ""):
            try:
                kwargs[key] = _coerce(defaults[key], raw)
            except (TypeError, ValueError):
                continue
    return replace(base, **kwargs)
