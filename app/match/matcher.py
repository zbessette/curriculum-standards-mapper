from __future__ import annotations

import sqlite3
from collections import defaultdict

from app.match.candidates import retrieve_candidates
from app.match.confidence import band_from_similarity, band_from_verdict
from app.match.verify import verify_pair
from app.store import dao


def resolve_engine_mode(requested: str, *, chat_available: bool) -> str:
    if requested == "auto":
        return "thorough" if chat_available else "fast"
    return requested


def match_course(conn: sqlite3.Connection, *, course_id: int, framework_id: int,
                 engine_mode: str, settings, chat_client=None) -> int:
    """Match a course's chunks to a framework's leaf standards and store suggestions.

    Idempotent: refreshes only `pending` rows; never overwrites accept/reject decisions.
    Returns the number of suggestions written.
    """
    standards = [s for s in dao.list_standards(conn, framework_id)
                 if s.level == 1 and s.embedding is not None]
    chunks = [c for c in dao.list_course_chunks(conn, course_id) if c.embedding is not None]

    candidates = retrieve_candidates(chunks, standards,
                                     top_k=settings.top_k, floor=settings.sim_floor)

    standard_text = {s.id: s.text for s in standards}
    chunk_text = {c.id: c.text for c in chunks}

    records: list[tuple] = []
    for cand in candidates:
        if engine_mode == "thorough":
            verdict, rationale = verify_pair(
                chat_client, chunk_text[cand.chunk_id], standard_text[cand.standard_id]
            )
            band = band_from_verdict(verdict, cand.similarity, high=settings.sim_high)
            if band is None:
                continue
            records.append((cand.standard_id, cand.chunk_id, cand.similarity,
                            verdict, rationale, band))
        else:  # fast
            band = band_from_similarity(cand.similarity, high=settings.sim_high,
                                        med=settings.sim_med)
            records.append((cand.standard_id, cand.chunk_id, cand.similarity,
                            None, None, band))

    by_standard: dict[int, list[tuple]] = defaultdict(list)
    for record in records:
        by_standard[record[0]].append(record)
    kept: list[tuple] = []
    for standard_records in by_standard.values():
        standard_records.sort(key=lambda r: r[2], reverse=True)
        kept.extend(standard_records[: settings.evidence_per_standard])

    written = 0
    with conn:
        dao.delete_pending_suggestions_for_course(conn, course_id)
        decided = {(s.standard_id, s.chunk_id)
                   for s in dao.list_suggestions_for_course(conn, course_id)}
        for standard_id, chunk_id, similarity, verdict, rationale, band in kept:
            if (standard_id, chunk_id) in decided:
                continue
            dao.insert_suggestion(
                conn, course_id=course_id, standard_id=standard_id, chunk_id=chunk_id,
                similarity=similarity, verdict=verdict, rationale=rationale,
                confidence_band=band, status="pending", engine_mode=engine_mode,
            )
            written += 1
    return written
