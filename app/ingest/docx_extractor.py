from __future__ import annotations

from pathlib import Path

import docx

from app.ingest.models import ExtractResult, Segment


def extract_docx(path: str | Path) -> ExtractResult:
    document = docx.Document(str(path))
    segments: list[Segment] = []

    current_heading = "Document"
    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if para.style.name.startswith("Heading"):
            current_heading = text
            continue
        segments.append(Segment(text=text, location=current_heading))

    # python-docx's document.paragraphs excludes table content, so tables are read
    # separately. They are appended after all paragraphs (not interleaved in document
    # order) and get a generic "Table N" location.
    seen_cells: set[int] = set()
    for index, table in enumerate(document.tables, start=1):
        for row in table.rows:
            for cell in row.cells:
                tc_id = id(cell._tc)  # merged cells repeat the same underlying <w:tc>
                if tc_id in seen_cells:
                    continue
                seen_cells.add(tc_id)
                text = cell.text.strip()
                if text:
                    segments.append(Segment(text=text, location=f"Table {index}"))

    quality = "ok" if segments else "empty"
    return ExtractResult(segments=segments, quality=quality)
