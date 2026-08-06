from app.corpus.models import ParsedStandard
from app.corpus.sync import sync_framework
from app.embed.fake import FakeEmbeddingClient
from app.store import dao
from app.store.db import connect, init_schema


def _conn(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    return conn


def _parsed(skills=("alpha", "beta")):
    return [ParsedStandard(number=7, title="Networking", strand="Tech",
                           code="Standard 7", skills=list(skills))]


def test_first_sync_creates_the_framework(tmp_path):
    conn = _conn(tmp_path)
    result = sync_framework(conn, FakeEmbeddingClient(dim=8), name="MA ISSN",
                            source_url="u", version="v", parsed=_parsed())
    assert result.added_standards == 1
    assert result.added_skills == 2
    standards = dao.list_standards(conn, result.framework_id)
    assert len([s for s in standards if s.level == 1]) == 2


def test_resync_with_no_changes_touches_nothing(tmp_path):
    conn = _conn(tmp_path)
    first = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed())
    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed())
    assert again.framework_id == first.framework_id
    assert again.added_skills == 0 and again.updated_skills == 0
    assert len(dao.list_standards(conn, first.framework_id)) == 3  # 1 parent + 2 leaves


def test_resync_preserves_accepted_decisions(tmp_path):
    conn = _conn(tmp_path)
    result = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                            source_url="u", version="v", parsed=_parsed())
    leaf = [s for s in dao.list_standards(conn, result.framework_id) if s.level == 1][0]
    course = dao.insert_course(conn, name="C")
    dao.insert_suggestion(conn, course_id=course, standard_id=leaf.id, chunk_id=None,
                          similarity=0.9, verdict=None, rationale=None,
                          confidence_band="high", status="accepted", engine_mode="fast")
    conn.commit()

    sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                   version="v2", parsed=_parsed(("alpha", "beta", "gamma")))

    kept = dao.list_suggestions_for_course(conn, course)
    assert len(kept) == 1 and kept[0].status == "accepted"
    assert kept[0].standard_id == leaf.id, "the standard's identity must survive a resync"


def test_new_skills_are_added_on_resync(tmp_path):
    conn = _conn(tmp_path)
    first = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed())
    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                           version="v2", parsed=_parsed(("alpha", "beta", "gamma")))
    assert again.added_skills == 1
    texts = {s.text for s in dao.list_standards(conn, first.framework_id) if s.level == 1}
    assert "gamma" in texts


def test_changed_wording_is_updated_and_reembedded(tmp_path):
    conn = _conn(tmp_path)
    first = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                           source_url="u", version="v", parsed=_parsed(("alpha", "beta")))
    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                           version="v2", parsed=_parsed(("alpha REVISED", "beta")))
    assert again.updated_skills == 1
    texts = {s.text for s in dao.list_standards(conn, first.framework_id) if s.level == 1}
    assert "alpha REVISED" in texts and "alpha" not in texts


def test_skills_dropped_upstream_are_retired_not_deleted_when_in_use(tmp_path):
    conn = _conn(tmp_path)
    result = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F",
                            source_url="u", version="v", parsed=_parsed(("alpha", "beta")))
    leaves = [s for s in dao.list_standards(conn, result.framework_id) if s.level == 1]
    used = [s for s in leaves if s.text == "beta"][0]
    course = dao.insert_course(conn, name="C")
    dao.insert_suggestion(conn, course_id=course, standard_id=used.id, chunk_id=None,
                          similarity=0.9, verdict=None, rationale=None,
                          confidence_band="high", status="accepted", engine_mode="fast")
    conn.commit()

    again = sync_framework(conn, FakeEmbeddingClient(dim=8), name="F", source_url="u",
                           version="v2", parsed=_parsed(("alpha",)))
    # 'beta' is gone upstream but the user mapped it — it must survive (the row is
    # kept and marked retired via a text prefix, since the schema has no status column).
    assert again.retired_skills == 1
    still_there = {s.text for s in dao.list_standards(conn, result.framework_id)}
    assert any("beta" in t for t in still_there)
    assert dao.list_suggestions_for_course(conn, course)[0].status == "accepted"
