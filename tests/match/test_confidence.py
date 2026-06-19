from app.match.confidence import band_from_similarity, band_from_verdict


def test_band_from_similarity():
    assert band_from_similarity(0.9, high=0.8, med=0.68) == "high"
    assert band_from_similarity(0.7, high=0.8, med=0.68) == "med"
    assert band_from_similarity(0.6, high=0.8, med=0.68) == "low"


def test_band_from_verdict():
    assert band_from_verdict("no", 0.99, high=0.8) is None
    assert band_from_verdict("yes", 0.85, high=0.8) == "high"
    assert band_from_verdict("yes", 0.7, high=0.8) == "med"
    assert band_from_verdict("partial", 0.9, high=0.8) == "med"
    assert band_from_verdict("partial", 0.6, high=0.8) == "low"
    assert band_from_verdict("", 0.9, high=0.8) == "low"
