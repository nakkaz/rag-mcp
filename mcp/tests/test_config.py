# mcp/tests/test_config.py
import rag_mcp.config as config


def test_defaults():
    assert config.SEARCH_INDEX_NAME == "documents"
    assert config.BLOB_CONTAINER == "documents"
    assert config.EMBEDDING_DIM == 1536


def test_ensure_required(monkeypatch):
    for var in ("MCP_API_KEY", "BLOB_CONNECTION_STRING", "AOAI_ENDPOINT", "AOAI_KEY",
                "AOAI_EMBEDDING_DEPLOYMENT", "AOAI_CHAT_DEPLOYMENT",
                "SEARCH_ENDPOINT", "SEARCH_QUERY_KEY"):
        monkeypatch.setattr(config, var, None)
    try:
        config.ensure_required()
        assert False
    except RuntimeError as exc:
        assert "MCP_API_KEY" in str(exc)
