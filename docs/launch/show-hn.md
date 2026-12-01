# Show HN (borrador)

Estado: borrador. Lo publica el autor. No enviar sin su revisión.

## Título

Show HN: local-delegate, send mechanical LLM work to a local model over MCP

## Texto

I built local-delegate, an MCP server that lets Claude Code (or any MCP client) hand mechanical text tasks to a model running on your own machine: summarizing a large log, classifying items, extracting fields, drafting boilerplate, writing a commit message from a diff.

The point is the `path` argument. Instead of pasting a file into the prompt, the client passes a path and the server reads it locally, so the content never enters the client's context window. Only the short result comes back.

It talks to any OpenAI-compatible endpoint (llama-swap, Ollama, LM Studio, vLLM), runs as stdio or as a shared HTTP daemon, and is MIT licensed.

Repository: https://github.com/ZahiriNatZuke/local-delegate

I would like feedback on the tool contracts and on which mechanical tasks you would delegate.

## Notas para el autor

- No pongas cifras de ahorro sin el método del README.
- Responde a los comentarios el mismo día de la publicación.
