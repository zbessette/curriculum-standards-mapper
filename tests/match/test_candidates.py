from app.store.models import Standard, Chunk
from app.match.candidates import retrieve_candidates, Candidate


def _std(id, vec):
    return Standard(id=id, framework_id=1, code=str(id), text=f"s{id}", level=1, embedding=vec)


def _chunk(id, vec):
    return Chunk(id=id, document_id=1, text=f"c{id}", location="p.1", embedding=vec)


def test_retrieves_nearest_standards_above_floor():
    standards = [_std(10, [1.0, 0.0]), _std(20, [0.0, 1.0])]
    chunks = [_chunk(1, [1.0, 0.05])]
    cands = retrieve_candidates(chunks, standards, top_k=2, floor=0.5)
    top = max(cands, key=lambda c: c.similarity)
    assert top.standard_id == 10 and top.chunk_id == 1
    assert all(c.standard_id != 20 for c in cands)


def test_skips_items_without_embeddings():
    standards = [_std(10, [1.0, 0.0]), _std(20, None)]
    chunks = [_chunk(1, [1.0, 0.0]), _chunk(2, None)]
    cands = retrieve_candidates(chunks, standards, top_k=5, floor=0.1)
    assert {(c.standard_id, c.chunk_id) for c in cands} == {(10, 1)}


def test_empty_inputs_return_empty():
    assert retrieve_candidates([], [_std(1, [1.0, 0.0])], top_k=5, floor=0.1) == []
    assert retrieve_candidates([_chunk(1, [1.0, 0.0])], [], top_k=5, floor=0.1) == []
