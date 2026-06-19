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


@dataclass
class Course:
    id: int
    name: str
    created_at: str | None = None


@dataclass
class Document:
    id: int
    course_id: int
    filename: str
    type: str | None = None
    path: str | None = None
    file_hash: str | None = None
    extract_quality: str | None = None


@dataclass
class Chunk:
    id: int
    document_id: int
    text: str
    location: str | None = None
    embedding: list[float] | None = None


@dataclass
class Suggestion:
    id: int
    course_id: int
    standard_id: int
    chunk_id: int | None
    similarity: float | None
    verdict: str | None
    rationale: str | None
    confidence_band: str | None
    status: str
    engine_mode: str | None
