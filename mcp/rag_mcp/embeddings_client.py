# mcp/rag_mcp/embeddings_client.py
from openai import AzureOpenAI


class Embedder:
    """Cliente de embeddings contra Azure OpenAI (solo embed_query)."""

    def __init__(self, endpoint, api_key, deployment, api_version):
        self.client = AzureOpenAI(api_key=api_key, api_version=api_version, azure_endpoint=endpoint)
        self.deployment = deployment

    def embed_query(self, text):
        resp = self.client.embeddings.create(model=self.deployment, input=text)
        return resp.data[0].embedding
