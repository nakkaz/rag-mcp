import io
import pytest
from rag_indexer.parsers import extract_text, SUPPORTED_EXTENSIONS


def test_txt_y_md_se_decodifican():
    assert extract_text("a.txt", "hola".encode("utf-8")) == "hola"
    assert "# Título" in extract_text("a.md", "# Título\n\ncuerpo".encode("utf-8"))


def test_docx():
    from docx import Document
    doc = Document()
    doc.add_paragraph("primera")
    doc.add_paragraph("segunda")
    buf = io.BytesIO()
    doc.save(buf)
    out = extract_text("a.docx", buf.getvalue())
    assert "primera" in out and "segunda" in out


def test_pdf_con_texto():
    pypdf = pytest.importorskip("pypdf")
    from reportlab.pdfgen import canvas  # dep de test
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(100, 700, "contenido pdf")
    c.save()
    out = extract_text("a.pdf", buf.getvalue())
    assert "contenido pdf" in out


def test_extension_desconocida_devuelve_vacio():
    assert extract_text("a.zip", b"...") == ""


def test_extensiones_soportadas():
    assert SUPPORTED_EXTENSIONS == {".txt", ".md", ".docx", ".pdf"}
