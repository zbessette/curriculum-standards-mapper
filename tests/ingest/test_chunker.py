from app.ingest.models import Segment
from app.ingest.chunker import chunk_segments


def test_short_segments_pass_through_grouped_by_location():
    segs = [Segment("alpha", "p.1"), Segment("beta", "p.1"), Segment("gamma", "p.2")]
    out = chunk_segments(segs, max_chars=800, overlap=100)
    assert [(c.text, c.location) for c in out] == [
        ("alpha\nbeta", "p.1"),
        ("gamma", "p.2"),
    ]


def test_long_text_is_windowed_with_overlap():
    text = "x" * 1000
    out = chunk_segments([Segment(text, "p.1")], max_chars=400, overlap=100)
    assert len(out) == 3
    assert all(len(c.text) <= 400 for c in out)
    assert all(c.location == "p.1" for c in out)
    assert out[0].text[-50:] == out[1].text[200:250]


def test_empty_input_returns_empty():
    assert chunk_segments([], max_chars=400, overlap=100) == []
