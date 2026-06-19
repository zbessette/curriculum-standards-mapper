from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def test_course_create_find_list(tmp_path):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="Networking I")
    conn.commit()
    assert dao.find_course_by_name(conn, "Networking I").id == cid
    assert dao.find_course_by_name(conn, "Nope") is None
    assert [c.name for c in dao.list_courses(conn)] == ["Networking I"]


def test_document_insert_and_find_by_hash(tmp_path):
    conn = _conn(tmp_path)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(
        conn, course_id=cid, filename="u4.pdf", doc_type="pdf",
        path="/x/u4.pdf", file_hash="abc", extract_quality="ok",
    )
    conn.commit()
    found = dao.find_document_by_hash(conn, cid, "abc")
    assert found.id == did and found.filename == "u4.pdf"
    assert dao.find_document_by_hash(conn, cid, "other") is None


def test_chunk_insert_and_list_roundtrip(tmp_path):
    conn = _conn(tmp_path)
    emb = FakeEmbeddingClient(dim=8)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(
        conn, course_id=cid, filename="f", doc_type="pdf",
        path="/f", file_hash="h", extract_quality="ok",
    )
    dao.insert_chunk(conn, document_id=did, text="alpha", location="p.1",
                     embedding=emb.embed("alpha"))
    conn.commit()
    chunks = dao.list_chunks(conn, did)
    assert len(chunks) == 1
    assert chunks[0].text == "alpha" and chunks[0].location == "p.1"
    assert chunks[0].embedding is not None and len(chunks[0].embedding) == 8
