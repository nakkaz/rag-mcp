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

Genera `SESSION_SECRET` con algo aleatorio, p.ej. `python -c "import secrets; print(secrets.token_hex(32))"`.

> **Importante:** al arrancar, `server.py` descubre las tools del MCP llamando a
> `docs-rag` una vez. Si `docs-rag` no está accesible en ese momento, el proceso no
> levanta (falla el import) y no sirve ni la página de login. Asegúrate de que el MCP
> está en marcha y `MCP_BASE_URL`/`MCP_API_KEY` son correctos antes de arrancar o
> reiniciar la web. No hay reintento automático.

## Tests

```powershell
.venv\Scripts\python -m pytest tests -v
```
