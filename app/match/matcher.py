from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from typing import Protocol

from app.llm.client import ChatClient
from app.match.candidates import retrieve_candidates
from app.match.confidence import band_from_similarity, band_from_verdict
from app.match.verify import verify_pair
from app.store import dao


class MatchSettings(Protocol):
    sim_high: float
    sim_med: float
    sim_floor: float
    top_k: int
    evidence_per_standard: int


@dataclass
class _MatchRecord:
    standard_id: int
    chunk_id: int
    similarity: float
    verdict: str | None
    rationale: str | None
    band: str


def resolve_engine_mode(requested: str, *, chat_available: bool) -> str:
    if requested == "auto":
        return "thorough" if chat_available else "fast"
    return requested


def match_course(conn: sqlite3.Connection, *, course_id: int, framework_id: int,
                 engine_mode: str, settings: MatchSettings,
                 chat_client: ChatClient | None = None) -> int:
    """Match a course's chunks to a framework's leaf standards and store suggestions.

    Idempotent: refreshes only `pending` rows; never overwrites accept/reject decisions.
    Returns the number of suggestions written.
    """
    if engine_mode == "thorough" and chat_client is None:
        raise ValueError("chat_client is required when engine_mode='thorough'")
    standards = [s for s in dao.list_standards(conn, framework_id)
                 if s.level == 1 and s.embedding is not None]
    chunks = [c for c in dao.list_course_chunks(conn, course_id) if c.embedding is not None]

    candidates = retrieve_candidates(chunks, standards,
                                     top_k=settings.top_k, floor=settings.sim_floor)

    standard_text = {s.id: s.text for s in standards}
    chunk_text = {c.id: c.text for c in chunks}

    records: list[_MatchRecord] = []
    for cand in candidates:
        if engine_mode == "thorough":
            verdict, rationale = verify_pair(
                chat_client, chunk_text[cand.chunk_id], standard_text[cand.standard_id]
            )
            band = band_from_verdict(verdict, cand.similarity, high=settings.sim_high)
            if band is None:
                continue
            records.append(_MatchRecord(cand.standard_id, cand.chunk_id, cand.similarity,
                                        verdict, rationale, band))
        else:  # fast
            band = band_from_similarity(cand.similarity, high=settings.sim_high,
                                        med=settings.sim_med)
            records.append(_MatchRecord(cand.standard_id, cand.chunk_id, cand.similarity,
                                        None, None, band))

    by_standard: dict[int, list[_MatchRecord]] = defaultdict(list)
    for record in records:
        by_standard[record.standard_id].append(record)
    kept: list[_MatchRecord] = []
    for standard_records in by_standard.values():
        standard_records.sort(key=lambda r: r.similarity, reverse=True)
        kept.extend(standard_records[: settings.evidence_per_standard])

    written = 0
    with conn:
        dao.delete_pending_suggestions_for_course(conn, course_id)
        decided = {(s.standard_id, s.chunk_id)
                   for s in dao.list_suggestions_for_course(conn, course_id)}
        for rec in kept:
            if (rec.standard_id, rec.chunk_id) in decided:
                continue
            dao.insert_suggestion(
                conn, course_id=course_id, standard_id=rec.standard_id, chunk_id=rec.chunk_id,
                similarity=rec.similarity, verdict=rec.verdict, rationale=rec.rationale,
                confidence_band=rec.band, status="pending", engine_mode=engine_mode,
            )
            written += 1
    return written
