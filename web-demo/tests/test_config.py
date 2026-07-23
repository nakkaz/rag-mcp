import web_demo.config as config


def test_defaults():
    assert config.AOAI_CHAT_DEPLOYMENT  # tiene default
    assert config.AOAI_API_VERSION == "2024-10-21"


def test_ensure_required_lists_missing(monkeypatch):
    for var in ("WEB_USER", "WEB_PASSWORD_HASH", "SESSION_SECRET",
                "MCP_BASE_URL", "MCP_API_KEY", "AOAI_ENDPOINT", "AOAI_KEY"):
        monkeypatch.setattr(config, var, None)
    try:
        config.ensure_required()
        assert False, "esperaba RuntimeError"
    except RuntimeError as exc:
        assert "WEB_USER" in str(exc)
