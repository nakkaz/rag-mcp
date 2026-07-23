import web_demo.config as config
from web_demo import app as app_module
from web_demo.security import hash_password

from fastapi.testclient import TestClient


class FakeAgent:
    async def run(self, messages, user_text):
        messages.append({"role": "user", "content": user_text})
        yield {"type": "token", "text": "hola"}
        messages.append({"role": "assistant", "content": "hola"})
        yield {"type": "done"}


def _client(monkeypatch):
    monkeypatch.setattr(config, "WEB_USER", "demo")
    monkeypatch.setattr(config, "WEB_PASSWORD_HASH", hash_password("pw"))
    monkeypatch.setattr(config, "SESSION_SECRET", "test-secret")
    application = app_module.create_app(agent=FakeAgent(), https_only=False)
    return TestClient(application)


def test_chat_requires_login(monkeypatch):
    client = _client(monkeypatch)
    resp = client.post("/chat", json={"message": "hola"})
    assert resp.status_code == 401


def test_login_bad_credentials(monkeypatch):
    client = _client(monkeypatch)
    resp = client.post("/login", data={"username": "demo", "password": "malo"})
    assert resp.status_code == 401


def test_login_then_chat_streams(monkeypatch):
    client = _client(monkeypatch)
    login = client.post("/login", data={"username": "demo", "password": "pw"})
    assert login.status_code in (200, 303)
    resp = client.post("/chat", json={"message": "hola"})
    assert resp.status_code == 200
    body = resp.text
    assert "hola" in body
    assert "done" in body
