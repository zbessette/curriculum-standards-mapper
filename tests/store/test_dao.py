import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.match.vector_index import NumpyVectorIndex


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def test_insert_and_get_framework(tmp_path):
    conn = _conn(tmp_path)
    fid = dao.insert_framework(conn, name="MA ISSN", source_url="http://x", version="2024")
    fw = dao.get_framework(conn, fid)
    assert fw.id == fid
    assert fw.name == "MA ISSN"
    assert fw.version == "2024"


def test_get_framework_missing_raises_keyerror(tmp_path):
    conn = _conn(tmp_path)
    with pytest.raises(KeyError):
        dao.get_framework(conn, 9999)


def test_standards_store_embedding_and_are_searchable(tmp_path):
    conn = _conn(tmp_path)
    emb = FakeEmbeddingClient(dim=8)
    fid = dao.insert_framework(conn, name="MA ISSN")

    s1 = dao.insert_standard(
        conn, framework_id=fid, code="2.E.02", text="network topology",
        strand="Strand 2", embedding=emb.embed("network topology"),
    )
    dao.insert_standard(
        conn, framework_id=fid, code="2.F.01", text="incident response",
        strand="Strand 2", embedding=emb.embed("incident response"),
    )

    standards = dao.list_standards(conn, fid)
    assert len(standards) == 2

    idx = NumpyVectorIndex()
    for s in standards:
        idx.add(s.id, s.embedding)
    # Fake embeddings are deterministic but NOT semantic, so query with the exact
    # stored text — its vector is identical, guaranteeing a top-1 match. This tests
    # the store→deserialize→index→search path, not semantic quality.
    top = idx.search(emb.embed("network topology"), k=1)
    assert top[0][0] == s1
    assert top[0][1] > 0.999   # exact-text query → near-perfect cosine after round-trip


def test_inserts_require_caller_commit(tmp_path):
    db = tmp_path / "t.db"
    conn = connect(db)
    init_schema(conn)
    dao.insert_framework(conn, name="X")
    # Not committed yet: a separate connection must not see it.
    other = connect(db)
    assert other.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 0
    conn.commit()
    after = connect(db)
    assert after.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 1
