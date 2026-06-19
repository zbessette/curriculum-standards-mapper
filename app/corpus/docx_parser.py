from __future__ import annotations

import re
from pathlib import Path

import docx

from app.corpus.models import ParsedStandard

_STANDARD_RE = re.compile(r"^Standard\s+(\d+)\s*:\s*(.+)$")


def parse_docx(path: str | Path) -> list[ParsedStandard]:
    """Parse a MA CVTE framework .docx into ParsedStandard records.

    Only Heading-3 "Standard N: Title" entries under a Heading-2 section whose
    name ends in "Standards" are treated as standards; other sections
    (Introduction, Credentials of Value, Sample Performance Tasks) are skipped.
    """
    doc = docx.Document(str(path))
    standards: list[ParsedStandard] = []
    in_standards_section = False
    current_strand = ""
    current: ParsedStandard | None = None
    collecting_skills = False

    for para in doc.paragraphs:
        style = para.style.name
        text = para.text.strip()
        if not text:
            continue

        if style == "Heading 2":
            current_strand = text
            in_standards_section = text.endswith("Standards")
            current = None
            collecting_skills = False
            continue

        if not in_standards_section:
            continue

        if style == "Heading 3":
            match = _STANDARD_RE.match(text)
            if match:
                current = ParsedStandard(
                    number=int(match.group(1)),
                    title=match.group(2).strip(),
                    strand=current_strand,
                )
                standards.append(current)
            else:
                current = None
            collecting_skills = False
            continue

        if current is None:
            continue

        if text.lower().startswith("skills:"):
            collecting_skills = True
            inline_skill = text[len("skills:"):].strip()
            if inline_skill:  # handle "Skills: <first skill>" on one line
                current.skills.append(inline_skill)
            continue
        if text.lower().startswith("aligned credentials"):
            continue

        if collecting_skills:
            current.skills.append(text)
        else:
            current.objective = (
                f"{current.objective} {text}".strip() if current.objective else text
            )

    return standards
