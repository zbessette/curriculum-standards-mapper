import httpx
import pytest

from app.corpus.fetch import DownloadError, download_source, parse_downloaded
from app.corpus.catalog import find_source


def test_downloads_to_a_file(tmp_path):
    def handler(request):
        assert "standards-skills.docx" in str(request.url)
        return httpx.Response(200, content=b"PK-fake-docx")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    path = download_source(find_source("plumbing"), tmp_path, client=client)
    assert path.exists() and path.read_bytes() == b"PK-fake-docx"
    assert path.suffix == ".docx"


def test_http_error_is_reported_readably(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(404, text="nope")))
    with pytest.raises(DownloadError, match="couldn't be downloaded"):
        download_source(find_source("plumbing"), tmp_path, client=client)


def test_network_failure_is_reported_readably(tmp_path):
    def boom(request):
        raise httpx.ConnectError("offline")

    client = httpx.Client(transport=httpx.MockTransport(boom))
    with pytest.raises(DownloadError, match="internet"):
        download_source(find_source("plumbing"), tmp_path, client=client)


def test_parse_downloaded_dispatches_on_kind(tmp_path, monkeypatch):
    calls = {}
    monkeypatch.setattr("app.corpus.fetch.parse_docx", lambda p: calls.setdefault("docx", p) or [])
    monkeypatch.setattr("app.corpus.fetch.parse_academic_pdf", lambda p: calls.setdefault("pdf", p) or [])
    parse_downloaded(find_source("plumbing"), tmp_path / "a.docx")
    parse_downloaded(find_source("dlcs"), tmp_path / "b.pdf")
    assert "docx" in calls and "pdf" in calls
