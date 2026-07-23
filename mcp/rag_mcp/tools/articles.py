# mcp/rag_mcp/tools/articles.py
import asyncio
import re
import unicodedata

from rag_mcp import templates
from rag_mcp.llm_client import chat_json

_PLAYBOOK = """Conduce un flujo SOCRÁTICO para redactar un artículo: UNA pregunta por turno,
con una breve explicación. No combines preguntas.

Ya tienes un 'borrador' (titulo, resumen, contenido, referencias) sintetizado del material
aportado. NO vuelvas a preguntar lo ya redactado. Pregunta SOLO por los 'huecos' devueltos,
uno a uno. Las secciones opcionales aceptan 'no'/'N/A'.

Cuando el usuario confirme el contenido, muestra un PREVIEW en Markdown del artículo completo
y pide confirmación explícita. Solo entonces llama a crear_articulo con el 'flujo_id', el
'titulo' y el dict 'secciones'.

Tras crear, el resultado indica reindexar y luego llamar SIEMPRE a revisar_articulo con el
'nombre_fichero' devuelto; muestra los hallazgos al usuario. La revisión no es opcional."""

_REDACTAR_SYS = (
    "Eres un redactor técnico. Te paso material de origen (notas y/o un artículo existente a "
    "editar). Redacta en español, en Markdown conciso, un artículo con: titulo, resumen, "
    "contenido y referencias. NO inventes datos que no estén en el material: si una sección "
    "no se puede completar, déjala como cadena vacía y añade su nombre a 'huecos'. "
    'Responde SOLO JSON: {"titulo": str, "resumen": str, "contenido": str, '
    '"referencias": str, "huecos": [str]}.'
)

_REVISAR_SYS = (
    "Eres un revisor de documentación. Revisas un artículo (titulo, resumen, contenido, "
    "referencias). Comprueba que esté completo, claro y bien estructurado, y que las "
    "referencias respalden el contenido. "
    'Responde SOLO JSON: {"hallazgos": [str]}.'
)


def slug(titulo):
    s = unicodedata.normalize("NFKD", titulo or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "articulo"


def make_iniciar_articulo(chat, blob, flow):
    async def iniciar_articulo(material: str = "", nombre_fichero: str = "") -> dict:
        """Arranca un artículo: sintetiza un borrador y abre el flujo de autoría.

        Fuentes (al menos una): 'material' libre del usuario, o 'nombre_fichero' de un
        artículo existente en el corpus para editarlo. Devuelve flujo_id + playbook +
        borrador (titulo, resumen, contenido, referencias) + huecos. Sigue el playbook y
        pasa el flujo_id a crear_articulo.

        Args:
            material: texto/notas de origen (opcional).
            nombre_fichero: nombre de un artículo .md existente para editarlo (opcional).
        """
        existente = ""
        if nombre_fichero:
            existente = await asyncio.to_thread(blob.read_article, nombre_fichero)
        if not material.strip() and not existente:
            return {"error": "Necesito 'material' o el 'nombre_fichero' de un artículo "
                             "existente para empezar."}
        fuentes = []
        if existente:
            fuentes.append("ARTÍCULO EXISTENTE (a editar):\n" + existente)
        if material.strip():
            fuentes.append("MATERIAL APORTADO:\n" + material.strip())
        borrador = await asyncio.to_thread(chat_json, chat, _REDACTAR_SYS, "\n\n".join(fuentes))
        return {
            "flujo_id": flow.start(),
            "playbook": _PLAYBOOK,
            "borrador": borrador,
            "huecos": borrador.get("huecos", []),
            "nombre_sugerido": nombre_fichero or "",
        }

    return iniciar_articulo


def make_crear_articulo(blob, flow, reindexer=None):
    async def crear_articulo(flujo_id: str, titulo: str, secciones: dict,
                             nombre_fichero: str = "") -> dict:
        """Renderiza el artículo en Markdown, lo sube al contenedor y lo reindexa.

        Requiere el 'flujo_id' de iniciar_articulo (rechaza si es inválido/caducado). Llama
        SOLO tras el preview y la confirmación explícita del usuario. Si el indexer está
        configurado, dispara automáticamente el reindexado del documento recién subido.
        Devuelve {source, reindexed, siguiente_paso} (+ 'aviso' si el reindex falló).

        Args:
            flujo_id: identificador devuelto por iniciar_articulo.
            titulo: título del artículo (encabezado y base del nombre de fichero).
            secciones: dict con resumen, contenido, referencias (titulo se toma del arg).
            nombre_fichero: nombre del blob a escribir; por defecto '<slug(titulo)>.md'.
        """
        if flow.pending(flujo_id) is None:
            return {"error": "flujo_id inválido o caducado.",
                    "instruccion": "Llama a iniciar_articulo y reintenta."}
        secciones = dict(secciones)
        secciones["titulo"] = titulo
        contenido = templates.render_article(secciones)
        name = nombre_fichero or f"{slug(titulo)}.md"
        await asyncio.to_thread(blob.upload_article, name, contenido)

        # Reindexado automático del documento recién subido. El .md ya está a salvo en el
        # Blob, así que un fallo del indexer no rompe la creación: se avisa y se deja el
        # fallback manual.
        reindexed, aviso = False, None
        if reindexer is not None:
            try:
                await asyncio.to_thread(reindexer.reindex_blob, name)
                reindexed = True
            except Exception as exc:
                aviso = (
                    f"El reindexado automático de '{name}' falló ({exc}). El documento está "
                    f"subido, pero aún no es consultable: dispara el reindex del indexer a "
                    f"mano (POST al endpoint reindex con {{\"blob\": \"{name}\"}})."
                )

        out = {"source": name, "reindexed": reindexed}
        if reindexed:
            out["siguiente_paso"] = (
                f"OBLIGATORIO ahora: llama a revisar_articulo con nombre_fichero='{name}' y "
                "muestra los hallazgos al usuario. La revisión no es opcional."
            )
        else:
            if aviso:
                out["aviso"] = aviso
            out["siguiente_paso"] = (
                f"OBLIGATORIO ahora: 1) dispara el reindex del indexer (HTTP) para que "
                f"'{name}' entre en el índice; 2) llama a revisar_articulo con "
                f"nombre_fichero='{name}' y muestra los hallazgos. La revisión no es opcional."
            )
        return out

    return crear_articulo


def make_revisar_articulo(blob, chat):
    async def revisar_articulo(nombre_fichero: str) -> dict:
        """Revisa la calidad de un artículo releyéndolo del corpus (contexto limpio).

        Devuelve {hallazgos}.

        Args:
            nombre_fichero: nombre del artículo .md en el contenedor.
        """
        try:
            contenido = await asyncio.to_thread(blob.read_article, nombre_fichero)
        except Exception:
            return {"error": f"No existe el artículo '{nombre_fichero}' en el corpus."}
        return await asyncio.to_thread(chat_json, chat, _REVISAR_SYS,
                                       "ARTÍCULO PUBLICADO:\n" + contenido)

    return revisar_articulo


def register_article_tools(mcp, chat, blob, flow, reindexer=None):
    mcp.tool()(make_iniciar_articulo(chat, blob, flow))
    mcp.tool()(make_crear_articulo(blob, flow, reindexer))
    mcp.tool()(make_revisar_articulo(blob, chat))
