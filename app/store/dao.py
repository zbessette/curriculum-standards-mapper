from __future__ import annotations

import sqlite3

from app.store.db import serialize_vector, deserialize_vector
from app.store.models import Framework, Standard


def insert_framework(
    conn: sqlite3.Connection,
    name: str,
    source_url: str | None = None,
    version: str | None = None,
    imported_at: str | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO frameworks (name, source_url, version, imported_at) "
        "VALUES (?, ?, ?, ?)",
        (name, source_url, version, imported_at),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_framework(conn: sqlite3.Connection, framework_id: int) -> Framework:
    row = conn.execute(
        "SELECT * FROM frameworks WHERE id = ?", (framework_id,)
    ).fetchone()
    if row is None:
        raise KeyError(framework_id)
    return Framework(
        id=row["id"], name=row["name"], source_url=row["source_url"],
        version=row["version"], imported_at=row["imported_at"],
    )


def insert_standard(
    conn: sqlite3.Connection,
    framework_id: int,
    code: str,
    text: str,
    strand: str | None = None,
    parent_id: int | None = None,
    level: int = 0,
    embedding: list[float] | None = None,
) -> int:
    blob = serialize_vector(embedding) if embedding is not None else None
    cur = conn.execute(
        "INSERT INTO standards "
        "(framework_id, code, text, strand, parent_id, level, embedding) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (framework_id, code, text, strand, parent_id, level, blob),
    )
    conn.commit()
    return int(cur.lastrowid)


def _row_to_standard(row: sqlite3.Row) -> Standard:
    emb = deserialize_vector(row["embedding"]).tolist() if row["embedding"] else None
    return Standard(
        id=row["id"], framework_id=row["framework_id"], code=row["code"],
        text=row["text"], strand=row["strand"], parent_id=row["parent_id"],
        level=row["level"], embedding=emb,
    )


def list_standards(conn: sqlite3.Connection, framework_id: int) -> list[Standard]:
    rows = conn.execute(
        "SELECT * FROM standards WHERE framework_id = ? ORDER BY id", (framework_id,)
    ).fetchall()
    return [_row_to_standard(r) for r in rows]
