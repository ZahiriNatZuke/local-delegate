# Pendientes anotados al integrar (para T29, T37, T47 y T78)

Notas tomadas por la sesión principal al integrar cada tarea; cada línea dice en qué tarea se comprueba.
Al hacer esa tarea, se tacha aquí con su evidencia.

- Tras integrar T5: añadir en server._new_turn la línea 'overtake=turn.Overtake.from_config(),' tras 'yield_s=config.TURN_YIELD_S,' (CRLF), de T26. Documentar LOCAL_DELEGATE_TURN_OVERTAKE* en docs/wiki/Configuration.md (T28/T33).
- REQ-075: el cliente 'local-delegate-cli-tools' (T14) es uso real; no clasificarlo como test por prefijo 'local-delegate-cli'.
- T24: registrar SubagentStop en install.py/settings.json (T22 lo dejó PLUGIN_ONLY en test_plugin_package). T29: comprobar si el systemMessage de SubagentStop llega al hilo principal; si no, hacerlo vía mod.
- T34: quitar --warn-only del paso del check bilingüe en ci.yml (job lint). Wiki: Page.md = es, Page.en.md = en.
- Documentar LOCAL_DELEGATE_MAX_INPUT_MB en README y docs/wiki/Configuration.md (T11). Prueba en vivo: 400 real con/sin schema; local_boilerplate con salida vacía.
- Arreglos T43 tras T13 (server.py): H1 fidelity_suite warn_ok por campo + salida cruda; H2 _empty_source_keys labels_url; H3 is_clean_run palabras + unir con lint_patterns.clean_verdict; H4 quitar reintento empty_source; H8 contrato candidates y filtro de pie. T29: --repeat 3 es/en, 12 logs >150k, CHANGELOG 40/150/600, log en rojo en vivo.
- Además T43/T11: I-1 inflight 0 bytes = ausente + aviso al saltar roto; I-2 400 con cuerpo vacío reintenta sin schema; M-1 cerrojo 2 s; M-3 _num >4300 dígitos; M-5 OSError -> InputError.
- T29: capturas del panel claro/oscuro con backend local y de pago simulado (T17); rellenar cloud-prices.json con precios reales verificados (T17 lo dejó vacío).
- T37: suggest_delegate_read.py y suggest_delegate_shell.py hacen float() de LD_HOOK_READ_SUGGEST_KB sin validar nan/inf (T88 lo arregló solo en read_classifier).
- T29: install --provider openrouter real (ids que faltan en el catálogo, Scaleway sin probar); measure_hook_latency.py --probe-url contra proveedores para afinar 1,5 s y 3 s (requiere clave del usuario: opcional).
- T37: hook_common.transcript_cwd acepta un int y open(5) cierra el fd 5 (lo vio T20).
- T29/T41: serve.sh en Linux con GPU real y join por https real; fijar el tag de ghcr.io/mostlygeek/llama-swap:cuda a una versión (T23 dejó tag móvil); apiKeys de llama-swap contra la versión real.
- T29: off/on reales con Claude Code, Codex y opencode; /mcp desactivar en un proyecto; /plugin desactivado; latencia de hooks que ahora leen ~/.claude.json (~240 KB). T37: Codex enabled=false no apaga sus hooks (codex_hooks.py); la banda del mod no muestra el interruptor.
- T37: el guardián de proxy no ve build_opener() sin ProxyHandler (setup.pair_check lo tenía, con la clave); ampliar.
- Mod: la CLI local 2.1.332 da 22 fallos en status.test.ts (también en main); el CI fija 2.1.292 y pasa. Subir CLAUDE_CODE_VERSION queda fuera del plan: anotar en Para Yohan/backlog.
- T78: citas en vivo (ruido de cifras/rutas parafraseadas) y batería de fidelidad sin empeorar con el bloque de citas.
- T29: install --agents --agent <nombre> sobre agentes reales; comprobar que SubagentStop dispara en Claude Code. T53: local_status con WEB_HOST=0.0.0.0 sin token y con LOCAL_DELEGATE_TIMEOUT=30s.
- T59: doctor y benchmark contra el daemon dejan client=local-delegate-cli y no entran al panel. T14/REQ-021: comprobar si summarize, commit-msg y lint-summary existen en cli.py.
- T76: en modo default, Claude Code aplica updatedInput sin permissionDecision (si no, replantear).
- T67: README:490 «once tools» y 15,8 KB por turno (Codex) desactualizados → T34; Tools.en.md sin local_job → T33; prueba en vivo de local_job (start/status/cancel, chip del panel, una fila) → T78.
- T63: Desktop envía session.attach con surface desktop y abre el panel; enlace http://127.0.0.1:9393 en superficie remota; clics en widget; capturas claro/oscuro.
- T75: dos local_summarize iguales con path a la vez → una fila normal y una coalesced; repetir cancelando una.
- T68: transcript_lab --run con tres transcripts reales, valorar crudo vs condensado.
- T37 (de T70): basedpyright marca `checks.py:3102` y `:3107`: `month < first_month` y `now - cost._instant(...)` darían TypeError con mes `None` (log legado con `LOCAL_DELEGATE_LOG` fijo) o fecha ilegible. Posible defecto real; decidir y arreglar con test.
- T38 (de T70): comprobar en `gh pr checks` que `typecheck` sale verde y que su recuento en CI coincide con la línea base 15.
- T29 (de T78, 2026-11-30): CHANGELOG entero con max_words=150 por local_job: avisa de palabras, secciones y truncados, pero NO de las secciones degradadas a frases genéricas («Cambios realizados.», «Correcciones varias.»); evidencia en #739. Arreglar antes de cerrar #739.
- T95: matrix.allowed_direction acepta MODEL_LONG_PREVIOUS (decisión del agente): revisar en T37. check_bilingual_docs: Tools.md 19 encabezados frente a 18 en Tools.en.md (anterior a T95) → T80/T34.
- T81 (de T79, 2026-11-30): el piloto con citas ahora se niega si el MCP va por HTTP; para correrlo de verdad hace falta un MCP stdio propio del banco (--mcp-config + --strict-mcp-config). Decidir en T81.
- #750 (2026-12-01): timeout de local_translate con la GPU llena por un llama-server AJENO al llama-swap real (laboratorio en el 9595). Repetir con la GPU libre; arreglo propuesto: el error de timeout dice la VRAM usada y si hay otros llama-server fuera del llama-swap (nvidia-smi --query-compute-apps). Debe cerrarse antes de la 0.57.0.
- Hoja ciega de transcripts (REQ-089): repetir la corrida con la GPU libre (después de T29) y que la juzgue un agente ciego.
