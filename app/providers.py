from __future__ import annotations

import sqlite3

from app.config import Settings
from app.embed.client import EmbeddingClient, OllamaEmbeddingClient
from app.embed.gemini import GeminiEmbeddingClient
from app.llm.client import ChatClient, OllamaChatClient
from app.llm.gemini import GeminiChatClient
from app.store import dao

_SIGNATURE_KEY = "embedding_signature"


class EmbeddingMismatch(RuntimeError):
    """Stored vectors came from a different embedding model than the current one."""

    def __init__(self, stored: str, requested: str) -> None:
        super().__init__(
            f"This database was built with embedding model '{stored}', but the current "
            f"provider is '{requested}'. Vectors from different models are not "
            f"comparable. Either switch back to '{stored}' in Settings, or start a "
            f"fresh data directory and re-import the framework and curricula."
        )
        self.stored = stored
        self.requested = requested


def make_embedding_client(settings: Settings) -> EmbeddingClient:
    if settings.provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("Gemini selected but no API key is set (Settings -> API key).")
        return GeminiEmbeddingClient(
            model=settings.gemini_embedding_model, api_key=settings.gemini_api_key,
            host=settings.gemini_host,
            output_dimensionality=settings.gemini_output_dimensionality,
        )
    return OllamaEmbeddingClient(model=settings.embedding_model, host=settings.ollama_host)


def make_chat_client(settings: Settings) -> ChatClient:
    if settings.provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError("Gemini selected but no API key is set (Settings -> API key).")
        return GeminiChatClient(
            model=settings.gemini_chat_model, api_key=settings.gemini_api_key,
            host=settings.gemini_host,
        )
    return OllamaChatClient(model=settings.chat_model, host=settings.ollama_host)


def embedding_signature(settings: Settings) -> str:
    """Identifies the vector space of stored embeddings.

    The Gemini branch includes output dimensionality because it changes the vector
    length. The Ollama branch does not: the model alone determines the dimension.
    """
    if settings.provider == "gemini":
        return (f"gemini:{settings.gemini_embedding_model}"
                f":{settings.gemini_output_dimensionality}")
    return f"ollama:{settings.embedding_model}"


def _has_embeddings(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT EXISTS(SELECT 1 FROM standards WHERE embedding IS NOT NULL) "
        "OR EXISTS(SELECT 1 FROM chunks WHERE embedding IS NOT NULL)"
    ).fetchone()
    return bool(row[0])


def ensure_embedding_compatible(conn: sqlite3.Connection, settings: Settings) -> None:
    """Raise EmbeddingMismatch if stored vectors came from a different model.

    A database with no embeddings yet is always compatible — the signature is simply
    re-stamped. Note: a database populated before this guard existed has no recorded
    signature, so its first run after upgrading is necessarily unguarded.
    """
    stored = dao.get_meta(conn, _SIGNATURE_KEY)
    requested = embedding_signature(settings)
    if stored is not None and stored != requested and _has_embeddings(conn):
        raise EmbeddingMismatch(stored, requested)


def record_embedding_signature(conn: sqlite3.Connection, settings: Settings) -> None:
    dao.set_meta(conn, _SIGNATURE_KEY, embedding_signature(settings))
