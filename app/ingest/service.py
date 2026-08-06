from __future__ import annotations

import sqlite3
from pathlib import Path

from app.embed.client import EmbeddingClient
from app.ingest.ingest import ingest_document

SUPPORTED_SUFFIXES = (".pdf", ".docx")


class UnsupportedUpload(ValueError):
    def __init__(self, filename: str) -> None:
        super().__init__(
            f"{filename!r} is not a supported file type "
            f"(supported: {', '.join(SUPPORTED_SUFFIXES)})."
        )


def _safe_name(filename: str) -> str:
    """Strip any directory component so an upload can't escape uploads_dir."""
    name = Path(filename).name
    if name in ("", ".", ".."):
        return "upload"
    return name


def _unique_path(uploads_dir: Path, name: str) -> Path:
    candidate = uploads_dir / name
    if not candidate.exists():
        return candidate
    stem, suffix = Path(name).stem, Path(name).suffix
    counter = 2
    while (uploads_dir / f"{stem}-{counter}{suffix}").exists():
        counter += 1
    return uploads_dir / f"{stem}-{counter}{suffix}"


def save_and_ingest(conn: sqlite3.Connection, embed_client: EmbeddingClient, *,
                    course_id: int, filename: str, data: bytes,
                    uploads_dir: Path, max_chars: int = 800,
                    overlap: int = 100) -> int:
    """Persist an uploaded file, then ingest it. Returns the document id."""
    name = _safe_name(filename)
    if Path(name).suffix.lower() not in SUPPORTED_SUFFIXES:
        raise UnsupportedUpload(filename)

    uploads_dir = Path(uploads_dir)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    path = _unique_path(uploads_dir, name)
    path.write_bytes(data)

    return ingest_document(conn, embed_client, course_id=course_id, path=path,
                           max_chars=max_chars, overlap=overlap)
