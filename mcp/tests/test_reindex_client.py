# mcp/tests/test_reindex_client.py
import rag_mcp.reindex_client as rc


def test_reindex_blob_postea_el_nombre(monkeypatch):
    captured = {}

    class _Resp:
        def raise_for_status(self): pass
        def json(self): return {"status": "ok", "scope": "a.md"}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return _Resp()

    monkeypatch.setattr(rc.httpx, "post", fake_post)
    client = rc.ReindexClient("https://func/api/reindex?code=abc", timeout=5.0)
    out = client.reindex_blob("a.md")

    assert captured["url"] == "https://func/api/reindex?code=abc"
    assert captured["json"] == {"blob": "a.md"}
    assert captured["timeout"] == 5.0
    assert out == {"status": "ok", "scope": "a.md"}
