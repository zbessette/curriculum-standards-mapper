import sqlite3

import pytest

from app.store.db import connect, init_schema
from app.store import dao
from app.embed.fake import FakeEmbeddingClient
from app.corpus.models import ParsedStandard
from app.corpus.importer import load_framework


def _conn(tmp_path):
    c = connect(tmp_path / "t.db")
    init_schema(c)
    return c


def _parsed():
    return [
        ParsedStandard(number=7, title="Networking", strand="Tech",
                       objective="o1", skills=["alpha", "beta"]),
        ParsedStandard(number=8, title="Cyber", strand="Tech",
                       objective="o2", skills=["gamma"]),
    ]


def test_load_inserts_parents_and_embedded_leaves(tmp_path):
    conn = _conn(tmp_path)
    fid = load_framework(
        conn, FakeEmbeddingClient(dim=8),
        name="MA ISSN", source_url="http://x", version="NG", parsed=_parsed(),
    )
    standards = dao.list_standards(conn, fid)
    parents = [s for s in standards if s.level == 0]
    leaves = [s for s in standards if s.level == 1]

    assert len(parents) == 2 and len(leaves) == 3
    assert all(leaf.embedding is not None for leaf in leaves)
    assert all(parent.embedding is None for parent in parents)

    net = next(p for p in parents if p.code == "Standard 7")
    net_leaves = [s for s in leaves if s.parent_id == net.id]
    assert [s.code for s in net_leaves] == ["7.1", "7.2"]
    assert [s.text for s in net_leaves] == ["alpha", "beta"]
    assert net.text == "Networking" and net.strand == "Tech"


class _BoomEmbed:
    def embed(self, text: str) -> list[float]:
        if text == "beta":
            raise RuntimeError("boom")
        return [0.1] * 8


def test_load_is_atomic_on_embed_failure(tmp_path):
    conn = _conn(tmp_path)
    with pytest.raises(RuntimeError):
        load_framework(
            conn, _BoomEmbed(),
            name="MA ISSN", source_url=None, version=None, parsed=_parsed(),
        )
    # Whole import rolled back — no framework, no standards.
    assert conn.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM standards").fetchone()[0] == 0


def test_rolls_back_when_db_insert_fails_mid_transaction(tmp_path, monkeypatch):
    conn = _conn(tmp_path)
    from app.store import dao as real_dao

    calls = {"n": 0}
    original_insert_standard = real_dao.insert_standard

    def flaky_insert_standard(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:  # fail on the 2nd standard insert (mid-transaction)
            raise sqlite3.OperationalError("simulated mid-transaction failure")
        return original_insert_standard(*args, **kwargs)

    monkeypatch.setattr("app.store.dao.insert_standard", flaky_insert_standard)

    with pytest.raises(sqlite3.OperationalError):
        load_framework(
            conn, FakeEmbeddingClient(dim=8),
            name="MA ISSN", source_url=None, version=None, parsed=_parsed(),
        )

    # The framework row and the first insert must have been rolled back too.
    assert conn.execute("SELECT count(*) FROM frameworks").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM standards").fetchone()[0] == 0
