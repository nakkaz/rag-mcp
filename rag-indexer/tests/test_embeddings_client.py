from rag_indexer.embeddings_client import Embedder


class _Resp:
    def __init__(self, vecs): self.data = [type("D", (), {"embedding": v}) for v in vecs]


class _FakeEmbeddings:
    def create(self, model, input):
        return _Resp([[0.1, 0.2] for _ in input])


class _FakeClient:
    embeddings = _FakeEmbeddings()


def test_embed_passages_batches():
    emb = Embedder.__new__(Embedder)
    emb.client = _FakeClient()
    emb.deployment = "x"
    out = emb.embed_passages(["a", "b", "c"])
    assert len(out) == 3 and out[0] == [0.1, 0.2]
    assert emb.embed_passages([]) == []
