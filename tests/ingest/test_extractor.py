import pytest
from app.ingest.extractor import extract
from app.ingest.pdf_extractor import extract_pdf
from app.ingest.docx_extractor import extract_docx


def test_pdf_extracts_per_page_with_locations(text_pdf):
    result = extract_pdf(text_pdf)
    assert result.quality == "ok"
    assert [s.location for s in result.segments] == ["p.1", "p.2"]
    assert "configure a small office network" in result.segments[0].text


def test_scanned_pdf_flagged_needs_ocr(scanned_pdf):
    result = extract_pdf(scanned_pdf)
    assert result.quality == "needs_ocr"
    assert result.segments == []


def test_docx_extracts_paragraphs_and_tables(lesson_docx):
    result = extract_docx(lesson_docx)
    assert result.quality == "ok"
    texts = [s.text for s in result.segments]
    assert "Students configure IP addressing." in texts
    assert any("Diagram a small network topology." in t for t in texts)
    para = next(s for s in result.segments if "IP addressing" in s.text)
    assert para.location == "Unit 4: Networking"


def test_dispatch_by_extension(text_pdf, lesson_docx):
    assert extract(text_pdf).quality == "ok"
    assert extract(lesson_docx).quality == "ok"
    with pytest.raises(ValueError, match=r"\.txt"):
        extract("notes.txt")


def test_docx_dedupes_merged_table_cells(merged_cell_docx):
    out = extract_docx(merged_cell_docx)
    merged = [s for s in out.segments if "Merged objective" in s.text]
    assert len(merged) == 1  # merged cell counted once, not once per grid position
