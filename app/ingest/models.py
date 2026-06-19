from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Segment:
    text: str
    location: str


@dataclass
class ExtractResult:
    segments: list[Segment] = field(default_factory=list)
    quality: str = "ok"  # "ok" | "needs_ocr" | "empty"
