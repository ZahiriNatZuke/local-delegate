# Research: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

Investigación del 2026-12-23 sobre la 0.57.6 (`main` en `8cb306a9`): lectura de las 31 tarjetas abiertas
del Project 3, dos agentes de solo lectura y comprobaciones de la sesión principal. Rutas relativas a la
raíz del repo; `SRC` = `src/local_delegate`, `HOOKS` = `SRC/resources/hooks`,
`PLUGIN` = `SRC/resources/claude-plugin/local-delegate`.

## Current behavior

### Tablero

31 tarjetas abiertas: 11 «Por hacer», 3 «Bloqueado», 17 «Backlog». La puesta al día de noviembre
(`.sdd/changes/puesta-al-dia-board-2026-11/`, 0.57.0) ya construyó parte de lo que piden y dejó decisiones
en `evidence/decisiones.md`; varias tarjetas siguen abiertas solo por la parte que necesita al usuario.

### Descartadas (dependen de algo más que una decisión)

| Tarjeta | Motivo |
| --- | --- |
| Lanzamiento en Show HN y Reddit | Se publica con la cuenta del usuario; textos en `docs/launch/`. Dos PR a listas enviados y abiertos (`evidence/t82-envios.md` de noviembre). |
| Marketplaces de Claude Code y de Cline | Formulario web con su cuenta; Cline exige probar la instalación con Cline en VS Code. |
| GitHub Sponsors y Polar | Alta con datos bancarios y fiscales. |
| Skills de chat en Claude Desktop | Hay que mirar la ventana de Desktop. |
| Panel del mod en Claude Desktop | Construido en la 0.57.0 (`PLUGIN/mod/desktop-panel.js`); falta verlo en un Desktop real. |
| Prueba con GPU alquilada; encenderla y apagarla | Alquilar y pagar; `scripts/remote_gpu_poc.py` listo. |
| Arreglos locales de la Mac | Se hacen en la Mac. |
| Piloto pagado | Necesita clientes. |
| SSO y roles, flota de GPU, redacción de PII | Edición Enterprise: el plan de mercado la ata a 10–20 clientes de la edición para equipos. |
| Nota de Socket que baja | El token no tiene `alerts:list` (403) y la página de alertas responde con un reto anti-bots. Hallazgo: `supplyChain` 89 (0.38.0) → 83 (0.41.1) → 79 (0.50.0) → 73 (0.57.0 y 0.57.6); las 32 dependencias de ejecución tienen 95 o más salvo `pywin32` 312 (73, transitiva de `mcp` en Windows). |

### Hechos por tarjeta que entra

- **Corte de 90 días del enfriamiento (P-4).** Corrido el 2026-12-23 con
  `scripts/measure_cooldown.py --since 2026-09-15T19:26:41 --until 2026-12-14T19:26:41 --exclude 2026-09-15T19:31:14,2026-09-15T19:35:14 --json`:
  `result: inconclusive`, 1540 delegaciones, 17 fallos que cuentan (mínimo 10), 1 episodio (mínimo 5), 92 filas
  fuera por versión `>= 0.57.0`, 2856 filas y 2 episodios fuera por ventanas de prueba, `partial: false`.
  Decisión del usuario del 2026-10-27: se cierra con lo que dé; los valores por defecto (3 fallos, 120 s, tope
  900 s) se quedan y la documentación dice que no están medidos. El SDD `delegacion-precisa-y-fiable` sigue en
  `implementing` por P-4 (y P-17, a comprobar al cerrarlo).
- **Defecto visto al correrlo:** con `--json` y la salida redirigida en Windows, el script escribe en cp1252 y
  el JSON no se lee como UTF-8 (las etiquetas de `test_windows` llevan tildes).
- **Envoltorio `scripts/medir_enfriamiento.py`.** Lo usan dos tests de `tests/test_measure_cooldown.py:393-470`
  y lo cita `scripts/measure_cooldown.py:50`; el CHANGELOG y los SDD cerrados lo nombran como historia.
- **`doctor` y nombres retirados.** Ya mira el entorno, `~/.claude/settings.json`, `~/.claude/settings.local.json`,
  el `env` de los MCP en `~/.claude.json` (usuario y proyectos), interruptores y telemetría
  (`SRC/checks.py:2939-2974,3009-3045`; `tests/test_doctor_retired_names.py:33-75`). Faltan el lanzador del
  daemon (`SRC/service.py:70-82`) y el `.claude/settings.local.json` de cada proyecto. El registro de nombres
  está vacío hoy (`SRC/deprecations.py:61`). Decidido en noviembre: cubrirlo. El resto fuera del repo
  (`lanzar-tanda-afinidad.ps1` con `LOCAL_DELEGATE_COMMIT_IDIOMA`) no está en `D:\Projects\llms`: sin localizar.
- **Plazo del sondeo del hook.** 0,3 s local, 1,5 s remoto, 3,0 s de pago (`HOOKS/hook_common.py:688-690,716-741`),
  caché de 60 s (`:784-808`); sin variable para cambiarlo; `tests/test_hook_probe_timeout.py:62` fija `== 0.3`.
  `scripts/measure_hook_latency.py --probe-url` ya recomienda un plazo. Criterio de la tarjeta: el hook no calla
  con un backend sano a 250 ms.
- **Puente de Desktop en macOS.** Ruta, `install --desktop`, token por entorno y Llavero, `doctor` y `update` ya
  admiten `darwin` (`SRC/desktop_config.py:83-93`, `SRC/install.py:59,3236-3251,3497`, `SRC/token_source.py:140-154`,
  `SRC/checks.py:599-605`). Faltan: `desktop_fix_hint` solo ofrece el puente en Windows (`SRC/checks.py:1941-1945`),
  la wiki dice que macOS se niega (`docs/wiki/Claude-plugin.md:215-231`) y el docstring de `SRC/desktop_bridge.py:6`.
  La prueba en una Mac es del usuario.
- **Huecos del bloqueo de lectura.** Un solo clasificador (`HOOKS/read_classifier.py`) para hooks, mod y Codex.
  Medido en noviembre sobre Claude Code: ningún escape pasa del 5 % de las lecturas grandes (1,08 % a 30 días).
  `scripts/measure_read_escapes.py` no mide Codex (`:26-27`) ni distingue lo que frena el mod: cuenta `blocked`
  solo si el resultado es error (`scripts/measure_read_paths.py:188-199`) y el resumen del mod vuelve como
  resultado normal (`PLUGIN/mod/read.js:1190-1196`). Regla fijada: solo se cierra lo que pase del 5 %.
- **Medición de control.** `scripts/control_measurement.py` monta un banco de 3 tareas sobre ficheros de 2–3
  líneas, instala siempre con `--dry-run` y no lanza `claude`: no puede dar una cifra. `scripts/adoption_experiment.py`
  ya tiene tareas con fichero grande, hecho plantado y reglas de validez y corrección.
- **`pinned_tools`.** Por defecto 4 tools (`PLUGIN/.claude-plugin/plugin.json:35-40`, copia en
  `PLUGIN/mod/pinned-tools.js:22`); `tests/test_mod_static.py:152-188` fija las 4; control negativo en
  `.github/workflows/ci.yml:533-540`. Decidido en noviembre: se mantiene hasta la medición de control.
- **Bloque de `CLAUDE.md`.** Plantilla `SRC/resources/memory/local-delegate.md` (34 líneas, 2363 caracteres) y
  `.en.md`; la escribe el componente `memory` (`SRC/install.py:3365-3390`). No hay variante corta.
- **Citas con línea.** Ya en las dos tools (`SRC/citations.py:64-160`, `SRC/server.py:1276-1285,10819-10823`):
  hasta 8, solo cifras, rutas e identificadores, y escalares literales en `extract`. El piloto
  (`scripts/adoption_experiment.py --citations`, 48 corridas, 21,6 USD equivalentes según `--dry-run`) se niega si
  el MCP va por HTTP: necesita un MCP stdio propio del banco (`--mcp-config` + `--strict-mcp-config`).
- **Paquete de confianza.** `SECURITY.md` solo en español; PyPI por Trusted Publishing y registro MCP por OIDC
  (`.github/workflows/publish.yml:53-137`); CodeQL, `vendor-audit.yml`, `docs/wiki/Repo-hardening.md`. No hay
  SBOM ni attestations. `uv export --format cyclonedx1.5` existe en uv 0.10.12 (sin dependencia nueva).
- **Edición para equipos.** Informe `mercado-y-monetizacion-2026-11` (vault): núcleo MIT intacto; de pago
  (Team): autenticación en el daemon, panel de equipo, políticas, auditoría, despliegue con un comando y clave
  sin conexión; código de pago en repo aparte con licencia comercial; clave Ed25519; Team gratis hasta 5.
  Cimientos: token único del puerto (`SRC/daemon.py:646-650`, `SRC/web/auth.py:282-366`), que además es clave
  HMAC de la cookie y de la prueba de identidad del mod (`auth.py:84-96,210-245`); filas de uso con `host` y
  `client` pero sin usuario (`SRC/server.py:1680-1907`); `/api/stats` con `by_project` (`SRC/web/metrics.py:613-759`),
  sin exportación; `path_guard.py`, `ALLOWED_DIRS`, bloqueo de lectura y `secrets_mask.py`, sin configuración por
  proyecto; logs best-effort que escriben sin cerrojo si expira (`SRC/server.py:1395-1407`); `setup --serve`
  levanta solo llama-swap con Docker, systemd y TLS (`SRC/setup.py:623-753`); un solo backend (`SRC/config.py:119`).
  **No hay mecanismo de extensiones** (`entry_points`), **las tools leen `path` en la máquina del servidor**
  (`HOOKS/path_rules.py:3`) y **el log de uso es local a cada máquina**.

### CI

- El vigilante de precios está en rojo en `main` porque el CI que lanzó sobre la rama del PR #804 tuvo el
  trabajo `test (macos-latest)` cancelado (cuelgue conocido del runner); relanzado el 2026-12-23.
- PR #799 (pyyaml y ruff): falla `tests/test_setup_local.py::test_pending_or_malformed_hash_downloads_nothing`
  en macOS porque el test exige `tmp_path` vacío y `tmp_path` es también `config.LOG_DIR`
  (`tests/conftest.py:53-68`): un `inflight.json.lock` de otro hilo lo rompe. Intermitente, anterior al PR.
- PR #800–#803 de Dependabot en verde y `CLEAN`.

## Impact map

| Area | Current responsibility | Expected impact | Evidence |
| --- | --- | --- | --- |
| `scripts/` de medición | Medir enfriamiento, escapes de lectura, control y adopción | Borrar el envoltorio, salida UTF-8, medir Codex y el mod, banco de control real, MCP stdio del banco | `scripts/measure_cooldown.py`, `measure_read_escapes.py`, `control_measurement.py`, `adoption_experiment.py` |
| `SRC/checks.py`, `SRC/service.py` | `doctor` | Nombres retirados en lanzador y `settings.local.json` de proyecto; pista del puente en macOS; lista de extensiones | `SRC/checks.py:1941-1945,2939-3045` |
| `HOOKS/hook_common.py` | Sondeo del backend | Variable validada para el plazo | `hook_common.py:688-808` |
| `SRC/extensions.py` (nuevo), `SRC/daemon.py`, `SRC/web/auth.py`, `SRC/server.py`, `SRC/cli.py`, hooks de lectura | Núcleo | Puntos de extensión: identidad, sumideros de eventos, política, rutas web, subcomandos | Ver «Edición para equipos» |
| Plugin y plantillas de memoria | `pinned_tools`, bloque de `CLAUDE.md` | Cambian solo si la medición lo decide | `plugin.json:35-40`, `resources/memory/` |
| `.github/workflows/publish.yml`, `docs/`, `SECURITY.md` | Publicación y documentación | SBOM, attestations, página de seguridad, borradores VSAQ y DPA | `publish.yml:53-137` |
| Repo nuevo `local-delegate-team` (privado, `D:\Projects\local-delegate-team`) | No existe | Tokens, auditoría, políticas, panel del equipo, despliegue, licencia | Decisiones del usuario del 2026-12-23 |
| Project 3 y memoria | Backlog y notas | Tarjetas cerradas o anotadas; jornada en el vault | `gh project item-list 3` |

## Existing conventions

- Código, nombres, comentarios y mensajes del programa en inglés; textos de salida por i18n (`es`/`en`);
  docs y wiki en dos idiomas (`Page.md` = es, `Page.en.md` = en), con `scripts/check_bilingual_docs.py`.
- El repo mezcla LF y CRLF fichero a fichero: comprobar con `git ls-files --eol` tras editar; no reescribir
  finales de línea. `SRC/web/metrics.py` es CRLF.
- Commits firmados, uno por tarea, con rutas explícitas (`git commit -m … -- <rutas>`); sin coautoría.
- Lo que el programa puede calcular no se le pide al modelo. Un control debe poder dar un resultado distinto.
- Una release toca CHANGELOG, README y `docs/wiki/`; suite completa también después de `bump_version.py`.
- Lo pesado va por `bash ~/.claude/scripts/turnstile.sh`; `pytest` con xdist en CI; guardianes de nombres
  (`tests/test_detect_spanish_names.py`) y de tiempos (`tests/perf.py`).
- Toda prueba en vivo se marca con `test-window`; una repro usa `LOCAL_DELEGATE_LOG_DIR` temporal.
- Secretos cifrados con DPAPI; nunca literales en comandos ni en el repo.

## Dependencies and integrations

- Sin dependencias nuevas en el núcleo: extensiones por `importlib.metadata.entry_points`; SBOM con `uv export`.
- Acciones nuevas en CI: `actions/attest-build-provenance` y `actions/attest-sbom` (fijadas por SHA).
- Repo de equipos: `local-delegate-mcp` (núcleo) y `cryptography` (Ed25519; ya transitiva del núcleo vía
  `mcp` → `pyjwt[crypto]`, versión 50.0.0 en `uv.lock`). Nota de Socket a comprobar antes de declararla.
- Docker Compose, llama-swap y Caddy para el despliegue (imágenes fijadas por versión).
- `claude -p` con `CLAUDE_CONFIG_DIR` limpio para las mediciones: necesita un inicio de sesión del usuario.

## Risks and unknowns

- **Confirmado:** el token único es clave HMAC de la cookie y de la prueba de identidad del mod; los tokens
  por usuario no pueden romper eso ni `LOCAL_DELEGATE_WEB_TOKEN`.
- **Confirmado:** los hooks son sensibles a la latencia y solo usan la biblioteca estándar; consultar una
  política no puede encarecer el camino sin extensiones.
- **Supuesto:** `claude plugin install` dentro de un `CLAUDE_CONFIG_DIR` limpio no toca el `~/.claude.json`
  real; se comprueba con la huella antes y después (un E2E lo borró una vez con `use_cli=True`).
- **Supuesto:** 15 tareas por brazo bastan para la regla fijada; si un brazo queda con menos de 12 corridas
  válidas, el resultado es «no concluyente» y nada cambia.
- **Sin verificar aquí:** el despliegue en un servidor Linux con GPU real y el puente de Desktop en una Mac.
- **Riesgo:** con núcleo MIT en Python, el control de licencia se puede saltar; se acepta (es un freno, no DRM).
- **Riesgo:** sin anclaje externo, un administrador del servidor puede borrar la cadena de auditoría entera; se
  mitiga con un ancla exportable, no se elimina.
