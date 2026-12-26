# Verification: Rediseño del panel del daemon sobre Astro y Tailwind

## Environment

- Revision: `073d2a31`, la punta del PR `ZahiriNatZuke/local-delegate#814` (abierto, sin mezclar), leída desde la rama `chore/sdd-close-0-58-0`.
- Relevant runtime and tool versions: Python 3.11.15, Node 24.18.0 en local (Node 24 en CI), Astro 7.5.3, Tailwind 4.3.5, Chart.js 4.5.1 vendorizado, Windows 11 Enterprise LTSC 2024 (10.0.26200), paquete en 0.58.0 sin publicar.

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

«Suite» es la suite completa sobre la rama integrada, en Windows: 11606 pasan, 33 saltadas (ninguna por falta de navegador), 0 fallos (sesión principal, 2026-12-26). Los tests de navegador del panel (304) y los de Node (61) pasan según la misma fuente. Los tests nombrados se comprobaron por búsqueda y este registro no los volvió a correr, salvo que lo diga. «CI» es `gh pr checks 814` sobre `073d2a31`, mirado el 2026-12-26 a las 00:25 (Uruguay). `evidence/` está en la carpeta de este cambio.

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | Las notas de diseño se escribieron antes del primer commit de interfaz (`e99f451d`, 20:50, frente a `d8938de3`, 21:13) y la revisión final las usa como contrato. | pass | `evidence/ui/design-notes.md`, `evidence/ui/finish-review.md`. |
| REQ-002 | `test_now_comes_before_the_saving_the_detail_and_the_machine` y `test_the_state_of_now_is_in_the_first_view`; la revisión final confirma el orden y la primera vista a 1440 y 390. | pass | `tests/test_panel_ui_layout.py`, `evidence/ui/finish-review.md`; suite. |
| REQ-003 | Tests de navegador por sección, con las condiciones de aparición (`test_spend_of_a_paid_backend`, `test_an_optional_block_is_hidden_without_its_data`, `test_hooks_hide_when_they_are_not_active`, `test_images_of_the_range_come_from_the_log`, `test_quota_shows_the_calibrated_window_and_says_the_other_is_not`). No se cruzó fila a fila con el inventario de `research.md`; el ahorro neto por cliente no se comprueba con valor. | pass | `tests/test_panel_ui_{now,saving,detail}.py`, `evidence/tests-map.md`; suite. |
| REQ-004 | Tests por control, incluidas las elecciones recordadas (`ld-tests`, `ld-lang`, `ld-theme`) y el almacenamiento bloqueado. | pass | `tests/test_panel_ui_controls.py`; suite. |
| REQ-005 | `test_every_text_is_readable_at_level_aa`, `test_the_focus_is_always_visible`, `test_a_dialog_opens_and_closes_and_the_focus_comes_back`; sin prosa y temas revisados sobre capturas. | pass | `tests/test_panel_ui_layout.py`, `tests/test_panel_ui_dialogs.py`, `evidence/ui/finish-review.md`; suite. |
| REQ-006 | `test_no_horizontal_scroll`, `test_huge_figures_and_long_names_stay_in_their_box` y `test_the_stuck_navigation_keeps_its_whole_links_on_screen` (dejó de ser fallo esperado en `bde0be30`). | pass | `tests/test_panel_ui_layout.py`; suite; sesión principal, 2026-12-26. |
| REQ-007 | `test_with_reduced_motion_nothing_moves_and_everything_is_there`, `test_nothing_moves_in_a_loop`, `test_nothing_moves_by_itself_and_whoever_asks_gets_stillness`. | pass | `tests/test_panel_ui_states.py`, `tests/test_panel_frontend.py`; suite. |
| REQ-008 | Jobs `build` (web) y `panel` del CI en verde. El diff de `theme.css` solo añade colores y mantiene los que ya había; no hay un test automático que compare los colores de la web construida. | pass | CI; `git diff` de `frontend/packages/ui/src/theme.css` contra `origin/main`. |
| REQ-009 | `test_only_the_client_layer_talks_to_the_network`. | pass | `tests/test_panel_frontend.py`; suite. |
| REQ-010 | `test_the_detail_of_a_delegation_counts_like_the_server`, `test_the_front_passes_its_own_tests` y los tests de Node de contabilidad, estados, rangos y formatos. | pass | `tests/test_panel_frontend.py`, `frontend/apps/panel/test/`; 61 de Node (sesión principal, 2026-12-26). |
| REQ-011 | `test_the_series_cover_more_rows_than_the_events_endpoint` (usa `MAX_EVENTS + 100` filas), `test_the_day_is_the_local_one`, `test_every_chart_adds_up_to_the_totals_of_the_range`. | pass | `tests/test_metrics_series.py`, `tests/test_panel_ui_series.py`; suite. |
| REQ-012 | `scripts/check_vendor.py` corrido para este registro: integridad correcta y sin CVE conocidas; avisa de que hay Chart.js 4.6.4, que no bloquea. `test_chart_js_is_revalidated_with_a_strong_etag`. | pass | Salida del script (código 0); `tests/test_panel_serving.py`. |
| REQ-013 | `test_no_request_leaves_the_daemon`, `test_the_page_asks_nobody_else`; tipografía Jost empaquetada con su licencia; `LOCAL_DELEGATE_WEB_FONTS` registrada como nombre retirado. | pass | `tests/test_panel_ui_security.py`, `tests/test_panel_frontend.py`, `tests/test_doctor_retired_names.py`, `src/local_delegate/resources/panel/panel/`; suite. |
| REQ-014 | `test_the_files_of_the_built_panel_are_behind_the_token`, `test_the_built_panel_is_behind_the_same_host_guard`, `test_the_built_panel_asks_for_the_token_like_the_page`. En los tres módulos solo se quitó una línea de importación. | pass | `tests/test_web_auth.py`, `tests/test_host_guard.py`, `tests/test_panel_stdio_token_and_empty_host.py`; suite. |
| REQ-015 | `test_the_headers_of_the_page` (cabecera completa), `test_the_policy_blocks_nothing_of_the_panel_and_does_block_an_inline_handler`, `test_hostile_names_are_painted_as_text`, `test_the_data_is_painted_as_text`. | pass | `tests/test_panel_serving.py`, `tests/test_panel_ui_security.py`, `tests/test_panel_frontend.py`; suite; CodeQL en verde en CI. |
| REQ-016 | `test_the_built_panel_does_not_cover_the_routes_of_an_extension` y los tests de rutas de una extensión de prueba (`/team/whoami`, `/team/admin`). Ningún test usa literalmente `/team/dashboard`. | pass | `tests/test_extensions.py`; suite. |
| REQ-017 | Los tests de API siguen en verde; los borrados y adaptados que lista el corte son de la plantilla o de la página vieja. | pass | `evidence/cut-over.md`, `evidence/tests-map.md`; suite. |
| REQ-018 | La salida está versionada en `src/local_delegate/resources/panel/`; `build_panel.py --check` coincide; el job `panel` y la comprobación de rueda y sdist (`--check-dist`, en `install-smoke`) pasan en CI; tests del chequeo en `tests/test_build_panel.py`. | pass | CI; sesión principal, 2026-12-26. |
| REQ-019 | El panel se abre desde el paquete instalado de PyPI, sin Node: `uv tool install "local-delegate-mcp[llamaswap]==0.58.0"` y el daemon instalado sirve `/` y `/panel/…`. | pass | Sesión principal, 2026-12-26, sobre el entorno real: `/` responde 200 (88,7 KB) con el marcador de arranque sustituido y política de contenido estricta, sin ninguna URL de otros hosts en la página; `/panel/index.….css`, el script, la fuente y su licencia responden 200; `/api/stats?tz_offset_min=-180` trae `series`. El CI comprueba además que la rueda y el sdist llevan el panel.
| REQ-020 | Ficheros con huella en el nombre, caché larga para ellos y `no-cache` para la página (`test_a_built_file_is_served_and_cached_for_long`, `test_the_headers_of_the_page`). No hay un test que compare dos construcciones distintas. | pass | `tests/test_panel_serving.py`, `src/local_delegate/resources/panel/panel/`; suite. |
| REQ-021 | `test_every_text_asked_for_is_in_the_catalogue` y `test_the_markup_has_no_text_of_its_own`. Control positivo hecho para este registro con un componente temporal fuera del repo: con un texto literal la guardia falla, con `{t(...)}` pasa. | pass | `tests/test_panel_frontend.py`; suite. |
| REQ-022 | La tabla de equivalencias cubre 265 tests viejos con equivalente o motivo; todos los `módulo::test` que cita existen (comprobado por programa). Quedan notas de cobertura parcial, y la fila que llama fallo esperado al test de la navegación fija está desfasada desde `bde0be30`. | pass | `evidence/tests-map.md`, `evidence/cut-over.md`; suite. |
| REQ-023 | Capturas del README en claro y oscuro regeneradas con el panel nuevo y la 0.58.0 (`bde0be30`) y miradas; `test_the_screenshot_shows_the_current_project_version`. La wiki no incrusta capturas del panel. | pass | `docs/assets/`, `tests/test_capture.py`; sesión principal, 2026-12-26; suite. |
| REQ-024 | `test_the_frontend_pins_exact_versions_and_keeps_pnpm_hardened`; notas de Socket entre 83 y 100. | pass | `tests/test_site.py`, `evidence/dependencies.md`; suite. |
| REQ-025 | Revisión independiente con 15 arreglos, aplicados en `2a763ea8` y `dcb9c325`; hay 75 capturas fechadas después de `2a763ea8`, fuera del repo. No hubo segunda pasada del revisor y este registro no cotejó los arreglos uno a uno en pantalla. | pass | `evidence/ui/finish-review.md`; `D:/Projects/local-delegate/.playwright-mcp/panel-redesign/`. |
| REQ-026 | Versión 0.58.0 publicada con el panel dentro: CHANGELOG, README y wiki al día, PR #814 mezclado con el CI en verde y sin alertas, etiqueta `v0.58.0` y PyPI. | pass | Sesión principal, 2026-12-26: `gh pr view 814` (MERGED), `publish.yml` en verde (`check-version`, `pypi`, `mcp-registry`, `attest`), PyPI anuncia 0.58.0 y `local-delegate --version` da 0.58.0.

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

No existe `.sdd/project.json`; se lista lo que se corrió.

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| Suite completa (pytest) en Windows | yes | pass | 11606 pasan, 33 saltadas, 0 fallos (sesión principal, 2026-12-26). |
| Tests de Node del frontend | yes | pass | 61 pasan (sesión principal, 2026-12-26). |
| Tests de navegador del panel (`tests/test_panel_ui_*.py` y `tests/test_panel*.py`) | yes | pass | 304 pasan (sesión principal, 2026-12-26). |
| `python scripts/build_panel.py --check` | yes | pass | El panel construido coincide con sus fuentes (sesión principal, 2026-12-26). |
| `python -I scripts/check_vendor.py` | yes | pass | Corrido para este registro. |
| `gh pr checks 814` | yes | pass | Los 26 checks en verde (`lint`, `typecheck`, `panel`, `build`, `install-smoke`, `secrets`, CodeQL sin alertas, tests en Linux, macOS y Windows, `ci-gate`); PR mezclado el 2026-12-26. |

## Quality checks

- [x] Project-native tests pass.
- [x] Lint, formatting, type checking, and build checks pass where applicable.
- [x] Secret scanning passes.
- [ ] No unrelated changes are present.

La última queda sin marcar porque el PR #814 lleva el resto de la versión 0.58.0 además del panel.

## Deviations and residual risk

- Sin comprobar: el panel abierto desde la rueda instalada sin Node y la versión publicada.
- Sin comprobar: reproducibilidad byte a byte del panel construido entre Windows y Linux más allá de lo que comprueba el job `panel` del CI.
- Sin comprobar: el panel contra datos reales de la Mac. Firefox y Safari no se probaron.
- Los resultados de CI de macOS, Windows y pruebas en español sobre `073d2a31` no habían terminado al redactar; el primer CI con el panel dentro pasó los tests en los tres sistemas y solo falló CodeQL (13 alertas, arregladas en `073d2a31`; sesión principal, 2026-12-26).
