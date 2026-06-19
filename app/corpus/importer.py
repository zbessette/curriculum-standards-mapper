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

    Runs in a single transaction: if any embedding or insert fails, nothing is
    persisted.
    """
    with conn:  # commit on success, roll back on exception
        framework_id = dao.insert_framework(
            conn, name=name, source_url=source_url,
            version=version, imported_at=imported_at,
        )
        for standard in parsed:
            parent_id = dao.insert_standard(
                conn, framework_id=framework_id,
                code=f"Standard {standard.number}", text=standard.title,
                strand=standard.strand, level=0, embedding=None,
            )
            for index, skill in enumerate(standard.skills, start=1):
                dao.insert_standard(
                    conn, framework_id=framework_id,
                    code=f"{standard.number}.{index}", text=skill,
                    strand=standard.strand, parent_id=parent_id, level=1,
                    embedding=embed_client.embed(skill),
                )
    return framework_id
