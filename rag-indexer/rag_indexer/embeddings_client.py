from openai import AzureOpenAI

_BATCH = 64


class Embedder:
    """Cliente de embeddings contra un deployment de Azure OpenAI."""

    def __init__(self, endpoint, api_key, deployment, api_version):
        self.client = AzureOpenAI(api_key=api_key, api_version=api_version, azure_endpoint=endpoint)
        self.deployment = deployment

    def embed_passages(self, texts):
        if not texts:
            return []
        out = []
        for i in range(0, len(texts), _BATCH):
            resp = self.client.embeddings.create(model=self.deployment, input=texts[i:i + _BATCH])
            out.extend(d.embedding for d in resp.data)
        return out

    def embed_query(self, text):
        return self.embed_passages([text])[0]
