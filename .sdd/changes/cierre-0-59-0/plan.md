# Implementation plan: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Approach

La negativa vive en un solo sitio, `auth.refuses_to_listen`: se le quita la condición de la extensión y
quienes ya la consultan (daemon, web del modo stdio) heredan el cambio; se adelanta a la comprobación del
puerto y al relevo de otro daemon. La entrada de desarrollo, que no monta la puerta, se niega siempre fuera
de loopback. Los avisos de `local_status` y `doctor` pasan de «está abierto» a «no se sirve» con el token
que mira el daemon, y `doctor` gana el aviso de carpetas permitidas. La sesión principal hace T1–T4 y
T7–T9, en serie porque comparten documentos. Los textos del sitio (T5) y del panel (T6) van en dos agentes
con ficheros propios, sin commits, sin instalar paquetes ni tocar `pnpm-lock.yaml`, y con sus builds de uno
en uno; la sesión principal revisa y guarda por rutas. El issue 825 se investiga aparte, de solo lectura, y
su arreglo lo hace la sesión principal. Lo de publicación va al final y en serie.

Esta carpeta no lleva el detalle de ningún aviso privado. Antes de cada push se busca en el diff, en los
mensajes de commit y en el cuerpo del PR el identificador, el autor o la prueba de concepto de un aviso.

## Ordered tasks

- [x] T1 — Negativa sin token fuera de loopback, siempre, y antes de mirar el puerto o relevar (REQ-001, REQ-002, REQ-004)
  - Files or modules: `src/local_delegate/web/auth.py`, `daemon.py`, `web/metrics.py` (`run_in_thread`),
    `server.py` (`_describe_config_warnings`), `checks.py`, `checks_extensions.py`, `config.py` (comentarios),
    `resources/i18n/{es,en}/{cli,mcp,doctor,extensions}.json`, `tests/test_daemon.py` (invertir el caso de
    control de la línea 506 y el comentario de la 318), `tests/test_config_warnings.py`, `tests/test_extensions.py`
  - Verification: tests nuevos con mutante que restaura la condición vieja, y la reproducción en vivo con el
    daemon aislado
  - Depends on: none
- [x] T2 — La entrada de desarrollo se niega siempre fuera de loopback (REQ-003)
  - Files or modules: `src/local_delegate/web/metrics.py` (bloque `__main__`), `resources/i18n/{es,en}/panel.json`
    (solo `panel.dev.refuse_open_host`, que la sesión principal cambia antes de lanzar T6),
    `tests/test_config_warnings.py`
  - Verification: test con host abierto y token
  - Depends on: T1
- [x] T3 — Aviso de `doctor` sin carpetas permitidas y causa en `update` (REQ-005, REQ-006)
  - Files or modules: `src/local_delegate/checks.py`, `update.py`, `resources/i18n/{es,en}/{doctor,install}.json`,
    tests de `doctor` y de `update`
  - Verification: tests con los tres casos de `doctor` y el de `update`
  - Depends on: T1
- [x] T4 — Documentación del puerto (REQ-007)
  - Files or modules: `SECURITY.md`, `SECURITY.es.md`,
    `docs/wiki/{Daemon,Architecture,Configuration,Security,Integration-install,Troubleshooting}*.md`,
    tabla de variables de `README.md` y `README.es.md` (después de T5), `docs/trust/vsaq.md`
  - Verification: tests de documentación y búsqueda de «sigue permitido», «stays allowed» y `0.0.0.0`
  - Depends on: T1, T5
- [x] T5 — Eslogan y textos del sitio, imagen para compartir, README, `pyproject.toml` y fichas (REQ-008, REQ-009)
  - Files or modules: `frontend/apps/site/**`, `tests/test_site.py`, primera frase de `README.md` y
    `README.es.md`, `description` de `pyproject.toml`, fichas del plugin y del registro MCP
  - Verification: `tests/test_site.py` y capturas miradas
  - Depends on: none
- [x] T6 — Textos del panel que no atribuyen todo a Claude (REQ-010)
  - Files or modules: `src/local_delegate/resources/i18n/{es,en}/panel.json` (todo menos
    `panel.dev.refuse_open_host`), `frontend/apps/panel/**` si un texto cambia de sitio, el panel construido
    en `src/local_delegate/resources/panel/` regenerado con `scripts/build_panel.py`, tests del panel,
    `evidence/panel-texts.md`
  - Verification: test de la lista cerrada, `build_panel.py` sin diferencias pendientes y capturas en claro y en oscuro
  - Depends on: T2 (solo su cambio de la clave `panel.dev.refuse_open_host`)
- [x] T7 — Causa y arreglo del issue 825 (REQ-011)
  - Files or modules: según la causa; el troceo y el reintento de `local_summarize` en `server.py`
  - Verification: corrida en vivo antes y después y test de regresión
  - Depends on: none
- [x] T8 — Compromisos del plan ante incidentes (REQ-012)
  - Files or modules: `docs/trust/incident-response.md`, `docs/trust/vsaq.md`, `docs/trust/dpa-template.md`,
    `docs/trust/README.md`
  - Verification: tests de documentación y lectura cruzada
  - Depends on: T4
- [x] T9 — Regla de etiquetas `v*` (REQ-013)
  - Files or modules: ruleset del repositorio; `docs/trust/incident-response.md`, `docs/wiki/Repo-hardening*.md`
    (con la orden para desactivarla)
  - Verification: `gh api …/rulesets/<id>`; no se prueba con una etiqueta `v*` real porque `publish.yml` se dispararía
  - Depends on: T8
- [x] T16 — El servicio no relanza un daemon que se niega por configuración (REQ-020, REQ-001)
  - Código de salida propio (78) en `config.py` y `daemon.py`; `RestartPreventExitStatus` en la unidad;
    `KeepAlive` con `SuccessfulExit` en falso y variable del gestor en el LaunchAgent; aviso de `doctor`
    para definiciones anteriores; documentos y CHANGELOG.
  - Verify: tests del servicio, del daemon y de los avisos; prueba real en WSL con systemd de usuario.
    macOS queda para la prueba del dueño (no hay Mac en esta sesión).
- [x] T10 — Revisión final con contexto limpio y arreglo de sus hallazgos (REQ-015)
  - Files or modules: `review.md` y lo que pidan los hallazgos
  - Verification: dos jueces, seguridad y regresiones sin hallazgos bloqueantes
  - Depends on: T1, T2, T3, T4, T5, T6, T7, T8, T9
- [x] T11 — Versión 0.59.0 (REQ-016)
  - Files or modules: `scripts/bump_version.py`, `CHANGELOG.md`, `README*.md`, `docs/wiki/`
  - Verification: suite completa y `ruff` después de subir la versión
  - Depends on: T10
- [ ] T12 — Alertas en cero en el PR después del último push (REQ-014)
  - Files or modules: ninguno si están en cero
  - Verification: consulta de alertas de CodeQL y de dependencias del PR tras el último push
  - Depends on: T11
- [ ] T13 — Mezclar y dejar los tres repositorios sin nada abierto (REQ-014, REQ-017)
  - Files or modules: PR 824; issues y PR de `local-delegate`, `lookout` y `local-delegate-team`
  - Verification: CI en verde, consulta de alertas de `main` después de mezclar y consultas de `gh`; la
    respuesta a cualquier aviso privado, aprobada antes por el dueño
  - Depends on: T12
- [ ] T14 — Publicar y comprobar lo publicado (REQ-018)
  - Files or modules: `scripts/release.py`, esta PC
  - Verification: firmas de la Release y del SBOM, nota de Socket, instalación y `local_status`
  - Depends on: T13
- [ ] T15 — Avisos privados en cero (REQ-019)
  - Files or modules: avisos de seguridad en GitHub; el CHANGELOG puede citarlo después
  - Verification: `gh api …/security-advisories` en los tres repositorios
  - Depends on: T14

## Test strategy

- Unit: `refuses_to_listen` con y sin extensiones; avisos de `local_status` y de `doctor`; la lista cerrada
  de textos del panel; la causa de `update`.
- Integration: `daemon.serve` con host fuera de loopback y sin token (sale con 78 sin escuchar, también con
  `::` y con otro daemon colgado); `run_in_thread` devuelve `None`; la entrada de desarrollo sale.
- End-to-end or manual: reproducción con el daemon aislado y un backend de eco; capturas del sitio y del
  panel; corrida en vivo del issue 825; instalación de la versión publicada.
- Security and secret scanning: revisor de seguridad sobre el diff, `personal-security-check` antes de
  guardar, búsqueda previa a cada push, GitGuardian y CodeQL en el PR.

## Migration and compatibility

- Quien escucha fuera de loopback sin token: el daemon deja de arrancar y dice qué poner; `update` da la
  causa; un servicio instalado lo reintenta según su gestor y cada intento deja una línea en un log
  acotado. El CHANGELOG lo marca como cambio incompatible. No hay datos que migrar.
- Regla de etiquetas: si bloquea una publicación, se desactiva con
  `gh api -X PUT repos/ZahiriNatZuke/local-delegate/rulesets/<id> -f enforcement=disabled` y se vuelve a
  activar después.
- Vuelta atrás del código: revertir los commits de T1–T3; no dejan estado.

## Plan review

- [x] Every requirement maps to at least one task and verification step.
- [x] Risky or destructive operations have safeguards and rollback.
- [x] Dependencies and configuration changes are explicit.
- [x] The plan does not include unrelated work.

Revisión adversarial del 2026-12-26 (un revisor con contexto limpio): veredicto «revise» con tres bloqueos,
resueltos en esta versión del plan y de la especificación: la entrada de desarrollo entra como REQ-003 y T2;
esta carpeta no lleva detalle de avisos y hay búsqueda previa a cada push; y el ciclo entre publicar y
cerrar avisos se partió en T13, T14 y T15 con la excepción escrita en REQ-017. También se incorporaron el
orden de la negativa (antes del puerto y del relevo), el token con que deciden los avisos, la causa en
`update`, los ficheros que faltaban en T1 y T4, el panel construido en T6, la consulta de alertas en dos
momentos (segunda pasada: la de `main` va en T13, después de mezclar), la comprobación y la vuelta atrás de la regla de etiquetas, y la lista cerrada de REQ-010.
