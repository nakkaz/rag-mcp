# rag-mcp

`rag-mcp` es un sistema de **Retrieval-Augmented Generation (RAG) documental** con un
**servidor MCP** asociado (`docs-rag`). Permite indexar un corpus de documentos
heterogéneo (`.txt`, `.md`, `.docx`, `.pdf`) mediante embeddings vectoriales y exponerlo
a cualquier cliente compatible con MCP (Claude Code, Cursor, GitHub Copilot, Claude
Desktop) para **buscar**, **preguntar en lenguaje natural** y **redactar artículos
nuevos** que se publican en el mismo corpus.

El proyecto está pensado para operar con **coste próximo a cero** en Azure.

## ¿Qué hay aquí?

| Carpeta | Para qué |
|---|---|
| `mcp/` | Servidor MCP `docs-rag`: expone las cinco tools de búsqueda y autoría a los clientes. |
| `rag-indexer/` | Azure Function que parsea, trocea, vectoriza e indexa los documentos del contenedor de Blob Storage. |
| `docs/` | Documentación adicional, incluyendo el spec y el plan de implementación en `docs/superpowers/`. |

## Arquitectura, en una frase

```
Documentos (.txt/.md/.docx/.pdf)
subidos al contenedor Blob "documents"
          │
          ▼  (reindex por HTTP)
   rag-indexer (Azure Function)
   parse → chunk → embed
          │
          ▼
   Azure AI Search (tier Free)
   índice "documents" (chunks + vector)
          │  (solo lectura)
          ▼
Cliente MCP ──Authorization: Bearer <MCP_API_KEY>──►  rag-mcp
(Claude / Cursor / Copilot)                            servidor docs-rag
```

Detalle completo en [`docs/superpowers/specs/`](docs/superpowers/specs/).

## Quick start

1. **Sube documentos** al contenedor Blob `documents` (portal de Azure, `azcopy` o un
   script propio). Formatos soportados: `.txt`, `.md`, `.docx`, `.pdf`.
2. **Dispara el reindexado** con una petición HTTP a la función `reindex` del
   `rag-indexer` (cuerpo vacío = reconstrucción completa del índice). Ver
   [`rag-indexer/README.md`](rag-indexer/README.md).
3. **Conecta el servidor MCP** desde tu cliente (Claude Code, Cursor, GitHub Copilot...)
   con el header `Authorization: Bearer <MCP_API_KEY>`. Ver [`mcp/README.md`](mcp/README.md).
4. **Pruébalo**: pide a tu cliente MCP que busque algo en el corpus (tool
   `buscar_documentos` o `consultar`), o que redacte un artículo nuevo (tool
   `iniciar_articulo`).

## Documentación

- [`mcp/README.md`](mcp/README.md) — arquitectura del servidor MCP, configuración,
  arranque local, conexión desde clientes y deploy opcional.
- [`rag-indexer/README.md`](rag-indexer/README.md) — arquitectura del pipeline de
  ingesta, provisión de recursos en Azure, configuración y reindexado.
- [`AGENTS.md`](AGENTS.md) / [`CLAUDE.md`](CLAUDE.md) — reglas para agentes IA que
  operen sobre este repositorio.
- [`docs/superpowers/`](docs/superpowers/) — spec de diseño y plan de implementación.
- https://docs.google.com/presentation/d/1UG-un6I-siYvWR9fo-dY1wGveuxO3mRiTTZrNVxNpp0/edit?usp=sharing — presentación del TFM
