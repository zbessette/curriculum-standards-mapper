from __future__ import annotations

import sys

from app.config import get_settings
from app.embed.client import OllamaEmbeddingClient
from app.ingest.ingest import ingest_document
from app.store import dao
from app.store.db import connect, init_schema


def build_report_line(*, filename: str, quality: str, n_chunks: int) -> str:
    return f"  {filename}: quality={quality}, {n_chunks} chunks"


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python -m app.ingest.ingest_cli <course name> <file> [<file> ...]")
        return 2

    course_name, file_paths = argv[0], argv[1:]
    settings = get_settings()
    conn = connect(settings.db_path)
    init_schema(conn)

    course = dao.find_course_by_name(conn, course_name)
    if course is None:
        course_id = dao.insert_course(conn, name=course_name)
        conn.commit()
    else:
        course_id = course.id

    print(f"Ingesting into course '{course_name}' (#{course_id}):")
    with OllamaEmbeddingClient(
        model=settings.embedding_model, host=settings.ollama_host
    ) as embed_client:
        for file_path in file_paths:
            document_id = ingest_document(
                conn, embed_client, course_id=course_id, path=file_path,
                max_chars=settings.chunk_max_chars, overlap=settings.chunk_overlap,
            )
            row = conn.execute(
                "SELECT filename, extract_quality FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            n_chunks = len(dao.list_chunks(conn, document_id))
            print(build_report_line(
                filename=row["filename"], quality=row["extract_quality"],
                n_chunks=n_chunks,
            ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
