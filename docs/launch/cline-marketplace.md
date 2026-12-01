# Envío al marketplace de Cline (borrador)

Estado: borrador. El PR o el alta lo hace la sesión principal tras publicar la 0.57.0 (T82).
Metadatos de referencia: `.claude-plugin/marketplace.json` y `src/local_delegate/resources/claude-plugin/.claude-plugin/marketplace.json`.

## Título del PR

Add local-delegate: delegate mechanical work to a local LLM via MCP

## Entrada propuesta

```json
{
  "name": "local-delegate",
  "description": "Delegate mechanical text work (summaries, log triage, field extraction, boilerplate) to a local OpenAI-compatible model over MCP, so large files never enter the context window.",
  "repository": "https://github.com/ZahiriNatZuke/local-delegate",
  "homepage": "https://zahirinatzuke.github.io/local-delegate/",
  "license": "MIT",
  "keywords": ["mcp", "local-models", "delegation", "ollama", "llama-swap"]
}
```

## Cuerpo del PR

local-delegate is an MCP server (stdio or a shared HTTP daemon) that sends mechanical, text-in and text-out tasks to a local model served through any OpenAI-compatible endpoint (llama-swap, Ollama, LM Studio, vLLM). Callers pass a `path` instead of `text`, and the server reads the file, so the content never enters the client's context.

Install: `uvx local-delegate-mcp` (stdio), or `uv tool install local-delegate-mcp` to also set up the Claude Code hooks.

- License: MIT.
- Repository: https://github.com/ZahiriNatZuke/local-delegate
- Requirements: a local OpenAI-compatible model endpoint.

## Notas para quien envía

- Revisar el formato exacto que pida el README de la lista en el momento del envío; este borrador no lo ha verificado contra la lista.
- No añadir cifras de ahorro a la descripción sin el método que las respalde.

## Icono

El del panel (favicon de marca): `docs/launch/icon/local-delegate.svg` y, para Cline, `docs/launch/icon/local-delegate-400.png` (400 × 400, fondo transparente). Decisión del 2026-11-30.
