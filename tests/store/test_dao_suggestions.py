from app.store.db import connect, init_schema
from app.store import dao


def _setup(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="1.1", text="skill", level=1)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    chid = dao.insert_chunk(conn, document_id=did, text="passage", location="p.1",
                            embedding=[0.1] * 4)
    conn.commit()
    return conn, cid, sid, chid


def test_insert_and_list_suggestions(tmp_path):
    conn, cid, sid, chid = _setup(tmp_path)
    dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=chid,
                          similarity=0.83, verdict="yes", rationale="because",
                          confidence_band="high", status="pending", engine_mode="thorough")
    conn.commit()
    sugg = dao.list_suggestions_for_course(conn, cid)
    assert len(sugg) == 1
    assert sugg[0].standard_id == sid and sugg[0].chunk_id == chid
    assert sugg[0].confidence_band == "high" and sugg[0].status == "pending"


def test_delete_pending_preserves_decisions(tmp_path):
    conn, cid, sid, chid = _setup(tmp_path)
    dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=chid,
                          similarity=0.7, verdict=None, rationale=None,
                          confidence_band="med", status="accepted", engine_mode="fast")
    dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=None,
                          similarity=0.6, verdict=None, rationale=None,
                          confidence_band="low", status="pending", engine_mode="fast")
    conn.commit()
    removed = dao.delete_pending_suggestions_for_course(conn, cid)
    conn.commit()
    assert removed == 1
    remaining = dao.list_suggestions_for_course(conn, cid)
    assert [s.status for s in remaining] == ["accepted"]


def test_list_course_chunks_spans_documents(tmp_path):
    conn, cid, sid, chid = _setup(tmp_path)
    did2 = dao.insert_document(conn, course_id=cid, filename="g", doc_type="pdf",
                               path="/g", file_hash="h2", extract_quality="ok")
    dao.insert_chunk(conn, document_id=did2, text="p2", location="p.1", embedding=[0.2] * 4)
    conn.commit()
    chunks = dao.list_course_chunks(conn, cid)
    assert len(chunks) == 2
    assert {c.text for c in chunks} == {"passage", "p2"}
