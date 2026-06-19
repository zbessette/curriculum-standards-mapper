import docx
import pytest


@pytest.fixture
def sample_docx(tmp_path):
    """A tiny doc mirroring the real structure, including a decoy section."""
    doc = docx.Document()

    doc.add_paragraph("Introduction", style="Heading 2")
    doc.add_paragraph("Intro text — not a standard.", style="Normal")

    doc.add_paragraph("Technical & Integrated Academic Standards", style="Heading 2")
    doc.add_paragraph("Standard 7: Fundamentals of Networking", style="Heading 3")
    doc.add_paragraph("Students will be able to configure small", style="Normal")
    doc.add_paragraph("office networks.", style="Normal")
    doc.add_paragraph("Aligned Credentials: CompTIA Network+", style="Normal")
    doc.add_paragraph("Skills:", style="Normal")
    doc.add_paragraph("Configure IP addressing and subnetting.", style="Normal")
    doc.add_paragraph("Diagram a small network topology.", style="List Paragraph")

    doc.add_paragraph("Standard 8: Fundamentals of Cybersecurity", style="Heading 3")
    doc.add_paragraph("Students will be able to apply security basics.", style="Normal")
    doc.add_paragraph("Skills:", style="Normal")
    doc.add_paragraph("Explain incident response procedures.", style="Normal")

    # Decoy: a non-"Standards" section that repeats a Standard heading.
    doc.add_paragraph("Sample Performance Tasks", style="Heading 2")
    doc.add_paragraph("Standard 7: Fundamentals of Networking", style="Heading 3")
    doc.add_paragraph("Build a sample network (a task, not a standard).", style="Normal")

    path = tmp_path / "sample.docx"
    doc.save(str(path))
    return path
