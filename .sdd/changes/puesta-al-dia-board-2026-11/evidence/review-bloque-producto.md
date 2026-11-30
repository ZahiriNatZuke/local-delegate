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

## Cierre (T92, 2026-11-30)

Rama `wt/t92`. H6 queda para la prueba en vivo (T29), igual que comprobar si el `systemMessage` de
`SubagentStop` llega al modelo (segunda mitad de H2).

| Id | Commit | Qué se hizo | Test que lo prueba (con control) |
|---|---|---|---|
| H1 | `bcb6bd8e` → `df033f7c`, `9c6f9e77` → `36411b1f` (test en macOS) | el interruptor vive en la carpeta de datos por defecto, que no sigue a `LOCAL_DELEGATE_LOG_DIR` (CLI, servidor, hooks, mod y `doctor` resuelven la misma ruta); `on` borra la copia vieja del `LOG_DIR` y `doctor` avisa de ella | `test_switch.py::test_off_from_one_environment_is_seen_from_another` (con `LOG_DIR` distinto en el lector fallaba antes), `::test_on_deletes_an_old_copy_in_log_dir_and_doctor_warns_about_it`, `::test_mod_and_python_agree` |
| H2 | `977d6304` → `e000c8a2` | sin `agent_transcript_path` y sin el transcript propio del subagente, el hook calla; nunca cuenta el del hilo principal | `test_subagent_stop_notice.py::test_never_counts_the_main_thread` (control: el mismo fichero como transcript del subagente sí se cuenta) |
| H3 | `6f9f3be1` → `56ee3193` | `install --agents` solo toca los elegidos; los que ya delegan y están atrasados salen en la lista marcados «ya delega» | `test_agents.py::test_a_delegator_left_out_of_the_pick_is_not_rewritten_and_a_picked_one_is`, `::test_an_empty_choice_touches_nothing`, `::test_cli_without_terminal_lists_the_candidates_and_writes_nothing` |
| H4 | `858ef66e` → `d294a2ca` | con la delegación apagada (interruptor o `/mcp`), `pinned-tools.js` devuelve lo del motor sin fijar | `pinned-tools.test.ts`: «with the switch off nothing is pinned» (control: sin el fichero sí fija) y «with /mcp disabling…» |
| H5 | `6a6fa17e` → `f66c9a31` | antes de un adelanto se estima su duración con la mediana reciente de su tool (`ToolDurations`, aprendida al soltar cada turno); si la espera añadida acumulada pasaría de 30 s, o no hay historia, no se adelanta | `test_turn_fairness.py::test_the_added_wait_never_passes_30_s` (5 flujos) con control `::test_the_late_streams_did_pass_30_s_with_the_window_alone`; `::test_without_history_nobody_overtakes`, `::test_an_overtake_that_would_pass_30_s_of_added_wait_does_not_happen` |
| H7 | `46ae600c` → `494be400` | `/plugin` se lee como Claude Code: `settings.local.json` del proyecto, luego `settings.json` del proyecto, luego el de usuario; manda el más específico que diga algo | `test_switch.py::test_plugin_disabled_follows_the_project_settings_too` (7 combinaciones; antes fallaban 4) |
| H8 | `6e48e1f4` → `93739bd0` | `BASH_MAX_OUTPUT_LENGTH` sigue vigente (doc de Claude Code, «Environment variables», 2026-11-30) y pierde ante `bashOutputMaxChars`; el umbral lo mira con esa precedencia | `test_shell_hook_dump_hint.py::test_the_threshold_follows_bash_max_output_length_without_bash_output_max_chars` |
| H9 | `4ad9e6f5` → `59a72198` | tope de 8 MiB para `~/.claude.json` en hooks y mod; por encima no se aplica `/mcp` del proyecto | `test_switch.py::test_a_claude_json_above_the_size_cap_is_not_read` (control: bajo el tope sí se lee) |
| H10 | `6f9f3be1` → `56ee3193` | con `--agent`, el aviso de fichero versionado sale antes de empezar a escribir | `test_agents.py::test_cli_with_agent_warns_about_a_versioned_file_before_writing` (falla con el `cli.py` anterior) |
| H11 | `6f9f3be1` → `56ee3193` | solo se añaden las `local_*` que faltan; `uninstall` no quita una que ya estaba | `test_agents.py::test_only_the_missing_tools_are_added_and_uninstall_keeps_the_ones_already_there` |
