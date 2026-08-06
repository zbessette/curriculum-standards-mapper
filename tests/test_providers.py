import pytest

from app.config import Settings
from app.store.db import connect, init_schema
from app.store import dao
from app.embed.client import OllamaEmbeddingClient
from app.embed.gemini import GeminiEmbeddingClient
from app.llm.client import OllamaChatClient
from app.llm.gemini import GeminiChatClient
from app.providers import (
    EmbeddingMismatch, embedding_signature, ensure_embedding_compatible,
    make_chat_client, make_embedding_client, record_embedding_signature,
)


def test_factory_returns_ollama_by_default():
    s = Settings()
    assert isinstance(make_embedding_client(s), OllamaEmbeddingClient)
    assert isinstance(make_chat_client(s), OllamaChatClient)


def test_factory_returns_gemini_when_selected():
    s = Settings(provider="gemini", gemini_api_key="k")
    assert isinstance(make_embedding_client(s), GeminiEmbeddingClient)
    assert isinstance(make_chat_client(s), GeminiChatClient)


def test_gemini_without_key_is_rejected_early():
    with pytest.raises(ValueError, match="API key"):
        make_embedding_client(Settings(provider="gemini", gemini_api_key=""))


def test_signature_tracks_provider_and_model():
    assert embedding_signature(Settings()) == "ollama:mxbai-embed-large"
    assert embedding_signature(Settings(provider="gemini")) == "gemini:gemini-embedding-001:768"


def test_signature_changes_with_gemini_dimensionality():
    a = Settings(provider="gemini", gemini_output_dimensionality=768)
    b = Settings(provider="gemini", gemini_output_dimensionality=1536)
    assert embedding_signature(a) != embedding_signature(b)


def test_compatibility_guard(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    local = Settings()
    gemini = Settings(provider="gemini", gemini_api_key="k")

    ensure_embedding_compatible(conn, local)
    record_embedding_signature(conn, local)
    # An un-embedded DB is always compatible (see test_empty_database_allows_provider_switch);
    # the guard only has something to protect once real vectors are stored.
    fid = dao.insert_framework(conn, name="F")
    dao.insert_standard(conn, framework_id=fid, code="1.1", text="s", level=1,
                        embedding=[0.1] * 4)
    conn.commit()
    ensure_embedding_compatible(conn, local)

    with pytest.raises(EmbeddingMismatch) as err:
        ensure_embedding_compatible(conn, gemini)
    assert "mxbai-embed-large" in str(err.value)
    assert "gemini" in str(err.value)


def test_empty_database_allows_provider_switch(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    record_embedding_signature(conn, Settings())
    conn.commit()
    # No embeddings stored yet -> switching is harmless, must not raise.
    ensure_embedding_compatible(conn, Settings(provider="gemini", gemini_api_key="k"))


def test_guard_trips_once_embeddings_exist(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    dao.insert_standard(conn, framework_id=fid, code="1.1", text="s", level=1,
                        embedding=[0.1] * 4)
    record_embedding_signature(conn, Settings())
    conn.commit()
    with pytest.raises(EmbeddingMismatch):
        ensure_embedding_compatible(conn, Settings(provider="gemini", gemini_api_key="k"))


def test_meta_dao_roundtrip(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    assert dao.get_meta(conn, "k") is None
    dao.set_meta(conn, "k", "v1")
    dao.set_meta(conn, "k", "v2")
    conn.commit()
    assert dao.get_meta(conn, "k") == "v2"
