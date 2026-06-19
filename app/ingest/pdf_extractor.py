from __future__ import annotations

from pathlib import Path

import pymupdf

from app.ingest.models import ExtractResult, Segment


def extract_pdf(path: str | Path) -> ExtractResult:
    doc = pymupdf.open(str(path))
    try:
        segments: list[Segment] = []
        for page in doc:
            text = page.get_text().strip()
            if text:
                segments.append(Segment(text=text, location=f"p.{page.number + 1}"))
    finally:
        doc.close()
    # A PDF with pages but no extractable text is almost certainly scanned.
    # (A zero-page PDF also lands here; callers can check segment count.)
    quality = "ok" if segments else "needs_ocr"
    return ExtractResult(segments=segments, quality=quality)
