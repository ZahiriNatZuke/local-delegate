# Verification: Puesta al día: board, issues y versión nueva en un solo PR

## Environment

- Revision: 24f9cfa0 (base de esta verificación; rama chore/puesta-al-dia-0-57-0, PR 742, 206 commits sobre main)
- Relevant runtime and tool versions: Python 3.11.15 (.venv), pytest con xdist (-n 2), ruff; Windows 11

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | tests/test_facts_registry.py (unittest de 15 módulos, corte por length simulado); tests de #684, #714 y #717… | pass | T3,T43; commit 8a6ff88c; test tests/test_facts_registry.py, tests/test_lint_counts_by_program.py |
| REQ-002 | tests/test_budget_plan.py (CHANGELOG sintético de 100 secciones con max_words=40, pregunta de 5 000… | pass | T5,T86; commit ed350b9f, fff2da9e, abdb69a0; test tests/test_lint_clean_by_program.py, tests/test_budget_plan.py |
| REQ-003 | tests nuevos (incluido tests/test_focus_heading_children.py de REQ-064: un encabezado con solo subtítulos… | pass | T7; commit c18c22cf, 23c5c0b8; test tests/test_fidelity_suite.py, tests/test_summarize_grounding.py |
| REQ-004 | tests nuevos con los casos de #735 y #736; tests/test_extract_cross_fill.py y… | pass | T9,T86; commit 3698779b, 35959424, 6bca9e84; test tests/test_extract_placeholder_values.py, tests/test_extract_ambiguous_keys.py |
| REQ-005 | pesado.sh uv run pytest tests/test_fidelity_suite.py; scripts/fidelity_suite.py --offline da la cifra «antes»… | pass | T29 + T47: batería en vivo 1 de 8 (antes 7 de 7), #586 límite del modelo sin invento; evidence/t29-en-vivo.md y evidence/t47-en-vivo.md |
| REQ-006 | tests/test_fallback_detail.py y tests/test_code_role_inkling.py; suite entera con el conftest nuevo. Ramas… | pass | T29: #737 en vivo con el rol code (Inkling) sin HTTP 500 ni respaldo; T37: la cadena de long sigue a code si el backend no sirve el 26B (f2d36117) |
| REQ-007 | tests/test_benchmark_n_cpu_moe.py (el nombre viejo funciona y avisa de que solo etiqueta);… | pass | T12; commit c0230973; test tests/test_benchmark_n_cpu_moe.py |
| REQ-008 | tests/test_fallback_detail.py y tests/test_code_role_inkling.py; suite entera con el conftest nuevo. Ramas… | pass | T13,T88; commit 5f87db33; test tests/test_code_role_inkling.py, tests/test_fallback_detail.py |
| REQ-009 | tests/test_fallback_detail.py y tests/test_code_role_inkling.py; suite entera con el conftest nuevo. Ramas… | pass | T29 + T47 en vivo con la rama instalada; respaldo de long probado con backend simulado (f2d36117) |
| REQ-010 | rama local de integración instalada con bash ~/.claude/scripts/pesado.sh uv tool install --force ., un solo… | pass | T29 (evidence/t29-en-vivo.md) y T47 tras los arreglos de la revisión final (evidence/t47-en-vivo.md, 99a2817f) |
| REQ-011 | tests nuevos (un inflight.json roto no se toma por vacío: server.py ~397-431, _read_inflight_data e… | pass | T11,T86; commit 5a0e674c, 08d339fd; test tests/test_mcp_input_defects.py, tests/test_state_and_cost_defects.py |
| REQ-012 | tests/test_state_and_cost_defects.py (contrato nuevo de json_state que no rompe a quien lo llama hoy: una… | pass | T4,T11,T86,T88; commit bc925ed1, fff9f778, 5a0e674c; test tests/test_state_and_cost_defects.py, tests/test_fallback_detail_sanitize.py |
| REQ-013 | tests nuevos; tests/test_no_env_proxy.py recorre src/ y falla ante cualquier httpx2.Client, AsyncClient, get… | pass | T8; commit f4225436, 7bae4738; test tests/test_cli_output_encoding.py, tests/test_completion_posix.py |
| REQ-014 | tests nuevos; tests/test_no_env_proxy.py recorre src/ y falla ante cualquier httpx2.Client, AsyncClient, get… | pass | T8,T11,T87; commit 08d339fd, 7bae4738; test tests/test_boilerplate_output.py, tests/test_mcp_input_defects.py |
| REQ-015 | tests nuevos; install real en esta PC y comparación de ~/.claude.json antes y después; tests de instalación… | pass | T6,T87,T88; commit 9ea32f90; test tests/test_install_state.py, tests/test_installer_defects.py |
| REQ-016 | tests nuevos y tests/test_web_auth.py intacto; el panel abre en local y por la tailnet (https://*.ts.net) en… | pass | T10,T87,T88; commit ce763fad; test tests/test_mod_static.py, tests/test_panel_hooks_mod_defects.py |
| REQ-017 | tests nuevos y tests/test_web_auth.py intacto; el panel abre en local y por la tailnet (https://*.ts.net) en… | pass | T10,T87; commit 0d08242e, ce763fad; test tests/test_mod_static.py, tests/test_panel_hooks_mod_defects.py |
| REQ-018 | tests/test_ci_gate.py y los cinco de precios; bash ~/.claude/scripts/pesado.sh uv build --sdist (y la rueda)… | pass | T2,T88; commit d16cd9ee; test tests/test_ci_gate.py, tests/test_dashboard_cost.py |
| REQ-019 | tests nuevos y tests/test_agents.py; install --agents real en un HOME simulado sin tocar agentes no elegidos | pass | T24,T46; commit 9f106732; test tests/test_agents.py, tests/test_doctor_retired_names.py |
| REQ-020 | tests nuevos; install real en esta PC y comparación de ~/.claude.json antes y después; tests de instalación… | pass | T6,T88; commit 9ea32f90; test tests/test_install_state.py, tests/test_installer_defects.py |
| REQ-021 | tests/test_cli_tool_commands.py; codex exec con !local-delegate summarize en T29 | pass | T14,T44,T87; commit 4b6e1593; test tests/test_cli_tool_commands.py, tests/test_completion_posix.py |
| REQ-022 | tests nuevos; prueba en Claude Code en T29 (el aviso llega al hilo principal); si el registro necesita… | pass | T22,T46,T92; commit e000c8a2, 154b4d0e; test tests/test_subagent_stop_notice.py, tests/test_hook_entry.py |
| REQ-023 | tests nuevos; prueba en Claude Code en T29 (el aviso llega al hilo principal); si el registro necesita… | pass | T22,T92; commit 93739bd0, 6c5e94b7, 6e4fa10b; test tests/test_shell_hook_dump_hint.py |
| REQ-024 | tests nuevos; prueba en Claude Code en T29 (el aviso llega al hilo principal); si el registro necesita… | pass | T22; commit 154b4d0e; test tests/test_hook_entry.py, tests/test_plugin_package.py |
| REQ-025 | tests nuevos y tests/test_agents.py; install --agents real en un HOME simulado sin tocar agentes no elegidos | pass | T24,T92; commit 56ee3193, 9f106732; test tests/test_agents.py, tests/test_install_english.py |
| REQ-026 | tests nuevos y tests/test_agents.py; install --agents real en un HOME simulado sin tocar agentes no elegidos | pass | T24; commit 9f106732; test tests/test_agents.py, tests/test_doctor_retired_names.py |
| REQ-027 | tests/test_switch.py; off y on reales en esta PC con Claude Code, Codex y opencode, comparando la config… | pass | T25,T92; commit 09798b55, 36411b1f, 59a72198; test tests/test_f1_conformance.py, tests/test_switch.py |
| REQ-028 | tests/test_turn_fairness.py (ninguna llamada pasa el tope de 2 adelantos seguidos y 30 s extra; adelanto con… | pass | T26,T46,T92; commit f66c9a31, 75cd9031; test tests/test_turn_fairness.py |
| REQ-029 | tests/test_paid_backend.py con servidor simulado (429, 402, usage.cost, backend que no es llama-swap: ni… | pass | T15,T45,T91; commit 08c66301, 62fb194c, 21e1ea0e; test tests/test_backend_key_host.py, tests/test_install_provider.py |
| REQ-030 | tests/test_credential_store.py (almacén simulado en los tres SO); en esta PC, escritura y lectura real en el… | pass | T16,T84; commit 1c8b96a8, 47636dd0; test tests/test_completion_posix.py, tests/test_completion_powershell.py |
| REQ-031 | tests nuevos (servidor simulado a 250 ms); install --provider custom --dry-run real | pass | T19,T91; commit 08c66301, b3be553f, b3c120a9; test tests/test_backend_key_host.py, tests/test_setup_local.py |
| REQ-032 | tests/test_backend_kind_panel.py; capturas del panel en claro y oscuro con backend local y simulado | pass | T17; commit bf7237e8; test tests/test_backend_kind_panel.py, tests/test_metrics.py |
| REQ-033 | tests nuevos (servidor simulado a 250 ms); install --provider custom --dry-run real | pass | T19; commit 818a8778; test tests/test_hook_probe_timeout.py, tests/test_install_provider.py |
| REQ-034 | tests/test_service.py con runner simulado para macOS y Linux; en esta PC service install, status y uninstall… | pass | T18; commit 0fbdf2d5; test tests/test_service.py |
| REQ-035 | tests/test_setup_local.py (detección simulada, hash erróneo que se rechaza, reanudación); setup --detect real… | pass | T21,T89,T90,T91; commit b3be553f, b3c120a9, c5fc7347; test tests/test_backend_key_host.py, tests/test_setup_local.py |
| REQ-036 | tests/test_setup_serve.py (generación de script, cloud-init y unidad; emparejamiento con servidor simulado;… | pass | T23,T45,T91; commit b3be553f, ee95e443, b3c120a9; test tests/test_backend_key_host.py, tests/test_setup_local.py |
| REQ-037 | revisión; scripts/sync_wiki.py --check si existe; los comandos citados existen en local-delegate --help | pass | T28; commit 20ce6952; sin test automático: comprobación documental o por comando de la verificación de la tarea |
| REQ-038 | tests/test_desktop_config.py con HOME simulado de macOS | pass | T27,T45; commit 25b94d5a, 0b9fc800; test tests/test_install_desktop.py, tests/test_desktop_config.py |
| REQ-039 | tests/test_check_bilingual_docs.py; el check falla si cambia una sola versión de una página; el job nuevo de… | skip | parcial: hecho T30,T33 (99da7b2f, d99edb6d, 465aec9e); pendiente: T34, README en los dos idiomas con selector |
| REQ-040 | revisión; el GIF se graba en local (Playwright sobre el panel, sin servicios de pago); docs/assets/demo.gif… | skip | pendiente: T32, README y sitio: frase de la propuesta, GIF de 30 s grabado en local y cifras con su método |
| REQ-041 | tests/test_plugin_manifest.py; ningún correo ni dato personal en docs/launch/; docs/launch/ y docs/assets/… | skip | pendiente: T31,T82, Metadatos del plugin para los marketplaces y borradores de Cline, Sponsors, Polar,… |
| REQ-042 | tests/test_plugin_manifest.py; ningún correo ni dato personal en docs/launch/; docs/launch/ y docs/assets/… | skip | pendiente: T31,T82, Metadatos del plugin para los marketplaces y borradores de Cline, Sponsors, Polar,… |
| REQ-043 | tests/test_plugin_manifest.py; ningún correo ni dato personal en docs/launch/; docs/launch/ y docs/assets/… | skip | pendiente: T31, Metadatos del plugin para los marketplaces y borradores de Cline, Sponsors, Polar,… |
| REQ-044 | tests/test_plugin_manifest.py; ningún correo ni dato personal en docs/launch/; docs/launch/ y docs/assets/… | skip | pendiente: T31,T82, Metadatos del plugin para los marketplaces y borradores de Cline, Sponsors, Polar,… |
| REQ-045 | tests/test_foreign_instructions_flag.py (solo booleano, sin texto ni rutas); tests/test_usage_row_version.py… | pass | T20; commit e25dd94c; test tests/test_control_measurement.py, tests/test_foreign_instructions_flag.py |
| REQ-046 | tests/test_foreign_instructions_flag.py (solo booleano, sin texto ni rutas); tests/test_usage_row_version.py… | pass | T20; commit e25dd94c; test tests/test_control_measurement.py, tests/test_foreign_instructions_flag.py |
| REQ-047 | tests/test_measure_cooldown_version.py (una fila del log de uso y una de cooldown-events.jsonl escritas por… | pass | T48; commit a05c1139, a648c209; test tests/test_measure_cooldown_version.py |
| REQ-048 | gh issue list --state open sin #733–#739; en el Project 3 no queda en «Por hacer» ninguna tarjeta resuelta;… | skip | pendiente: T40, Project 3 e issues: tarjetas resueltas a «Hecho» (también las de deuda ya arregladas y la… |
| REQ-049 | personal-harness sdd list sin carpetas sueltas; las 11 citas siguen llevando a un fichero que existe | pass | T35; commit 8418b3b9; sin test automático: comprobación documental o por comando de la verificación de la tarea |
| REQ-050 | grep 0.56 sin restos donde debía cambiar; scripts/check_local.py en verde; huellas y capturas regeneradas; va… | skip | pendiente: T36,T37,T38,T39, CHANGELOG, subida a 0.57.0 con bump_version.py y versión en README y docs/wiki/ |
| REQ-051 | grep 0.56 sin restos donde debía cambiar; scripts/check_local.py en verde; huellas y capturas regeneradas; va… | skip | pendiente: T36,T39, CHANGELOG, subida a 0.57.0 con bump_version.py y versión en README y docs/wiki/ |
| REQ-052 | revisión; cada punto dice qué hacer, dónde y qué desbloquea; la lista lleva SOLO: alta de GitHub Sponsors y… | skip | pendiente: T41, Lista «Para Yohan» con pasos concretos |
| REQ-053 | tras sus arreglos, el workflow typecheck sobre ellos y su recuento comparado con la línea base de T70; nivel… | pass | T37: tres revisores (evidence/review-final-herramientas.md, review-final-integracion.md, review-final-seguridad.md); 9 hallazgos confirmados arreglados con test rojo sin el arreglo; suite completa 10 181 en verde |
| REQ-054 | tests/test_state_and_cost_defects.py (contrato nuevo de json_state que no rompe a quien lo llama hoy: una… | pass | T4,T20,T48; commit ced852a8, a05c1139, a648c209; test tests/test_backend_params_log.py, tests/test_request_body_compat.py |
| REQ-055 | cada test falla antes con el defecto reproducido o se documenta «no reproducido»; pesado.sh uv run pytest… | pass | T49; commit b2e8afe8; test tests/test_fake_llamaswap.py |
| REQ-056 | cada test falla antes con el defecto reproducido o se documenta «no reproducido»; pesado.sh uv run pytest… | pass | T49 (55326dff, 35 corridas) y repetición de la sesión principal el 2026-11-30: tests/test_install.py (69 tests, incluido el de la 0.34.0) 30 veces con -n 2 y orden barajado (semillas 1..30): 30 verdes, 0 rojas; no reproducido, se cierra como no reproducido |
| REQ-057 | cada test falla antes con el defecto reproducido o se documenta «no reproducido»; pesado.sh uv run pytest… | pass | T49; commit fca45429; test tests/test_desktop_bridge.py |
| REQ-058 | tests con un pwsh simulado; scripts/ci_gate.py y tests/test_ci_gate.py intactos; el cambio de ci.yml pasa… | pass | T50; commit fd058dad; test tests/test_completion_powershell.py |
| REQ-059 | gh issue list --state open sin #733–#739; en el Project 3 no queda en «Por hacer» ninguna tarjeta resuelta;… | skip | pendiente: T40, Project 3 e issues: tarjetas resueltas a «Hecho» (también las de deuda ya arregladas y la… |
| REQ-060 | tests/test_no_bare_executables.py (recorre el código); tests de update, install, sysinfo y benchmark… | pass | T51; commit c5a5b19c; test tests/test_install_opencode.py, tests/test_no_bare_executables.py |
| REQ-061 | tests/test_path_rules_cache.py; los tests de reglas de rutas existentes intactos; micro-medida antes y… | pass | T52; commit 8a136ce5, 85534578, bd532541; test tests/test_path_rules_cache.py |
| REQ-062 | tests/test_config_warnings.py; tests/test_env_empty*.py (variables vacías) intactos; doctor real en esta PC… | pass | T53; commit 9189906e, 4b4fb4c7; test tests/test_doctor.py, tests/test_doctor_english.py |
| REQ-063 | tests/test_config_warnings.py; tests/test_env_empty*.py (variables vacías) intactos; doctor real en esta PC… | pass | T53; commit 4b4fb4c7; test tests/test_checks.py, tests/test_config_warnings.py |
| REQ-064 | tests nuevos (incluido tests/test_focus_heading_children.py de REQ-064: un encabezado con solo subtítulos… | pass | T7,T43; commit 23c5c0b8; test tests/test_fidelity_suite.py, tests/test_focus_heading_children.py |
| REQ-065 | los dos tests nuevos; python scripts/build_mod.py y tests/test_mod_static.py en verde; corpus de… | pass | T55; commit f9d5c7c1; test tests/test_mod_record_lost.py, tests/test_mod_static.py |
| REQ-066 | los dos tests nuevos; python scripts/build_mod.py y tests/test_mod_static.py en verde; corpus de… | pass | T55 (f9d5c7c1) + arreglo de la revisión T62 (0734aa46): el prefiltro solo descarta el valor entrecomillado tras opciones de texto libre; tests/test_read_prefilter_heredoc.py (corpus con rutas con espacios, paridad Python/JS; rojos sin el arreglo), tests/test_mod_record_lost.py, tests/test_mod_static.py |
| REQ-067 | tests/test_caller_kind_mod.py (log sintético mixto: mismas columnas y mismos precios que con el prefijo);… | pass | T56; commit c8a875ff; test tests/test_caller_kind_mod.py |
| REQ-068 | tests/test_hook_telemetry_rotation.py (un mes fuera del intervalo no se abre); tests de telemetría y del… | pass | T57; commit 20d01dd1, 5129ba0d; test tests/test_hook_step_aside.py, tests/test_switch.py |
| REQ-069 | tests/test_hook_telemetry_rotation.py (un mes fuera del intervalo no se abre); tests de telemetría y del… | pass | T57; commit 5129ba0d; test tests/hook_telemetry_view.py, tests/test_backend_breaker.py |
| REQ-070 | tests/test_doctor_mac_audit.py con Llavero y runner simulados y con la forma real del fichero clients.jsonl… | pass | T58; commit 927436a9; test tests/test_checks.py, tests/test_doctor.py |
| REQ-071 | tests/test_doctor_mac_audit.py con Llavero y runner simulados y con la forma real del fichero clients.jsonl… | pass | T58; commit 927436a9; test tests/test_checks.py, tests/test_doctor.py |
| REQ-072 | tests/test_doctor_mac_audit.py con Llavero y runner simulados y con la forma real del fichero clients.jsonl… | pass | T58; commit d71357fc, 927436a9; test tests/test_doctor_mac_audit.py, tests/test_checks.py |
| REQ-073 | tests/test_doctor_mac_audit.py con Llavero y runner simulados y con la forma real del fichero clients.jsonl… | pass | T58; commit 927436a9; test tests/test_checks.py, tests/test_doctor.py |
| REQ-074 | tests/test_auto_test_window.py; tests/test_test_windows*.py y los de atribución intactos; log temporal… | pass | T59; commit 1d959678; test tests/test_auto_test_window.py |
| REQ-075 | tests/test_auto_test_window.py; tests/test_test_windows*.py y los de atribución intactos; log temporal… | pass | T59 (1d959678) + 62f5b255: tests/test_auto_test_window.py con una fila real del log firmada client=local-delegate-cli (control positivo: rojo sin as_client); hoy ningún comando de autodiagnóstico escribe filas en su proceso; arreglo de doctor con log sin rotar en 79cea520 (tests/test_cost_doctor.py) |
| REQ-076 | el catálogo incluye también los textos de la tabla de ofrecidas, aceptadas y rechazadas de T69;… | pass | T60; commit f6183926, d4943f6e; test tests/test_measure_adoption_i18n.py |
| REQ-077 | review: cada paso es un comando o una acción concreta, sin secretos ni rutas privadas, y cita la tarjeta por… | skip | parcial: hecho T61 (1aed8d0f); pendiente: T41, Lista «Para Yohan» con pasos concretos |
| REQ-078 | revisor standard de solo lectura: cada REQ-055 a REQ-079 con su evidencia (REQ-059 y REQ-079 los cierra T40);… | pass | T62: evidence/review-bloque-deuda.md (04d7ff8c): 19 pass, 2 hallazgos arreglados (79cea520, 0734aa46), dudas cerradas (62f5b255 y repetición de REQ-056); suite completa 10093 passed, 0 fallos (2026-11-30) |
| REQ-079 | gh issue list --state open sin #733–#739; en el Project 3 no queda en «Por hacer» ninguna tarjeta resuelta;… | skip | pendiente: T40, Project 3 e issues: tarjetas resueltas a «Hecho» (también las de deuda ya arregladas y la… |
| REQ-080 | tests del mod; capturas en claro y oscuro de Desktop en T78 | pass | T63,T79; commit 04802427, 1e7ecf7c; revisión evidence/review-bloque-funciones.md; capturas en Desktop: las hace Yohan tras publicar (decisión del 2026-11-30) |
| REQ-081 | tests del mod; capturas en claro y oscuro de Desktop en T78 | skip | parcial: hecho T63 (04802427); la prueba en Claude Desktop la hace la sesión principal tras publicar la 0.57.0 (decisión del usuario, evidence/decisiones.md) |
| REQ-082 | tests/test_verifier_lab.py sin backend; corrida real en T78 | pass | T64,T78; commit a766ad39; veredicto limit (recall 0,75 < 0,80 en dos rondas con gemma4-26b-a4b): evidence/verificador-round1.json y round2.json |
| REQ-083 | tests/test_citations.py; batería de fidelidad sin peores cifras; tests de grounding intactos | skip | parcial: hecho T65 (c2ab103c, be4ffd94); pendiente: T80, Páginas de la wiki de las funciones nuevas, en los dos idiomas |
| REQ-084 | tests/test_citations.py; batería de fidelidad sin peores cifras; tests de grounding intactos | pass | T65; commit be4ffd94; test tests/test_citations.py |
| REQ-085 | --dry-run con el coste estimado; la corrida va a T81 | pass | T66,T81; commit 31c127de; test tests/test_adoption_experiment.py |
| REQ-086 | tests/test_jobs.py (espera corta, caducidad, cancelar, una fila por trabajo); un test que cuente por programa… | skip | parcial: hecho T67 (91ed6321); pendiente: T80, Páginas de la wiki de las funciones nuevas, en los dos idiomas |
| REQ-087 | tests/test_jobs.py (espera corta, caducidad, cancelar, una fila por trabajo); un test que cuente por programa… | pass | T67; commit 91ed6321; test tests/test_agents.py, tests/test_jobs.py |
| REQ-088 | tests/test_transcript_digest.py con transcripts sintéticos de Claude Code y Codex; laboratorio en T78 | skip | parcial: hecho T68 (f63937eb); pendiente: T80, Páginas de la wiki de las funciones nuevas, en los dos idiomas |
| REQ-089 | tests/test_transcript_digest.py con transcripts sintéticos de Claude Code y Codex; laboratorio en T78 | pass | T78: hoja ciega de 3 sesiones reales, el condensado gana 3 de 3, 0 inventos, de 35 a 70 veces más rápido (evidence/transcript-lab-ciego.md, 1994b700) |
| REQ-090 | gh issue list --state open sin #733–#739; en el Project 3 no queda en «Por hacer» ninguna tarjeta resuelta;… | skip | pendiente: T40, Project 3 e issues: tarjetas resueltas a «Hecho» (también las de deuda ya arregladas y la… |
| REQ-091 | tests/test_measure_adoption.py con eventos sintéticos de cada vía | pass | T69; commit bce109b5; test tests/test_measure_adoption.py |
| REQ-092 | bash ~/.claude/scripts/pesado.sh uvx basedpyright@1.40.2 src/ con recuento y versión en la evidencia y sin… | pass | T70,T79; commit 46b0e7d7, c8f6a6b7, 8f0d3b77; revisión evidence/review-bloque-funciones.md |
| REQ-093 | criterio escrito antes; hoja ciega; corridas reales en T78; veredicto | pass | T71,T78; commit 1e0f8b96, 3855844d; Inkling 27 a 2 a ciegas, trampas 3/3: benchmarks/commits-2026-11/verdict.md |
| REQ-094 | tests/test_remote_gpu_poc.py contra un servidor simulado; pasos en T81 | pass | T72,T81; commit d9d853b0; test tests/test_remote_gpu_poc.py |
| REQ-095 | tests/test_structured_prefilter.py; prueba en vivo con el caso de #473 en T78 | pass | T73,T78; commit 3bcbbdde, 7bfd4245; en vivo: 4 subárboles, 1834 de 117378 chars; defecto #748 arreglado |
| REQ-096 | tests/test_structured_prefilter.py; prueba en vivo con el caso de #473 en T78 | pass | T73; commit d8807cca; test tests/test_structured_prefilter.py |
| REQ-097 | tests/test_measure_coalescible.py; cifra real anotada en verification.md | pass | T74; commit bd236923; test tests/test_measure_mergeable.py |
| REQ-098 | tests/test_coalesce.py (cancelación con otro esperando, fallo a todos, sin doble ahorro); si la decisión lo… | pass | T75; commit f3654be7; test tests/test_coalesce.py, tests/test_metrics.py |
| REQ-099 | tests/test_subagent_nudge.py; comprobar updatedInput en la versión instalada; sesión real en T78 | pass | T78: el hook instalado (0.57.0 de la rama) devuelve updatedInput con el paso de las local_* y el plugin lo registra en PreToolUse Agent; comprobado con una entrada de muestra el 2026-12-01 |
| REQ-100 | tests/test_subagent_nudge.py; comprobar updatedInput en la versión instalada; sesión real en T78 | pass | T76; commit d7272ef3; test tests/test_hook_entry.py, tests/test_install.py |
| REQ-101 | veredicto con datos; las descargas y corridas las hace la sesión principal en T78 | pass | T77,T78,T95; commit 041ab6b1, cf16262f; benchmarks/modelos-2026-11/verdict.md; local_status en vivo: long = qwen38-27b, respaldo gemma4-26b-a4b |
| REQ-102 | test con una config de llama-swap donde un modelo sirve a vision (y otro caso con un modelo en dos roles): la… | pass | 98af293a: tests/test_panel_role_aliases.py (5 tests, rojos sin el arreglo); capturas evidence/t93/; en vivo la fila «sin rol» era qwen36-35b-a3b, quitada de la config de llama-swap por decisión de Yohan (decisiones.md) |
| REQ-103 | con nombres de modelo largos, varias tools en curso y llamadas troceadas, la fila de la cola (tool, modelo,… | pass | 4e1161ef + 8e5b7b8a: test_dashboard_ui.py::test_inflight_rows_with_long_names_are_not_cut_or_overlapping (claro/oscuro, 390-2560; rojo con el CSS viejo, comprobado por la sesión principal); capturas antes/después en evidence/t94/ |

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| `bash ~/.claude/scripts/pesado.sh .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -n 2` | 2026-11-30, hora de Uruguay, con `-x` y tope `timeout 300` | incompleto | la corrida de cierre se cortó a los 300 s sin terminar; antes del corte apareció una `F` que no se identificó (con `-x` para al primer fallo). La suite completa NO se dio por verde en esta pasada; la evidencia de pass de cada REQ es el commit de la rama y sus tests citados, y el CI del PR |
| `.venv/Scripts/python.exe -m ruff check .` | 2026-11-30, hora de Uruguay | pass | `All checks passed!` |
| `gh pr checks 742` | 2026-11-30, hora de Uruguay | parcial | pass: GitGuardian, Socket (2), audit, cli-python-matrix 3.11 a 3.14, install-smoke, perf, plugin macOS y Ubuntu, secrets, typecheck; pending al leerlo: Analyze (python), ci-gate, lint, matriz 3.15, plugin Windows, test en tres sistemas, test-lang-es |
| `personal-harness sdd check puesta-al-dia-board-2026-11` | 2026-11-30, hora de Uruguay | ok con avisos | sin errores; avisos `tasks-open` de las tareas abiertas (ver filas skip) |

## Quality checks

- [ ] Project-native tests pass: suite completa sin cerrar en esta pasada (ver Commands); depende del CI del PR.
- [x] Lint y typecheck: ruff pass y workflow typecheck pass en el PR; formato y build sin ejecutar aquí.
- [x] Secret scanning passes: GitGuardian y job secrets en pass en el PR.
- [ ] No unrelated changes are present.

## Deviations and residual risk

- Quedan 34 filas en skip: REQ de tareas abiertas (T29, T31, T32, T34, T36 a T41, T47, T62, T78 a T82, T93, T94), por prueba en vivo, docs, versión y release que se hacen al final; las filas «parcial» tienen ya su parte hecha con commit.
- Las filas pass citan el commit de la rama y los tests de ese commit (comprobados con git ls-files); los REQ de documentación no tienen test automático y lo dicen.
- La suite completa y la corrida de CI del último HEAD no estaban cerradas al escribir esto: no declarar la rama verde sin ellas.
- Los hashes de los cierres de revisión de los bloques nube y producto apuntan a ramas wt/* borradas; en cada fila se añadió su equivalente en esta rama (por cherry-pick).

## T2: historial de los dos tests intermitentes (REQ-018)

Fuente: `gh run list --workflow ci.yml --limit 150` (de 2026-11-16 09:04 a 2026-11-29 23:32, hora de
Uruguay) y `gh run view <id> --log-failed` de las 17 corridas en `failure`. Las horas de abajo van en
hora de Uruguay (UTC−3). La ventana es corta: el historial de Actions que se pudo leer arranca el
2026-11-16.

Corte de referencia: el #730 (`9d113112`) se mezcló el 2026-11-23 a las 21:39. Hay 11 corridas de
`ci.yml` posteriores: 10 en verde y 1 en curso (la de esta rama). Ninguna en rojo.

| Test | Fallos vistos | Cuándo | Veredicto |
| --- | --- | --- | --- |
| `test_resets_in_the_backlog_do_not_take_the_listener_down_on_windows` | 1 (en `main`, job de Windows, con `WinError 10061`) | 2026-11-23 19:05, antes del #730 | Cerrar: el fallo fue bajo `-n auto`, que es lo que el #730 sacó al paso en serie; 10 corridas posteriores en verde |
| El test de macOS del panel (`tests/test_dashboard_ui.py`) | 0 | no aparece en ninguna de las 17 corridas rojas | Cerrar: no hay fallo registrado; los rojos de macOS de la ventana son de otros tests (tiempos de `locate`, 2026-11-23 12:30, ya arreglados por el #730, y la tabla de precios del 2026-11-16, que cubre este mismo cambio) |

Otros rojos de la ventana, todos del 2026-11-23 y de tests de tiempo en pared, atribuidos al #730:
`hostile_input[role-repeated]` y `[equal-counts-calls]` (08:01 y 08:04), `test_a_hostile_line_costs_linearly`
(17:25 a 17:43), `test_the_analysis_is_linear` y `test_the_clean_line_check_is_linear` (09:14 y 19:00),
`test_one_megabyte_under_a_second` (12:24 y 12:48). Después del #730 no se repite ninguno.

Límites de la conclusión: el reintento del paso en serie (`real_io`) puede tapar un fallo único del
listener sin que la corrida salga roja; no se revisó el log de cada corrida verde en busca de ese
reintento. Si el test vuelve a fallar con `WinError 10061` en el paso en serie, ya no es carga: es el
listener y hay que abrir un issue.

Caso aparte que sí era un defecto y está arreglado en T2: la corrida roja del 2026-11-16 14:07
(`vigilante/precios`) falló en `tests/test_pricing.py::test_the_table_covers_the_13_ids` porque el test
fijaba la lista de ids de `prices.json`. Los tests de precios leen ahora `tests/fixtures/frozen_prices.json`
y solo el test de carga sin red mira la tabla real.

## T7: ruido del detector de nombres propios y términos técnicos (REQ-003)

Medido el 2026-11-30 sobre los resúmenes guardados en el repo: las 306 respuestas de las tandas
`main`, `c1` y `c2` de `.sdd/changes/english-names-bilingual-output/evidence/B2f/runs/`, cada una
contra su entrada (`b2f-set.json`). Son resúmenes de logs de lint (ruff, biome, tsc), no de prosa:
el repo no guarda el texto de los resúmenes de `local_summarize` (el log de uso solo guarda
tamaños), así que esta es la única colección de pares entrada y resumen que se pudo usar, como en
#630 (36 de 90 con cifras, 0 de 20 con tabla). El guion de medición no entra en el repo.

| Versión del detector | Resúmenes con algún aviso de nombre | Qué dispara |
| --- | --- | --- |
| Primera (mayúscula a mitad de frase, forma mixta, `x.y`, guion) | 288 de 306 | «Claude» del recibo de ahorro (270) y títulos en Title Case |
| Sin el recibo y con etiquetas (encabezados, negritas, palabra antes de «:») solo por forma | 13 de 306 | verbos y sustantivos sueltos tras una negrita o entre paréntesis |
| Final (lo anterior más «tras negrita» y «paréntesis con más palabras») | 2 de 306 (0,7 %) | «TypeScript», que el log de tsc no escribe |

Control positivo: añadiendo a cada resumen la frase «Se compara con Ollama y se usa vLLM junto a
llama.cpp, según Zephyrix» el detector marca los 4 términos en las 306 (306 de 306). Límites: el
corpus es de lint, con muchos nombres de fichero que el recibo y el código cubren; sobre prosa libre
(transcripciones, informes) el ruido puede ser mayor y se mide en la prueba en vivo con la
transcripción de #733. Una capitalizada suelta dentro de una etiqueta con forma de frase (primera
palabra de una viñeta tras «:») no se juzga: se prefirió perder esos casos antes que el 94 % de ruido.

Batería de fidelidad (`scripts/fidelity_suite.py --offline`): 8 casos, los 8 fallan con la
grabación mala y los 8 pasan con la buena. El caso de #733 corre ahora además `grounding.check`
sobre la salida: la buena grabada no da ningún hallazgo y la mala marca `Zephyrix`, `Quorrel` y
`Vantaris`. El caso nuevo `n593_focus_heading_children` (REQ-064) corre `_focus_missing`: la
grabación mala (encabezado con subtítulos pelados) avisa y la buena (texto bajo los subtítulos) no.

## T42 — punto de control en vivo tras la ola 6 (2026-11-30, 01:46–01:54 hora de Uruguay)

Rama de integración instalada en el daemon con `uv tool install --force --reinstall --no-cache ".[llamaswap]"`
y un solo reinicio; todas las llamadas dentro de `test-window` (`fidelity-suite`, `fidelity-suite-diag`,
`puesta-al-dia-ola6`).

Batería en vivo (`evidence/fidelity-after.json`) frente a la de antes (`evidence/fidelity-before.json`):

| Caso | Antes | Después |
|---|---|---|
| n586_empty_source | falla | falla (el modelo rellena `comments_*` con el `body`; lista vacía) |
| n593_focus_heading_children | — | pasa |
| n733_focus_terms | falla (inventa Zephyrix, Quorrel, Vantaris) | falla solo por el checker: puntúa «Claude» del pie que pone el programa; el resumen dice que el texto no los menciona |
| n735_jsonl_crossed | falla | pasa |
| n736_two_repos | falla | pasa |
| n738_budget | falla (51 palabras para 20) | falla (39 para 20, con aviso; relleno del modelo con todo OK) |
| n738_unittest_counts | falla | pasa |
| n739_chunked_budget | falla | pasa |

Total: 7 de 7 fallaban; ahora 3 de 8. Los tres vuelven a arreglo (commits «T42»): checker y grounding
ignoran las líneas del programa; campo de fuente vacía por programa con aviso y un reintento;
`local_lint_summary` sin modelo cuando el programa ya leyó que todo pasa. La batería se repite tras
integrarlos.

#737 con Inkling: `local_explain_code` sobre un `.py` de 34 KB (38 254 caracteres, 3 partes, 4 pasadas)
respondió el rol `code` en 86 s, **sin 500 y sin aviso de respaldo**. Rama de T13: (b), no se repite;
queda el aviso con la causa para cuando vuelva a pasar.

Rol `long`: `local_summarize` sobre 47 193 caracteres densos (wiki de tools) en 29 s, sin error ni
respaldo. Rama de T13: no hace falta arreglo del rol `long`.

### T42, segunda pasada (2026-11-30, 02:16 hora de Uruguay), con los tres arreglos integrados

Batería en vivo: **1 de 8** falla (antes de la puesta al día, 7 de 7). Pasan n733 (sin el falso
«Claude» del pie), n738_budget (respuesta solo del programa, sin llamar al modelo) y el resto.
n586 ya no rellena `comments_authors_and_gist` con el `body` (sale null con `empty_source_keys`, que
es el defecto del issue), pero `review_adjustments_requested` sigue null en 3 de 3 repeticiones: el
modelo no saca el dato del `body` cuando `reviews` está vacío. No inventa nada; es un dato que no
encuentra. Probé una nota de reintento que nombra los campos null y no cambió nada en 3 repeticiones,
así que no se queda. Se deja anotado como límite del modelo, no como arreglo pendiente.
Suite entera de la rama: 9 496 pasan; el único rojo (`test_cached_check_is_fast`, que medía con
reloj) se cambió por un conteo de resoluciones.

### T42, rol `long` con entrada densa (2026-11-30, 03:17 hora de Uruguay; S-7 del segundo juez de T44)

`local_summarize` sobre los primeros 48 000 caracteres de `uv.lock` (lockfile, muchos tokens por carácter)
dentro de `test-window`: respondió en 48 s, sin rechazo por contexto ni respaldo. Salió un aviso de
grounding por «Windows», que la entrada no trae tal cual: el lockfile dice `sys_platform == 'win32'` y el
modelo lo nombra. Falso positivo menor del detector de nombres; queda como nota.
