# rag-indexer — Azure Function

Pipeline de ingesta del RAG documental: parsea, trocea y vectoriza los documentos de un
contenedor de Azure Blob Storage y sincroniza el resultado con un índice de Azure AI
Search. El disparo es **bajo demanda vía HTTP** (sin trigger automático).

```
Azure Blob Storage (contenedor "documents")
          │  list_blobs / download_blob
          ▼
   rag-indexer (Azure Function, plan Consumption)
     parsers.py     -> extrae texto según extensión (.txt/.md/.docx/.pdf)
     chunking.py    -> trocea el texto con solape
     embeddings_client.py -> vectoriza cada chunk (Azure OpenAI)
     search_client.py     -> upsert/borrado en el índice
     reindex.py     -> orquesta: rebuild completo o un único blob; poda huérfanos
          │
          ▼
   Azure AI Search (tier Free)
   índice "documents": chunks + vector + fuente
```

La función **solo indexa**. La consulta del índice la hace el servidor MCP (`mcp/`).

## Tabla de contenidos

1. [Arquitectura y recursos de Azure](#1-arquitectura-y-recursos-de-azure)
2. [Provisión inicial](#2-provisión-inicial)
3. [Configuración local](#3-configuración-local)
4. [Disparar el reindexado](#4-disparar-el-reindexado)
5. [Formatos soportados](#5-formatos-soportados)
6. [Tests](#6-tests)

---

## 1. Arquitectura y recursos de Azure

| Recurso | Tier | Notas |
|---|---|---|
| **Azure Blob Storage** | Standard LRS | Contenedor `documents`: fuente de verdad de los documentos. |
| **Azure AI Search** | **Free (F)** | Índice `documents`. Límites del tier: **~50 MB de almacenamiento, 3 índices, sin semantic ranker**. Soporta búsqueda vectorial, que es lo único que necesita este proyecto. |
| **Azure OpenAI** | S0 | Deployment de embeddings `text-embedding-3-small` (1536 dimensiones). |
| **Azure Function** | Consumption | Ejecuta el pipeline de parseo/chunking/embedding bajo demanda. Coste ≈ €0 en reposo. |
| **Storage Account** (runtime de la Function) | Standard LRS | Estado interno de la Function App; puede reutilizarse o ser distinto del contenedor `documents`. |

El tier **Free** de Azure AI Search es suficiente para el corpus de este proyecto y
mantiene el coste en €0; si el corpus creciera por encima de sus límites, el único
cambio necesario es subir de tier el servicio de Search (no afecta al código).

## 2. Provisión inicial

```powershell
$RG      = "rg-rag-mcp"
$LOC     = "swedencentral"
$STORAGE = "stragmcp$(Get-Random)"
$AOAI    = "aoai-rag-mcp"
$SEARCH  = "srch-rag-mcp-$(Get-Random)"
$FUNC    = "func-rag-mcp-$(Get-Random)"

# Resource group
az group create -n $RG -l $LOC

# Storage: contenedor de documentos + runtime de la Function
az storage account create -n $STORAGE -g $RG -l $LOC --sku Standard_LRS --kind StorageV2
az storage container create -n documents --account-name $STORAGE

# Azure OpenAI + deployment de embeddings
az cognitiveservices account create -n $AOAI -g $RG -l $LOC `
    --kind OpenAI --sku S0 --custom-domain $AOAI --yes
az cognitiveservices account deployment create -n $AOAI -g $RG `
    --deployment-name text-embedding-3-small `
    --model-name text-embedding-3-small --model-version "1" --model-format OpenAI `
    --sku-name Standard --sku-capacity 50

# Azure AI Search en tier Free
az search service create -n $SEARCH -g $RG -l $LOC --sku free

# Function App (Linux, Python 3.11, Consumption)
az functionapp create -n $FUNC -g $RG `
    --storage-account $STORAGE --consumption-plan-location $LOC `
    --os-type Linux --runtime python --runtime-version 3.11 --functions-version 4
```

Captura los endpoints y las keys que necesitarás en `local.settings.json`:

```powershell
az storage account show-connection-string -n $STORAGE -g $RG --query connectionString -o tsv
az cognitiveservices account keys list -n $AOAI -g $RG --query "key1" -o tsv
az search admin-key show --service-name $SEARCH -g $RG --query "primaryKey" -o tsv
```

## 3. Configuración local

```powershell
cd rag-indexer
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt pytest reportlab
```

Copia `local.settings.json.example` a `local.settings.json` (gitignored) y rellena los
valores:

```json
{
  "IsEncrypted": false,
  "Values": {
    "AzureWebJobsStorage": "<connection-string-del-storage>",
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "BLOB_CONNECTION_STRING": "<connection-string-del-storage>",
    "BLOB_CONTAINER": "documents",
    "AOAI_ENDPOINT": "https://<tu-recurso>.openai.azure.com/",
    "AOAI_KEY": "<key1-de-Azure-OpenAI>",
    "AOAI_EMBEDDING_DEPLOYMENT": "text-embedding-3-small",
    "SEARCH_ENDPOINT": "https://<tu-search>.search.windows.net",
    "SEARCH_KEY": "<admin-key-de-AI-Search>",
    "SEARCH_INDEX_NAME": "documents"
  }
}
```

`SEARCH_KEY` debe ser la **admin key** (el indexer escribe en el índice); el servidor
MCP usa en cambio una query key de solo lectura.

## 4. Disparar el reindexado

En local:

```powershell
cd rag-indexer
func start
```

En otra terminal, con `func start` corriendo:

```powershell
# Rebuild completo (cuerpo vacío)
Invoke-RestMethod -Uri http://localhost:7071/api/reindex -Method Post -Body "{}" -ContentType "application/json"

# Reindexar un único documento
Invoke-RestMethod -Uri http://localhost:7071/api/reindex -Method Post `
  -Body '{"blob": "mi-documento.md"}' -ContentType "application/json"
```

Un cuerpo vacío (`{}` o sin cuerpo) dispara la reconstrucción completa: lista todos los
blobs, los reparsea/trocea/vectoriza y hace *upsert*, y **poda del índice** los chunks
cuyo blob ya no exista. Pasar `{"blob": "<nombre>"}` reindexa solo ese documento
(borra sus chunks previos y sube los nuevos).

En Azure, la misma petición POST se hace contra
`https://<func>.azurewebsites.net/api/reindex` (con la function key correspondiente si
el nivel de autenticación de la función lo exige).

## 5. Formatos soportados

| Extensión | Cómo se extrae el texto |
|---|---|
| `.txt`, `.md` | Decodificación UTF-8 directa (el Markdown se conserva como texto). |
| `.docx` | `python-docx`, concatenando los párrafos. |
| `.pdf` | `pypdf`, extrayendo el texto por página. |

**Caveat importante**: los PDF **escaneados sin capa de texto** no se indexan — el
proyecto **no incluye OCR**. Cuando el indexer detecta un PDF sin texto extraíble, lo
omite y deja un aviso en los logs en lugar de indexar contenido vacío. Cualquier
extensión no soportada se omite igual, con su propio aviso.

## 6. Tests

Tests unitarios con mocks/fakes (sin red): parsers de cada formato, cliente de Blob,
chunking, cliente de Search y el orquestador de reindexado.

```powershell
.venv\Scripts\python -m pytest tests -v
```
