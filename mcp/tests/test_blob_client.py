# mcp/tests/test_blob_client.py
from rag_mcp.blob_client import BlobWriter


class _FakeBlobClient:
    def __init__(self, store, name): self.store = store; self.name = name
    def upload_blob(self, data, overwrite, content_settings=None):
        self.store[self.name] = data
    def download_blob(self):
        data = self.store[self.name]
        return type("D", (), {"readall": lambda self_: data})()


class _FakeContainer:
    def __init__(self): self.store = {}
    def get_blob_client(self, name): return _FakeBlobClient(self.store, name)


def test_upload_y_read_article():
    w = BlobWriter.__new__(BlobWriter)
    w.container = _FakeContainer()
    w.upload_article("doc.md", "# Hola")
    assert w.read_article("doc.md") == "# Hola"
