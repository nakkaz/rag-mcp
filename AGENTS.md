# AGENTS.md — Reglas para agentes IA que operan en este repositorio

Este fichero lo lee cualquier agente IA que trabaje sobre el repositorio `rag-mcp`
(Claude Desktop, Claude Code, Cursor, GitHub Copilot). Sigue estas reglas siempre que
el usuario te pida buscar/consultar el corpus documental, o crear/editar/revisar un
artículo.

## Contexto del proyecto

`rag-mcp` es un RAG documental (búsqueda semántica sobre `.txt`/`.md`/`.docx`/`.pdf`)
con un servidor MCP asociado, **`docs-rag`** (código en `mcp/`), que expone cinco
tools. El índice que consulta lo mantiene un pipeline de ingesta independiente
(`rag-indexer/`) que parsea, trocea y vectoriza los documentos subidos a un
contenedor de Blob Storage.

Cualquier cliente MCP se conecta al servidor con un token estático en
`Authorization: Bearer <MCP_API_KEY>` — ver `mcp/README.md` para el detalle de
configuración y conexión.

## Las cinco tools

| Tool | Qué hace |
|---|---|
| `buscar_documentos` | Búsqueda semántica cruda sobre el corpus: devuelve fragmentos con su fuente y score. |
| `consultar` | Responde una pregunta en lenguaje natural con RAG + LLM, citando las fuentes usadas. |
| `iniciar_articulo` | Abre el flujo de autoría de un artículo nuevo (o la edición de uno existente): sintetiza un borrador y devuelve un `flujo_id` + el playbook socrático. |
| `crear_articulo` | Renderiza el Markdown final del artículo y lo sube al contenedor de documentos. Exige el `flujo_id` de `iniciar_articulo`. |
| `revisar_articulo` | Relee el artículo ya publicado desde el corpus (contexto limpio) y hace una revisión de calidad. |

## Dos flujos

### Flujo de autoría

1. **Empieza siempre con `iniciar_articulo`.** Pásale el material de origen (notas del
   usuario) y/o el nombre de un artículo existente a editar. Devuelve `flujo_id` +
   `playbook` + un borrador ya sintetizado + los huecos pendientes.
2. **Conduce el Q&A de forma socrática: una pregunta por turno**, con una breve
   explicación, preguntando solo por los huecos devueltos. No repitas preguntas sobre
   datos que el usuario ya haya dado. No combines varias preguntas en un turno.
3. Cuando el usuario confirme el contenido, muéstrale un **preview en Markdown** del
   artículo completo y pide confirmación explícita antes de publicar.
4. Llama a **`crear_articulo`** con el `flujo_id`, el título y las secciones. Esto sube
   el `.md` al contenedor de documentos y, si el servidor tiene configurado
   `REINDEXER_URL`, **dispara automáticamente el reindexado** del documento recién
   subido llamando al endpoint HTTP del `rag-indexer`. Si el reindexer no está
   configurado, o si la llamada falla, `crear_articulo` no falla por ello: el artículo
   queda subido igualmente y la respuesta trae un `aviso` + la instrucción de disparar
   el reindex a mano (ver README del `rag-indexer`).
5. Revisa el `siguiente_paso` que devuelve `crear_articulo`: si el reindex se disparó solo,
   el único paso pendiente es `revisar_articulo`; si no (sin `REINDEXER_URL` configurada o
   con fallo), dispara antes el reindexado por HTTP a mano.
6. **Llama siempre a `revisar_articulo`** con el nombre de fichero devuelto y muestra
   los hallazgos al usuario. Este paso **no es opcional**, aunque ninguna tool lo
   fuerce técnicamente: sigue el `siguiente_paso` que devuelve `crear_articulo`.

Nota: los documentos subidos **directamente al Blob** (fuera de `crear_articulo`, p.ej.
un fichero externo vía portal/`azcopy`) siguen necesitando reindex manual siempre —
`REINDEXER_URL` solo automatiza el reindex del artículo que la propia `crear_articulo`
acaba de subir.

### Flujo de consulta

- Usa `buscar_documentos` cuando quieras los fragmentos crudos (por ejemplo, para
  explorar qué hay en el corpus sobre un tema).
- Usa `consultar` cuando el usuario haga una pregunta directa en lenguaje natural: el
  propio servidor recupera el contexto y redacta la respuesta citando las fuentes.

## Templates

El template Markdown del artículo vive **dentro del servidor MCP**, en
`mcp/templates/`, y lo lee el propio servidor al renderizar. Los clientes no necesitan
acceso al sistema de archivos del servidor ni deben hardcodear la estructura del
artículo: la aporta `iniciar_articulo` en su respuesta.
