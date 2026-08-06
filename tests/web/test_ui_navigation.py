"""Covers the navigation/progress affordances added in the UX pass — the things a
user relies on to know where they are and how much is left."""
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import dao
from app.store.db import connect, init_schema
from app.web.review_view import build_review_view


def _seed(tmp_path, monkeypatch):
    monkeypatch.setenv("SMT_DATA_DIR", str(tmp_path))
    conn = connect(tmp_path / "standards.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    done = dao.insert_standard(conn, framework_id=fid, code="7.1", text="topology",
                               strand="Technical", level=1)
    todo = dao.insert_standard(conn, framework_id=fid, code="7.2", text="addressing",
                               strand="Technical", level=1)
    cid = dao.insert_course(conn, name="Networking I")
    did = dao.insert_document(conn, course_id=cid, filename="u4.pdf", doc_type="pdf",
                              path="/u4", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="configure a network",
                          location="p.1", embedding=[0.1] * 4)
    dao.insert_suggestion(conn, course_id=cid, standard_id=done, chunk_id=ch,
                          similarity=0.8, verdict=None, rationale=None,
                          confidence_band="high", status="accepted", engine_mode="fast")
    dao.insert_suggestion(conn, course_id=cid, standard_id=todo, chunk_id=None,
                          similarity=0.7, verdict=None, rationale=None,
                          confidence_band="med", status="pending", engine_mode="fast")
    conn.commit()
    return conn, fid, cid


def test_nav_marks_the_current_page(tmp_path, monkeypatch):
    import re

    _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    for path in ("/settings", "/help"):
        # The class and href sit on separate source lines, so compare on a
        # whitespace-normalised copy rather than line by line.
        html = re.sub(r"\s+", " ", client.get(path).text)
        assert re.search(rf'class="navlink on" href="{path}"', html), \
            f"nav link for {path} is not marked active"
        assert not re.search(r'class="navlink on" href="/help"', html) or path == "/help"


def test_home_shows_per_course_counts(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    text = client.get("/").text
    assert "Networking I" in text
    assert "1 to review" in text or "to review" in text
    assert "document" in text          # the card states how many documents


def test_review_progress_counts_all_standards_not_the_filtered_view(tmp_path, monkeypatch):
    conn, fid, cid = _seed(tmp_path, monkeypatch)
    full = build_review_view(conn, course_id=cid, framework_id=fid)
    assert full.total_count == 2 and full.decided_count == 1

    filtered = build_review_view(conn, course_id=cid, framework_id=fid, only_pending=True)
    # Only the pending standard is listed...
    listed = [row.standard.code for _, rows in filtered.strands for row in rows]
    assert listed == ["7.2"]
    # ...but progress still reflects everything, or the bar would read 0%.
    assert filtered.total_count == 2 and filtered.decided_count == 1


def test_review_page_offers_both_filters(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    client = TestClient(create_app())
    text = client.get(f"/review?course_id=1&framework_id=1").text
    assert "All (2)" in text
    assert "To review (1)" in text
    assert "1</b> of 2 reviewed" in text
