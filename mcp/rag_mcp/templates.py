# mcp/rag_mcp/templates.py
from pathlib import Path

from jinja2 import Template

_DIR = Path(__file__).resolve().parent.parent / "templates"

_SECCIONES = ("titulo", "resumen", "contenido", "referencias")


def render_article(secciones):
    """Renderiza el artículo (Markdown) a partir de un dict de secciones.

    El contenido es Markdown y va crudo. Las secciones ausentes quedan vacías.
    """
    tpl = Template((_DIR / "article.md").read_text(encoding="utf-8"))
    datos = {k: "" for k in _SECCIONES}
    datos.update({k: ("" if v is None else v) for k, v in secciones.items()})
    return tpl.render(**datos)
