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


def test_html_maintenance_page_is_rejected_not_parsed(tmp_path):
    """Publishers can answer 200 with an HTML notice; that must not reach the parser."""
    page = b"<!DOCTYPE html><html><head><title>Systems Maintenance</title></head></html>"
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=page)))
    with pytest.raises(DownloadError, match="web page instead"):
        download_source(find_source("plumbing"), tmp_path, client=client)
    assert not (tmp_path / "plumbing.docx").exists(), "must not save the junk"


def test_truncated_or_wrong_file_type_is_rejected(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=b"not a document at all")))
    with pytest.raises(DownloadError, match="moved or been replaced"):
        download_source(find_source("plumbing"), tmp_path, client=client)


def test_a_real_docx_payload_is_accepted(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=b"PK\x03\x04 real docx bytes")))
    path = download_source(find_source("plumbing"), tmp_path, client=client)
    assert path.exists() and path.read_bytes().startswith(b"PK")


def test_a_real_pdf_payload_is_accepted(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=b"%PDF-1.7 real pdf")))
    path = download_source(find_source("dlcs"), tmp_path, client=client)
    assert path.suffix == ".pdf" and path.read_bytes().startswith(b"%PDF")
