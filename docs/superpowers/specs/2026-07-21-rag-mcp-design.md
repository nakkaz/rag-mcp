# rag-mcp — Diseño del sistema

- **Estado:** aprobado
- **Fecha:** 2026-07-21
- **Autor:** Rubén Polo

## 1. Propósito

`rag-mcp` es un sistema de **Retrieval-Augmented Generation (RAG) documental** con un
**servidor MCP** asociado que permite a cualquier cliente compatible (Claude Code,
Cursor, GitHub Copilot, Claude Desktop) **crear documentos** y **consultarlos** en
lenguaje natural sobre un corpus indexado.

El sistema resuelve dos necesidades:

1. **Ingesta y búsqueda semántica** de un corpus documental heterogéneo
   (`.txt`, `.md`, `.docx`, `.pdf`) mediante embeddings vectoriales.
2. **Autoría asistida por LLM**: crear artículos nuevos con un flujo guiado
   (socrático) y una revisión de calidad, publicándolos en el mismo corpus para que
   queden inmediatamente indexables.

El foco del proyecto es demostrar un pipeline RAG completo y un servidor MCP limpio,
operables con **coste próximo a cero** en Azure.

## 2. Alcance

**Dentro de alcance:**

- Almacenamiento de documentos en Azure Blob Storage.
- Indexación de `.txt`, `.md`, `.docx` y `.pdf` (con capa de texto) en Azure AI Search.
- Un servidor MCP con cinco herramientas: búsqueda cruda, consulta RAG+LLM, y el
  trío de autoría (iniciar / crear / revisar artículo).
- Autenticación por token estático (Bearer).
- Reindexado bajo demanda (HTTP).

**Fuera de alcance (no-goals):**

- OCR de PDF escaneados (sin capa de texto). Se detectan y se omiten con aviso.
- Gestión de usuarios/roles, multi-tenant, o control de acceso por documento.
- Reindexado automático por eventos (se hace bajo demanda).
- Interfaz gráfica propia: el consumo es vía cliente MCP.

## 3. Arquitectura

```
  Documentos (.txt/.md/.docx/.pdf)
  subidos vía portal / azcopy / script ──┐
                                          ▼
   crear_articulo ────sube .md────►  Azure Blob Storage
                                     contenedor "documents"
                                          │  (lee blobs)
                                          ▼
                                  rag-indexer (Azure Function, Consumption)
                                  parse → chunk → embed
                                  disparo: HTTP manual
                                          │  upsert / prune
                                          ▼
                                  Azure AI Search (tier Free)
                                  índice "documents" (chunks + vector)
                                          │  vector_search (solo lectura)
   Cliente MCP ──Bearer <API_KEY>───►  rag-mcp (local o App Service)
   (Claude / Cursor / Copilot)         buscar_documentos, consultar,
                                       iniciar_articulo, crear_articulo, revisar_articulo
```

Tres componentes con responsabilidades aisladas y comunicación por interfaces
bien definidas:

| Componente | Responsabilidad | Depende de |
|---|---|---|
| **Blob Storage** (contenedor `documents`) | Fuente de verdad de los documentos. | — |
| **rag-indexer** (Azure Function) | Parsear, trocear, vectorizar y sincronizar el índice con el contenedor. | Blob Storage, Azure OpenAI (embeddings), Azure AI Search (escritura). |
| **rag-mcp** (servidor MCP) | Exponer las tools de búsqueda y autoría a los clientes. | Azure AI Search (lectura), Azure OpenAI (embeddings + chat), Blob Storage (escritura/lectura de artículos). |

### 3.1 Flujos de datos

**Crear un artículo:**

1. `iniciar_articulo` abre un flujo (`flujo_id`), devuelve el playbook socrático y un
   template neutro.
2. El cliente conduce el Q&A (una pregunta por turno); el servidor sintetiza el borrador
   con el LLM.
3. `crear_articulo` renderiza el markdown final y lo **sube al contenedor Blob**. Acto
   seguido, si el servidor tiene configurado el indexer (`REINDEXER_URL`), dispara él mismo
   el reindexado del documento recién subido (HTTP, vía `ReindexClient`); si no está
   configurado, o si esa llamada falla, la autoría **no se rompe**: el artículo queda
   subido igual y la respuesta incluye un `aviso` junto con la instrucción de reindexar a
   mano. En ambos casos devuelve `siguiente_paso`, que siempre exige `revisar_articulo`
   (y, solo si el reindex no se disparó o falló, también el reindex manual antes).
4. El documento queda consultable en cuanto el reindexado (automático o manual) termina.
5. `revisar_articulo` re-lee el blob (fuente de verdad) y hace control de calidad.

**Ingerir documentos externos:**

1. Se suben ficheros al contenedor `documents` (portal, `azcopy`, script).
2. Se dispara el endpoint HTTP de reindexado.
3. El indexer parsea, trocea, vectoriza y hace upsert; poda del índice los chunks cuyo
   blob ya no exista.

**Consultar:**

- `buscar_documentos` → búsqueda vectorial → chunks + fuente + score.
- `consultar` → RAG: recupera contexto y el LLM del servidor redacta una respuesta citando
  las fuentes.

## 4. Componente: rag-indexer

Azure Function (Python 3.11, plan Consumption). Módulos:

- **`config.py`** — variables de entorno (Blob, AOAI, Search) + carga de `local.settings.json`
  en local + `ensure_required()`.
- **`blob_client.py`** — `BlobStore`: `list_blobs()`, `read_blob(nombre) -> bytes`.
- **`parsers.py`** — `extract_text(nombre, contenido: bytes) -> str`, con dispatch por
  extensión:
  - `.txt` / `.md`: decode UTF-8 (se conserva el markdown como texto).
  - `.docx`: `python-docx` (concatena párrafos).
  - `.pdf`: `pypdf` (texto por página). Si el PDF no tiene capa de texto, devuelve vacío y
    se registra un aviso (no se indexa).
  - Extensión desconocida: se omite con aviso.
- **`chunking.py`** — `chunk_text(texto, size, overlap)` puro, con solape.
- **`embeddings_client.py`** — `Embedder.embed(textos)` contra Azure OpenAI
  (`text-embedding-3-small`, 1536 dims).
- **`search_client.py`** — `SearchStore`: `ensure_index()`, `upsert(docs)`,
  `ids_by_source(nombre)`, `all_ids()`, `delete_ids(ids)`.
- **`reindex.py`** — `Reindexer` (orquestador con inyección de dependencias):
  - `rebuild()`: lista blobs → para cada uno parse → chunk → embed → upsert; poda los
    chunks cuyo blob ya no existe.
  - `reindex_blob(nombre)`: reindexa un único blob.
- **`function_app.py`** — endpoint HTTP `reindex` (`POST`): body vacío = rebuild completo;
  `{"blob": "<nombre>"}` = reindexa uno.

**Esquema del índice `documents`:**

| Campo | Tipo | Notas |
|---|---|---|
| `id` | key (string) | `<nombre_blob_saneado>_<índice_chunk>`; alfabeto válido de Search (`A-Za-z0-9_-=`). |
| `content` | string, searchable | Texto del chunk. |
| `vector` | Collection(Single), 1536 dims | Embedding del chunk (HNSW, cosine). |
| `source` | string, filterable | Nombre del blob (citable). |
| `title` | string, searchable | Título derivado del nombre o metadatos. |
| `chunk_index` | int | Posición del chunk dentro del documento. |

## 5. Componente: rag-mcp

Servidor MCP remoto (FastMCP + ASGI, servido con uvicorn/gunicorn). Módulos:

- **`server.py`** — ensambla FastMCP + clientes + middleware de auth → app ASGI.
- **`config.py`** — env vars: `MCP_API_KEY`, `BLOB_CONNECTION_STRING`,
  `BLOB_CONTAINER=documents`, `AOAI_*`, `SEARCH_*` (índice `documents`), y
  `REINDEXER_URL` (opcional: URL completa del endpoint `reindex` del indexer, con su
  function key; si no se define, no se añade a `ensure_required` y el reindexado tras
  `crear_articulo` queda manual).
- **`auth.py`** — `TokenAuthMiddleware`: exige `Authorization: Bearer <token>` y lo compara
  en tiempo constante con `MCP_API_KEY`. `401` si falta o no coincide.
- **`embeddings_client.py`** — `Embedder.embed_query(texto)` (Azure OpenAI).
- **`search_client.py`** — `SearchStore.vector_search(vector, top_k)` (solo lectura).
- **`blob_client.py`** — `BlobWriter.upload_article(nombre, markdown)` y
  `read_article(nombre)`.
- **`llm_client.py`** — razonamiento server-side vía Azure OpenAI chat (`gpt-5-mini`). Usa
  `max_completion_tokens` y la `temperature` por defecto (en vez de `max_tokens` y una
  `temperature` personalizada) para ser compatible con los modelos GPT-5 (también funciona
  así con `gpt-4o`).
- **`flow.py`** — estado del flujo socrático (`flujo_id`); `crear_articulo` exige un
  `flujo_id` válido de `iniciar_articulo`.
- **`templates.py`** — lee `templates/` y renderiza el artículo.
- **`reindex_client.py`** — `ReindexClient.reindex_blob(nombre)`: dispara por HTTP el
  reindexado de un blob concreto contra la `REINDEXER_URL` configurada. Opcional: solo se
  instancia si `REINDEXER_URL` está definida.
- **`tools/search.py`** — `buscar_documentos(query, top_k)`, `consultar(pregunta)`.
- **`tools/articles.py`** — `iniciar_articulo`, `crear_articulo` (con reindex automático
  opcional vía `ReindexClient` + fallback manual), `revisar_articulo`.

**Template del artículo (`templates/article.md`):** neutro y configurable, con secciones
por defecto: Título, Resumen, Contenido, Referencias. No se impone un dominio concreto.

**Herramientas expuestas:**

| Tool | Qué hace |
|---|---|
| `buscar_documentos` | Búsqueda semántica cruda sobre el corpus (chunks + fuente + score). |
| `consultar` | Responde una pregunta con RAG + LLM, citando fuentes. |
| `iniciar_articulo` | Abre el flujo de autoría (devuelve `flujo_id` + playbook + template). |
| `crear_articulo` | Renderiza el markdown y lo sube al contenedor Blob. |
| `revisar_articulo` | Re-lee el artículo del Blob y hace control de calidad. |

## 6. Autenticación

Token estático compartido. El cliente envía `Authorization: Bearer <MCP_API_KEY>`. El
servidor lo compara en tiempo constante con la variable de entorno `MCP_API_KEY`. Sin token
válido → `401`. No hay login web, OAuth ni gestión de usuarios (fuera de alcance para el
entregable).

## 7. Recursos de Azure y coste

| Recurso | Tier | Coste aprox. |
|---|---|---|
| Azure AI Search | **Free (F)** | €0 (límites: 50 MB, 3 índices, sin semantic ranker). |
| Azure OpenAI | S0 | Céntimos: `text-embedding-3-small` (embeddings) + `gpt-5-mini` (chat). |
| Blob Storage | Standard LRS | Céntimos. Reutiliza la cuenta de la Function; contenedor `documents`. |
| Azure Function | Consumption | ~€0 en reposo (pago por ejecución). |
| rag-mcp | **Local** (recomendado) / App Service B1 opcional | €0 en local. |

**Coste objetivo: prácticamente €0.** Azure AI Search Free soporta búsqueda vectorial; sus
límites son suficientes para el corpus del proyecto. El servidor MCP se ejecuta en local
para el demo (con el token estático); el despliegue en App Service queda documentado como
opción.

## 8. Testing

Tests unitarios con mocks/fakes (sin red):

- `parsers`: fixtures pequeños de cada formato (`.txt`, `.md`, `.docx`, `.pdf`) + PDF sin
  texto (caso de omisión).
- `blob_client` (indexer y MCP): mock del SDK de Blob.
- `reindex`: rebuild y reindex_blob sobre un `BlobStore` fake; verificación de upsert y poda.
- `chunking`: solape y límites (lógica pura).
- `auth`: token válido, ausente e incorrecto.
- `tools/search`: `buscar_documentos` y `consultar` con `Embedder`/`SearchStore` fake.
- `tools/articles`: `crear_articulo` con `BlobWriter` mockeado; flujo `flujo_id`.

Los clientes de red reales (Azure OpenAI, AI Search, Blob) se validan en un smoke E2E manual.

## 9. Estructura del repositorio

```
rag-mcp/
  README.md
  AGENTS.md / CLAUDE.md          reglas para agentes IA (autoría + consulta)
  docs/
    superpowers/specs/           este spec
    superpowers/plans/           plan de implementación
    (guías de setup y deploy)
  mcp/
    server.py  build_zip.py  requirements.txt  conftest.py
    rag_mcp/
      config.py auth.py embeddings_client.py search_client.py
      blob_client.py llm_client.py flow.py templates.py
      tools/ search.py articles.py
    templates/ article.md
    tests/
  rag-indexer/
    function_app.py  host.json  requirements.txt  conftest.py
    rag_indexer/
      config.py chunking.py embeddings_client.py search_client.py
      blob_client.py parsers.py reindex.py
    tests/
```

## 10. Decisiones de diseño

- **Function propia (no indexer nativo de Search):** control total del parsing y el chunking,
  y un pipeline explícito y demostrable.
- **Reindexado bajo demanda (HTTP):** determinista y sin coste en reposo; adecuado para un
  demo. Sigue siendo HTTP en todos los casos, pero en el flujo de autoría `crear_articulo`
  lo dispara automáticamente contra el `rag-indexer` cuando `REINDEXER_URL` está
  configurada (con fallback manual si falla o no está configurada); la ingesta de
  documentos externos subidos directamente al contenedor Blob sigue siendo siempre manual.
  Un trigger por eventos queda como evolución futura.
- **Token estático:** mínima superficie de auth suficiente para el entregable.
- **Azure OpenAI (no modelos locales):** integración Azure-nativa coherente y coste ínfimo.
- **Modelo `mini` GA barato para el chat (`gpt-5-mini`)** en lugar de `gpt-4o`, por coste.
