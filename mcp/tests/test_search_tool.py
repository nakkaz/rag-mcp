# mcp/tests/test_search_tool.py
import asyncio
from rag_mcp.tools.search import make_buscar_documentos, make_consultar


class _Embedder:
    def embed_query(self, text): return [0.1, 0.2]


class _Store:
    def vector_search(self, vec, k):
        return [{"content": "frag", "source": "a.md", "score": 0.7}]


class _Chat:
    def complete(self, system, user): return '{"respuesta": "ok", "fuentes": ["a.md"]}'


def test_buscar_documentos_recorta_top_k():
    fn = make_buscar_documentos(_Embedder(), _Store())
    out = asyncio.run(fn("consulta", top_k=99))
    assert out[0]["source"] == "a.md" and out[0]["score"] == 0.7


def test_consultar_devuelve_respuesta_con_fuentes():
    buscar = make_buscar_documentos(_Embedder(), _Store())
    fn = make_consultar(_Chat(), buscar)
    out = asyncio.run(fn("¿qué es X?"))
    assert out["respuesta"] == "ok" and "a.md" in out["fuentes"]
