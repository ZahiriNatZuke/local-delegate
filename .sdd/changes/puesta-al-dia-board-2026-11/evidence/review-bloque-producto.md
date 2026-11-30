# Revisión del bloque «producto» (T46)

Juez de solo lectura (Opus/medium), 2026-11-30, lecturas por rangos, sin ejecutar tests.
**Veredicto: no conforma** (REQ-022 y REQ-028); sin hallazgos de seguridad.

## Matriz por requisito

| REQ | Estado | Base |
|---|---|---|
| REQ-019 | cumple | `doctor` revisa `settings.local.json` y las entradas MCP `local-delegate*` de `~/.claude.json` |
| REQ-022 | no cumple | `SubagentStop` usa `systemMessage` (quizá no llega al modelo) y sin `agent_transcript_path` cuenta el hilo principal (H2) |
| REQ-023 | con notas | reconocimiento en `read_classifier`, solo stdlib; el umbral no mira `BASH_MAX_OUTPUT_LENGTH` (H8) |
| REQ-024 | con notas | ningún hueco pasa del 5 %; Codex no se midió |
| REQ-025 | con notas | escribe solo en `~/.claude/agents` y `uninstall` deshace lo suyo; H3, H10, H11 |
| REQ-026 | cumple | 4 tools por defecto |
| REQ-027 | con notas | interruptor en hooks, lectura, mod, servidor y `doctor`; H1, H4, H6, H7, H9 |
| REQ-028 | no cumple | los 30 s limitan la ventana de adelantos, no la espera añadida (H5) |

## Hallazgos y destino

| Id | Severidad | Hallazgo | Destino |
|---|---|---|---|
| H1 | importante | la ruta del interruptor depende de `LOCAL_DELEGATE_LOG_DIR` en cada proceso: `off` en la terminal puede escribir donde el daemon no mira, y `doctor` dice «apagado» mientras el servidor delega | T92 |
| H2 | importante | `SubagentStop` sin `agent_transcript_path` cuenta las `local_*` del hilo principal; `systemMessage` puede no llegar al modelo | T92 (callar sin esa ruta) y T29 (comprobar si llega) |
| H3 | importante | `install --agents` reescribe agentes que ya declaran `local_delegate` aunque no se elijan | T92 |
| H4 | importante | con el interruptor apagado, el mod sigue fijando 4 tools | T92 |
| H5 | importante | el tope de 30 s del turno común limita la ventana, no la espera añadida; el test lo acepta | decisión del usuario |
| H6 | importante | falta la prueba real `off`/`on` con Claude Code, Codex y opencode | T29 |
| H7 | menor | `/plugin` desactivado solo se lee en `settings.json` de usuario, no en el de proyecto | T92 |
| H8 | menor | el umbral de la sugerencia de shell no mira `BASH_MAX_OUTPUT_LENGTH` | T92, tras comprobar qué lee Claude Code |
| H9 | menor | los hooks parsean `~/.claude.json` entero en cada proceso, sin tope de tamaño | T92: tope de tamaño |
| H10 | menor | `--agent NOMBRE` escribe en ficheros versionados sin aviso previo | T92 |
| H11 | menor | `uninstall` puede quitar una tool `local_*` que el agente ya tenía | T92: añadir solo las que falten |

## Sin revisar

`status.js` y `commands.js` con el interruptor apagado; registro y borrado de `SubagentStop` en `uninstall`
y el `hooks.json` del plugin; regex de `read_classifier.known_test_or_lint`; `config.TURN_OVERTAKE*` y
`web/turn_api.py`; contenido de los tests de T22 y T24. Lo cubre T37.
