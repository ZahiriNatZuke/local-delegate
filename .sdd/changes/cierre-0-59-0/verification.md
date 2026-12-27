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
| REQ-014 | Tras el último push (`6efc6549`): `gh pr checks 824` y consultas de `code-scanning/alerts` (ref del PR y de la rama), `dependabot/alerts` y `secret-scanning/alerts`; tras mezclar, las mismas sobre `main` | pass | 26 checks en verde y ninguno pendiente; 0 alertas abiertas de CodeQL, Dependabot y secretos en el PR y, después de mezclar, en `main` (`aac5cc51`); la alerta 379 consta como `fixed` |
| REQ-015 | Dos jueces del resultado con contexto limpio (2026-12-27), revisor de seguridad y revisor de regresiones (2026-12-26); suite completa después de aplicar sus hallazgos | pass | `review.md`: sin bloqueos, 12 mejoras de los jueces aplicadas. Suite completa tras aplicarlas: 11 819 pasan, 35 saltados y 1 falla (una palabra de un test nuevo sin clasificar en el léxico del detector de nombres), corregida y repetidos sus tests; la corrida completa en verde es la de REQ-016 |
| REQ-016 | `scripts/bump_version.py 0.59.0` (con capturas del README regeneradas), `bump_version.py --check`, `uv lock --check`, sección `[0.59.0]` del CHANGELOG, y después suite completa, `ruff check` y `ruff format --check` | pass | Todos los ficheros declaran 0.59.0; el lock solo cambia la línea de versión del paquete; 11 983 pasan, 34 saltados, 0 fallan; `ruff` limpio |
| REQ-017 | `gh pr merge 824 --squash --delete-branch`; `gh issue list`, `gh pr list` y consultas de alertas en `local-delegate`, `lookout` y `local-delegate-team`; corridas de `main` | pass | PR 824 mezclado el 2026-12-27 00:45 (hora de Uruguay) como `aac5cc51`, rama borrada, issue 825 cerrado por el PR; 0 issues y 0 PR abiertos en los tres repositorios; en `main`, `ci-gate`, Linux y Windows en verde, y `test (macos-latest)` cancelado a los 15 min sin máquina (tolerado por `ci_gate.py`, no se relanza). El aviso privado se resuelve en REQ-019, con la versión ya publicada |
| REQ-018 | `scripts/release.py 0.59.0`; corrida de `publish.yml`; API de PyPI; `gh release view v0.59.0`; `sha256sum` de la rueda y el sdist de la Release contra los de PyPI; `gh attestation verify` de procedencia y con `--predicate-type https://cyclonedx.org/bom`; nota de Socket; en esta PC `service stop`, `uv tool install --force --no-cache --refresh "local-delegate-mcp[llamaswap]==0.59.0"`, `update`, `doctor` y `local_status` llamado por MCP con el cliente del paquete | pass | Publicada el 2026-12-27 01:30 (hora de Uruguay): los cinco trabajos de `publish.yml` en verde; rueda y sdist de la Release con la misma huella que los de PyPI; procedencia firmada desde `refs/tags/v0.59.0` y dos SBOM firmados (dependencias: 38 componentes; panel: 294) sobre la rueda y el sdist; Socket igual que la 0.58.2 (licencia 90, mantenimiento 100, calidad 100, cadena de suministro 73, vulnerabilidades 100); esta PC con la 0.59.0, daemon arriba, `doctor` con 43 comprobaciones bien y 3 avisos que no son de esta versión, y `local_status` responde `local-delegate v0.59.0` con el backend arriba |
| REQ-019 | `gh api repos/ZahiriNatZuke/<repo>/security-advisories` en `local-delegate`, `lookout` y `local-delegate-team` | pass | 2026-12-27 10:40 (hora de Uruguay): en `local-delegate` un solo aviso, `GHSA-3xxp-r78q-cqvg`, en estado `published` (aceptado y publicado ese día a las 10:13, CVE pedido), con afectadas `<= 0.58.2`, corregida `0.59.0`, gravedad alta 7.5 y crédito aceptado de quien avisó; ninguno en `triage` ni `draft`. `lookout` y `local-delegate-team` responden 404: son privados y no tienen avisos. La respuesta aprobada no se pudo dejar como comentario (GitHub los quita al publicar): por decisión del dueño va como sección «Maintainer assessment and fix» en la descripción pública del aviso |
| REQ-020 | `tests/test_service.py` (definiciones de hoy y anteriores, unidad y LaunchAgent), `tests/test_daemon.py` (código 78; 0 bajo launchd) y `tests/test_config_warnings.py` (aviso de `doctor`); prueba real con `systemctl --user` en WSL: unidad anterior, unidad nueva y control de un daemon matado en loopback | pass | `evidence/service-refusal-live.md`: unidad anterior 5 relanzamientos, unidad nueva 0 con `status=78/CONFIG`, daemon matado repuesto; macOS sin probar en real (lo prueba el dueño) |

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| `.venv/Scripts/python.exe -m pytest -n 6 -q -p no:cacheprovider` | 2026-12-27, tras subir la versión | pass | 11 983 pasan, 34 saltados, 0 fallan (4 min 01 s) |
| `ruff check` y `ruff format --check` | 2026-12-27 | pass | sin hallazgos |
| `scripts/bump_version.py --check` | 2026-12-27 | pass | todas las referencias en 0.59.0 |
| `scripts/build_panel.py --check` | 2026-12-27 | pass | el panel compilado coincide con el del repo |
| gitleaks sobre el árbol y los commits de la rama | 2026-12-27 | pass | sin fugas |
| CI del PR 824 | 2026-12-27 | pass | 26 checks en verde; 0 alertas de CodeQL, Dependabot y secretos |

## Quality checks

- [x] Project-native tests pass.
- [x] Lint, formatting, type checking, and build checks pass where applicable.
- [x] Secret scanning passes.
- [x] No unrelated changes are present.

## Deviations and residual risk

- El nombre con que se presenta el cliente MCP de OpenCode no se comprobó contra una sesión real: la regla
  busca `opencode` dentro del nombre.
- Los tests de interfaz del panel con navegador los corre el CI; en esta PC Playwright se instaló solo al
  subir la versión, para la captura del panel.
- El soporte de IPv6 queda fuera: el daemon lo dice y hay tarjeta en el tablero.
- En macOS el servicio que no relanza solo tiene tests: la ejecución con `launchctl` la hace el dueño en su
  Mac (tarjeta del tablero, con los pasos).
- El trabajo `test (macos-latest)` de `main` tras la mezcla quedó cancelado sin máquina; no se relanza.
