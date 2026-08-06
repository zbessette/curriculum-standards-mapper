import inspect

from app.corpus import import_dese
from app.ingest import ingest_cli
from app.match import match_cli


def test_entrypoints_use_the_provider_factory():
    for module in (import_dese, ingest_cli, match_cli):
        source = inspect.getsource(module)
        assert "make_embedding_client" in source or "make_chat_client" in source, module
        assert "OllamaEmbeddingClient(" not in source, module
        assert "OllamaChatClient(" not in source, module


def test_import_and_ingest_guard_embedding_compatibility():
    for module in (import_dese, ingest_cli):
        source = inspect.getsource(module)
        assert "ensure_embedding_compatible" in source, module
        assert "record_embedding_signature" in source, module
