from __future__ import annotations

from pathlib import Path

from app.ingest.docx_extractor import extract_docx
from app.ingest.models import ExtractResult
from app.ingest.pdf_extractor import extract_pdf


def extract(path: str | Path) -> ExtractResult:
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path)
    if suffix == ".docx":
        return extract_docx(path)
    raise ValueError(f"Unsupported file type: {suffix!r} (supported: .pdf, .docx)")
