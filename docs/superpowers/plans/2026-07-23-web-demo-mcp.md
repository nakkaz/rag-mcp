# Web-demo (cliente MCP + chat agéntico) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Web pública muy simple, protegida por usuario+contraseña, con un chat agéntico que orquesta las 5 tools del MCP `docs-rag` reutilizando el Azure OpenAI existente.

**Architecture:** Backend FastAPI (nuevo dir `web-demo/`) desplegable en Azure App Service. Actúa como **cliente MCP real** por HTTP streamable + `Bearer` contra el `docs-rag` remoto. Un bucle agéntico sobre `gpt-5-mini` (Azure OpenAI) decide tool-calls y el backend las ejecuta vía MCP. Login con un único usuario/contraseña (secretos solo en env vars), sesión por cookie firmada, estado de conversación en memoria por sesión, respuesta por SSE.

**Tech Stack:** Python 3.11, FastAPI, Starlette `SessionMiddleware`, `AsyncAzureOpenAI` (paquete `openai`), SDK `mcp` (cliente `streamablehttp_client` + `ClientSession`), `pbkdf2_hmac` (stdlib) para el hash de contraseña, HTML + JS vanilla para la UI, pytest + pytest-asyncio.

---

## File Structure

```
web-demo/
  .env.example              # plantilla de env vars (sin valores)
  requirements.txt          # deps de runtime
  pytest.ini                # asyncio_mode = auto
  build_zip.py              # empaqueta para deploy (separadores '/'), calcado del de mcp/
  hash_password.py          # CLI: genera WEB_PASSWORD_HASH a partir de una contraseña
  server.py                 # entrypoint ASGI: expone `app`
  README.md                 # config local, arranque, deploy a App Service
  web_demo/
    __init__.py
    config.py               # env vars + ensure_required()
    security.py             # hash_password() / verify_password() (pbkdf2)
    auth.py                 # verificación de credenciales + dependencia de sesión
    session_state.py        # store en memoria de transcripciones por session id
    prompt.py               # carga AGENTS.md como system prompt
    mcp_client.py           # McpClient (list_tools/call_tool) + helpers de conversión
    llm.py                  # AzureChat.run() -> eventos normalizados; accumulador de tool-calls
    agent.py                # Agent.run() -> bucle agéntico, async generator de eventos
    app.py                  # FastAPI: /login, /logout, /, /chat (SSE), estáticos
    static/
      index.html            # UI de chat mínima
      app.js                # cliente SSE + render Markdown básico
  tests/
    test_security.py
    test_config.py
    test_session_state.py
    test_prompt.py
    test_mcp_client.py
    test_llm.py
    test_agent.py
    test_auth.py
    test_app.py
```

Responsabilidades (unidades con frontera clara):
- **config**: única fuente de verdad de las env vars.
- **security**: primitivas puras de hash/verify (sin estado, sin I/O).
- **auth**: valida credenciales y protege rutas (usa config + security).
- **session_state**: memoria de conversaciones (dict por session id).
- **prompt**: lee `AGENTS.md` del repo y lo devuelve como system prompt.
- **mcp_client**: habla el protocolo MCP; nada de LLM.
- **llm**: encapsula todo lo específico de OpenAI (streaming + deltas de tool_calls) y emite eventos normalizados.
- **agent**: orquesta llm + mcp_client; no conoce OpenAI ni HTTP.
- **app**: ensambla todo y sirve HTTP/SSE + estáticos.

---

## Task 1: Scaffolding, config y dependencias

**Files:**
- Create: `web-demo/web_demo/__init__.py` (vacío)
- Create: `web-demo/requirements.txt`
- Create: `web-demo/pytest.ini`
- Create: `web-demo/.env.example`
- Create: `web-demo/web_demo/config.py`
- Test: `web-demo/tests/test_config.py`

- [ ] **Step 1: Crear `requirements.txt`**

```
fastapi>=0.110.0
uvicorn>=0.30.0
gunicorn>=21.2.0
openai>=1.40.0
mcp>=1.6.0
httpx>=0.27.0
itsdangerous>=2.1.0
python-multipart>=0.0.9
truststore
```

- [ ] **Step 2: Crear `pytest.ini`**

```ini
[pytest]
asyncio_mode = auto
testpaths = tests
```

- [ ] **Step 3: Crear `.env.example`**

```
WEB_USER=
WEB_PASSWORD_HASH=
SESSION_SECRET=
MCP_BASE_URL=
MCP_API_KEY=
AOAI_ENDPOINT=
AOAI_KEY=
AOAI_CHAT_DEPLOYMENT=gpt-5-mini
AOAI_API_VERSION=2024-10-21
```

- [ ] **Step 4: Crear `web_demo/__init__.py` vacío**

- [ ] **Step 5: Escribir el test de config (falla)**

`web-demo/tests/test_config.py`:
```python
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
```

- [ ] **Step 6: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_config.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'web_demo.config'`)

- [ ] **Step 7: Implementar `web_demo/config.py`**

```python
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
```

- [ ] **Step 8: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_config.py -v`
Expected: PASS (2 passed)

- [ ] **Step 9: Commit**

```bash
git add web-demo/requirements.txt web-demo/pytest.ini web-demo/.env.example web-demo/web_demo/__init__.py web-demo/web_demo/config.py web-demo/tests/test_config.py
git commit -m "feat(web-demo): scaffolding y config por env vars"
```

---

## Task 2: Hash y verificación de contraseña (pbkdf2, stdlib)

**Files:**
- Create: `web-demo/web_demo/security.py`
- Test: `web-demo/tests/test_security.py`

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_security.py`:
```python
from web_demo.security import hash_password, verify_password


def test_hash_roundtrip():
    h = hash_password("s3cret")
    assert h.startswith("pbkdf2_sha256$")
    assert verify_password("s3cret", h) is True


def test_wrong_password_fails():
    h = hash_password("s3cret")
    assert verify_password("nope", h) is False


def test_malformed_hash_is_false():
    assert verify_password("x", "no-es-un-hash") is False
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_security.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'web_demo.security'`)

- [ ] **Step 3: Implementar `web_demo/security.py`**

```python
# web-demo/web_demo/security.py
import hashlib
import hmac
import os

_ITERATIONS = 240_000


def hash_password(password: str) -> str:
    """Devuelve 'pbkdf2_sha256$<iter>$<salt_hex>$<hash_hex>'."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Compara en tiempo constante. False si el hash está mal formado."""
    try:
        algo, iterations, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"),
            bytes.fromhex(salt_hex), int(iterations),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_security.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Crear el CLI `hash_password.py`**

`web-demo/hash_password.py`:
```python
# web-demo/hash_password.py
"""Genera el valor de WEB_PASSWORD_HASH. Uso: python hash_password.py <contraseña>"""
import sys

from web_demo.security import hash_password

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python hash_password.py <contraseña>")
        sys.exit(1)
    print(hash_password(sys.argv[1]))
```

- [ ] **Step 6: Verificar el CLI a mano**

Run: `cd web-demo && python hash_password.py demo123`
Expected: imprime una línea `pbkdf2_sha256$240000$...$...`

- [ ] **Step 7: Commit**

```bash
git add web-demo/web_demo/security.py web-demo/hash_password.py web-demo/tests/test_security.py
git commit -m "feat(web-demo): hash/verify de contraseña (pbkdf2) y CLI generador"
```

---

## Task 3: Estado de conversación en memoria

**Files:**
- Create: `web-demo/web_demo/session_state.py`
- Test: `web-demo/tests/test_session_state.py`

Nota: se guarda la transcripción COMPLETA (incluidos mensajes `assistant` con `tool_calls` y mensajes `tool`), no solo los turnos visibles. Así el `flujo_id` de autoría persiste entre turnos.

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_session_state.py`:
```python
from web_demo.session_state import ConversationStore


def test_new_session_starts_empty():
    store = ConversationStore()
    assert store.get("sid-1") == []


def test_messages_persist_per_session():
    store = ConversationStore()
    msgs = store.get("sid-1")
    msgs.append({"role": "user", "content": "hola"})
    assert store.get("sid-1") == [{"role": "user", "content": "hola"}]
    assert store.get("sid-2") == []


def test_reset_clears_session():
    store = ConversationStore()
    store.get("sid-1").append({"role": "user", "content": "hola"})
    store.reset("sid-1")
    assert store.get("sid-1") == []
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_session_state.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implementar `web_demo/session_state.py`**

```python
# web-demo/web_demo/session_state.py
class ConversationStore:
    """Transcripciones en memoria, keyed por session id. Sin persistencia."""

    def __init__(self):
        self._sessions = {}

    def get(self, sid: str) -> list:
        """Devuelve (creando si hace falta) la lista mutable de mensajes de la sesión."""
        return self._sessions.setdefault(sid, [])

    def reset(self, sid: str) -> None:
        self._sessions[sid] = []
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_session_state.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add web-demo/web_demo/session_state.py web-demo/tests/test_session_state.py
git commit -m "feat(web-demo): store de conversaciones en memoria por sesión"
```

---

## Task 4: System prompt desde AGENTS.md

**Files:**
- Create: `web-demo/web_demo/prompt.py`
- Test: `web-demo/tests/test_prompt.py`

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_prompt.py`:
```python
from web_demo.prompt import load_system_prompt


def test_prompt_includes_playbook_and_preamble():
    prompt = load_system_prompt()
    # preámbulo que fija el rol del agente web
    assert "cliente MCP" in prompt
    # contenido real de AGENTS.md (flujo socrático)
    assert "socrátic" in prompt.lower()
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_prompt.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implementar `web_demo/prompt.py`**

`AGENTS.md` está en la raíz del repo, dos niveles por encima de este módulo (`web-demo/web_demo/prompt.py` → repo root).

```python
# web-demo/web_demo/prompt.py
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_AGENTS_MD = _REPO_ROOT / "AGENTS.md"

_PREAMBLE = (
    "Eres un asistente que opera como cliente MCP del servidor `docs-rag` a través "
    "de una web. Dispones de sus cinco tools. Sigue al pie de la letra el siguiente "
    "playbook del proyecto. Responde siempre en español y en Markdown.\n\n"
    "-----\n\n"
)


def load_system_prompt() -> str:
    playbook = _AGENTS_MD.read_text(encoding="utf-8")
    return _PREAMBLE + playbook
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_prompt.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add web-demo/web_demo/prompt.py web-demo/tests/test_prompt.py
git commit -m "feat(web-demo): system prompt cargado desde AGENTS.md"
```

---

## Task 5: Cliente MCP (list_tools / call_tool + helpers)

**Files:**
- Create: `web-demo/web_demo/mcp_client.py`
- Test: `web-demo/tests/test_mcp_client.py`

Los métodos de red (`list_tools`, `call_tool`) se validan en el smoke manual (Task 10). Aquí testeamos los **helpers puros** de conversión, que es donde está la lógica.

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_mcp_client.py`:
```python
from types import SimpleNamespace

from web_demo.mcp_client import to_openai_tool, tool_result_text


def test_to_openai_tool_maps_schema():
    mcp_tool = SimpleNamespace(
        name="consultar",
        description="Responde con RAG",
        inputSchema={"type": "object", "properties": {"pregunta": {"type": "string"}}},
    )
    out = to_openai_tool(mcp_tool)
    assert out == {
        "type": "function",
        "function": {
            "name": "consultar",
            "description": "Responde con RAG",
            "parameters": {"type": "object", "properties": {"pregunta": {"type": "string"}}},
        },
    }


def test_to_openai_tool_handles_missing_description():
    mcp_tool = SimpleNamespace(name="t", description=None, inputSchema={"type": "object"})
    assert to_openai_tool(mcp_tool)["function"]["description"] == ""


def test_tool_result_text_joins_text_blocks():
    result = SimpleNamespace(content=[
        SimpleNamespace(type="text", text="parte 1"),
        SimpleNamespace(type="text", text="parte 2"),
    ])
    assert tool_result_text(result) == "parte 1\nparte 2"


def test_tool_result_text_ignores_non_text_blocks():
    result = SimpleNamespace(content=[
        SimpleNamespace(type="text", text="hola"),
        SimpleNamespace(type="image", text=None),
    ])
    assert tool_result_text(result) == "hola"
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_mcp_client.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implementar `web_demo/mcp_client.py`**

```python
# web-demo/web_demo/mcp_client.py
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def to_openai_tool(mcp_tool) -> dict:
    """Convierte una tool del MCP al formato de function-calling de OpenAI."""
    return {
        "type": "function",
        "function": {
            "name": mcp_tool.name,
            "description": mcp_tool.description or "",
            "parameters": mcp_tool.inputSchema,
        },
    }


def tool_result_text(result) -> str:
    """Extrae y concatena los bloques de texto de un CallToolResult."""
    parts = [b.text for b in result.content
             if getattr(b, "type", None) == "text" and getattr(b, "text", None)]
    return "\n".join(parts)


class McpClient:
    """Cliente MCP contra docs-rag por HTTP streamable + Bearer.

    Abre una sesión efímera por operación (el servidor es stateless_http).
    """

    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url
        self.headers = {"Authorization": f"Bearer {api_key}"}

    async def list_tools(self) -> list:
        async with streamablehttp_client(self.base_url, headers=self.headers) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                resp = await session.list_tools()
                return list(resp.tools)

    async def call_tool(self, name: str, arguments: dict):
        async with streamablehttp_client(self.base_url, headers=self.headers) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool(name, arguments)
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_mcp_client.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add web-demo/web_demo/mcp_client.py web-demo/tests/test_mcp_client.py
git commit -m "feat(web-demo): cliente MCP y helpers de conversión de tools"
```

---

## Task 6: LLM — streaming de Azure OpenAI y acumulación de tool-calls

**Files:**
- Create: `web-demo/web_demo/llm.py`
- Test: `web-demo/tests/test_llm.py`

`AzureChat.run()` es un async generator que emite eventos normalizados:
- `{"type": "token", "text": "..."}`
- `{"type": "tool_calls", "calls": [{"id","name","arguments"}]}`

La acumulación de deltas de tool_calls (índice a índice) se extrae a la función pura `apply_tool_call_deltas`, que es lo que testeamos. El `run()` en sí (que habla con Azure) se valida en el smoke manual.

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_llm.py`:
```python
from types import SimpleNamespace

from web_demo.llm import apply_tool_call_deltas


def _delta(index, id=None, name=None, args=None):
    fn = SimpleNamespace(name=name, arguments=args)
    return SimpleNamespace(index=index, id=id, function=fn)


def test_accumulates_single_tool_call_across_deltas():
    acc = {}
    apply_tool_call_deltas(acc, [_delta(0, id="call_1", name="consul", args='{"pre')])
    apply_tool_call_deltas(acc, [_delta(0, args='gunta":"x"}')])
    apply_tool_call_deltas(acc, [_delta(0, name="tar")])
    assert acc[0]["id"] == "call_1"
    assert acc[0]["name"] == "consultar"
    assert acc[0]["arguments"] == '{"pregunta":"x"}'


def test_accumulates_multiple_tool_calls():
    acc = {}
    apply_tool_call_deltas(acc, [_delta(0, id="a", name="t0", args="{}")])
    apply_tool_call_deltas(acc, [_delta(1, id="b", name="t1", args="{}")])
    assert set(acc.keys()) == {0, 1}
    assert acc[1]["name"] == "t1"
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_llm.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implementar `web_demo/llm.py`**

```python
# web-demo/web_demo/llm.py
from openai import AsyncAzureOpenAI


def apply_tool_call_deltas(acc: dict, deltas) -> None:
    """Fusiona los deltas de tool_calls del stream en `acc` (keyed por index)."""
    for d in deltas or []:
        slot = acc.setdefault(d.index, {"id": None, "name": "", "arguments": ""})
        if getattr(d, "id", None):
            slot["id"] = d.id
        fn = getattr(d, "function", None)
        if fn is not None:
            if getattr(fn, "name", None):
                slot["name"] += fn.name
            if getattr(fn, "arguments", None):
                slot["arguments"] += fn.arguments


class AzureChat:
    """Chat de Azure OpenAI en streaming, con tool-calling. Emite eventos normalizados."""

    def __init__(self, endpoint, api_key, deployment, api_version):
        self.client = AsyncAzureOpenAI(
            api_key=api_key, api_version=api_version, azure_endpoint=endpoint)
        self.deployment = deployment

    async def run(self, messages, tools):
        # GPT-5 solo acepta temperature por defecto y usa max_completion_tokens.
        stream = await self.client.chat.completions.create(
            model=self.deployment,
            messages=messages,
            tools=tools or None,
            stream=True,
            max_completion_tokens=16384,
        )
        tool_acc = {}
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if getattr(delta, "content", None):
                yield {"type": "token", "text": delta.content}
            if getattr(delta, "tool_calls", None):
                apply_tool_call_deltas(tool_acc, delta.tool_calls)
        if tool_acc:
            calls = [tool_acc[i] for i in sorted(tool_acc)]
            yield {"type": "tool_calls", "calls": calls}
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_llm.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add web-demo/web_demo/llm.py web-demo/tests/test_llm.py
git commit -m "feat(web-demo): AzureChat en streaming + acumulación de tool-calls"
```

---

## Task 7: Agente — bucle agéntico

**Files:**
- Create: `web-demo/web_demo/agent.py`
- Test: `web-demo/tests/test_agent.py`

El `Agent` orquesta `llm` + `mcp` sin conocer OpenAI ni HTTP. `run(messages, user_text)` es un async generator que:
1. Añade el turno del usuario a `messages` (mutación in place → persiste en la sesión).
2. Llama a `llm.run([system] + messages, tools)`, retransmitiendo tokens.
3. Si hay `tool_calls`: añade el mensaje `assistant` con `tool_calls`, ejecuta cada tool vía `mcp`, añade los mensajes `tool`, y repite.
4. Si no hay tool_calls: añade el `assistant` final y termina.
Emite eventos: `token`, `tool` (start/end), `done`.

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_agent.py`:
```python
import json
from types import SimpleNamespace

from web_demo.agent import Agent


class FakeLLM:
    """Reproduce guiones de eventos: una lista por cada llamada a run()."""
    def __init__(self, scripts):
        self.scripts = list(scripts)
        self.calls = []

    async def run(self, messages, tools):
        self.calls.append([m for m in messages])
        for ev in self.scripts.pop(0):
            yield ev


class FakeMcp:
    def __init__(self):
        self.invoked = []

    async def call_tool(self, name, arguments):
        self.invoked.append((name, arguments))
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=f"resultado de {name}")])


async def _drain(agen):
    return [ev async for ev in agen]


async def test_plain_answer_streams_tokens_and_persists():
    llm = FakeLLM([[{"type": "token", "text": "hola "}, {"type": "token", "text": "mundo"}]])
    messages = []
    agent = Agent(llm, FakeMcp(), system_prompt="SYS", tools=[])
    events = await _drain(agent.run(messages, "¿hola?"))

    assert {"type": "token", "text": "hola "} in events
    assert events[-1] == {"type": "done"}
    # persistencia: user + assistant final
    assert messages[0] == {"role": "user", "content": "¿hola?"}
    assert messages[-1] == {"role": "assistant", "content": "hola mundo"}
    # el system prompt se antepone en la llamada al LLM, no se guarda en messages
    assert llm.calls[0][0] == {"role": "system", "content": "SYS"}


async def test_tool_call_then_final_answer():
    llm = FakeLLM([
        [{"type": "tool_calls", "calls": [{"id": "c1", "name": "consultar",
                                           "arguments": '{"pregunta":"x"}'}]}],
        [{"type": "token", "text": "respuesta final"}],
    ])
    mcp = FakeMcp()
    messages = []
    agent = Agent(llm, mcp, system_prompt="SYS", tools=[])
    events = await _drain(agent.run(messages, "pregunta"))

    assert mcp.invoked == [("consultar", {"pregunta": "x"})]
    assert {"type": "tool", "name": "consultar", "status": "start"} in events
    assert {"type": "tool", "name": "consultar", "status": "end"} in events
    # transcripción: user, assistant(tool_calls), tool, assistant(final)
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant" and messages[1]["tool_calls"]
    assert messages[2] == {"role": "tool", "tool_call_id": "c1", "content": "resultado de consultar"}
    assert messages[3] == {"role": "assistant", "content": "respuesta final"}
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_agent.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implementar `web_demo/agent.py`**

```python
# web-demo/web_demo/agent.py
import json

from web_demo.mcp_client import tool_result_text

_MAX_ITERATIONS = 8


class Agent:
    """Bucle agéntico: LLM decide tool-calls, se ejecutan vía MCP, hasta respuesta final."""

    def __init__(self, llm, mcp, system_prompt, tools):
        self.llm = llm
        self.mcp = mcp
        self.system_prompt = system_prompt
        self.tools = tools

    async def run(self, messages, user_text):
        messages.append({"role": "user", "content": user_text})

        for _ in range(_MAX_ITERATIONS):
            assistant_text = ""
            tool_calls = []
            convo = [{"role": "system", "content": self.system_prompt}] + messages
            async for ev in self.llm.run(convo, self.tools):
                if ev["type"] == "token":
                    assistant_text += ev["text"]
                    yield ev
                elif ev["type"] == "tool_calls":
                    tool_calls = ev["calls"]

            if not tool_calls:
                messages.append({"role": "assistant", "content": assistant_text})
                yield {"type": "done"}
                return

            messages.append({
                "role": "assistant",
                "content": assistant_text or None,
                "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": c["arguments"]}}
                    for c in tool_calls
                ],
            })
            for c in tool_calls:
                yield {"type": "tool", "name": c["name"], "status": "start"}
                try:
                    args = json.loads(c["arguments"] or "{}")
                    result = await self.mcp.call_tool(c["name"], args)
                    content = tool_result_text(result)
                except Exception as exc:  # noqa: BLE001 - se reporta al modelo
                    content = f"ERROR ejecutando {c['name']}: {exc}"
                yield {"type": "tool", "name": c["name"], "status": "end"}
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": content})

        yield {"type": "token", "text": "\n\n_(límite de pasos alcanzado)_"}
        yield {"type": "done"}
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_agent.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add web-demo/web_demo/agent.py web-demo/tests/test_agent.py
git commit -m "feat(web-demo): bucle agéntico sobre LLM + MCP"
```

---

## Task 8: Auth web (verificación de credenciales + dependencia de sesión)

**Files:**
- Create: `web-demo/web_demo/auth.py`
- Test: `web-demo/tests/test_auth.py`

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_auth.py`:
```python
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
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_auth.py -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implementar `web_demo/auth.py`**

```python
# web-demo/web_demo/auth.py
import hmac

from web_demo import config
from web_demo.security import verify_password


def check_credentials(username: str, password: str) -> bool:
    """Valida usuario+contraseña contra las env vars, en tiempo constante."""
    user_ok = hmac.compare_digest(username or "", config.WEB_USER or "")
    pass_ok = verify_password(password or "", config.WEB_PASSWORD_HASH or "")
    return user_ok and pass_ok
```

- [ ] **Step 4: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_auth.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add web-demo/web_demo/auth.py web-demo/tests/test_auth.py
git commit -m "feat(web-demo): verificación de credenciales de login"
```

---

## Task 9: App FastAPI (login, logout, chat SSE, protección de rutas)

**Files:**
- Create: `web-demo/web_demo/app.py`
- Create: `web-demo/server.py`
- Test: `web-demo/tests/test_app.py`

La app inyecta `agent`, `store` y `mcp` como atributos del módulo para poder sustituirlos por fakes en test. En arranque real (`server.py`) se construyen con las clases reales y se descubren las tools del MCP una vez.

- [ ] **Step 1: Escribir el test (falla)**

`web-demo/tests/test_app.py`:
```python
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
    application = app_module.create_app(agent=FakeAgent())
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
    assert "hola" in body       # token emitido por SSE
    assert "done" in body       # evento de cierre
```

- [ ] **Step 2: Ejecutar el test para verlo fallar**

Run: `cd web-demo && python -m pytest tests/test_app.py -v`
Expected: FAIL (`ModuleNotFoundError` o `AttributeError: create_app`)

- [ ] **Step 3: Implementar `web_demo/app.py`**

```python
# web-demo/web_demo/app.py
import json
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import (HTMLResponse, JSONResponse, RedirectResponse,
                               StreamingResponse)
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from web_demo import config
from web_demo.auth import check_credentials
from web_demo.session_state import ConversationStore

_STATIC = Path(__file__).resolve().parent / "static"


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def create_app(agent, store: ConversationStore | None = None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key=config.SESSION_SECRET or "dev")
    store = store or ConversationStore()

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        if not request.session.get("user"):
            return RedirectResponse("/login", status_code=303)
        return (_STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/login", response_class=HTMLResponse)
    async def login_page():
        return (_STATIC / "login.html").read_text(encoding="utf-8")

    @app.post("/login")
    async def login(request: Request, username: str = Form(...), password: str = Form(...)):
        if not check_credentials(username, password):
            return JSONResponse({"error": "usuario o contraseña incorrectos"}, status_code=401)
        request.session["user"] = username
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    async def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.post("/chat")
    async def chat(request: Request):
        user = request.session.get("user")
        if not user:
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        payload = await request.json()
        user_text = (payload or {}).get("message", "")
        sid = user  # un único usuario compartido; una transcripción por sesión de login
        messages = store.get(sid)

        async def event_stream():
            async for ev in agent.run(messages, user_text):
                yield _sse(ev)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    if _STATIC.exists():
        app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")

    return app
```

- [ ] **Step 4: Crear placeholders mínimos de estáticos para que el test cargue**

Crea `web-demo/web_demo/static/login.html` y `web-demo/web_demo/static/index.html` con contenido mínimo (se completan en Task 10):

`login.html`:
```html
<!doctype html><meta charset="utf-8"><title>Login</title>
<form method="post" action="/login">
  <input name="username" placeholder="usuario">
  <input name="password" type="password" placeholder="contraseña">
  <button>Entrar</button>
</form>
```

`index.html`:
```html
<!doctype html><meta charset="utf-8"><title>docs-rag demo</title>
<div id="chat"></div>
```

- [ ] **Step 5: Ejecutar el test para verlo pasar**

Run: `cd web-demo && python -m pytest tests/test_app.py -v`
Expected: PASS (3 passed)

- [ ] **Step 6: Implementar `server.py` (entrypoint real)**

```python
# web-demo/server.py
import truststore
truststore.inject_into_ssl()

import anyio

from web_demo import config
from web_demo.agent import Agent
from web_demo.app import create_app
from web_demo.llm import AzureChat
from web_demo.mcp_client import McpClient, to_openai_tool
from web_demo.prompt import load_system_prompt

config.ensure_required()

mcp = McpClient(config.MCP_BASE_URL, config.MCP_API_KEY)
llm = AzureChat(config.AOAI_ENDPOINT, config.AOAI_KEY,
                config.AOAI_CHAT_DEPLOYMENT, config.AOAI_API_VERSION)

# Descubre las tools del MCP una vez, al arrancar.
tools = [to_openai_tool(t) for t in anyio.run(mcp.list_tools)]

agent = Agent(llm, mcp, system_prompt=load_system_prompt(), tools=tools)
app = create_app(agent=agent)
```

- [ ] **Step 7: Ejecutar toda la suite**

Run: `cd web-demo && python -m pytest tests -v`
Expected: PASS (todos los tests de las tareas 1-9)

- [ ] **Step 8: Commit**

```bash
git add web-demo/web_demo/app.py web-demo/server.py web-demo/web_demo/static/login.html web-demo/web_demo/static/index.html web-demo/tests/test_app.py
git commit -m "feat(web-demo): app FastAPI con login, chat SSE y entrypoint"
```

---

## Task 10: UI de chat, build/deploy y smoke manual

**Files:**
- Modify: `web-demo/web_demo/static/index.html`
- Modify: `web-demo/web_demo/static/login.html`
- Create: `web-demo/web_demo/static/app.js`
- Create: `web-demo/build_zip.py`
- Create: `web-demo/README.md`

- [ ] **Step 1: Completar `login.html`**

```html
<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Acceso — docs-rag demo</title>
<style>
  body{font-family:system-ui,sans-serif;display:grid;place-items:center;height:100vh;margin:0;background:#0f172a;color:#e2e8f0}
  form{background:#1e293b;padding:2rem;border-radius:12px;display:grid;gap:.75rem;width:280px}
  h1{font-size:1.1rem;margin:0 0 .5rem}
  input{padding:.6rem;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#e2e8f0}
  button{padding:.6rem;border:0;border-radius:8px;background:#6366f1;color:#fff;font-weight:600;cursor:pointer}
  #err{color:#f87171;font-size:.85rem;min-height:1rem}
</style></head>
<body>
<form id="f">
  <h1>docs-rag · demo TFM</h1>
  <input name="username" placeholder="usuario" autocomplete="username">
  <input name="password" type="password" placeholder="contraseña" autocomplete="current-password">
  <button>Entrar</button>
  <div id="err"></div>
</form>
<script>
document.getElementById('f').addEventListener('submit', async (e) => {
  e.preventDefault();
  const data = new FormData(e.target);
  const resp = await fetch('/login', {method:'POST', body:data});
  if (resp.redirected) { location.href = resp.url; return; }
  document.getElementById('err').textContent = 'Usuario o contraseña incorrectos';
});
</script>
</body></html>
```

- [ ] **Step 2: Completar `index.html`**

```html
<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>docs-rag · demo TFM</title>
<style>
  :root{color-scheme:dark}
  body{font-family:system-ui,sans-serif;margin:0;background:#0f172a;color:#e2e8f0;display:flex;flex-direction:column;height:100vh}
  header{padding:.75rem 1rem;background:#1e293b;display:flex;justify-content:space-between;align-items:center}
  header h1{font-size:1rem;margin:0}
  header a{color:#94a3b8;font-size:.85rem}
  #log{flex:1;overflow-y:auto;padding:1rem;display:flex;flex-direction:column;gap:.75rem}
  .msg{max-width:70ch;padding:.6rem .9rem;border-radius:12px;white-space:pre-wrap;line-height:1.45}
  .user{align-self:flex-end;background:#6366f1;color:#fff}
  .assistant{align-self:flex-start;background:#1e293b}
  .tool{align-self:flex-start;font-size:.8rem;color:#a5b4fc;font-style:italic}
  form{display:flex;gap:.5rem;padding:1rem;background:#1e293b}
  #inp{flex:1;padding:.7rem;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#e2e8f0}
  button{padding:.7rem 1.2rem;border:0;border-radius:8px;background:#6366f1;color:#fff;font-weight:600;cursor:pointer}
</style></head>
<body>
<header>
  <h1>docs-rag · demo TFM</h1>
  <form method="post" action="/logout"><a href="#" onclick="this.closest('form').submit();return false">salir</a></form>
</header>
<div id="log"></div>
<form id="f">
  <input id="inp" placeholder="Escribe tu mensaje…" autocomplete="off">
  <button>Enviar</button>
</form>
<script src="/static/app.js"></script>
</body></html>
```

- [ ] **Step 3: Crear `app.js` (cliente SSE)**

```javascript
// web-demo/web_demo/static/app.js
const log = document.getElementById('log');
const form = document.getElementById('f');
const inp = document.getElementById('inp');

function bubble(cls, text) {
  const el = document.createElement('div');
  el.className = 'msg ' + cls;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return el;
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const message = inp.value.trim();
  if (!message) return;
  bubble('user', message);
  inp.value = '';

  const resp = await fetch('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  });
  if (resp.status === 401) { location.href = '/login'; return; }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let answer = null;
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split('\n\n');
    buffer = frames.pop();
    for (const frame of frames) {
      const line = frame.replace(/^data: /, '').trim();
      if (!line) continue;
      const ev = JSON.parse(line);
      if (ev.type === 'token') {
        if (!answer) answer = bubble('assistant', '');
        answer.textContent += ev.text;
        log.scrollTop = log.scrollHeight;
      } else if (ev.type === 'tool') {
        if (ev.status === 'start') bubble('tool', '⚙️ ejecutando ' + ev.name + '…');
      } else if (ev.type === 'done') {
        answer = null;
      }
    }
  }
});
```

- [ ] **Step 4: Crear `build_zip.py` (calcado del de `mcp/`, adaptado)**

```python
# web-demo/build_zip.py
"""Empaqueta web-demo para 'az webapp deploy' con separadores '/' (compatibles Linux)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build.zip"
INCLUDE = ["server.py", "requirements.txt", "web_demo"]
EXCLUDE_DIRS = {"__pycache__", ".venv", ".pytest_cache", "tests"}


def _iter_files():
    for name in INCLUDE:
        path = ROOT / name
        if path.is_file():
            yield path
        elif path.is_dir():
            for p in path.rglob("*"):
                if p.is_file() and not (EXCLUDE_DIRS & set(p.relative_to(ROOT).parts)):
                    yield p


if __name__ == "__main__":
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in _iter_files():
            z.write(f, f.relative_to(ROOT).as_posix())
    print(f"Escrito {OUT}")
```

- [ ] **Step 5: Verificar que build_zip funciona**

Run: `cd web-demo && python build_zip.py`
Expected: imprime `Escrito .../build.zip` y el zip existe.

- [ ] **Step 6: Crear `README.md`**

Documenta: (a) config local copiando `.env.example` a `local.settings.json`; (b) generar el hash con `python hash_password.py <pw>` y meterlo en `WEB_PASSWORD_HASH`; (c) arranque local `uvicorn server:app`; (d) deploy a App Service B1 (mismo patrón que `mcp/README.md` §5, con las env vars de esta app y `startup-file` = `gunicorn -w 1 -k uvicorn.workers.UvicornWorker --bind=0.0.0.0:8000 server:app`); (e) recordatorio de que `MCP_BASE_URL` apunta al `/mcp` del servidor docs-rag ya desplegado y que los secretos van solo en Application Settings.

```markdown
# web-demo — cliente MCP + chat agéntico (demo TFM)

Web mínima protegida por usuario+contraseña donde un evaluador usa el MCP `docs-rag`
sin configurar nada. Actúa como **cliente MCP** contra el servidor `docs-rag` y usa
Azure OpenAI (`gpt-5-mini`) para el bucle agéntico. Todos los secretos viven **solo**
en variables de entorno del servidor.

## Config local

```powershell
cd web-demo
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt pytest pytest-asyncio
```

Copia `.env.example` a `local.settings.json` (formato `{ "Values": { ... } }`) y rellena.
Genera el hash de la contraseña (nunca la escribas en claro):

```powershell
.venv\Scripts\python hash_password.py <contraseña>    # copia la salida a WEB_PASSWORD_HASH
```

`MCP_BASE_URL` = URL del endpoint `/mcp` del docs-rag (local `http://127.0.0.1:8000/mcp`
o la pública). `MCP_API_KEY` = el mismo token Bearer del docs-rag.

## Arranque local

```powershell
.venv\Scripts\python -m uvicorn server:app --host 127.0.0.1 --port 8080
```

Abre `http://127.0.0.1:8080`, entra con el usuario/contraseña y chatea.

## Deploy a Azure App Service (B1)

Mismo patrón que `mcp/README.md`. `startup-file`:
`gunicorn -w 1 -k uvicorn.workers.UvicornWorker --bind=0.0.0.0:8000 server:app`.
Application Settings: `WEB_USER`, `WEB_PASSWORD_HASH`, `SESSION_SECRET`, `MCP_BASE_URL`,
`MCP_API_KEY`, `AOAI_ENDPOINT`, `AOAI_KEY`, `AOAI_CHAT_DEPLOYMENT`, `AOAI_API_VERSION`,
`SCM_DO_BUILD_DURING_DEPLOYMENT=true`. Empaqueta con `python build_zip.py` y despliega
con `az webapp deploy --src-path build.zip --type zip`.

## Tests

```powershell
.venv\Scripts\python -m pytest tests -v
```
```

- [ ] **Step 7: Smoke manual (con el docs-rag corriendo en local o desplegado)**

1. Arranca el `docs-rag` (ver `mcp/README.md` §3) y anota su `MCP_API_KEY`.
2. Rellena `local.settings.json` de `web-demo` (incl. `MCP_BASE_URL` al `/mcp`).
3. `uvicorn server:app --port 8080`, abre la web, login.
4. Prueba consulta: "¿qué documentos hay sobre X?" → debe verse el evento ⚙️ de una tool y una respuesta con fuentes.
5. Prueba autoría: "quiero crear un artículo sobre Y" → el agente debe hacer preguntas socráticas de una en una.
Expected: tokens en streaming, badges de tool-calling, y el flujo de autoría respeta el playbook de `AGENTS.md`.

- [ ] **Step 8: Commit**

```bash
git add web-demo/web_demo/static/ web-demo/build_zip.py web-demo/README.md
git commit -m "feat(web-demo): UI de chat SSE, build_zip y README de despliegue"
```

---

## Self-Review (hecho al escribir el plan)

- **Cobertura del spec:** auth/un usuario (Task 2,8,9) · cliente MCP HTTP+Bearer (Task 5) · agente sobre gpt-5-mini con tools del MCP (Task 6,7) · system prompt = AGENTS.md (Task 4) · estado en memoria por sesión (Task 3,9) · SSE (Task 6,7,9,10) · config solo en env vars (Task 1) · deploy App Service (Task 10). Todas las secciones del spec tienen tarea.
- **Placeholders:** ninguno; todo el código va completo. El README de Task 10 incluye su contenido.
- **Consistencia de tipos/nombres:** `ConversationStore.get/reset`, `McpClient.list_tools/call_tool`, `to_openai_tool`, `tool_result_text`, `apply_tool_call_deltas`, `AzureChat.run`, `Agent(llm, mcp, system_prompt, tools).run(messages, user_text)`, eventos `{token|tool|tool_calls|done}`, `create_app(agent, store=None)`, `check_credentials` — usados de forma coherente entre tareas.
- **Nota de deps de test:** `pytest-asyncio` se instala junto a `pytest` (documentado en el README); `pytest.ini` fija `asyncio_mode = auto`.
```
