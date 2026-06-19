from app.ingest.ingest_cli import build_report_line


def test_build_report_line():
    line = build_report_line(filename="u4.pdf", quality="ok", n_chunks=12)
    assert "u4.pdf" in line
    assert "ok" in line
    assert "12" in line
