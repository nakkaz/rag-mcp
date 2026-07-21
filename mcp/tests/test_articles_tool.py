# mcp/tests/test_articles_tool.py
import asyncio
from rag_mcp.flow import FlowStore
from rag_mcp.tools.articles import (
    make_iniciar_articulo, make_crear_articulo, make_revisar_articulo, slug,
)


class _Chat:
    def __init__(self, payload): self.payload = payload
    def complete(self, system, user): return self.payload


class _Blob:
    def __init__(self): self.store = {}
    def upload_article(self, name, md): self.store[name] = md
    def read_article(self, name): return self.store[name]


def test_slug():
    assert slug("Mi Título Ñandú!") == "mi-titulo-nandu"


def test_iniciar_exige_material_o_path():
    flow = FlowStore()
    fn = make_iniciar_articulo(_Chat("{}"), _Blob(), flow)
    out = asyncio.run(fn())
    assert "error" in out


def test_iniciar_devuelve_flujo_y_borrador():
    flow = FlowStore()
    chat = _Chat('{"titulo": "T", "resumen": "R", "contenido": "C", '
                 '"referencias": "", "huecos": ["referencias"]}')
    fn = make_iniciar_articulo(chat, _Blob(), flow)
    out = asyncio.run(fn(material="unas notas"))
    assert out["borrador"]["titulo"] == "T"
    assert out["huecos"] == ["referencias"]
    assert flow.pending(out["flujo_id"]) == []


def test_crear_rechaza_flujo_invalido():
    flow = FlowStore()
    fn = make_crear_articulo(_Blob(), flow)
    out = asyncio.run(fn(flujo_id="nope", titulo="T", secciones={}))
    assert "error" in out


def test_crear_sube_markdown_y_pide_reindex():
    flow = FlowStore(); blob = _Blob()
    fid = flow.start()
    fn = make_crear_articulo(blob, flow)
    out = asyncio.run(fn(flujo_id=fid, titulo="Mi Doc",
                         secciones={"resumen": "r", "contenido": "c"}))
    assert out["source"] == "mi-doc.md"
    assert "# Mi Doc" in blob.store["mi-doc.md"]
    assert "reindex" in out["siguiente_paso"].lower()


def test_revisar_relee_del_blob():
    blob = _Blob(); blob.store["mi-doc.md"] = "# Mi Doc\n\ncuerpo"
    chat = _Chat('{"hallazgos": ["falta ejemplo"]}')
    fn = make_revisar_articulo(blob, chat)
    out = asyncio.run(fn("mi-doc.md"))
    assert out["hallazgos"] == ["falta ejemplo"]
