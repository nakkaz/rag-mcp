# Despliegue en Azure — paso a paso

Guía completa para levantar `rag-mcp` en Azure desde cero, con coste ≈ €0
(Azure AI Search en tier **Free**, Function en **Consumption**, App Service **B1** opcional).

Arquitectura que vas a desplegar:

```
Blob Storage (contenedor "documents")
        │  lee blobs
        ▼
rag-indexer (Azure Function, HTTP "reindex")  ──►  Azure AI Search (Free, índice "documents")
        │  embeddings                                        ▲
        ▼                                                    │ vector_search (lectura)
Azure OpenAI (text-embedding-3-small + gpt-5-mini)           │
                                                    rag-mcp (App Service B1) ──► clientes MCP
```

Todos los comandos son **PowerShell**. Ejecuta los bloques en orden.

---

## 0. Prerrequisitos

```powershell
winget install Microsoft.AzureCLI
winget install Microsoft.AzureFunctionsCoreTools
# Reabre la terminal tras instalar
az --version      # debe responder
func --version    # debe responder 4.x
```

Login y selección de suscripción:

```powershell
az login
az account list -o table
az account set --subscription "<nombre-o-id-de-tu-suscripcion>"
```

> Necesitas que tu suscripción tenga habilitado **Azure OpenAI** (si es una cuenta nueva,
> puede requerir solicitar acceso en el portal). El resto de servicios están disponibles por
> defecto.

---

## 1. Variables

Define todo aquí una vez. Los nombres con `$rand` tienen que ser únicos globalmente.

```powershell
$rand    = Get-Random -Maximum 9999
$RG      = "rg-rag-mcp"
$LOC     = "swedencentral"                 # región con Azure OpenAI + modelos disponibles

$AOAI    = "aoai-rag-mcp-$rand"            # Azure OpenAI (único global)
$SEARCH  = "srch-rag-mcp-$rand"            # Azure AI Search (único global, minúsculas)
$STORAGE = "stragmcp$rand"                 # Storage (3-24, minúsculas, sin guiones)
$FUNC    = "func-rag-mcp-$rand"            # Function App (único global)
$PLAN    = "plan-rag-mcp"
$APP     = "mcp-rag-$rand"                 # App Service del MCP (único global => URL pública)
$WEBAPP  = "web-rag-$rand"                 # App Service de la web-demo/chat (único global => URL pública)

$CONTAINER = "documents"
$INDEX     = "documents"
$EMB_DEPLOY  = "text-embedding-3-small"
$CHAT_DEPLOY = "gpt-5-mini"

# Token que exigirá el MCP a los clientes (guárdalo, lo necesitas al conectar el cliente):
$MCP_API_KEY = [Convert]::ToBase64String((1..24 | ForEach-Object { Get-Random -Maximum 256 }))
$MCP_API_KEY
```

Apunta el valor de `$MCP_API_KEY` que se imprime.

---

## 2. Resource group

```powershell
az group create -n $RG -l $LOC
```

---

## 3. Azure OpenAI + los dos deployments

```powershell
# El recurso
az cognitiveservices account create -n $AOAI -g $RG -l $LOC `
    --kind OpenAI --sku S0 --custom-domain $AOAI --yes

# Deployment de embeddings (1536 dims)
az cognitiveservices account deployment create -n $AOAI -g $RG `
    --deployment-name $EMB_DEPLOY `
    --model-name text-embedding-3-small --model-version "1" --model-format OpenAI `
    --sku-name Standard --sku-capacity 50

# Deployment de chat (autoría/revisión de artículos)
az cognitiveservices account deployment create -n $AOAI -g $RG `
    --deployment-name $CHAT_DEPLOY `
    --model-name gpt-5-mini --model-version "2025-08-07" --model-format OpenAI `
    --sku-name GlobalStandard --sku-capacity 20
```

> Notas sobre el modelo de chat:
> - `gpt-4o-mini` (versión `2024-07-18`) quedó **DEPRECADO**; por eso se usa `gpt-5-mini`.
> - La disponibilidad y la **cuota** de cada modelo varían por región/suscripción.
>   Compruébalas con `az cognitiveservices account list-models -n $AOAI -g $RG` y
>   `az cognitiveservices usage list -l $LOC`, y elige un modelo **GA** con cuota > 0.
> - Los modelos GPT-5 requieren `max_completion_tokens` (en vez de `max_tokens`) y
>   `temperature` por defecto (no personalizable); el servidor ya lo maneja así en
>   `llm_client.py`, así que no hay que tocar código.
>
> Si un `--model-version` da error por disponibilidad en tu región, lista las versiones
> válidas con:
> `az cognitiveservices account list-models -n $AOAI -g $RG --query "[].{model:name,version:version}" -o table`

---

## 4. Azure AI Search (tier Free)

```powershell
az search service create -n $SEARCH -g $RG -l $LOC --sku free
```

> **Límite:** solo puede existir **un** servicio Search Free por suscripción (50 MB, 3
> índices, sin semantic ranker; soporta búsqueda vectorial, que es lo que usamos). El índice
> `documents` lo crea automáticamente la Function la primera vez que se ejecuta (Task de
> `ensure_index`); no hay que crearlo a mano.

---

## 5. Storage Account + contenedor de documentos

```powershell
az storage account create -n $STORAGE -g $RG -l $LOC --sku Standard_LRS --kind StorageV2

# Connection string (la usan tanto la Function como el MCP para leer/escribir blobs)
$BLOB_CONN = az storage account show-connection-string -n $STORAGE -g $RG --query connectionString -o tsv

# Contenedor "documents"
az storage container create -n $CONTAINER --connection-string $BLOB_CONN
```

---

## 6. Capturar endpoints y keys

```powershell
$AOAI_ENDPOINT   = "https://$AOAI.openai.azure.com/"
$AOAI_KEY        = az cognitiveservices account keys list -n $AOAI -g $RG --query key1 -o tsv

$SEARCH_ENDPOINT = "https://$SEARCH.search.windows.net"
$SEARCH_ADMIN    = az search admin-key show --service-name $SEARCH -g $RG --query primaryKey -o tsv       # lectura/escritura -> indexer
$SEARCH_QUERY    = az search query-key list --service-name $SEARCH -g $RG --query "[0].key" -o tsv         # solo lectura -> MCP

# Comprueba que no están vacíos:
$AOAI_ENDPOINT; $AOAI_KEY.Substring(0,6)+"..."; $SEARCH_ENDPOINT; $SEARCH_ADMIN.Substring(0,6)+"..."; $SEARCH_QUERY.Substring(0,6)+"..."
```

---

## 7. Desplegar el indexer (`rag-indexer`)

### 7.1 Crear la Function App (Consumption, Python 3.11)

```powershell
az functionapp create -n $FUNC -g $RG `
    --storage-account $STORAGE `
    --consumption-plan-location $LOC `
    --os-type Linux --runtime python --runtime-version 3.11 --functions-version 4
```

### 7.2 App Settings del indexer

```powershell
az functionapp config appsettings set -n $FUNC -g $RG --settings `
  "BLOB_CONNECTION_STRING=$BLOB_CONN" `
  "BLOB_CONTAINER=$CONTAINER" `
  "AOAI_ENDPOINT=$AOAI_ENDPOINT" `
  "AOAI_KEY=$AOAI_KEY" `
  "AOAI_EMBEDDING_DEPLOYMENT=$EMB_DEPLOY" `
  "SEARCH_ENDPOINT=$SEARCH_ENDPOINT" `
  "SEARCH_KEY=$SEARCH_ADMIN" `
  "SEARCH_INDEX_NAME=$INDEX"
```

### 7.3 Publicar el código

Lánzalo **desde dentro de `rag-indexer/`** (donde están `function_app.py` y `host.json`) y
con el flag `--python`:

```powershell
cd rag-indexer
func azure functionapp publish $FUNC --python
cd ..
```

Tarda 1-2 min (Azure instala `requirements.txt` en el host Linux y reinicia). Termina
mostrando la function `reindex` con su URL.

> **`--python` es necesario** porque `func` deduce el lenguaje del directorio actual y, en un
> clon fresco, no existe `local.settings.json` (está en `.gitignore`), así que no puede leer
> `FUNCTIONS_WORKER_RUNTIME` y falla con *"Can't determine project language / Worker runtime
> cannot be 'None'"*. El flag lo fuerza. Las App Settings ya están en Azure (§7.2), por lo que
> no hace falta `local.settings.json` para publicar en la nube.
>
> Si `func` falla por SSL tras el proxy corporativo, apunta Node a tu bundle de CA antes:
> `$env:NODE_EXTRA_CA_CERTS = "$env:USERPROFILE\corp-ca-bundle.pem"` (ver §13).

### 7.4 Subir documentos y disparar el primer reindexado

Sube algún documento de prueba al contenedor:

```powershell
# un fichero suelto
az storage blob upload --connection-string $BLOB_CONN -c $CONTAINER `
    -f ".\ruta\a\mi-documento.pdf" -n "mi-documento.pdf"

# o una carpeta entera
az storage blob upload-batch --connection-string $BLOB_CONN -d $CONTAINER -s ".\mis-docs"
```

Dispara el reindex (rebuild completo). Necesitas la function key:

```powershell
$FUNC_KEY = az functionapp keys list -n $FUNC -g $RG --query "functionKeys.default" -o tsv
$REINDEX_URL = "https://$FUNC.azurewebsites.net/api/reindex?code=$FUNC_KEY"

# rebuild completo (cuerpo vacío)
Invoke-RestMethod -Uri $REINDEX_URL -Method Post -ContentType "application/json" -Body "{}"

# (opcional) reindexar un solo documento
Invoke-RestMethod -Uri $REINDEX_URL -Method Post -ContentType "application/json" `
    -Body '{"blob":"mi-documento.pdf"}'
```

Respuesta esperada: `{"status":"ok","scope":"full"}`. Verifica en el portal
(`$SEARCH` → Indexes → `documents` → Search explorer, query `*`) que hay chunks.

---

## 8. Desplegar el MCP (`rag-mcp`) en App Service

> Alternativa: para el demo puedes ejecutarlo en **local** (`uvicorn`) sin App Service —
> ver `mcp/README.md`. Aquí va el despliegue en Azure.

### 8.1 Crear el App Service (Linux, B1)

```powershell
az appservice plan create -n $PLAN -g $RG --is-linux --sku B1 -l $LOC
az webapp create -g $RG --plan $PLAN -n $APP --runtime "PYTHON:3.11"
```

### 8.2 Startup command (gunicorn+uvicorn directo, NO script bash)

```powershell
az webapp config set -g $RG -n $APP `
  --startup-file "gunicorn -w 1 -k uvicorn.workers.UvicornWorker --bind=0.0.0.0:8000 server:app"
```

### 8.3 App Settings del MCP

```powershell
az webapp config appsettings set -g $RG -n $APP --settings `
  "SCM_DO_BUILD_DURING_DEPLOYMENT=true" `
  "MCP_API_KEY=$MCP_API_KEY" `
  "BLOB_CONNECTION_STRING=$BLOB_CONN" `
  "BLOB_CONTAINER=$CONTAINER" `
  "AOAI_ENDPOINT=$AOAI_ENDPOINT" `
  "AOAI_KEY=$AOAI_KEY" `
  "AOAI_EMBEDDING_DEPLOYMENT=$EMB_DEPLOY" `
  "AOAI_CHAT_DEPLOYMENT=$CHAT_DEPLOY" `
  "SEARCH_ENDPOINT=$SEARCH_ENDPOINT" `
  "SEARCH_QUERY_KEY=$SEARCH_QUERY" `
  "SEARCH_INDEX_NAME=$INDEX" `
  "REINDEXER_URL=$REINDEX_URL"
```

> `SCM_DO_BUILD_DURING_DEPLOYMENT=true` es **obligatorio y debe estar ANTES del deploy**: sin
> él no se instala `requirements.txt` y el contenedor entra en crash-loop (502).

> `REINDEXER_URL=$REINDEX_URL` habilita el **reindex automático** al crear artículos: con
> esta variable configurada, `crear_articulo` dispara por sí solo el reindexado del
> documento recién subido (llamando al mismo endpoint `reindex` de la sección 7.4), y ya
> no hace falta repetir el paso manual tras publicar un artículo. Si se omite, o si la
> llamada falla, el reindex del artículo sigue quedando manual (la tool avisa en su
> respuesta). La ingesta de documentos externos (subidos directamente al contenedor) sigue
> requiriendo siempre el reindex manual del paso 7.4.

### 8.4 Build + deploy del código

```powershell
cd mcp
python build_zip.py     # genera build.zip (NO uses Compress-Archive)
az webapp deploy -g $RG -n $APP --src-path build.zip --type zip
cd ..
```

Tarda 1-3 min. Termina en `{ "status": "Succeeded" }`.

### 8.5 Verificar

```powershell
az webapp log tail -g $RG -n $APP     # busca "gunicorn ... starting" / "Application startup complete"

# sin token -> 401
curl.exe -i "https://$APP.azurewebsites.net/mcp"
# con token -> ya no 401 (handshake MCP)
curl.exe -i -H "Authorization: Bearer $MCP_API_KEY" "https://$APP.azurewebsites.net/mcp"
```

---

## 8B. Desplegar la web-demo (chat del TFM) en App Service

La **web-demo** (código en `web-demo/`) es una web mínima con login usuario+contraseña y un
chat agéntico que actúa como **cliente MCP** del `docs-rag` que acabas de desplegar. Es lo
que compartes con el tribunal para que use el MCP sin configurar nada. Reutiliza el **mismo
App Service Plan `$PLAN`** del paso 8 (no cuesta un B1 extra) y el **mismo Azure OpenAI**.

> El código de la web-demo vive en la rama `feat/web-demo`. Sitúate en ella antes de
> empaquetar: `git checkout feat/web-demo`.
>
> **Requisito de orden:** el MCP (§8) debe estar **arrancado y accesible** antes de iniciar
> la web-demo. Al arrancar, `server.py` descubre las tools llamando al MCP una vez; si el MCP
> no responde, el proceso de la web no levanta. Deja el MCP en marcha (no lo apagues con
> `az webapp stop`) mientras uses la web.

### 8B.1 Generar las credenciales de login (nunca en el repo)

El repo es público, así que la contraseña **no** se guarda en código: se guarda su *hash* como
App Setting. Genera el hash con el CLI de la propia web-demo y un secreto de sesión aleatorio:

```powershell
$WEB_USER = "tribunal"                     # el usuario que darás al evaluador

cd web-demo
$WEB_PASSWORD_HASH = python hash_password.py "<la-contraseña-que-daras-al-tribunal>"
cd ..

$SESSION_SECRET = python -c "import secrets; print(secrets.token_hex(32))"

# comprueba que no están vacíos (el hash empieza por 'pbkdf2_sha256$'):
$WEB_PASSWORD_HASH; $SESSION_SECRET
```

Apunta el `$WEB_USER` y la contraseña en claro **fuera del repo** (es lo que entregarás al
tribunal); en Azure solo viaja el hash.

### 8B.2 Crear el App Service (reutiliza el plan `$PLAN`)

```powershell
az webapp create -g $RG --plan $PLAN -n $WEBAPP --runtime "PYTHON:3.11"
```

### 8B.3 Startup command

```powershell
az webapp config set -g $RG -n $WEBAPP `
  --startup-file "gunicorn -w 1 -k uvicorn.workers.UvicornWorker --bind=0.0.0.0:8000 server:app"
```

### 8B.4 App Settings de la web-demo

```powershell
az webapp config appsettings set -g $RG -n $WEBAPP --settings `
  "SCM_DO_BUILD_DURING_DEPLOYMENT=true" `
  "WEB_USER=$WEB_USER" `
  "WEB_PASSWORD_HASH=$WEB_PASSWORD_HASH" `
  "SESSION_SECRET=$SESSION_SECRET" `
  "MCP_BASE_URL=https://$APP.azurewebsites.net/mcp" `
  "MCP_API_KEY=$MCP_API_KEY" `
  "AOAI_ENDPOINT=$AOAI_ENDPOINT" `
  "AOAI_KEY=$AOAI_KEY" `
  "AOAI_CHAT_DEPLOYMENT=$CHAT_DEPLOY" `
  "AOAI_API_VERSION=2024-10-21"
```

> `MCP_BASE_URL` apunta al `/mcp` del App Service del MCP (§8) y `MCP_API_KEY` es el **mismo
> token** que exige ese MCP: la web-demo es simplemente otro cliente MCP más. No necesita las
> claves de Blob ni de Search (solo habla con el MCP y con Azure OpenAI).

### 8B.5 Build + deploy del código

```powershell
cd web-demo
python build_zip.py     # genera build.zip (NO uses Compress-Archive)
az webapp deploy -g $RG -n $WEBAPP --src-path build.zip --type zip
cd ..
```

### 8B.6 Verificar y validar

```powershell
az webapp log tail -g $RG -n $WEBAPP     # busca "Application startup complete"

# URL pública de la web (ábrela en el navegador):
"https://$WEBAPP.azurewebsites.net"
```

Validación manual (lo que hará el tribunal):

1. Abre `https://$WEBAPP.azurewebsites.net` → te redirige a `/login`.
2. Entra con `$WEB_USER` + la contraseña en claro que elegiste en 8B.1.
3. **Consulta:** escribe *"¿qué documentos hay sobre &lt;tema&gt;?"* → verás el badge
   `⚙️ ejecutando consultar…` y una respuesta en streaming citando fuentes (el MCP en acción).
4. **Autoría:** escribe *"quiero crear un artículo sobre &lt;tema&gt;"* → el agente conduce el
   flujo socrático (una pregunta por turno), muestra un preview y, al confirmar, publica con
   `crear_articulo` y termina con `revisar_articulo`.

Para el entregable, comparte con el tribunal solo tres cosas: la **URL**, el **usuario** y la
**contraseña**. Nada de tokens ni configuración.

---

## 9. Conectar un cliente MCP

URL del servidor: `https://<APP>.azurewebsites.net/mcp` (imprime `"https://$APP.azurewebsites.net/mcp"`).

**Claude Code:**

```powershell
claude mcp add --transport http docs-rag "https://$APP.azurewebsites.net/mcp" --header "Authorization: Bearer $MCP_API_KEY"
```

**VS Code / GitHub Copilot** (`.vscode/mcp.json`):

```json
{
  "servers": {
    "docs-rag": {
      "type": "http",
      "url": "https://<APP>.azurewebsites.net/mcp",
      "headers": { "Authorization": "Bearer ${input:mcp_api_key}" }
    }
  },
  "inputs": [
    { "type": "promptString", "id": "mcp_api_key", "description": "MCP API key", "password": true }
  ]
}
```

---

## 10. Smoke test end-to-end

1. Sube un documento al contenedor (paso 7.4).
2. Dispara el reindex (paso 7.4).
3. En una conversación con el MCP conectado: *"busca en los documentos sobre &lt;tema&gt;"*
   (usa `buscar_documentos`) o una pregunta directa (usa `consultar`).
4. Prueba la autoría: *"quiero crear un artículo"* → flujo `iniciar_articulo` →
   `crear_articulo` (sube el `.md` al contenedor y, con `REINDEXER_URL` configurada,
   reindexa el documento por sí solo) → `revisar_articulo`. Si no configuraste
   `REINDEXER_URL` (o la llamada al indexer falló), `crear_articulo` avisa en su
   respuesta: en ese caso repite el reindex manual (paso 7.4) antes de `revisar_articulo`.

---

## 11. Operación y coste

- **Cambiar código** (`.py`/`requirements.txt`): indexer → `func azure functionapp publish $FUNC --python`;
  MCP → `python build_zip.py` + `az webapp deploy ...`; web-demo → igual que el MCP pero desde
  `web-demo/` y contra `-n $WEBAPP`.
- **web-demo y MCP comparten el plan `$PLAN`**: un solo B1 hospeda ambas webapps. La web-demo
  necesita que el MCP esté arrancado (no lo pares mientras uses la web).
- **Rotar la contraseña de la web**: regenera el hash (8B.1) y
  `az webapp config appsettings set -g $RG -n $WEBAPP --settings "WEB_PASSWORD_HASH=<nuevo>"`.
- **Cambiar configuración** (App Settings): no requiere redeploy, el servicio se reinicia solo.
- **Rotar el token del MCP**: `az webapp config appsettings set -g $RG -n $APP --settings "MCP_API_KEY=<nuevo>"`.
- **Coste**: Search Free €0 · Function Consumption ≈ €0 en reposo · Blob/AOAI céntimos ·
  App Service B1 ≈ €13/mes (el único coste real; apágalo o usa el MCP en local para bajarlo a €0).

Apagar el App Service para no facturar el B1 sin borrarlo:

```powershell
az webapp stop -g $RG -n $APP     # az webapp start ... para reactivarlo
```

## 12. Teardown (borrar todo)

```powershell
az group delete -n $RG --yes --no-wait
```

Borra el resource group entero con todos los recursos. (El servicio Search Free se libera y
podrás volver a crear otro Free en la suscripción.)

---

## 13. Troubleshooting — proxy corporativo (SSL)

Detrás de un proxy que intercepta TLS con una CA propia, las herramientas fallan con
`CERTIFICATE_VERIFY_FAILED / self-signed certificate in certificate chain` porque usan su
propio almacén de certificados, no el de Windows. Afecta a los comandos que tocan el **plano
de datos / SCM**: `az storage container create`, `az storage blob upload*`, `az webapp deploy`
y `func azure functionapp publish` (los de `management.azure.com` suelen ir por una ruta
permitida y no fallan).

**Fix (una vez por terminal):** genera un bundle PEM con las CA de tu máquina (incluye la del
proxy) y apunta las herramientas a él.

```powershell
$pem = "$env:USERPROFILE\corp-ca-bundle.pem"
Get-ChildItem Cert:\LocalMachine\Root, Cert:\LocalMachine\CA, Cert:\CurrentUser\Root | ForEach-Object {
  "-----BEGIN CERTIFICATE-----"
  [Convert]::ToBase64String($_.RawData, [System.Base64FormattingOptions]::InsertLineBreaks)
  "-----END CERTIFICATE-----"
} | Set-Content -Path $pem -Encoding ascii

# Azure CLI (az) usa REQUESTS_CA_BUNDLE:
$env:REQUESTS_CA_BUNDLE = $pem
# Azure Functions Core Tools (func) usa Node -> NODE_EXTRA_CA_CERTS:
$env:NODE_EXTRA_CA_CERTS = $pem
```

Deja ambas variables puestas durante todo el despliegue. Son **por terminal**: si abres otra,
vuelve a asignarlas (el `.pem` ya generado se reutiliza) y re-ejecuta el bloque de la §1
(Variables), que también se pierden al cambiar de terminal.

Si la CA del proxy no está en `LocalMachine\Root`, añade `Cert:\CurrentUser\CA` a la
exportación. Como **último recurso** (inseguro, solo para desatascar el demo) puedes desactivar
la verificación del CLI en esa terminal: `$env:AZURE_CLI_DISABLE_CONNECTION_VERIFICATION = "1"`
(no lo dejes puesto).
