# mcp/tests/test_templates.py
from rag_mcp.templates import render_article


def test_render_article_incluye_secciones():
    md = render_article({"titulo": "Mi Doc", "resumen": "resumen aquí",
                         "contenido": "cuerpo", "referencias": "[1] x"})
    assert "# Mi Doc" in md
    assert "resumen aquí" in md
    assert "## Contenido" in md and "cuerpo" in md
    assert "## Referencias" in md and "[1] x" in md


def test_secciones_ausentes_quedan_vacias():
    md = render_article({"titulo": "Solo Título"})
    assert "# Solo Título" in md   # no lanza por claves ausentes
