# mcp/rag_mcp/search_client.py
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery


class SearchStore:
    """Wrapper de Azure AI Search en modo solo lectura (vector_search)."""

    def __init__(self, endpoint, api_key, index_name):
        self.client = SearchClient(endpoint=endpoint, index_name=index_name,
                                   credential=AzureKeyCredential(api_key))

    def vector_search(self, vector, top_k):
        vec_query = VectorizedQuery(vector=vector, k_nearest_neighbors=top_k, fields="content_vector")
        results = self.client.search(search_text=None, vector_queries=[vec_query],
                                     select=["content", "source"], top=top_k)
        return [{"content": r["content"], "source": r["source"], "score": r["@search.score"]}
                for r in results]
