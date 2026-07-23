# Web-demo: cliente MCP + chat agéntico — Diseño

**Fecha:** 2026-07-23
**Estado:** Aprobado (pendiente de plan de implementación)

## Objetivo

Ofrecer una web pública muy simple, protegida por usuario+contraseña, donde un
evaluador del TFM pueda usar el MCP `docs-rag` **sin configurar nada**. La web
integra un agente conversacional (chat) que orquesta las cinco tools del MCP,
incluido el flujo socrático de autoría de artículos.

Restricción dura: **el repositorio es público**, así que ningún secreto
(contraseña, claves, tokens) puede vivir en el código. Todo va en variables de
entorno del servidor (Application Settings de Azure App Service).

## Decisiones tomadas

| Decisión | Elección |
|---|---|
| Experiencia | Chat/agente completo (las 5 tools, incl. autoría) |
| Motor LLM | Azure OpenAI `gpt-5-mini` ya desplegado (reutilizado) |
| Stack | Python + FastAPI, desplegado en Azure App Service |
| Conexión al MCP | Cliente MCP real por HTTP streamable + `Bearer` (Opción A) |
| Autenticación | Un único usuario+contraseña compartido |
| Estado de conversación | En memoria del proceso, por sesión |
| Respuesta del chat | Streaming SSE |

## Arquitectura

Un único backend **FastAPI** en un directorio nuevo `web-demo/` del repo. Hace
tres cosas:

1. Sirve una página de chat mínima (HTML + JS vanilla, sin framework de UI).
2. Login con usuario+contraseña guardados en el servidor; sesión por cookie firmada.
3. Corre el **bucle agéntico**: `gpt-5-mini` razona y decide tool-calls; el backend
   las ejecuta como **cliente MCP** contra el `docs-rag` remoto.

```
navegador ──HTTPS──► FastAPI web-demo ──┬─► Azure OpenAI (gpt-5-mini)  [razona + tool-calling]
   (login + chat)                       └─► MCP docs-rag (HTTP+Bearer) [ejecuta las 5 tools]
```

La web es "un cliente MCP más", igual que Claude Desktop: demuestra el servidor MCP
end-to-end y de forma honesta. No importa `rag_mcp` ni habla con Azure Search/Blob
directamente; solo necesita la clave del MCP.

## Componentes

### 1. Autenticación (`auth`)
- **Qué hace:** valida credenciales y gestiona la sesión web.
- **Cómo:** `/login` (POST usuario+contraseña) compara contra `WEB_USER` y
  `WEB_PASSWORD_HASH` (hash pbkdf2 o bcrypt) con comparación en tiempo constante
  (patrón `hmac.compare_digest` ya usado en `mcp/rag_mcp/auth.py`). Al validar, abre
  sesión con `SessionMiddleware` de Starlette firmada con `SESSION_SECRET`. Middleware
  que exige sesión válida en todo salvo `/login` y estáticos; sin sesión → redirect a
  login.
- **Depende de:** env vars `WEB_USER`, `WEB_PASSWORD_HASH`, `SESSION_SECRET`.
- **Nota:** un helper de línea de comandos (o instrucción en el README) para generar
  el hash de la contraseña, de modo que nunca se escriba en claro en ningún sitio.

### 2. Cliente MCP (`mcp_client`)
- **Qué hace:** conecta con el `docs-rag` remoto, descubre las tools y las invoca.
- **Cómo:** cliente MCP sobre HTTP streamable con cabecera `Authorization: Bearer
  <MCP_API_KEY>` apuntando a `MCP_BASE_URL`. Expone: `list_tools()` (schemas para
  pasar al LLM) y `call_tool(name, args)`.
- **Depende de:** env vars `MCP_BASE_URL`, `MCP_API_KEY`.

### 3. Agente (`agent`)
- **Qué hace:** el bucle de razonamiento + tool-calling.
- **Cómo:** llama a Azure OpenAI (`gpt-5-mini`) con tool-calling nativo. Las tool
  schemas provienen del MCP (paso 2), no se hardcodean. Bucle: modelo → (tool_calls)
  → ejecutar vía cliente MCP → devolver resultados al modelo → repetir hasta respuesta
  final.
- **System prompt:** es el contenido del **`AGENTS.md`** del proyecto (flujo socrático
  una-pregunta-por-turno, preview en Markdown antes de publicar, `revisar_articulo`
  siempre al final). Se carga como texto; la web se comporta igual que cualquier otro
  cliente MCP que respete el playbook.
- **Depende de:** env vars `AOAI_ENDPOINT`, `AOAI_KEY`, `AOAI_CHAT_DEPLOYMENT`,
  `AOAI_API_VERSION`; componentes 1 y 2.

### 4. Estado de conversación (`session_state`)
- **Qué hace:** conserva historial de mensajes y `flujo_id` de autoría entre turnos.
- **Cómo:** diccionario en memoria del proceso, keyed por session id de la cookie.
  Sin base de datos. Se pierde si el App Service se reinicia — aceptable para una demo.
- **Depende de:** id de sesión del componente 1.

### 5. API + UI (`app`)
- **Qué hace:** ensambla todo y sirve la interfaz.
- **Cómo:**
  - `GET /` → página de chat (si hay sesión) o redirect a login.
  - `GET /login` + `POST /login`.
  - `POST /chat` → recibe el mensaje del usuario, corre el agente y responde por
    **SSE**, emitiendo tokens y eventos de tool-calling (qué tool se invoca) para que
    el evaluador vea el MCP trabajando.
  - Estáticos: un `index.html` + JS mínimo que pinta el stream y renderiza Markdown.
- **Depende de:** componentes 1–4.

### 6. Configuración (todo en env vars del servidor)
`.env.example` en `web-demo/` (como en `mcp/`), sin valores reales:

```
WEB_USER=
WEB_PASSWORD_HASH=
SESSION_SECRET=
MCP_BASE_URL=
MCP_API_KEY=
AOAI_ENDPOINT=
AOAI_KEY=
AOAI_CHAT_DEPLOYMENT=gpt-5-mini
AOAI_API_VERSION=
```

## Flujo de datos (un turno de chat)

1. El navegador envía el mensaje del usuario a `POST /chat` (con cookie de sesión).
2. El backend recupera el historial de la sesión y lo pasa al agente.
3. El agente llama a `gpt-5-mini`; si el modelo pide tool-calls, el backend las
   ejecuta vía cliente MCP y devuelve los resultados al modelo.
4. Los tokens de la respuesta final (y los eventos de tool-calling) se emiten por SSE.
5. El backend actualiza el historial de la sesión (incluido `flujo_id` si se abrió un
   flujo de autoría).

## Manejo de errores

- **MCP caído / 401:** el agente devuelve un mensaje claro al usuario; se registra en
  logs del servidor. No se filtran claves.
- **Azure OpenAI error/timeout:** reintento acotado; si falla, mensaje de error legible
  por SSE.
- **Sesión expirada durante el chat:** `/chat` responde 401 y el JS redirige a login.
- **Login fallido:** mensaje genérico ("usuario o contraseña incorrectos"), sin pistas.

## Testing

- **auth:** hash correcto valida, incorrecto no; comparación en tiempo constante; rutas
  protegidas rechazan sin sesión.
- **mcp_client:** `list_tools`/`call_tool` contra un MCP simulado (schemas y errores).
- **agent:** el bucle ejecuta tool-calls y termina; el system prompt carga `AGENTS.md`.
- **app:** `/login` abre sesión; `/chat` sin sesión → 401; SSE emite eventos.

## Fuera de alcance (YAGNI)

- Múltiples usuarios / registro / roles.
- Persistencia de conversaciones (BD).
- Historial entre reinicios del servidor.
- Framework de UI (React/Next); basta HTML + JS vanilla.
