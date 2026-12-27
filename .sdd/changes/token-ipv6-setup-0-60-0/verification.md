# Verification: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Environment

- Revision: rama `feat/0-60-0-token-ipv6-setup`, PR #828
- Relevant runtime and tool versions: Windows 11 con Python 3.11 y uv; Ubuntu 24.04 en WSL; Claude Code 2.1.358; Codex. macOS solo por CI.

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | `tests/test_startup_imports.py` | pass | las cuatro órdenes no importan el servidor ni `mcp` |
| REQ-002 | tests del aviso de backend abierto (`doctor`, `local_status`, arranque) | pass | suite completa |
| REQ-003 | `tests/test_ipv6.py`, con daemon real en `::1` y `::` | pass | Windows y Linux |
| REQ-004 | `tests/test_port_token.py`, `tests/test_daemon.py` | pass | incluye el almacén que calla justo antes de escuchar |
| REQ-005 | `tests/test_port_token.py` en Linux (WSL y CI) | pass | un almacén que no responde no se escribe |
| REQ-006 | `tests/test_client_auth.py` | pass | lo escrito, lo ilegible y el ejecutable inestable salen en el log |
| REQ-007 | `tests/test_client_auth.py`, tests de `install` | pass | suite completa |
| REQ-008 | `update` real en esta PC | pass | Codex y opencode pasaron al puente, la variable de usuario ya no existe, `doctor` no avisa del token; Codex delegó de verdad; de opencode, no instalado, se probó a mano la orden de su entrada |
| REQ-009 | tests del mod (`claude plugin test`) y `tests/test_port_identity.py` | pass | tampoco lo mandan la CLI, el puente ni el hook de Codex |
| REQ-010 | `tests/test_panel_link.py`, `tests/test_port_identity.py` y Chromium contra el daemon real | pass | la segunda vez el código se niega; también con la web de una sesión stdio |
| REQ-011 | `tests/test_setup_engine.py` y `setup --engine` por consola | pass | se niega con el código 3 si algo cambió |
| REQ-012 | `tests/test_setup_engine.py` y una pasada con HOME simulado | pass | cuatro preguntas como mucho, contada la clave |
| REQ-013 | `tests/test_daemon_locked.py` y los tests del #826 | pass | sin probar en una Mac real |
| REQ-014 | `tests/test_desktop_config.py` en Linux | pass | sin probar en una Mac real |
| REQ-015 | `tests/test_daemon_locked.py` y `service status` real | pass | distingue «no responde» de «no tengo su token» |
| REQ-016 | lectura de CHANGELOG, README y wiki, y tests de documentación | pass | corregidas las frases que señaló la revisión |
| REQ-017 | lectura del Project 3 tras escribir | pass | seis tarjetas en «En curso» con su avance |

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| `uv run --locked pytest` (tres partes) | sí | pass | un test de tiempos (`test_residency_cli`) falló con la PC cargada y pasó solo |
| `uv run --locked ruff check` y `ruff format --check` | sí | pass | sin avisos |
| `claude plugin test` | sí | pass | 196 tests |
| `uv build --wheel` e instalación en esta PC | sí | pass | daemon 0.60.0 en marcha |

## Quality checks

- [x] Project-native tests pass.
- [x] Lint, formatting, type checking, and build checks pass where applicable.
- [x] Secret scanning passes.
- [x] No unrelated changes are present.

## Deviations and residual risk

- Sin probar en una Mac real: solo el CI de macOS y tests.
- opencode no está instalado en esta PC: se probó la orden de su entrada.
- `doctor` conserva un aviso ajeno a este cambio: la afinidad de modelos, pendiente de volver a medir.
