# web-demo/web_demo/config.py
import json
import os
from pathlib import Path

_LOCAL_SETTINGS = Path(__file__).resolve().parent.parent / "local.settings.json"
if _LOCAL_SETTINGS.exists():
    for k, v in json.loads(_LOCAL_SETTINGS.read_text(encoding="utf-8")).get("Values", {}).items():
        os.environ.setdefault(k, v)

# Login web (un único usuario compartido). El hash y el secreto viven SOLO en env vars.
WEB_USER = os.getenv("WEB_USER")
WEB_PASSWORD_HASH = os.getenv("WEB_PASSWORD_HASH")
SESSION_SECRET = os.getenv("SESSION_SECRET")

# MCP docs-rag remoto (endpoint /mcp completo).
MCP_BASE_URL = os.getenv("MCP_BASE_URL")
MCP_API_KEY = os.getenv("MCP_API_KEY")

# Azure OpenAI (chat agéntico), reutilizado del resto del proyecto.
AOAI_ENDPOINT = os.getenv("AOAI_ENDPOINT")
AOAI_KEY = os.getenv("AOAI_KEY")
AOAI_CHAT_DEPLOYMENT = os.getenv("AOAI_CHAT_DEPLOYMENT", "gpt-5-mini")
AOAI_API_VERSION = os.getenv("AOAI_API_VERSION", "2024-10-21")


def ensure_required():
    required = {
        "WEB_USER": WEB_USER,
        "WEB_PASSWORD_HASH": WEB_PASSWORD_HASH,
        "SESSION_SECRET": SESSION_SECRET,
        "MCP_BASE_URL": MCP_BASE_URL,
        "MCP_API_KEY": MCP_API_KEY,
        "AOAI_ENDPOINT": AOAI_ENDPOINT,
        "AOAI_KEY": AOAI_KEY,
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        raise RuntimeError(f"Faltan variables obligatorias: {', '.join(missing)}")
