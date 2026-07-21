import importlib
import rag_indexer.config as config


def test_ensure_required_lista_las_que_faltan(monkeypatch):
    for var in ("BLOB_CONNECTION_STRING", "AOAI_ENDPOINT", "AOAI_KEY",
                "AOAI_EMBEDDING_DEPLOYMENT", "SEARCH_ENDPOINT", "SEARCH_KEY"):
        monkeypatch.setattr(config, var, None)
    try:
        config.ensure_required()
        assert False, "debería lanzar"
    except RuntimeError as exc:
        assert "BLOB_CONNECTION_STRING" in str(exc)
        assert "SEARCH_ENDPOINT" in str(exc)


def test_defaults():
    assert config.SEARCH_INDEX_NAME == "documents"
    assert config.BLOB_CONTAINER == "documents"
    assert config.EMBEDDING_DIM == 1536
