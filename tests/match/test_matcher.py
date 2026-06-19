import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.llm.fake import FakeChatClient
from app.match.matcher import match_course, resolve_engine_mode


class _Settings:
    sim_high = 0.8
    sim_med = 0.68
    sim_floor = 0.5
    top_k = 5
    evidence_per_standard = 3


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="F")
    s_net = dao.insert_standard(conn, framework_id=fid, code="1.1",
                                text="network topology", level=1, embedding=[1.0, 0.0])
    dao.insert_standard(conn, framework_id=fid, code="1.2",
                        text="cryptography", level=1, embedding=[0.0, 1.0])
    cid = dao.insert_course(conn, name="C")
    did = dao.insert_document(conn, course_id=cid, filename="f", doc_type="pdf",
                              path="/f", file_hash="h", extract_quality="ok")
    dao.insert_chunk(conn, document_id=did, text="configure a network",
                     location="p.1", embedding=[1.0, 0.02])
    conn.commit()
    return conn, fid, cid, s_net


def test_resolve_engine_mode():
    assert resolve_engine_mode("auto", chat_available=True) == "thorough"
    assert resolve_engine_mode("auto", chat_available=False) == "fast"
    assert resolve_engine_mode("fast", chat_available=True) == "fast"


def test_fast_mode_writes_pending_suggestions_no_llm(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    written = match_course(conn, course_id=cid, framework_id=fid,
                           engine_mode="fast", settings=_Settings())
    assert written == 1
    sugg = dao.list_suggestions_for_course(conn, cid)
    assert len(sugg) == 1
    assert sugg[0].standard_id == s_net and sugg[0].status == "pending"
    assert sugg[0].engine_mode == "fast"
    assert sugg[0].verdict is None and sugg[0].rationale is None
    assert sugg[0].confidence_band == "high"


def test_thorough_mode_uses_llm_and_drops_no(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    chat = FakeChatClient('{"verdict": "no", "rationale": "unrelated"}')
    written = match_course(conn, course_id=cid, framework_id=fid,
                           engine_mode="thorough", settings=_Settings(), chat_client=chat)
    assert written == 0
    assert dao.list_suggestions_for_course(conn, cid) == []


def test_thorough_mode_keeps_verified(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    chat = FakeChatClient('{"verdict": "yes", "rationale": "Directly configures a network."}')
    match_course(conn, course_id=cid, framework_id=fid,
                 engine_mode="thorough", settings=_Settings(), chat_client=chat)
    sugg = dao.list_suggestions_for_course(conn, cid)
    assert len(sugg) == 1
    assert sugg[0].verdict == "yes"
    assert sugg[0].rationale == "Directly configures a network."
    assert sugg[0].engine_mode == "thorough"


def test_thorough_without_chat_client_raises(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    with pytest.raises(ValueError):
        match_course(conn, course_id=cid, framework_id=fid,
                     engine_mode="thorough", settings=_Settings())


def test_rerun_preserves_human_decisions(tmp_path):
    conn, fid, cid, s_net = _seed(tmp_path)
    match_course(conn, course_id=cid, framework_id=fid, engine_mode="fast", settings=_Settings())
    conn.execute("UPDATE suggestions SET status='accepted' WHERE course_id=?", (cid,))
    conn.commit()
    match_course(conn, course_id=cid, framework_id=fid, engine_mode="fast", settings=_Settings())
    sugg = dao.list_suggestions_for_course(conn, cid)
    statuses = [s.status for s in sugg]
    assert statuses.count("accepted") == 1
    assert len(sugg) == 1
