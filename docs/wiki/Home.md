**Español** · [English](Home.en.md)

# Wiki de local-delegate

Documentación extendida del MCP `local-delegate`. Para empezar rápido, ve al
[README](../../README.md).

## Páginas

- **[Catálogo de tools](Tools.md)** — las doce tools `local_*`: firma, qué devuelven, qué modelo usan y qué pasa cuando la entrada no cabe.
- **[Architecture](Architecture.md)** — daemon HTTP/compatibilidad stdio → endpoint OpenAI-compatible, guardrail, logging y dashboard.
- **[Daemon compartido](Daemon.md)** — un solo MCP persistente para Codex, Claude Code y otros clientes.
- **[Instalación de la integración](Integration-install.md)** — `install`/`uninstall`: entrada MCP, hooks, skill y bloque de memoria en CLAUDE.md/AGENTS.md.
- **[Codex: qué tiene y qué no del mod](Codex-capabilities.md)** — matriz Claude Code ↔ Codex (tools fijadas, comandos sin modelo, barra de estado) con su evidencia, y las tools directas con `--codex-direct-tools`.
- **[Entrega por plugin de Claude Code](Claude-plugin.md)** — hooks como plugin, vuelta a settings, `install --desktop` (puente del chat de Claude Desktop) y cómo deshacerlo.
- **[Configuration](Configuration.md)** — referencia completa de variables de entorno.
- **[Idioma](Language.md)** — español o inglés: precedencia, `language.json`, cómo elegir y cómo volver a seguir al sistema.
- **[Backend versions](Backend-versions.md)** — versiones probadas de llama-server/llama-swap, workspace de referencia y `local-delegate doctor`.
- **[Backend remoto Mac → PC](Remote-backend.md)** — MCP local en la Mac, inferencia autenticada en la GPU de la PC y `path` correcto.
- **[Local, API o GPU alquilada](Cloud-or-local.md)** — cuándo conviene cada backend, qué sale de la máquina, dónde va la clave, cómo ver el gasto y el método de la batería de fidelidad.
- **[Savings & metrics](Savings-and-metrics.md)** — semántica del ahorro, la web y las APIs.
- **[Publishing](Publishing.md)** — proceso de release (PyPI + registro MCP + CI/OIDC).
- **[Configuración del repositorio](Repo-hardening.md)** — protección de `main`, CI, CodeQL, Dependabot y secret scanning.
- **[Troubleshooting](Troubleshooting.md)** — problemas comunes.
- **[Seguridad](Security.md)** — qué datos salen de la máquina, modelo de amenaza, límites de la puerta de política y cómo verificar una versión.
- **[Extensiones](Extensions.md)** — cómo añadir autenticación, guardas, políticas, rutas web y subcomandos desde otro paquete.
- **[Edición para equipos](Team-edition.md)** — en desarrollo: qué añade el paquete comercial al núcleo MIT.

## Recipes

- **[llama-swap (RTX 5060 Ti Blackwell)](../recipes/llama-swap-blackwell.md)**
- **[Ollama](../recipes/ollama.md)**
- **[Integración con Claude Code](../recipes/claude-code-integration.md)** (subagentes + skill)
- **[Recipe técnica del backend remoto](../recipes/remote-backend.md)** (canary, rollback y alternativa MCP remoto completo)
- **[llama-swap · groups](../recipes/llama-swap-groups.md)** y **[llama-swap · visión](../recipes/llama-swap-vision.md)**
- **[Hooks de Claude Code](../recipes/claude-code-hooks.md)**

## Menú

El menú lateral de la wiki publicada está en [_Sidebar](_Sidebar.md) y repite la lista de arriba.
