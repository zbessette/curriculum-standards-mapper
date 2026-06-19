from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class Segment:
    text: str
    location: str


@dataclass
class ExtractResult:
    segments: list[Segment] = field(default_factory=list)
    quality: Literal["ok", "needs_ocr", "empty"] = "ok"
