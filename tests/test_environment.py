import httpx
import pytest

from app.config import Settings
from app.environment import ReadinessReport, check_readiness
from app.store.db import connect, init_schema
from app.store import dao


def _conn(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    return conn


def _ollama(models):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": m} for m in models]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ready_when_ollama_has_the_model_and_framework_exists(tmp_path):
    conn = _conn(tmp_path)
    dao.insert_framework(conn, name="F")
    conn.commit()
    report = check_readiness(conn, Settings(), http=_ollama(["mxbai-embed-large:latest"]))
    assert isinstance(report, ReadinessReport)
    assert report.provider_ok is True
    assert report.framework_loaded is True
    assert report.ready is True
    assert report.problems == []


def test_missing_embedding_model_is_reported_with_the_pull_command(tmp_path):
    conn = _conn(tmp_path)
    report = check_readiness(conn, Settings(), http=_ollama(["something-else"]))
    assert report.provider_ok is False
    assert any("ollama pull mxbai-embed-large" in p for p in report.problems)


def test_unreachable_ollama_is_reported_not_raised(tmp_path):
    conn = _conn(tmp_path)

    def boom(request):
        raise httpx.ConnectError("refused")

    report = check_readiness(conn, Settings(),
                             http=httpx.Client(transport=httpx.MockTransport(boom)))
    assert report.provider_ok is False
    assert any("Ollama" in p for p in report.problems)
    assert report.ready is False


def test_gemini_provider_only_needs_a_key(tmp_path):
    conn = _conn(tmp_path)
    dao.insert_framework(conn, name="F")
    conn.commit()
    ok = check_readiness(conn, Settings(provider="gemini", gemini_api_key="k"), http=None)
    assert ok.provider_ok is True and ok.ready is True

    missing = check_readiness(conn, Settings(provider="gemini"), http=None)
    assert missing.provider_ok is False
    assert any("API key" in p for p in missing.problems)


def test_missing_framework_is_reported(tmp_path):
    conn = _conn(tmp_path)
    report = check_readiness(conn, Settings(provider="gemini", gemini_api_key="k"), http=None)
    assert report.framework_loaded is False
    assert report.ready is False
