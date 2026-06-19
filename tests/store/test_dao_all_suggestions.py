from app.store.db import connect, init_schema
from app.store import dao


def test_list_all_suggestions_spans_courses(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    sid = dao.insert_standard(conn, framework_id=fid, code="1.1", text="s", level=1)
    c1 = dao.insert_course(conn, name="A")
    c2 = dao.insert_course(conn, name="B")
    dao.insert_suggestion(conn, course_id=c1, standard_id=sid, chunk_id=None, similarity=0.7,
                          verdict=None, rationale=None, confidence_band="med",
                          status="accepted", engine_mode="fast")
    dao.insert_suggestion(conn, course_id=c2, standard_id=sid, chunk_id=None, similarity=0.6,
                          verdict=None, rationale=None, confidence_band="low",
                          status="pending", engine_mode="fast")
    conn.commit()
    alls = dao.list_all_suggestions(conn)
    assert len(alls) == 2
    assert {s.course_id for s in alls} == {c1, c2}
