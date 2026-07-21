# mcp/tests/test_search_client.py
from rag_mcp.search_client import SearchStore


class _FakeClient:
    def search(self, **kw):
        return iter([{"content": "c1", "source": "a.md", "@search.score": 0.9}])


def test_vector_search_mapea_campos():
    store = SearchStore.__new__(SearchStore)
    store.client = _FakeClient()
    out = store.vector_search([0.1, 0.2], top_k=3)
    assert out == [{"content": "c1", "source": "a.md", "score": 0.9}]
