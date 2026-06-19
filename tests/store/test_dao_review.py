from app.store.db import connect, init_schema
from app.store import dao


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="1.1", text="skill", level=1)
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    chid = dao.insert_chunk(conn, document_id=did, text="passage", location="p.1",
                            embedding=[0.1] * 4)
    suid = dao.insert_suggestion(conn, course_id=cid, standard_id=sid, chunk_id=chid,
                                 similarity=0.8, verdict="yes", rationale="r",
                                 confidence_band="high", status="pending", engine_mode="thorough")
    conn.commit()
    return conn, fid, sid, cid, chid, suid


def test_get_standard_and_chunk(tmp_path):
    conn, fid, sid, cid, chid, suid = _seed(tmp_path)
    assert dao.get_standard(conn, sid).code == "1.1"
    assert dao.get_standard(conn, 999) is None
    assert dao.get_chunk(conn, chid).text == "passage"
    assert dao.get_chunk(conn, 999) is None


def test_get_and_update_suggestion_status(tmp_path):
    conn, fid, sid, cid, chid, suid = _seed(tmp_path)
    assert dao.get_suggestion(conn, suid).status == "pending"
    dao.update_suggestion_status(conn, suid, "accepted")
    conn.commit()
    assert dao.get_suggestion(conn, suid).status == "accepted"
    assert dao.get_suggestion(conn, 999) is None
