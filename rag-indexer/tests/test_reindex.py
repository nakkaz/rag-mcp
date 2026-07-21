from rag_indexer.reindex import Reindexer, doc_id


def test_doc_id_es_alfabeto_valido():
    did = doc_id("carpeta/mi archivo.pdf", 3)
    assert did.replace("_", "").replace("-", "").replace("=", "").isalnum()
    assert did.endswith("_3")


class _FakeBlob:
    def __init__(self, files): self.files = files
    def list_names(self): return list(self.files)
    def read_blob(self, name): return self.files[name]


class _FakeStore:
    def __init__(self, sources=()): self.upserted = []; self.deleted = []; self._sources = set(sources)
    def ids_by_source(self, source): return [f"{source}_old"]
    def scan_sources(self): return set(self._sources)
    def delete_ids(self, ids): self.deleted += ids; return len(ids)
    def upsert(self, docs): self.upserted += docs; return len(docs)


class _FakeEmbedder:
    def embed_passages(self, texts): return [[0.0, 1.0] for _ in texts]


def _reindexer(blob, store):
    return Reindexer(blob=blob, store=store, embedder=_FakeEmbedder(),
                     chunk_size=4, chunk_overlap=1)


def test_reindex_blob_sube_chunks_y_borra_previos():
    blob = _FakeBlob({"a.txt": b"abcdefgh"})
    store = _FakeStore()
    n = _reindexer(blob, store).reindex_blob("a.txt")
    assert n > 0
    assert store.deleted == ["a.txt_old"]          # borró los chunks previos del doc
    assert all(d["source"] == "a.txt" for d in store.upserted)


def test_rebuild_poda_huerfanos():
    blob = _FakeBlob({"a.txt": b"hola"})
    store = _FakeStore(sources={"a.txt", "viejo.md"})   # 'viejo.md' ya no está en blob
    _reindexer(blob, store).rebuild()
    assert "viejo.md_old" in store.deleted             # huérfano podado vía ids_by_source
