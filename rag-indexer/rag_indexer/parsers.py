"""Extracción de texto plano de los formatos soportados.

Los PDF con capa de texto se extraen con pypdf; los PDF escaneados (sin capa de
texto) devuelven cadena vacía y se registran con aviso (no se indexan). Las
extensiones no soportadas devuelven cadena vacía.
"""
import io
import logging
from pathlib import PurePosixPath

SUPPORTED_EXTENSIONS = {".txt", ".md", ".docx", ".pdf"}


def _ext(name):
    return PurePosixPath(name).suffix.lower()


def _text(content):
    return content.decode("utf-8", errors="replace")


def _docx(content):
    from docx import Document
    doc = Document(io.BytesIO(content))
    return "\n".join(p.text for p in doc.paragraphs if p.text)


def _pdf(name, content):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    pages = [(p.extract_text() or "") for p in reader.pages]
    text = "\n".join(pages).strip()
    if not text:
        logging.warning("[OMITIDO] %s: PDF sin capa de texto (¿escaneado?)", name)
    return text


def extract_text(name, content):
    """Devuelve el texto plano de un documento según su extensión. '' si no se soporta."""
    ext = _ext(name)
    if ext in (".txt", ".md"):
        return _text(content).strip()
    if ext == ".docx":
        return _docx(content).strip()
    if ext == ".pdf":
        return _pdf(name, content)
    logging.warning("[OMITIDO] %s: extensión no soportada", name)
    return ""
