from rag_indexer.search_client import SearchStore, _build_index


def test_build_index_tiene_campos_y_dim():
    idx = _build_index("documents", 1536)
    names = {f.name for f in idx.fields}
    assert {"id", "content", "content_vector", "source", "title", "chunk_index"} <= names
    vec = next(f for f in idx.fields if f.name == "content_vector")
    assert vec.vector_search_dimensions == 1536


class _FakeResult:
    def __init__(self, ok): self.succeeded = ok


class _FakeDocs:
    def __init__(self): self.upserted = []; self.deleted = []
    def merge_or_upload_documents(self, documents):
        self.upserted += documents
        return [_FakeResult(True) for _ in documents]
    def delete_documents(self, documents): self.deleted += documents
    def search(self, **kw):
        return [{"source": "a.md"}, {"source": "b.txt"}]


def test_scan_sources_y_delete():
    store = SearchStore.__new__(SearchStore)
    store.docs_client = _FakeDocs()
    assert store.scan_sources() == {"a.md", "b.txt"}
    assert store.delete_ids(["x", "y"]) == 2
