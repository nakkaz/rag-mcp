# mcp/tests/test_auth.py
import asyncio
from rag_mcp.auth import extract_token, TokenAuthMiddleware


def test_extract_token():
    assert extract_token("Bearer abc") == "abc"
    assert extract_token("bearer abc") == "abc"
    assert extract_token("Basic abc") is None
    assert extract_token(None) is None


def _run(mw, headers):
    sent = []
    async def receive(): return {"type": "http.request"}
    async def send(msg): sent.append(msg)
    scope = {"type": "http", "path": "/mcp", "headers":
             [(k.encode(), v.encode()) for k, v in headers.items()]}
    async def go(): await mw(scope, receive, send)
    asyncio.run(go())
    return sent


def test_rechaza_sin_token():
    async def app(scope, receive, send): raise AssertionError("no debería pasar")
    mw = TokenAuthMiddleware(app, api_key="secreto")
    start = _run(mw, {})[0]
    assert start["status"] == 401


def test_acepta_token_correcto():
    hits = []
    async def app(scope, receive, send): hits.append(True)
    mw = TokenAuthMiddleware(app, api_key="secreto")
    _run(mw, {"authorization": "Bearer secreto"})
    assert hits == [True]
