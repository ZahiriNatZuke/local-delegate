# Verification: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

## Environment

- Revision: `3f85d597` en la rama `chore/puesta-al-dia-2026-12`, con 17 ficheros sin commit al redactar (arreglo en curso del primer CI del PR #814). Repo de equipos `local-delegate-team`: `e05ddb5`.
- Relevant runtime and tool versions: Python 3.11.15 (`.venv`), `requires-python >=3.11`, Windows 11 Enterprise LTSC 2024 (10.0.26200), paquete en 0.58.0 (sin publicar).

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

«Suite» es la suite completa en Windows después de subir la versión (sesión principal, 2026-12-25); no cubre los cambios sin commit. Salvo que se diga otra cosa, los nombres de tests se comprobaron por búsqueda y este registro no los volvió a correr. «Equipos:» es una ruta dentro de `D:/Projects/local-delegate-team/`. `brief.md`, `plan.md` y `evidence/` están en la carpeta de este cambio.

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | Los PR de mantenimiento #800 a #806 están en `main`; el #799 (dependencias de desarrollo) se cerró sin mezclar el 2026-12-24 y sus versiones entraron después (`ruff` 0.17.8 y `playwright` 1.66.1 en `uv.lock`). Tras mezclar la versión no queda ningún PR abierto. | pass | `gh pr view 799` (CLOSED, 2026-12-24); `gh pr list --state open` vacío y corridas de `main` en verde sobre `11d73216` (sesión principal, 2026-12-26).
| REQ-002 | `test_pending_or_malformed_hash_downloads_nothing` mira solo la carpeta `downloads`. | pass | `tests/test_setup_local.py`; suite. |
| REQ-003 | Corte de 90 días anotado como no concluyente, valores declarados «no medidos» en los dos idiomas y SDD `delegacion-precisa-y-fiable` en estado `closed` con sus puertas aprobadas. | pass | `.sdd/changes/delegacion-precisa-y-fiable/verification.md` y `state.json`; `docs/wiki/Configuration.md` y `Configuration.en.md`. |
| REQ-004 | `scripts/medir_enfriamiento.py` y sus tests ya no existen, `rename-exceptions.md` no lo menciona y existe `test_json_output_is_utf8_on_a_cp1252_console`. | pass | `tests/test_measure_cooldown.py`; suite. |
| REQ-005 | Avisos de nombres retirados en tarea de Windows, LaunchAgent, systemd y `settings.local.json` de proyecto. | pass | `tests/test_doctor_retired_names.py`; suite. |
| REQ-006 | Variable validada, backend sano a 250 ms, valor inválido avisado por `doctor` y latencia a tres proveedores (los valores por defecto no cambian). | pass | `tests/test_hook_probe_timeout.py` (`test_healthy_backend_at_250ms_is_available_for_a_remote_origin`, `test_doctor_reports_an_invalid_override_from_the_shell_and_from_settings`); `evidence/hook-latency.md`; suite. |
| REQ-007 | `doctor` ofrece el puente en `win32` y `darwin`; wiki y docstring hablan de Windows y macOS. La Mac real queda para su tarjeta. | pass | `tests/test_desktop_config.py` (`test_doctor_offers_the_bridge_where_desktop_exists`); `docs/wiki/Claude-plugin.md`; `src/local_delegate/desktop_bridge.py`; suite. |
| REQ-008 | Medición de 30 y 90 días con Codex y el mod aparte; con el medidor corregido ningún cliente pasa del 5 % (Codex: 4,76 % y 4,96 %). | pass | `evidence/read-escapes.md`, sección «Segunda medición»; `tests/test_read_escape_measure.py`; suite. |
| REQ-009 | Banco de cuatro brazos: simulacro, reanudación, 15 tareas y corte si cambia el perfil real. | pass | `tests/test_control_measurement.py` (`test_dry_run_mounts_the_bench_and_estimates`, `test_a_change_in_the_real_profile_aborts`); `brief.md` (L6, simulacro de 60 corridas); suite. |
| REQ-010 | La medición de control no se corrió. | skip | Aplazada por orden expresa del dueño: no se le pide iniciar sesión (`brief.md` L7 y L8; nota de la ola 4 en `plan.md`). No existe `evidence/control-measurement.md`. |
| REQ-011 | No se aplicó la regla: depende de la medición de control. Las cuatro tools fijas y el bloque de `CLAUDE.md` quedan como estaban. | skip | Mismo aplazamiento; `test_pinned_tools_default_is_the_four_until_the_control_measurement` en `tests/test_mod_static.py`. `tests/test_memory_block.py` no existe todavía. |
| REQ-012 | El banco lleva su propio MCP stdio, pero el piloto de citas no se corrió y no hay veredicto. | skip | Mismo aplazamiento (`brief.md` L7 y L8); `tests/test_adoption_experiment.py` (`test_the_pilot_launches_claude_with_its_own_mcp`). No existe `evidence/citations-pilot.md`. |
| REQ-013 | `publish.yml` genera SBOM CycloneDX 1.5 y attestations, con las acciones de firma fijadas por SHA. La primera ejecución real ocurre al publicar. | pass | `tests/test_publish_workflow.py`; `.github/workflows/publish.yml`; suite. |
| REQ-014 | Página de seguridad en la wiki (es y en) con diagrama y verificación de versiones, `SECURITY.md` y `SECURITY.es.md`, y página propia en el sitio público en los dos idiomas, enlazada desde el pie y la barra. | pass | `docs/wiki/Security.md` y `.en.md`; `frontend/apps/site/src/pages/seguridad.astro` y `security.astro`; `tests/test_site.py` (`test_the_security_page_declares_its_metadata_and_its_twin`, `test_the_flow_figure_is_markup_with_a_text_alternative`); el flujo `Pages` de `main` salió en verde tras la mezcla.
| REQ-015 | VSAQ y DPA marcados como borrador, con marcadores en vez de datos personales, respaldo citado en las respuestas (las negativas llevan «—») y fuera del sdist. No se contrastó cada afirmación con el código. | pass | Lectura de `docs/trust/vsaq.md` y `dpa-template.md` al redactar este registro; `tests/test_build_hook.py` (`docs/trust/ does not ship`). |
| REQ-016 | Carga por entry points, registro de cada enganche y comportamiento sin extensiones. | pass | `tests/test_extensions.py` (`test_no_extension_installed_is_empty_and_open`, `test_healthy_extension_registers_every_hook`, `test_an_extension_adds_a_subcommand`); suite. |
| REQ-017 | Un test por cada camino de fallo cerrado (a a e) y estado en `doctor` y `local_status`; 401 y 403 comprobados en vivo. | pass | `tests/test_extensions.py`; `evidence/live-test.md`, «Resultados»; `evidence/security-review-contract.md` (su hallazgo de puerta se cerró en la tarea de los 11 hallazgos, T37); suite. |
| REQ-018 | La fila lleva `user`, también cada una en trabajo compartido. | pass | `tests/test_extensions.py` (`test_the_row_carries_the_user_of_the_request`, `test_calls_that_share_work_have_their_own_user_each`); suite. |
| REQ-019 | Combinación por ancestros, fallo cerrado y puerta en los clientes: comprobados en Windows, en vivo y en el CI de Linux, macOS y Windows. Sin política en uso la puerta ya no carga lo que no usa. | pass | CI del PR #814 en verde en los tres sistemas, con `test_the_gate_costs_less_than_starting_the_interpreter` (`tests/test_policy_gate.py`); medido en WSL: 0,45 arranques de Python para `Read` y 0,64 para una orden de consola (antes 0,66 y 2,04). `tests/test_extension_policy.py`, `tests/test_policy_gate_escapes.py`, `evidence/live-test.md`, `evidence/security-review-gate-3.md` y `security-review-gate-4.md`.
| REQ-020 | Repo privado creado y clonado, con tests, CI, README, wiki en dos idiomas, `SECURITY` y `.sdd/`. No consta la salida de `gh repo view`. | pass | `brief.md` (L8, «creado y privado»); Equipos: `LICENSE`, `pyproject.toml`, `docs/wiki/`, `tests/`, `.sdd/changes/team-edition-v0-1/`; su `brief.md` (L3 y L4, CI verde). |
| REQ-021 | Alta, hash en disco, tiempo constante y revocación inmediata; permisos y proxy en vivo. | pass | Equipos: `tests/test_tokens.py`, con CI verde al mezclar (`brief.md` de equipos, L3); `evidence/live-test.md` (401/200/403). |
| REQ-022 | Intención y resultado, `enforce` frente a `report`, filas editadas, borradas y reordenadas, y truncado; verificador en vivo. | pass | Equipos: `tests/test_audit.py` (`test_intent_that_cannot_be_written`, `test_result_that_cannot_be_written`); `evidence/live-test.md` (cortado, alterado, borrado). |
| REQ-023 | Combinación de ancestros, fichero roto con su línea, `check` y `export`; `join` y puerta en vivo. | pass | Equipos: `tests/test_policy.py`, `tests/test_join.py` (`test_after_join_a_block_rule_stops_the_read`); `evidence/live-test.md`. |
| REQ-024 | Usuario según el token, tope de cuerpo, CSV sin fórmulas y recogida en vivo; capturas en claro y oscuro. | pass | Equipos: `tests/test_team_dashboard.py`; `.sdd/changes/team-edition-v0-1/evidence/team-panel-light.png` y `team-panel-dark.png`; `evidence/live-test.md`. |
| REQ-025 | `deploy init` sin secretos, `docker compose config`, `caddy validate`, construcción de la imagen y `join`. No se probó un despliegue completo en un servidor. | pass | Equipos: `tests/test_deploy.py`, `tests/test_join.py`; `.sdd/changes/team-edition-v0-1/evidence/t12-fixes.md`, «Comprobado en vivo». |
| REQ-026 | Firma, gracia de 30 días, reloj atrás y sexto usuario tienen test con claves de prueba. La clave pública de producción no está en el paquete (`PUBLIC_KEYS` vacía): generarla es decisión del dueño. | skip | Equipos: `tests/test_license.py`; `src/local_delegate_team/license.py`; `docs/wiki/License.md`. Queda en la tarjeta «Generar la clave real de licencias y habilitar el cobro de la edición para equipos».
| REQ-027 | Notas de Socket de todas las dependencias del repo de equipos, con versión exacta: ninguna por debajo de 70. | pass | Equipos: `.sdd/changes/team-edition-v0-1/evidence/dependencies.md` (`cryptography` 51.0.1, `hatchling` 1.33.0, `pytest` 9.2.0, `ruff` 0.17.8, `pre-commit` 4.7.0, `pyyaml` 6.0.5) y `pyproject.toml`.
| REQ-028 | CHANGELOG 0.58.0, README es y en, wiki y página pública de la edición para equipos; documentación bilingüe OK. | pass | `CHANGELOG.md` `## [0.58.0]`; `README.md` y `README.es.md`; `docs/wiki/Team-edition.md` y `.en.md`; sesión principal, 2026-12-25. |
| REQ-029 | Versión 0.58.0 publicada de punta a punta: PR #814 mezclado con el CI en verde y sin alertas, etiqueta `v0.58.0`, PyPI, registro MCP y procedencia; entorno local actualizado y repo de equipos fijado a ella. | pass | Sesión principal, 2026-12-26: `publish.yml` en verde (`check-version`, `pypi`, `mcp-registry`, `attest`); PyPI anuncia 0.58.0; `local-delegate --version` da 0.58.0 y el daemon instalado sirve el panel nuevo (200, política de contenido estricta, sin otros hosts); Socket: `supplyChain` 73 igual que la 0.57.6 y `license` baja de 100 a 90; equipos: PR #9 mezclado con `local-delegate-mcp==0.58.0` del registro.
| REQ-030 | Tablero al día: 17 tarjetas a «Hecho» con su PR o versión, las aplazadas y descartadas anotadas, y 5 tarjetas nuevas para lo que depende del dueño. | pass | `gh project item-list 3 --owner ZahiriNatZuke` (sesión principal, 2026-12-26): ninguna tarjeta «En curso»; nuevas: prueba del puente en la Mac, puerta desde sesiones reales, clave real de licencias, cuestionario de seguridad y latencia a un VPS.
| REQ-031 | Nota de la jornada y de lo aprendido en el vault, punteros en la memoria del proyecto y en los índices globales, linter de memoria sin errores, y los SDD de este cambio y del repo de equipos con su registro de verificación completo. | pass | Vault: `projects/local-delegate/jornada-2026-12-25-arreglos-de-seguridad-de-equipos.md` y `projects/personal-dev-harness/hook-de-confianza-del-navegador-2026-12.md`; `memory-lint.mjs` sin hallazgos; equipos: `verification.md` completo (PR #9).

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

No hay `.sdd/project.json`: se listan solo las órdenes que constan como corridas.

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| Suite completa (`pytest`), Windows | Después de subir la versión | 11526 pasan, 34 saltadas (plataforma o herramienta ausente), 0 fallos; incluye 67 de navegador | Sesión principal, 2026-12-25 |
| `ruff check` | Sí | Limpio | Sesión principal, 2026-12-25 |
| `ruff format --check` | Sí | Limpio | Sesión principal, 2026-12-25 |
| Comprobación de documentación bilingüe (`scripts/check_bilingual_docs.py`) | Sí | OK | Sesión principal, 2026-12-25 |
| `bump_version.py --check` | Sí | 0.58.0 en todos los ficheros | Sesión principal, 2026-12-25 |
| Primer CI del PR #814 | Sí | Falló en Linux: coste de la puerta sin política y 19 alertas de CodeQL; en arreglo | Sesión principal, 2026-12-25 |
| `scripts/measure_hook_latency.py --probe-url …` (tres orígenes, 20 muestras) | 2026-12-23 | Los valores por defecto no cambian | `evidence/hook-latency.md` |
| `scripts/measure_read_escapes.py --days 30 --json` y `--days 90 --json` | 2026-12-24 | Ningún cliente pasa del 5 % tras corregir el medidor | `evidence/read-escapes.md` |
| Suite completa tras la cuarta revisión de la puerta, y mutantes | Antes de la versión | 11448 pasan, 36 saltadas, 0 fallos; 74 de 74 mutantes detectados | `evidence/security-review-gate-4.md`, «Resultado de los arreglos» |
| Prueba en vivo: `join`, puerta, `team policy check`, `team audit verify`, repetición con 19 negadas y 10 permitidas | 2026-12-25 | Como se esperaba; el bucle del #807 no se reprodujo en vivo | `evidence/live-test.md` |
| `docker compose config -q`, `caddy validate`, `docker build` (repo de equipos) | Sí | Correctos | Equipos: `evidence/t12-fixes.md` |

## Quality checks

- [ ] Project-native tests pass. (En Windows sí; el CI en Linux falló y está en arreglo.)
- [ ] Lint, formatting, type checking, and build checks pass where applicable. (`ruff` limpio; quedan las alertas de CodeQL del PR.)
- [ ] Secret scanning passes. (No consta un resultado.)
- [ ] No unrelated changes are present. (La rama lleva además la apertura del cambio SDD del rediseño del panel y la fusión de `main` con la web rediseñada.)

## Deviations and residual risk

- **Mediciones con perfiles limpios aplazadas** (control, regla de las tools fijas y piloto de citas; T26, T27 y T28), por orden del dueño. Antes de retomarlas hay que rediseñar el aislamiento del banco (`brief.md` L7).
- **Cambios sin commit** en la puerta, las extensiones, `doctor`, el lector de Codex y sus tests: la suite citada no los cubre. Hay que repetirla y actualizar las filas tras el CI.
- **Límites de la puerta de política** documentados y aceptados: programas con lenguaje propio, scripts que se escriben y ejecutan, `ssh`, `docker`, enlace duro, extraer un archivo en una carpeta superior a la de datos (`evidence/security-review-gate-3.md` y `-gate-4.md`).
- **Sin comprobar en vivo:** Claude Code y Codex reales llamando a la puerta, Caddy real delante del backend real, clientes en macOS y Linux, un servidor desplegado con carga (`evidence/live-test.md`, «Sin comprobar»).
- **Desajustes del plan:** la documentación y la prueba en vivo (T29, T33) figuran hechas aunque dependen de tareas aplazadas; la revisión de seguridad de equipos (T22) aún dice «sin arreglar», pero sus 11 hallazgos se arreglaron (PR #6 de equipos, `brief.md` L9); la revisión del contrato (T11) cita `security-review-extensions.md` y el fichero es `security-review-contract.md`; la licencia (T15) figura hecha con la clave pública vacía.
