from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration, SearchableField, SearchField,
    SearchFieldDataType, SearchIndex, SimpleField, VectorSearch, VectorSearchProfile,
)


def _build_index(name, dim):
    return SearchIndex(
        name=name,
        fields=[
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="source", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="title", type=SearchFieldDataType.String),
            SimpleField(name="chunk_index", type=SearchFieldDataType.Int32),
            SearchableField(name="content", type=SearchFieldDataType.String),
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True, vector_search_dimensions=dim,
                vector_search_profile_name="default",
            ),
        ],
        vector_search=VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw-default")],
            profiles=[VectorSearchProfile(name="default", algorithm_configuration_name="hnsw-default")],
        ),
    )


class SearchStore:
    """Wrapper de Azure AI Search: crea el índice y sincroniza chunks por documento."""

    def __init__(self, endpoint, api_key, index_name, dim):
        cred = AzureKeyCredential(api_key)
        self.index_client = SearchIndexClient(endpoint=endpoint, credential=cred)
        self.docs_client = SearchClient(endpoint=endpoint, index_name=index_name, credential=cred)
        self.index_name = index_name
        self.dim = dim

    def ensure_index(self):
        try:
            existing = self.index_client.get_index(self.index_name)
        except ResourceNotFoundError:
            self.index_client.create_index(_build_index(self.index_name, self.dim))
            return
        vec = next((f for f in existing.fields if f.name == "content_vector"), None)
        if vec is None or vec.vector_search_dimensions != self.dim:
            raise RuntimeError(
                f"Índice '{self.index_name}' existe con dimensión distinta de {self.dim}. "
                "Bórralo y deja que se recree."
            )

    def upsert(self, docs):
        if not docs:
            return 0
        result = self.docs_client.merge_or_upload_documents(documents=docs)
        return sum(1 for r in result if r.succeeded)

    def ids_by_source(self, source):
        ids, skip, page = [], 0, 1000
        while True:
            rows = list(self.docs_client.search(
                search_text="*", filter=f"source eq '{source}'",
                select=["id"], top=page, skip=skip))
            ids.extend(r["id"] for r in rows)
            if len(rows) < page:
                break
            skip += page
        return ids

    def scan_sources(self):
        seen, skip, page = set(), 0, 1000
        while True:
            rows = list(self.docs_client.search(
                search_text="*", select=["source"], top=page, skip=skip))
            seen.update(r["source"] for r in rows if r.get("source"))
            if len(rows) < page:
                break
            skip += page
        return seen

    def delete_ids(self, ids):
        if not ids:
            return 0
        self.docs_client.delete_documents(documents=[{"id": i} for i in ids])
        return len(ids)
