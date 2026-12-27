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
| REQ-006 | `test_a_daemon_that_does_not_come_back_beyond_loopback_is_told_why` (3 casos) | pass | `tests/test_update.py` |
| REQ-007 | `tests/test_check_bilingual_docs.py`, `tests/test_wiki.py` y búsqueda de «sigue permitido» y «stays allowed» en `README*`, `SECURITY*` y `docs/` | pass | Búsqueda sin resultados; 423 tests de documentación, idiomas y `doctor` en verde |
| REQ-008 | `tests/test_site.py`, `tests/test_release_metadata.py`, `tests/test_plugin_manifest.py`; capturas del sitio y de la imagen miradas | pass | 64 tests en verde; imagen `frontend/apps/site/public/og-image.png` y captura de escritorio en español miradas por la sesión principal |
| REQ-009 | Lectura de la nota contra la tabla de `docs/wiki/Savings-and-metrics.md` | pass | 15 delegó, 9 correctas, 3,24 → 2,08 USD (−36 %), tokens +27 %, 3,24 → 2,56 USD (−21 %): coinciden |
| REQ-010 | `tests/test_panel_texts_clients.py` (lista cerrada, en los dos idiomas), `test_opencode_is_not_valued_at_claude_prices`, capturas en claro y en oscuro | TBD | `evidence/panel-texts.md` |
| REQ-011 | TBD | TBD | TBD |
| REQ-012 | Lectura cruzada de `incident-response.md`, `vsaq.md` y `dpa-template.md`; tests de documentación | pass | Los tres dicen: libre sin compromiso, pago 72 h por contrato, plazos como objetivos, nadie sustituye como carencia |
| REQ-013 | `gh api repos/ZahiriNatZuke/local-delegate/rulesets/30598721` | pass | `enforcement: active`, `refs/tags/v*`, reglas `creation`, `update`, `deletion`, `current_user_can_bypass: always` |
| REQ-014 | TBD | TBD | TBD |
| REQ-015 | TBD | TBD | TBD |
| REQ-016 | TBD | TBD | TBD |
| REQ-017 | TBD | TBD | TBD |
| REQ-018 | TBD | TBD | TBD |
| REQ-019 | TBD | TBD | TBD |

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
