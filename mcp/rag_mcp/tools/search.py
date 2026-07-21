# mcp/rag_mcp/tools/search.py
import asyncio

from rag_mcp.llm_client import chat_json

_CONSULTAR_SYS = (
    "Eres un asistente que responde preguntas basándote SOLO en los fragmentos de "
    "documentos aportados. No inventes: si la respuesta no está en los fragmentos, dilo. "
    "Cita las fuentes usadas por su nombre de fichero. "
    'Responde SOLO JSON: {"respuesta": str, "fuentes": [str]}.'
)


def make_buscar_documentos(embedder, store):
    async def buscar_documentos(query: str, top_k: int = 5) -> list[dict]:
        """Busca fragmentos relevantes en el corpus documental (RAG).

        Devuelve los fragmentos más relevantes con el nombre del documento de origen
        para poder citarlo.

        Args:
            query: pregunta o palabras clave en lenguaje natural.
            top_k: número de fragmentos a devolver (entre 1 y 10).

        Returns:
            Lista de dicts con content (texto), source (nombre del documento) y score.
        """
        top_k = max(1, min(top_k, 10))
        vec = await asyncio.to_thread(embedder.embed_query, query)
        hits = await asyncio.to_thread(store.vector_search, vec, top_k)
        return [{"content": h["content"], "source": h["source"], "score": h["score"]} for h in hits]

    return buscar_documentos


def make_consultar(chat, buscar_documentos):
    async def consultar(pregunta: str) -> dict:
        """Responde una pregunta con RAG: recupera contexto del corpus y redacta la respuesta.

        Devuelve {respuesta, fuentes}. Úsala cuando el usuario haga una pregunta en lenguaje
        natural sobre el contenido de los documentos.
        """
        hits = await buscar_documentos(pregunta, top_k=5)
        fragmentos = "\n".join(f"- {h['content']} (fuente: {h['source']})" for h in hits)
        user = f"PREGUNTA: {pregunta}\n\nFRAGMENTOS:\n{fragmentos}"
        return await asyncio.to_thread(chat_json, chat, _CONSULTAR_SYS, user)

    return consultar


def register_search_tools(mcp, embedder, store, chat):
    buscar = make_buscar_documentos(embedder, store)
    mcp.tool()(buscar)
    mcp.tool()(make_consultar(chat, buscar))
    return buscar
