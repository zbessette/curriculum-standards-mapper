from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ParsedStandard:
    """One framework standard parsed from a source document, with its skills."""

    number: int
    title: str
    strand: str
    objective: str = ""
    skills: list[str] = field(default_factory=list)
    code: str = ""
