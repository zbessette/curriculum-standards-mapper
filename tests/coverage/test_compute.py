from app.store.db import connect, init_schema
from app.store import dao
from app.coverage.compute import build_coverage


def _seed(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="MA ISSN")
    p7 = dao.insert_standard(conn, framework_id=fid, code="Standard 7", text="Networking",
                             strand="Technical", level=0)
    l71 = dao.insert_standard(conn, framework_id=fid, code="7.1", text="topology",
                              strand="Technical", parent_id=p7, level=1)
    l72 = dao.insert_standard(conn, framework_id=fid, code="7.2", text="ip",
                              strand="Technical", parent_id=p7, level=1)
    p8 = dao.insert_standard(conn, framework_id=fid, code="Standard 8", text="Security",
                             strand="Technical", level=0)
    l81 = dao.insert_standard(conn, framework_id=fid, code="8.1", text="incident",
                              strand="Technical", parent_id=p8, level=1)
    c1 = dao.insert_course(conn, name="Networking I")
    c2 = dao.insert_course(conn, name="Cyber")
    dao.insert_suggestion(conn, course_id=c1, standard_id=l71, chunk_id=None, similarity=0.8,
                          verdict=None, rationale=None, confidence_band="high",
                          status="accepted", engine_mode="fast")
    dao.insert_suggestion(conn, course_id=c1, standard_id=l72, chunk_id=None, similarity=0.7,
                          verdict=None, rationale=None, confidence_band="med",
                          status="pending", engine_mode="fast")
    conn.commit()
    return conn, fid, c1, c2, p7, p8, l71, l72, l81


def test_overall_and_strand_stats(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    assert cov.total_leaves == 3
    assert cov.covered_leaves == 1
    assert cov.gap_count == 2
    assert len(cov.courses) == 2
    strand = cov.strands[0]
    assert strand.strand == "Technical" and strand.total == 3 and strand.covered == 1


def test_matrix_cell_statuses(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    rows = {r.standard.code: r for r in cov.matrix}
    assert rows["Standard 7"].cells[0].status == "covered"
    assert rows["Standard 7"].cells[1].status == "none"
    assert rows["Standard 8"].cells[0].status == "none"


def test_gaps_flag_pending_near_miss(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    gaps = {g.standard.code: g for g in cov.gaps}
    assert set(gaps) == {"7.2", "8.1"}
    assert gaps["7.2"].has_pending is True
    assert gaps["8.1"].has_pending is False


def test_per_course_coverage(tmp_path):
    conn, fid, c1, c2, p7, p8, l71, l72, l81 = _seed(tmp_path)
    cov = build_coverage(conn, framework_id=fid)
    by_course = {cc.course.name: cc for cc in cov.course_coverage}
    assert by_course["Networking I"].covered == 1
    assert by_course["Cyber"].covered == 0
    assert by_course["Networking I"].total == 3


def test_empty_framework_returns_zeros(tmp_path):
    conn = connect(tmp_path / "empty.db")
    init_schema(conn)
    fid = dao.insert_framework(conn, name="Empty")
    conn.commit()
    cov = build_coverage(conn, framework_id=fid)
    assert cov.total_leaves == 0
    assert cov.covered_leaves == 0
    assert cov.gap_count == 0
    assert cov.overall_pct == 0.0
    assert cov.matrix == [] and cov.gaps == [] and cov.strands == []
