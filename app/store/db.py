from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Sequence

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS frameworks (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    source_url  TEXT,
    version     TEXT,
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS standards (
    id           INTEGER PRIMARY KEY,
    framework_id INTEGER NOT NULL REFERENCES frameworks(id) ON DELETE CASCADE,
    code         TEXT NOT NULL,
    text         TEXT NOT NULL,
    strand       TEXT,
    parent_id    INTEGER REFERENCES standards(id) ON DELETE SET NULL,
    level        INTEGER NOT NULL DEFAULT 0,
    embedding    BLOB
);

CREATE TABLE IF NOT EXISTS courses (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    id              INTEGER PRIMARY KEY,
    course_id       INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    type            TEXT,
    path            TEXT,
    file_hash       TEXT,
    extract_quality TEXT,
    UNIQUE(course_id, file_hash)
);

CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    location    TEXT,
    embedding   BLOB
);

CREATE TABLE IF NOT EXISTS suggestions (
    id             INTEGER PRIMARY KEY,
    course_id      INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    standard_id    INTEGER NOT NULL REFERENCES standards(id) ON DELETE CASCADE,
    chunk_id       INTEGER REFERENCES chunks(id) ON DELETE SET NULL,
    similarity     REAL,
    verdict        TEXT,
    rationale      TEXT,
    confidence_band TEXT,
    status         TEXT NOT NULL DEFAULT 'pending',
    engine_mode    TEXT,
    UNIQUE(course_id, standard_id, chunk_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_suggestions_no_chunk
    ON suggestions(course_id, standard_id)
    WHERE chunk_id IS NULL;

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def serialize_vector(vec: Sequence[float] | np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def deserialize_vector(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
