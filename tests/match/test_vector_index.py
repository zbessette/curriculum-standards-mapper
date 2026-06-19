from app.match.vector_index import NumpyVectorIndex


def test_search_ranks_by_cosine_similarity():
    idx = NumpyVectorIndex()
    idx.add(1, [1.0, 0.0])
    idx.add(2, [0.0, 1.0])
    idx.add(3, [0.9, 0.1])

    results = idx.search([1.0, 0.0], k=2)

    ids = [r[0] for r in results]
    assert ids[0] == 1            # exact match first
    assert ids[1] == 3            # near match second
    assert results[0][1] >= results[1][1]


def test_search_on_empty_index_returns_empty():
    assert NumpyVectorIndex().search([1.0, 0.0], k=5) == []
