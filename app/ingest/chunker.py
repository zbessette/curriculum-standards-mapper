from __future__ import annotations

from itertools import groupby

from app.ingest.models import Segment


def chunk_segments(segments: list[Segment], max_chars: int = 800,
                   overlap: int = 100) -> list[Segment]:
    """Group consecutive segments by location, then window long text with overlap."""
    chunks: list[Segment] = []
    for location, group in groupby(segments, key=lambda s: s.location):
        text = "\n".join(s.text for s in group).strip()
        for piece in _window(text, max_chars, overlap):
            chunks.append(Segment(text=piece, location=location))
    return chunks


def _window(text: str, max_chars: int, overlap: int) -> list[str]:
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    step = max(1, max_chars - overlap)
    pieces: list[str] = []
    for start in range(0, len(text), step):
        piece = text[start:start + max_chars].strip()
        if piece:
            pieces.append(piece)
        if start + max_chars >= len(text):
            break  # window reached the end; avoid a redundant short tail
    return pieces
