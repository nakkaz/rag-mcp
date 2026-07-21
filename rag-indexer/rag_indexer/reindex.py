import base64
import logging
from pathlib import PurePosixPath

from rag_indexer.chunking import chunk_text
from rag_indexer.parsers import extract_text


def doc_id(name, index):
    """ID de chunk determinista con alfabeto válido de Search (A-Za-z0-9_-=)."""
    key = base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii")
    return f"{key}_{index}"


def _title(name):
    return PurePosixPath(name).stem


class Reindexer:
    """Sincroniza el índice con el contenedor de Blob. El índice es el único estado."""

    def __init__(self, blob, store, embedder, chunk_size, chunk_overlap):
        self.blob = blob
        self.store = store
        self.embedder = embedder
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def reindex_blob(self, name):
        """Reindexa un único documento: borra sus chunks previos y sube los nuevos."""
        self.store.delete_ids(self.store.ids_by_source(name))
        text = extract_text(name, self.blob.read_blob(name))
        chunks = chunk_text(text, self.chunk_size, self.chunk_overlap)
        if not chunks:
            logging.info("[VACÍO] %s (sin texto indexable)", name)
            return 0
        vectors = self.embedder.embed_passages(chunks)
        title = _title(name)
        docs = [
            {"id": doc_id(name, i), "source": name, "title": title,
             "chunk_index": i, "content": chunk, "content_vector": vec}
            for i, (chunk, vec) in enumerate(zip(chunks, vectors))
        ]
        n = self.store.upsert(docs)
        logging.info("[OK] %s -> %d chunks", name, n)
        return n

    def rebuild(self):
        """Reindexa todos los blobs y poda del índice los documentos ya inexistentes."""
        present = set()
        for name in self.blob.list_names():
            present.add(name)
            try:
                self.reindex_blob(name)
            except Exception as exc:                       # un doc malo no tumba el job
                logging.warning("[SKIP] %s: %s", name, exc)
        for orphan in self.store.scan_sources() - present:
            self.store.delete_ids(self.store.ids_by_source(orphan))
            logging.info("[PODA] %s", orphan)
