"""Catalog UI. Network-touching routes are exercised via monkeypatched download/parse,
so nothing here reaches doe.mass.edu."""
import pytest
from fastapi.testclient import TestClient

from app.corpus.models import ParsedStandard
from app.main import create_app
from app.store import dao
from app.store.db import connect, init_schema


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    return TestClient(create_app())


def _fake_download(monkeypatch, parsed):
    monkeypatch.setattr("app.web.routes.download_source", lambda s, d: d / "x")
    monkeypatch.setattr("app.web.routes.parse_downloaded", lambda s, p: parsed)


def test_catalog_lists_frameworks_grouped_by_category(client):
    text = client.get("/frameworks").text
    assert "Information Support Services &amp; Networking" in text
    assert "Plumbing" in text
    assert "Digital Literacy" in text
    assert "Career &amp; Technical" in text and "Academic" in text


def test_catalog_offers_csv_import(client):
    text = client.get("/frameworks").text
    assert "standard_code" in text and "Import CSV" in text


def test_preview_reports_contents_without_saving_anything(client, monkeypatch, tmp_path):
    _fake_download(monkeypatch, [
        ParsedStandard(number=1, title="Networking", strand="Tech", code="1",
                       skills=["configure IP addressing", "diagram a topology"]),
    ])
    resp = client.post("/frameworks/plumbing/preview")
    assert resp.status_code == 200
    assert "1</b> standards" in resp.text or "1 standards" in resp.text.replace("<b>", "")
    assert "configure IP addressing" in resp.text
    # nothing written
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    assert conn.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 0


def test_preview_reports_download_failure_readably(client, monkeypatch):
    from app.corpus.fetch import DownloadError

    def boom(source, directory):
        raise DownloadError("Couldn't reach the publisher to download 'Plumbing'.")

    monkeypatch.setattr("app.web.routes.download_source", boom)
    resp = client.post("/frameworks/plumbing/preview")
    assert resp.status_code == 200
    # Jinja escapes the apostrophe, so match on a quote-free fragment.
    assert "reach the publisher" in resp.text
    assert "Traceback" not in resp.text


def test_unknown_slug_is_404(client):
    assert client.post("/frameworks/not-real/preview").status_code == 404
    assert client.post("/frameworks/not-real/import").status_code == 404


def test_csv_upload_rejects_a_bad_file(client):
    resp = client.post("/frameworks/upload",
                       data={"name": "My standards"},
                       files={"file": ("bad.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert resp.status_code == 200
    assert "standard_code" in resp.text          # names the missing column


def test_csv_upload_requires_a_name(client):
    resp = client.post("/frameworks/upload", data={"name": "  "},
                       files={"file": ("x.csv", b"standard_code,standard,skill\n1,A,b\n",
                                       "text/csv")})
    assert "name" in resp.text.lower()


def test_browse_shows_the_stored_standards(client, tmp_path):
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN", source_url="u", version="v")
    parent = dao.insert_standard(conn, framework_id=fid, code="Standard 7",
                                 text="Networking", strand="Technical", level=0)
    dao.insert_standard(conn, framework_id=fid, code="7.1", text="configure a network",
                        strand="Technical", parent_id=parent, level=1)
    conn.commit()

    resp = client.get(f"/frameworks/{fid}/standards")
    assert resp.status_code == 200
    assert "Standard 7" in resp.text
    assert "configure a network" in resp.text


def test_browse_unknown_framework_is_404(client):
    assert client.get("/frameworks/999/standards").status_code == 404
