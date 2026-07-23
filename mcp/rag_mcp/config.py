# mcp/rag_mcp/config.py
import json
import os
from pathlib import Path

_LOCAL_SETTINGS = Path(__file__).resolve().parent.parent / "local.settings.json"
if _LOCAL_SETTINGS.exists():
    for k, v in json.loads(_LOCAL_SETTINGS.read_text(encoding="utf-8")).get("Values", {}).items():
        os.environ.setdefault(k, v)

# Auth: token estático Bearer.
MCP_API_KEY = os.getenv("MCP_API_KEY")

# Blob Storage (escritura de artículos + relectura en la revisión).
BLOB_CONNECTION_STRING = os.getenv("BLOB_CONNECTION_STRING")
BLOB_CONTAINER = os.getenv("BLOB_CONTAINER", "documents")

# Azure OpenAI (embeddings + chat).
AOAI_ENDPOINT = os.getenv("AOAI_ENDPOINT")
AOAI_KEY = os.getenv("AOAI_KEY")
AOAI_EMBEDDING_DEPLOYMENT = os.getenv("AOAI_EMBEDDING_DEPLOYMENT")
AOAI_CHAT_DEPLOYMENT = os.getenv("AOAI_CHAT_DEPLOYMENT", "gpt-5-mini")
AOAI_API_VERSION = "2024-10-21"

# Azure AI Search (solo lectura).
SEARCH_ENDPOINT = os.getenv("SEARCH_ENDPOINT")
SEARCH_QUERY_KEY = os.getenv("SEARCH_QUERY_KEY")
SEARCH_INDEX_NAME = os.getenv("SEARCH_INDEX_NAME", "documents")

# Indexer: URL completa del endpoint HTTP de reindex (con su function key ?code=...).
# Opcional: si se define, crear_articulo dispara el reindexado automáticamente tras subir el
# artículo; si no, el reindexado queda manual.
REINDEXER_URL = os.getenv("REINDEXER_URL")

EMBEDDING_DIM = 1536


def ensure_required():
    required = {
        "MCP_API_KEY": MCP_API_KEY,
        "BLOB_CONNECTION_STRING": BLOB_CONNECTION_STRING,
        "AOAI_ENDPOINT": AOAI_ENDPOINT,
        "AOAI_KEY": AOAI_KEY,
        "AOAI_EMBEDDING_DEPLOYMENT": AOAI_EMBEDDING_DEPLOYMENT,
        "AOAI_CHAT_DEPLOYMENT": AOAI_CHAT_DEPLOYMENT,
        "SEARCH_ENDPOINT": SEARCH_ENDPOINT,
        "SEARCH_QUERY_KEY": SEARCH_QUERY_KEY,
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        raise RuntimeError(f"Faltan variables obligatorias: {', '.join(missing)}")
