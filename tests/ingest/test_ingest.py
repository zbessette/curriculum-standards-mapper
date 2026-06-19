from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.ingest.ingest import ingest_document


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def test_ingest_stores_document_and_embedded_chunks(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="Networking I")
    conn.commit()

    did = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=text_pdf)

    row = conn.execute("SELECT extract_quality FROM documents WHERE id=?", (did,)).fetchone()
    assert row["extract_quality"] == "ok"
    chunks = dao.list_chunks(conn, did)
    assert len(chunks) == 2                       # one per page
    assert {c.location for c in chunks} == {"p.1", "p.2"}
    assert all(c.embedding is not None for c in chunks)


def test_ingest_is_idempotent_on_same_file(tmp_path, text_pdf):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="C")
    conn.commit()
    first = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=text_pdf)
    second = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=text_pdf)
    assert first == second                        # same document id returned
    assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 1
    assert len(dao.list_chunks(conn, first)) == 2  # not duplicated


def test_scanned_pdf_is_stored_flagged_with_no_chunks(tmp_path, scanned_pdf):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="C")
    conn.commit()
    did = ingest_document(conn, FakeEmbeddingClient(dim=8), course_id=cid, path=scanned_pdf)
    row = conn.execute("SELECT extract_quality FROM documents WHERE id=?", (did,)).fetchone()
    assert row["extract_quality"] == "needs_ocr"
    assert dao.list_chunks(conn, did) == []
