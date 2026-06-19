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
    text = "abcdefghij" * 100  # 1000 distinguishable chars (no whitespace)
    out = chunk_segments([Segment(text, "p.1")], max_chars=400, overlap=100)
    # step = 400 - 100 = 300 -> windows at 0, 300, 600 (last covers to end)
    assert len(out) == 3
    assert all(len(c.text) <= 400 for c in out)
    assert all(c.location == "p.1" for c in out)
    # consecutive windows share exactly `overlap` (100) chars
    assert out[0].text[-100:] == out[1].text[:100]
    assert out[1].text[-100:] == out[2].text[:100]


def test_empty_input_returns_empty():
    assert chunk_segments([], max_chars=400, overlap=100) == []


def test_overlap_is_exact_even_with_whitespace():
    text = " ".join(f"w{i:04d}" for i in range(250))  # ~1500 chars, spaces throughout
    out = chunk_segments([Segment(text, "p.1")], max_chars=400, overlap=100)
    assert len(out) >= 3
    for a, b in zip(out, out[1:]):
        assert a.text[-100:] == b.text[:100]  # exact 100-char overlap across spaces
