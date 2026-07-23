import web_demo.auth as auth
import web_demo.config as config
from web_demo.security import hash_password


def test_check_credentials_ok(monkeypatch):
    monkeypatch.setattr(config, "WEB_USER", "demo")
    monkeypatch.setattr(config, "WEB_PASSWORD_HASH", hash_password("pw"))
    assert auth.check_credentials("demo", "pw") is True


def test_check_credentials_wrong_user(monkeypatch):
    monkeypatch.setattr(config, "WEB_USER", "demo")
    monkeypatch.setattr(config, "WEB_PASSWORD_HASH", hash_password("pw"))
    assert auth.check_credentials("otro", "pw") is False


def test_check_credentials_wrong_password(monkeypatch):
    monkeypatch.setattr(config, "WEB_USER", "demo")
    monkeypatch.setattr(config, "WEB_PASSWORD_HASH", hash_password("pw"))
    assert auth.check_credentials("demo", "malo") is False
