from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: Path("data") / "standards.db")
    uploads_dir: Path = field(default_factory=lambda: Path("data") / "uploads")
    ollama_host: str = "http://localhost:11434"
    embedding_model: str = "mxbai-embed-large"
    chat_model: str = "qwen2.5:7b"
    default_engine_mode: str = "auto"  # auto | fast | thorough
    sim_high: float = 0.80
    sim_med: float = 0.68
    sim_floor: float = 0.55
    top_k: int = 5
    chunk_max_chars: int = 800
    chunk_overlap: int = 100
    evidence_per_standard: int = 3


def get_settings() -> Settings:
    """Build Settings, applying SMT_* environment overrides (read at call time)."""
    kwargs: dict = {}
    data_dir = os.environ.get("SMT_DATA_DIR")
    if data_dir:
        kwargs["db_path"] = Path(data_dir) / "standards.db"
        kwargs["uploads_dir"] = Path(data_dir) / "uploads"
    if v := os.environ.get("SMT_OLLAMA_HOST"):
        kwargs["ollama_host"] = v
    if v := os.environ.get("SMT_EMBEDDING_MODEL"):
        kwargs["embedding_model"] = v
    if v := os.environ.get("SMT_CHAT_MODEL"):
        kwargs["chat_model"] = v
    if v := os.environ.get("SMT_ENGINE_MODE"):
        kwargs["default_engine_mode"] = v
    if v := os.environ.get("SMT_SIM_HIGH"):
        kwargs["sim_high"] = float(v)
    if v := os.environ.get("SMT_SIM_MED"):
        kwargs["sim_med"] = float(v)
    if v := os.environ.get("SMT_SIM_FLOOR"):
        kwargs["sim_floor"] = float(v)
    if v := os.environ.get("SMT_TOP_K"):
        kwargs["top_k"] = int(v)
    if v := os.environ.get("SMT_CHUNK_MAX_CHARS"):
        kwargs["chunk_max_chars"] = int(v)
    if v := os.environ.get("SMT_CHUNK_OVERLAP"):
        kwargs["chunk_overlap"] = int(v)
    if v := os.environ.get("SMT_EVIDENCE_PER_STANDARD"):
        kwargs["evidence_per_standard"] = int(v)
    return Settings(**kwargs)
