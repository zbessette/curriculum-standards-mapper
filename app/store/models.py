from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Framework:
    id: int
    name: str
    source_url: str | None = None
    version: str | None = None
    imported_at: str | None = None


@dataclass
class Standard:
    id: int
    framework_id: int
    code: str
    text: str
    strand: str | None = None
    parent_id: int | None = None
    level: int = 0
    embedding: list[float] | None = None
