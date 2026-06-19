from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from app.embed.client import EmbeddingClient
from app.ingest.chunker import chunk_segments
from app.ingest.extractor import extract
from app.store import dao


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_document(
    conn: sqlite3.Connection,
    embed_client: EmbeddingClient,
    *,
    course_id: int,
    path: str | Path,
    max_chars: int = 800,
    overlap: int = 100,
) -> int:
    """Extract, chunk, embed, and store a curriculum file. Idempotent per (course, file hash)."""
    path = Path(path)
    file_hash = _file_hash(path)

    existing = dao.find_document_by_hash(conn, course_id, file_hash)
    if existing is not None:
        return existing.id  # unchanged file already ingested — skip

    result = extract(path)
    chunks = chunk_segments(result.segments, max_chars=max_chars, overlap=overlap)
    # Embed before opening the write transaction (keeps the DB lock brief; stays atomic).
    vectors = [embed_client.embed(chunk.text) for chunk in chunks]

    with conn:
        document_id = dao.insert_document(
            conn, course_id=course_id, filename=path.name,
            doc_type=path.suffix.lower().lstrip("."), path=str(path),
            file_hash=file_hash, extract_quality=result.quality,
        )
        for chunk, vector in zip(chunks, vectors):
            dao.insert_chunk(conn, document_id=document_id, text=chunk.text,
                             location=chunk.location, embedding=vector)
    return document_id
