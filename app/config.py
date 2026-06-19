from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(os.environ.get("SMT_DATA_DIR", "data"))


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: DATA_DIR / "standards.db")
    uploads_dir: Path = field(default_factory=lambda: DATA_DIR / "uploads")
    ollama_host: str = "http://localhost:11434"
    embedding_model: str = "mxbai-embed-large"
    chat_model: str = "qwen2.5:7b"
    default_engine_mode: str = "auto"  # auto | fast | thorough
    sim_high: float = 0.80
    sim_med: float = 0.68
    sim_floor: float = 0.55
    top_k: int = 5


def get_settings() -> Settings:
    """Build Settings, applying SMT_* environment overrides."""
    return Settings(
        ollama_host=os.environ.get("SMT_OLLAMA_HOST", "http://localhost:11434"),
        embedding_model=os.environ.get("SMT_EMBEDDING_MODEL", "mxbai-embed-large"),
        chat_model=os.environ.get("SMT_CHAT_MODEL", "qwen2.5:7b"),
        default_engine_mode=os.environ.get("SMT_ENGINE_MODE", "auto"),
        sim_high=float(os.environ.get("SMT_SIM_HIGH", "0.80")),
        sim_med=float(os.environ.get("SMT_SIM_MED", "0.68")),
        sim_floor=float(os.environ.get("SMT_SIM_FLOOR", "0.55")),
        top_k=int(os.environ.get("SMT_TOP_K", "5")),
    )
