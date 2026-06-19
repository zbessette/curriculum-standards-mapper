from app.store.db import connect, init_schema
from app.store import dao
from app.web.review_view import build_review_view, build_evidence


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    net = dao.insert_standard(conn, framework_id=fid, code="7.1",
                              text="network topology", strand="Technical", level=1)
    sec = dao.insert_standard(conn, framework_id=fid, code="8.1",
                              text="incident response", strand="Technical", level=1)
    dao.insert_standard(conn, framework_id=fid, code="9.1",
                        text="uncovered", strand="Technical", level=1)
    cid = dao.insert_course(conn, name="Networking I")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="configure a network",
                          location="p.1", embedding=[0.1] * 4)
    dao.insert_suggestion(conn, course_id=cid, standard_id=net, chunk_id=ch,
                          similarity=0.74, verdict="yes", rationale="why",
                          confidence_band="med", status="pending", engine_mode="thorough")
    dao.insert_suggestion(conn, course_id=cid, standard_id=sec, chunk_id=ch,
                          similarity=0.6, verdict="partial", rationale="meh",
                          confidence_band="low", status="accepted", engine_mode="thorough")
    conn.commit()
    return conn, fid, cid, net, sec


def test_view_lists_only_standards_with_suggestions(tmp_path):
    conn, fid, cid, net, sec = _seed(tmp_path)
    view = build_review_view(conn, course_id=cid, framework_id=fid)
    codes = {row.standard.code for _, rows in view.strands for row in rows}
    assert codes == {"7.1", "8.1"}
    assert view.selected is not None
    assert len(view.evidence) >= 1
    assert view.evidence[0].chunk.text == "configure a network"


def test_status_summary_per_standard(tmp_path):
    conn, fid, cid, net, sec = _seed(tmp_path)
    view = build_review_view(conn, course_id=cid, framework_id=fid)
    by_code = {row.standard.code: row for _, rows in view.strands for row in rows}
    assert by_code["7.1"].status == "pending"
    assert by_code["8.1"].status == "accepted"


def test_build_evidence_for_specific_standard(tmp_path):
    conn, fid, cid, net, sec = _seed(tmp_path)
    standard, evidence = build_evidence(conn, course_id=cid, standard_id=net)
    assert standard.code == "7.1"
    assert len(evidence) == 1
    assert evidence[0].suggestion.confidence_band == "med"
    assert evidence[0].chunk.location == "p.1"


def test_standard_codes_sort_naturally(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    ch = dao.insert_chunk(conn, document_id=did, text="t", location="p.1", embedding=[0.1] * 4)
    for code in ["1.10", "1.2", "2.1"]:
        s = dao.insert_standard(conn, framework_id=fid, code=code, text=code,
                                strand="S", level=1)
        dao.insert_suggestion(conn, course_id=cid, standard_id=s, chunk_id=ch, similarity=0.6,
                              verdict=None, rationale=None, confidence_band="low",
                              status="pending", engine_mode="fast")
    conn.commit()
    view = build_review_view(conn, course_id=cid, framework_id=fid)
    codes = [row.standard.code for _, rows in view.strands for row in rows]
    assert codes == ["1.2", "1.10", "2.1"]
