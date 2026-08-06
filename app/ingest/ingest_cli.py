from __future__ import annotations

import sys

from app.config import get_settings
from app.ingest.ingest import ingest_document
from app.providers import (
    ensure_embedding_compatible, make_embedding_client, record_embedding_signature,
)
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
    exit_code = 0
    ensure_embedding_compatible(conn, settings)
    with make_embedding_client(settings) as embed_client:
        for file_path in file_paths:
            try:
                document_id = ingest_document(
                    conn, embed_client, course_id=course_id, path=file_path,
                    max_chars=settings.chunk_max_chars, overlap=settings.chunk_overlap,
                )
            except Exception as exc:  # continue-on-error: report and keep going
                exit_code = 1
                print(f"  {file_path}: ERROR — {exc}", file=sys.stderr)
                continue
            document = dao.get_document(conn, document_id)
            n_chunks = dao.count_chunks(conn, document_id)
            print(build_report_line(
                filename=document.filename, quality=document.extract_quality,
                n_chunks=n_chunks,
            ))
    with conn:
        record_embedding_signature(conn, settings)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
