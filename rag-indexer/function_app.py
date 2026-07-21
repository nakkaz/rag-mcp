import json
import logging

import truststore
truststore.inject_into_ssl()  # almacén de certificados del SO (proxy corp en local; CAs públicas en Azure)

import azure.functions as func

from rag_indexer import config
from rag_indexer.blob_client import BlobStore
from rag_indexer.embeddings_client import Embedder
from rag_indexer.reindex import Reindexer
from rag_indexer.search_client import SearchStore

app = func.FunctionApp()


def build_reindexer():
    config.ensure_required()
    blob = BlobStore(config.BLOB_CONNECTION_STRING, config.BLOB_CONTAINER)
    embedder = Embedder(config.AOAI_ENDPOINT, config.AOAI_KEY,
                        config.AOAI_EMBEDDING_DEPLOYMENT, config.AOAI_API_VERSION)
    store = SearchStore(config.SEARCH_ENDPOINT, config.SEARCH_KEY,
                        config.SEARCH_INDEX_NAME, config.EMBEDDING_DIM)
    store.ensure_index()
    return Reindexer(blob=blob, store=store, embedder=embedder,
                     chunk_size=config.CHUNK_SIZE, chunk_overlap=config.CHUNK_OVERLAP)


def run_reindex(body_bytes, build=build_reindexer):
    """Cuerpo vacío -> rebuild completo. {"blob": "<nombre>"} -> reindexa uno."""
    target = None
    if body_bytes:
        target = json.loads(body_bytes).get("blob")
    reindexer = build()
    if target:
        reindexer.reindex_blob(target)
        return {"status": "ok", "scope": target}
    reindexer.rebuild()
    return {"status": "ok", "scope": "full"}


@app.route(route="reindex", auth_level=func.AuthLevel.FUNCTION, methods=["POST"])
def reindex(req: func.HttpRequest) -> func.HttpResponse:
    try:
        result = run_reindex(req.get_body())
    except Exception:
        logging.exception("reindex: error")
        return func.HttpResponse(json.dumps({"status": "error"}), status_code=500,
                                 mimetype="application/json")
    return func.HttpResponse(json.dumps(result), status_code=200, mimetype="application/json")
