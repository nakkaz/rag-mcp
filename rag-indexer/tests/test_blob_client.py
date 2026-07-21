from rag_indexer.blob_client import BlobStore


class _FakeBlob:
    def __init__(self, name): self.name = name


class _FakeDownload:
    def __init__(self, data): self._data = data
    def readall(self): return self._data


class _FakeContainer:
    def __init__(self, blobs): self._blobs = blobs
    def list_blobs(self): return [_FakeBlob(n) for n in self._blobs]
    def download_blob(self, name): return _FakeDownload(self._blobs[name])


def test_list_names_y_read():
    store = BlobStore.__new__(BlobStore)          # sin tocar el SDK real
    store.container = _FakeContainer({"a.md": b"hola", "b.txt": b"mundo"})
    assert sorted(store.list_names()) == ["a.md", "b.txt"]
    assert store.read_blob("a.md") == b"hola"
