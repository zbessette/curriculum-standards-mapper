import docx
import pymupdf
import pytest


@pytest.fixture
def text_pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Lesson 4.2: configure a small office network.")
    doc.new_page().insert_text((72, 72), "Lesson 4.3: firewalls and incident response.")
    path = tmp_path / "unit4.pdf"
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def scanned_pdf(tmp_path):
    """A PDF with a page but no text layer (simulates a scan)."""
    doc = pymupdf.open()
    doc.new_page()  # blank page, no text
    path = tmp_path / "scan.pdf"
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def lesson_docx(tmp_path):
    doc = docx.Document()
    doc.add_paragraph("Unit 4: Networking", style="Heading 1")
    doc.add_paragraph("Students configure IP addressing.", style="Normal")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Objective"
    table.rows[0].cells[1].text = "Diagram a small network topology."
    path = tmp_path / "lesson.docx"
    doc.save(str(path))
    return path


@pytest.fixture
def merged_cell_docx(tmp_path):
    doc = docx.Document()
    doc.add_paragraph("Plan", style="Heading 1")
    table = doc.add_table(rows=1, cols=2)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = "Merged objective"
    path = tmp_path / "merged.docx"
    doc.save(str(path))
    return path
