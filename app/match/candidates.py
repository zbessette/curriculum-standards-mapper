from __future__ import annotations

from dataclasses import dataclass

from app.match.vector_index import NumpyVectorIndex
from app.store.models import Chunk, Standard


@dataclass
class Candidate:
    standard_id: int
    chunk_id: int
    similarity: float


def retrieve_candidates(chunks: list[Chunk], standards: list[Standard], *,
                        top_k: int, floor: float) -> list[Candidate]:
    index = NumpyVectorIndex()
    for standard in standards:
        if standard.embedding is not None:
            index.add(standard.id, standard.embedding)

    candidates: list[Candidate] = []
    for chunk in chunks:
        if chunk.embedding is None:
            continue
        for standard_id, similarity in index.search(chunk.embedding, top_k):
            if similarity >= floor:
                candidates.append(Candidate(standard_id=standard_id,
                                            chunk_id=chunk.id, similarity=similarity))
    return candidates
