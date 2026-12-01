# r/LocalLLaMA (borrador)

Estado: borrador. Lo publica el autor. Revisar las reglas vigentes del subreddit antes de enviar.

## Título

local-delegate: an MCP server that offloads mechanical tasks to your local model

## Texto

Sharing a tool I use daily. local-delegate is an MCP server that sends mechanical text tasks (summaries, log triage, field extraction, boilerplate, commit messages from a diff) to a model you run locally.

The useful part is that the server reads files itself: the client passes a `path`, and the file contents never go through the cloud model's context. It works with any OpenAI-compatible backend (llama-swap, Ollama, LM Studio, vLLM).

Run it with `uvx local-delegate-mcp`. MIT licensed. Repo: https://github.com/ZahiriNatZuke/local-delegate

Happy to answer questions about the backend setup or the routing.

## Notas para el autor

- No añadir cifras de rendimiento sin medición reproducible.
- Confirmar la regla de autopromoción del subreddit antes de publicar.
