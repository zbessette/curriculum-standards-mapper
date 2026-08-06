from __future__ import annotations

import sqlite3

from app.store.db import serialize_vector, deserialize_vector
from app.store.models import Framework, Standard, Course, Document, Chunk, Suggestion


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


def insert_course(conn: sqlite3.Connection, name: str,
                  created_at: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO courses (name, created_at) VALUES (?, ?)", (name, created_at)
    )
    return int(cur.lastrowid)


def find_course_by_name(conn: sqlite3.Connection, name: str) -> Course | None:
    row = conn.execute("SELECT * FROM courses WHERE name = ?", (name,)).fetchone()
    return Course(id=row["id"], name=row["name"], created_at=row["created_at"]) if row else None


def list_courses(conn: sqlite3.Connection) -> list[Course]:
    rows = conn.execute("SELECT * FROM courses ORDER BY id").fetchall()
    return [Course(id=r["id"], name=r["name"], created_at=r["created_at"]) for r in rows]


def _row_to_document(row: sqlite3.Row) -> Document:
    return Document(
        id=row["id"], course_id=row["course_id"], filename=row["filename"],
        type=row["type"], path=row["path"], file_hash=row["file_hash"],
        extract_quality=row["extract_quality"],
    )


def insert_document(conn: sqlite3.Connection, *, course_id: int, filename: str,
                    doc_type: str | None, path: str | None, file_hash: str | None,
                    extract_quality: str | None) -> int:
    cur = conn.execute(
        "INSERT INTO documents (course_id, filename, type, path, file_hash, extract_quality) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, filename, doc_type, path, file_hash, extract_quality),
    )
    return int(cur.lastrowid)


def find_document_by_hash(conn: sqlite3.Connection, course_id: int,
                          file_hash: str) -> Document | None:
    row = conn.execute(
        "SELECT * FROM documents WHERE course_id = ? AND file_hash = ?",
        (course_id, file_hash),
    ).fetchone()
    return _row_to_document(row) if row else None


def insert_chunk(conn: sqlite3.Connection, *, document_id: int, text: str,
                 location: str | None, embedding: list[float] | None) -> int:
    blob = serialize_vector(embedding) if embedding is not None else None
    cur = conn.execute(
        "INSERT INTO chunks (document_id, text, location, embedding) VALUES (?, ?, ?, ?)",
        (document_id, text, location, blob),
    )
    return int(cur.lastrowid)


def _row_to_chunk(row: sqlite3.Row) -> Chunk:
    emb = deserialize_vector(row["embedding"]).tolist() if row["embedding"] else None
    return Chunk(id=row["id"], document_id=row["document_id"], text=row["text"],
                 location=row["location"], embedding=emb)


def list_chunks(conn: sqlite3.Connection, document_id: int) -> list[Chunk]:
    rows = conn.execute(
        "SELECT * FROM chunks WHERE document_id = ? ORDER BY id", (document_id,)
    ).fetchall()
    return [_row_to_chunk(r) for r in rows]


def get_document(conn: sqlite3.Connection, document_id: int) -> Document | None:
    row = conn.execute(
        "SELECT * FROM documents WHERE id = ?", (document_id,)
    ).fetchone()
    return _row_to_document(row) if row else None


def count_chunks(conn: sqlite3.Connection, document_id: int) -> int:
    return int(
        conn.execute(
            "SELECT count(*) FROM chunks WHERE document_id = ?", (document_id,)
        ).fetchone()[0]
    )


def list_course_chunks(conn: sqlite3.Connection, course_id: int) -> list[Chunk]:
    rows = conn.execute(
        "SELECT c.* FROM chunks c JOIN documents d ON c.document_id = d.id "
        "WHERE d.course_id = ? ORDER BY c.id",
        (course_id,),
    ).fetchall()
    return [_row_to_chunk(r) for r in rows]


def insert_suggestion(conn: sqlite3.Connection, *, course_id: int, standard_id: int,
                      chunk_id: int | None, similarity: float | None,
                      verdict: str | None, rationale: str | None,
                      confidence_band: str | None, status: str,
                      engine_mode: str | None) -> int:
    cur = conn.execute(
        "INSERT INTO suggestions (course_id, standard_id, chunk_id, similarity, verdict, "
        "rationale, confidence_band, status, engine_mode) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course_id, standard_id, chunk_id, similarity, verdict, rationale,
         confidence_band, status, engine_mode),
    )
    return int(cur.lastrowid)


def delete_pending_suggestions_for_course(conn: sqlite3.Connection, course_id: int) -> int:
    cur = conn.execute(
        "DELETE FROM suggestions WHERE course_id = ? AND status = 'pending'", (course_id,)
    )
    return cur.rowcount


def _row_to_suggestion(row: sqlite3.Row) -> Suggestion:
    return Suggestion(
        id=row["id"], course_id=row["course_id"], standard_id=row["standard_id"],
        chunk_id=row["chunk_id"], similarity=row["similarity"], verdict=row["verdict"],
        rationale=row["rationale"], confidence_band=row["confidence_band"],
        status=row["status"], engine_mode=row["engine_mode"],
    )


def list_suggestions_for_course(conn: sqlite3.Connection, course_id: int) -> list[Suggestion]:
    rows = conn.execute(
        "SELECT * FROM suggestions WHERE course_id = ? ORDER BY id", (course_id,)
    ).fetchall()
    return [_row_to_suggestion(r) for r in rows]


def get_standard(conn: sqlite3.Connection, standard_id: int) -> Standard | None:
    row = conn.execute("SELECT * FROM standards WHERE id = ?", (standard_id,)).fetchone()
    return _row_to_standard(row) if row else None


def get_chunk(conn: sqlite3.Connection, chunk_id: int) -> Chunk | None:
    row = conn.execute("SELECT * FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
    return _row_to_chunk(row) if row else None


def get_suggestion(conn: sqlite3.Connection, suggestion_id: int) -> Suggestion | None:
    row = conn.execute("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)).fetchone()
    return _row_to_suggestion(row) if row else None


def update_suggestion_status(conn: sqlite3.Connection, suggestion_id: int, status: str) -> None:
    conn.execute("UPDATE suggestions SET status = ? WHERE id = ?", (status, suggestion_id))


def get_course(conn: sqlite3.Connection, course_id: int) -> Course | None:
    row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    return Course(id=row["id"], name=row["name"], created_at=row["created_at"]) if row else None


def list_all_suggestions(conn: sqlite3.Connection) -> list[Suggestion]:
    rows = conn.execute("SELECT * FROM suggestions ORDER BY id").fetchall()
    return [_row_to_suggestion(r) for r in rows]


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def find_framework_by_name(conn: sqlite3.Connection, name: str) -> Framework | None:
    row = conn.execute("SELECT * FROM frameworks WHERE name = ?", (name,)).fetchone()
    return Framework(
        id=row["id"], name=row["name"], source_url=row["source_url"],
        version=row["version"], imported_at=row["imported_at"],
    ) if row else None


def update_framework_version(conn: sqlite3.Connection, framework_id: int,
                             version: str | None, imported_at: str | None) -> None:
    conn.execute(
        "UPDATE frameworks SET version = ?, imported_at = ? WHERE id = ?",
        (version, imported_at, framework_id),
    )


def update_standard_text(conn: sqlite3.Connection, standard_id: int, text: str,
                         embedding: list[float] | None) -> None:
    blob = serialize_vector(embedding) if embedding is not None else None
    conn.execute("UPDATE standards SET text = ?, embedding = ? WHERE id = ?",
                 (text, blob, standard_id))


def standard_is_referenced(conn: sqlite3.Connection, standard_id: int) -> bool:
    row = conn.execute(
        "SELECT EXISTS(SELECT 1 FROM suggestions WHERE standard_id = ?)", (standard_id,)
    ).fetchone()
    return bool(row[0])


def delete_standard(conn: sqlite3.Connection, standard_id: int) -> None:
    conn.execute("DELETE FROM standards WHERE id = ?", (standard_id,))
