from __future__ import annotations

import sqlite3

from app.corpus.models import ParsedStandard
from app.embed.client import EmbeddingClient
from app.store import dao


def load_framework(
    conn: sqlite3.Connection,
    embed_client: EmbeddingClient,
    *,
    name: str,
    source_url: str | None,
    version: str | None,
    parsed: list[ParsedStandard],
    imported_at: str | None = None,
) -> int:
    """Insert a framework, its standards (parents) and skills (embedded leaves).

    Embeddings are computed before the write transaction opens, so the DB lock is
    held only briefly. The whole insert runs in one transaction: if any embedding
    or insert fails, nothing is persisted.
    """
    # Embed first (slow, network I/O) — a failure here raises before any insert.
    embedded_skills = [
        [embed_client.embed(skill) for skill in standard.skills]
        for standard in parsed
    ]
    with conn:  # commit on success, roll back on exception
        framework_id = dao.insert_framework(
            conn, name=name, source_url=source_url,
            version=version, imported_at=imported_at,
        )
        for standard, skill_vectors in zip(parsed, embedded_skills):
            parent_id = dao.insert_standard(
                conn, framework_id=framework_id,
                code=f"Standard {standard.number}", text=standard.title,
                strand=standard.strand, level=0, embedding=None,
            )
            for index, (skill, vector) in enumerate(
                zip(standard.skills, skill_vectors), start=1
            ):
                dao.insert_standard(
                    conn, framework_id=framework_id,
                    code=f"{standard.number}.{index}", text=skill,
                    strand=standard.strand, parent_id=parent_id, level=1,
                    embedding=vector,
                )
    return framework_id
