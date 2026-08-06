"""Parser for MA academic frameworks that use bracketed standard codes.

Grammar (as published in the Digital Literacy & Computer Science framework):

    Kindergarten to Grade 2: Computational Thinking [CT]   <- grade band : strand
    Abstraction [K-2.CT.a]                                 <- a standard
    1. List the attributes of a common object...           <- a skill
    2. ...

Skills wrap across lines in the PDF, so continuation lines are joined back on.
"""
from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from app.corpus.models import ParsedStandard

_SECTION = re.compile(r"^(.{3,60}?):\s*(.{3,60}?)\s*\[([A-Z]{2,4})\]\s*$")
_STANDARD = re.compile(
    r"^(.{2,70}?)\s*\[((?:K-2|3-5|6-8|9-12|\d{1,2})\.[A-Z]{2,4}\.[a-z])\]\s*$"
)
_SKILL = re.compile(r"^(\d{1,2})\.\s+(.+)$")
_NOISE = ("Massachusetts Curriculum Framework", "Page ")


def parse_academic_pdf(path: str | Path) -> list[ParsedStandard]:
    doc = pymupdf.open(str(path))
    try:
        lines = [ln.strip() for page in doc for ln in page.get_text().splitlines()]
    finally:
        doc.close()

    parsed: list[ParsedStandard] = []
    strand = ""
    current: ParsedStandard | None = None
    pending: str | None = None

    def flush() -> None:
        nonlocal pending
        if current is not None and pending:
            text = re.sub(r"\s+", " ", pending).strip()
            if len(text) > 12:          # ignore stray numbering fragments
                current.skills.append(text)
        pending = None

    for line in lines:
        if not line or line.startswith(_NOISE):
            continue

        match = _STANDARD.match(line)
        if match:
            flush()
            current = ParsedStandard(number=len(parsed) + 1,
                                     title=match.group(1).strip(),
                                     strand=strand or "Other",
                                     code=match.group(2))
            parsed.append(current)
            continue

        match = _SECTION.match(line)
        if match:
            flush()
            strand = f"{match.group(2)} [{match.group(3)}]"
            continue

        match = _SKILL.match(line)
        if match and current is not None:
            flush()
            pending = match.group(2)
            continue

        if pending is not None and not re.fullmatch(r"\d+", line):
            pending += " " + line

    flush()
    return parsed
