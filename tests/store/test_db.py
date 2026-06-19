import sqlite3

import numpy as np
import pytest
from app.store.db import connect, init_schema, serialize_vector, deserialize_vector


def test_schema_creates_expected_tables(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = {r["name"] for r in rows}
    assert {
        "frameworks", "standards", "courses",
        "documents", "chunks", "suggestions",
    } <= names


def test_foreign_keys_enforced(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO standards (framework_id, code, text) VALUES (999, 'x', 'y')"
        )
        conn.commit()


def test_vector_roundtrip():
    vec = [0.1, 0.2, 0.3, 0.4]
    blob = serialize_vector(vec)
    out = deserialize_vector(blob)
    assert np.allclose(out, np.array(vec, dtype=np.float32))


def test_suggestions_unique_when_chunk_null(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_schema(conn)
    conn.execute("INSERT INTO frameworks (name) VALUES ('F')")
    conn.execute("INSERT INTO standards (framework_id, code, text) VALUES (1, 'c', 't')")
    conn.execute("INSERT INTO courses (name) VALUES ('C')")
    conn.execute("INSERT INTO suggestions (course_id, standard_id, chunk_id) VALUES (1, 1, NULL)")
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO suggestions (course_id, standard_id, chunk_id) VALUES (1, 1, NULL)")
        conn.commit()
