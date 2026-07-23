# mcp — servidor MCP `docs-rag`

Servidor **MCP remoto** (FastMCP sobre ASGI) que expone la búsqueda semántica y la
autoría de artículos sobre el corpus documental indexado por el proyecto hermano
`rag-indexer`. Cualquier cliente compatible con MCP (Claude Code, Cursor, GitHub
Copilot, Claude Desktop) se conecta con **una línea de configuración y un token
estático**. Las credenciales de Azure (OpenAI, Search, Blob) viven **solo en el
servidor**; el cliente nunca las ve.

```
Cliente MCP (Claude Code / Cursor / Copilot ...)
   │  HTTPS + Authorization: Bearer <MCP_API_KEY>
   ▼
servidor docs-rag (este proyecto)
   ├── auth.py    -> compara el token en tiempo constante con MCP_API_KEY; 401 si no coincide
   ├── tools/search.py
   │      buscar_documentos(query, top_k) -> embed_query + vector_search -> chunks + fuente + score
   │      consultar(pregunta)             -> RAG: recupera contexto y el LLM redacta la respuesta citando fuentes
   ├── tools/articles.py
   │      iniciar_articulo -> abre el flujo de autoría (flujo_id + playbook + borrador sintetizado)
   │      crear_articulo   -> renderiza el Markdown final, lo sube al contenedor Blob "documents"
   │                          y, si hay REINDEXER_URL configurada, dispara el reindexado
   │      revisar_articulo -> relee el artículo publicado del Blob y hace control de calidad
   ▼
Azure AI Search (lectura) · Azure OpenAI (embeddings + chat) · Blob Storage (lectura/escritura de artículos)
   │
   ▼ (opcional, si REINDEXER_URL está configurada)
rag-indexer — endpoint HTTP "reindex" del documento recién subido
```

## Herramientas expuestas

| Tool | Qué hace |
|---|---|
| `buscar_documentos` | Búsqueda semántica cruda sobre el corpus (chunks + fuente + score). |
| `consultar` | Responde una pregunta en lenguaje natural con RAG + LLM, citando las fuentes. |
| `iniciar_articulo` | Abre el flujo de autoría: sintetiza un borrador a partir del material aportado y devuelve `flujo_id` + playbook. |
| `crear_articulo` | Renderiza el Markdown final, lo sube al contenedor Blob (exige un `flujo_id` válido) y, si `REINDEXER_URL` está configurada, dispara el reindexado del documento. |
| `revisar_articulo` | Relee el artículo ya publicado y hace una revisión de calidad. |

El flujo de autoría es **socrático** (una pregunta por turno) y la revisión posterior a
la publicación es obligatoria — ver [`AGENTS.md`](../AGENTS.md) para el detalle del
comportamiento esperado del cliente.

`crear_articulo` intenta reindexar automáticamente el documento que acaba de subir
llamando al endpoint HTTP del `rag-indexer` (config `REINDEXER_URL`, opcional). Si esa
variable no está definida, o si la llamada al indexer falla, `crear_articulo` **no
falla**: el artículo queda subido igualmente y la respuesta incluye un `aviso` y la
instrucción de disparar el reindex manualmente. En ese caso, tras `crear_articulo` solo
queda `revisar_articulo` como paso siguiente obligatorio; si el reindex fue automático y
correcto, tampoco hace falta nada más que `revisar_articulo`. Los documentos subidos
**directamente al contenedor Blob** (fuera de este flujo, p.ej. un fichero externo vía
portal/`azcopy`) siguen requiriendo reindex manual siempre.

## Tabla de contenidos

1. [Arquitectura — recursos en Azure](#1-arquitectura--recursos-en-azure)
2. [Configuración local](#2-configuración-local)
3. [Arranque local](#3-arranque-local)
4. [Conexión desde un cliente MCP](#4-conexión-desde-un-cliente-mcp)
5. [Deploy opcional a Azure](#5-deploy-opcional-a-azure)
6. [Tests](#6-tests)

---

## 1. Arquitectura — recursos en Azure

El servidor **reutiliza los recursos de datos del `rag-indexer`** (Azure OpenAI, Azure
AI Search y el contenedor Blob); no provisiona nada propio salvo, opcionalmente, el
hosting en el que corre.

| Recurso | Propio del MCP | Para qué |
|---|---|---|
| Azure OpenAI | ❌ compartido con el indexer | Embeddings de la consulta (`text-embedding-3-small`) y chat de razonamiento (`gpt-5-mini`). |
| Azure AI Search | ❌ compartido con el indexer | Búsqueda vectorial de solo lectura sobre el índice `documents`. Usa la **query key**, nunca la admin key. |
| Blob Storage | ❌ compartido con el indexer | Lectura y escritura de artículos en el contenedor `documents`. |
| Hosting (local o App Service) | ✅ opcional | Sirve el proceso ASGI. Para el demo se recomienda correrlo en **local**. |

### Autenticación: token estático Bearer

El acceso lo controla un middleware ASGI propio (`rag_mcp/auth.py`): cada cliente
envía `Authorization: Bearer <MCP_API_KEY>` y el servidor lo compara en **tiempo
constante** con la variable de entorno `MCP_API_KEY`. Sin token válido → `401`. No hay
login web ni OAuth: es la mínima superficie de auth suficiente para este proyecto.

## 2. Configuración local

```powershell
cd mcp
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt pytest
```

Copia `.env.example` a `local.settings.json` (adaptando al formato que use tu entorno,
o simplemente exportando las mismas variables) y rellena los valores:

```
MCP_API_KEY=
BLOB_CONNECTION_STRING=
BLOB_CONTAINER=documents
AOAI_ENDPOINT=
AOAI_KEY=
AOAI_EMBEDDING_DEPLOYMENT=text-embedding-3-small
AOAI_CHAT_DEPLOYMENT=gpt-5-mini
SEARCH_ENDPOINT=
SEARCH_QUERY_KEY=
SEARCH_INDEX_NAME=documents
REINDEXER_URL=
```

`AOAI_CHAT_DEPLOYMENT` debe apuntar a un deployment de un modelo **GA** (no deprecado)
con cuota disponible en tu región/suscripción — por defecto `gpt-5-mini`. El servidor
(`llm_client.py`) llama al chat con `max_completion_tokens` y la `temperature` por
defecto, compatible tanto con los modelos GPT-5 como con `gpt-4o`.

`SEARCH_QUERY_KEY` debe ser la **query key** (solo lectura) del servicio de Azure AI
Search — la admin key la usa exclusivamente el `rag-indexer` para escribir el índice.
`MCP_API_KEY` es un token elegido por ti (por ejemplo, generado con
`openssl rand -hex 32`); es el valor que cada cliente enviará como Bearer.

`REINDEXER_URL` es **opcional**: es la URL completa del endpoint HTTP `reindex` del
`rag-indexer`, incluida su function key (`https://<func>.azurewebsites.net/api/reindex?code=<key>`).
Si la defines, `crear_articulo` dispara el reindexado del artículo recién subido
automáticamente; si la dejas vacía, el reindexado queda manual (dispáralo tú siguiendo
el README del `rag-indexer`).

## 3. Arranque local

```powershell
cd mcp
.venv\Scripts\python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

El endpoint MCP queda disponible en `http://127.0.0.1:8000/mcp`. Sin el header
`Authorization: Bearer <MCP_API_KEY>` correcto, cualquier petición recibe `401`.

## 4. Conexión desde un cliente MCP

Sustituye `<URL>` por `http://127.0.0.1:8000/mcp` (local) o la URL pública si has
hecho el deploy opcional, y `<MCP_API_KEY>` por el token configurado en el servidor.

### Claude Code

```bash
claude mcp add --transport http docs-rag <URL> --header "Authorization: Bearer <MCP_API_KEY>"
```

o en `.mcp.json`:

```json
{ "mcpServers": { "docs-rag": {
  "type": "http",
  "url": "<URL>",
  "headers": { "Authorization": "Bearer <MCP_API_KEY>" }
} } }
```

### GitHub Copilot / VS Code

En `.vscode/mcp.json` (workspace) o tu configuración de usuario:

```json
{
  "servers": {
    "docs-rag": {
      "type": "http",
      "url": "<URL>",
      "headers": { "Authorization": "Bearer ${input:docs_rag_key}" }
    }
  },
  "inputs": [
    { "type": "promptString", "id": "docs_rag_key", "description": "Token del MCP docs-rag", "password": true }
  ]
}
```

### Cursor y otros clientes con soporte HTTP + headers

Usa la misma forma: transporte `http`, `url` apuntando a `<URL>` y el header
`Authorization: Bearer <MCP_API_KEY>`.

No hay botón "Authenticate" ni login web: el acceso es siempre por token en la
cabecera.

## 5. Deploy opcional a Azure

Para el demo, **la forma recomendada es correr el servidor en local** (coste €0, sin
pasos adicionales). Si necesitas una URL pública, el servidor puede desplegarse a un
App Service Linux, plan **B1**:

```powershell
$RG   = "rg-rag-mcp"
$LOC  = "swedencentral"
$PLAN = "plan-docs-rag"
$APP  = "docs-rag-$(Get-Random)"

az appservice plan create --name $PLAN --resource-group $RG --is-linux --sku B1 --location $LOC
az webapp create --resource-group $RG --plan $PLAN --name $APP --runtime "PYTHON:3.11"

az webapp config set --resource-group $RG --name $APP `
  --startup-file "gunicorn -w 1 -k uvicorn.workers.UvicornWorker --bind=0.0.0.0:8000 server:app"

az webapp config appsettings set -n $APP -g $RG --settings `
  SCM_DO_BUILD_DURING_DEPLOYMENT=true `
  MCP_API_KEY="<token>" `
  BLOB_CONNECTION_STRING="<connection-string>" `
  BLOB_CONTAINER="documents" `
  AOAI_ENDPOINT="https://<tu-recurso>.openai.azure.com/" `
  AOAI_KEY="<key>" `
  AOAI_EMBEDDING_DEPLOYMENT="text-embedding-3-small" `
  AOAI_CHAT_DEPLOYMENT="gpt-5-mini" `
  SEARCH_ENDPOINT="https://<tu-search>.search.windows.net" `
  SEARCH_QUERY_KEY="<query-key>" `
  SEARCH_INDEX_NAME="documents" `
  REINDEXER_URL="<url-del-endpoint-reindex-del-indexer-con-su-?code=>"

cd mcp
python build_zip.py
az webapp deploy --resource-group $RG --name $APP --src-path build.zip --type zip
```

`SCM_DO_BUILD_DURING_DEPLOYMENT=true` es obligatorio: sin él, Azure no instala
`requirements.txt` y el proceso no arranca. Usa siempre `python build_zip.py` (nunca
`Compress-Archive`) para que el zip tenga separadores `/` compatibles con Linux.
`REINDEXER_URL` es opcional: si no la defines, el reindex tras `crear_articulo` queda
manual.

## 6. Tests

Tests unitarios con mocks/fakes sobre las tools (`buscar_documentos`, `consultar`,
`iniciar_articulo`, `crear_articulo`, `revisar_articulo`), el `ReindexClient` (mockeando
`httpx.post`) y el middleware de autenticación. Los clientes de red reales (Azure OpenAI, AI Search, Blob) se validan en
un smoke manual, no en la suite automática.

```powershell
.venv\Scripts\python -m pytest tests -v
```
