# Verification: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Environment

- Revision: rama `fix/desktop-panel-sbom-trust` sobre `b04e2914`, con los cambios de este cambio SDD
- Relevant runtime and tool versions: Windows 11, Python 3.11.15 del `.venv` (`uv sync --group dev --frozen`), `ruff` del proyecto

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | Tests de `tests/test_daemon.py` (8 casos de host, token y extensión; `::` y `::1` con la sonda real del puerto; daemon colgado que no se releva; log de errores) y corrida en vivo de `daemon.serve` con `0.0.0.0` y `::` sin token | pass | `evidence/port-refusal-live.md`; mutante con la condición vieja: fallan 7 tests |
| REQ-002 | `test_the_embedded_web_refuses_beyond_loopback_without_a_token` (6 casos), `test_open_host_without_token_is_an_error`, `test_open_host_without_token_is_said_with_an_extension_too`, `test_a_token_this_process_does_not_have_is_said_apart` | pass | `tests/test_config_warnings.py` |
| REQ-003 | `test_dev_entry_point_never_listens_beyond_loopback` con token y sin él | pass | `tests/test_config_warnings.py` |
| REQ-004 | Casos de control de los mismos tests (loopback sin token, host abierto con token) y corrida en vivo en loopback | pass | `evidence/port-refusal-live.md` |
| REQ-005 | `test_open_host_with_token_and_no_allowed_folders_warns`, `test_loopback_with_no_allowed_folders_does_not_warn`, `test_open_host_with_token_and_allowed_folders_is_fine`, `test_the_host_the_registered_daemon_wrote_down_counts` | pass | `tests/test_config_warnings.py` |
| REQ-006 | `test_a_daemon_that_does_not_come_up_beyond_loopback_is_told_why` (5 casos por `update` y por `service start`) y `test_a_cause_this_shell_cannot_see_is_read_from_the_error_log` (la causa que vive solo en el entorno del servicio, con dos controles) | pass | `tests/test_update.py` |
| REQ-007 | `tests/test_check_bilingual_docs.py`, `tests/test_wiki.py` y búsqueda de «sigue permitido» y «stays allowed» en `README*`, `SECURITY*` y `docs/` | pass | Búsqueda sin resultados; 423 tests de documentación, idiomas y `doctor` en verde |
| REQ-008 | `tests/test_site.py`, `tests/test_release_metadata.py`, `tests/test_plugin_manifest.py`; capturas del sitio y de la imagen miradas | pass | 64 tests en verde; imagen `frontend/apps/site/public/og-image.png` y captura de escritorio en español miradas por la sesión principal |
| REQ-009 | Lectura de la nota contra la tabla de `docs/wiki/Savings-and-metrics.md` | pass | 15 delegó, 9 correctas, 3,24 → 2,08 USD (−36 %), tokens +27 %, 3,24 → 2,56 USD (−21 %): coinciden |
| REQ-010 | `tests/test_panel_texts_clients.py` (lista cerrada, en los dos idiomas, con mutante), `test_opencode_is_not_valued_at_claude_prices`, capturas en claro y en oscuro con delegaciones de Codex y OpenCode | pass | `evidence/panel-texts.md`; capturas del ahorro en español oscuro y del coste en inglés claro miradas por la sesión principal |
| REQ-011 | Corridas en vivo con el backend real cambiando una variable cada vez, antes y después, y `tests/test_summarize_map_words_share.py` con mutante | pass | `evidence/issue-825.md`: 228, 321 y 442 s antes; 134, 153 y 168 s después, sin divisiones |
| REQ-012 | Lectura cruzada de `incident-response.md`, `vsaq.md` y `dpa-template.md`; tests de documentación | pass | `incident-response.md` dice las cuatro cosas (libre sin compromiso, pago 72 h por contrato, plazos como objetivos, nadie sustituye como carencia); `vsaq.md` dice el compromiso de aviso y, en «Continuity», que nadie sustituye al mantenedor; `dpa-template.md` solo fija las 72 h. Los tres cuentan las 72 h desde que se tiene conocimiento. Sin test sobre ese contenido: es lectura |
| REQ-013 | `gh api repos/ZahiriNatZuke/local-delegate/rulesets/30598721` | pass | `enforcement: active`, `refs/tags/v*`, reglas `creation`, `update`, `deletion`, `current_user_can_bypass: always` |
| REQ-014 | TBD | TBD | TBD |
| REQ-015 | Dos jueces del resultado con contexto limpio (2026-12-27), revisor de seguridad y revisor de regresiones (2026-12-26); suite completa después de aplicar sus hallazgos | pass | `review.md`: sin bloqueos, 12 mejoras de los jueces aplicadas. Suite completa tras aplicarlas: 11 819 pasan, 35 saltados y 1 falla (una palabra de un test nuevo sin clasificar en el léxico del detector de nombres), corregida y repetidos sus tests; la corrida completa en verde es la de REQ-016 |
| REQ-016 | `scripts/bump_version.py 0.59.0` (con capturas del README regeneradas), `bump_version.py --check`, `uv lock --check`, sección `[0.59.0]` del CHANGELOG, y después suite completa, `ruff check` y `ruff format --check` | pass | Todos los ficheros declaran 0.59.0; el lock solo cambia la línea de versión del paquete; 11 983 pasan, 34 saltados, 0 fallan; `ruff` limpio |
| REQ-017 | TBD | TBD | TBD |
| REQ-018 | TBD | TBD | TBD |
| REQ-019 | TBD | TBD | TBD |
| REQ-020 | `tests/test_service.py` (definiciones de hoy y anteriores, unidad y LaunchAgent), `tests/test_daemon.py` (código 78; 0 bajo launchd) y `tests/test_config_warnings.py` (aviso de `doctor`); prueba real con `systemctl --user` en WSL: unidad anterior, unidad nueva y control de un daemon matado en loopback | pass | `evidence/service-refusal-live.md`: unidad anterior 5 relanzamientos, unidad nueva 0 con `status=78/CONFIG`, daemon matado repuesto; macOS sin probar en real (lo prueba el dueño) |

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| TBD | TBD | TBD | TBD |

## Quality checks

- [ ] Project-native tests pass.
- [ ] Lint, formatting, type checking, and build checks pass where applicable.
- [ ] Secret scanning passes.
- [ ] No unrelated changes are present.

## Deviations and residual risk

- El nombre con que se presenta el cliente MCP de OpenCode no se comprobó contra una sesión real: la regla
  busca `opencode` dentro del nombre.
- Los tests de interfaz del panel con navegador no corren en el `.venv` de esta PC (falta Playwright); los
  corre el CI.
- El soporte de IPv6 queda fuera: el daemon lo dice y hay tarjeta en el tablero.
