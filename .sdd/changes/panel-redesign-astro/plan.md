# Implementation plan: Rediseño del panel del daemon sobre Astro y Tailwind

## Approach

El panel pasa a ser `frontend/apps/panel`, una app de Astro que produce **una página estática** más sus
ficheros (CSS, módulos de script, tipografía). No hay servidor de Node: el daemon de Python sigue sirviendo
todo.

- **Salida construida, versionada.** `pnpm build` deja el panel en `src/local_delegate/resources/panel/`
  (dentro del paquete, así entra en la rueda y en el sdist sin tocar el empaquetado más que para dejar de
  excluirla). Un chequeo de CI reconstruye y compara. La carpeta lleva `-text` en `.gitattributes` para que
  git no le cambie los finales de línea, y los nombres de fichero llevan la huella de su contenido.
- **Servicio.** `metrics.py` deja de tener la plantilla en una cadena: `render_index()` lee el
  `index.html` construido y sustituye un único marcador por los datos que hoy inyecta (catálogo de textos
  de los dos idiomas, alias antiguos y marca). Los ficheros se sirven con **rutas explícitas bajo
  `/panel/`** (no un mount en `/`, que taparía las extensiones), con caché larga porque el nombre cambia
  con el contenido; la página, sin caché. La política de contenido se calcula sobre el HTML servido, como
  hoy, y gana `default-src 'self'`.
- **Capa de cliente.** `src/api/`: un módulo por recurso (`stats`, `events`, `hooks`, `inflight`,
  `backend`, `status`, `system`), con los tipos de la respuesta, y un planificador de sondeo único que
  conoce la cadencia de cada uno, pausa con la pestaña oculta y nunca acumula peticiones.
- **Lógica.** `src/lib/`: contabilidad (`acct`), estados de backend y de modelo, rangos de fechas y
  formatos, como módulos de TypeScript con tests de `node --test` (Node 24 ejecuta TypeScript sin paso
  previo; no se añade ninguna dependencia de test). Los estados de backend salen del bloque compartido de
  `mod/common.js`, importado, no copiado.
- **Interfaz sin biblioteca de componentes.** Componentes de Astro para la estructura y módulos pequeños
  que pintan cada sección sobre el DOM. Las únicas dependencias siguen siendo Astro y Tailwind; Chart.js
  sigue vendorizado y se carga desde `/vendor/chart.umd.min.js`.
- **Agregados para las gráficas.** `/api/stats` gana un bloque `series` (por día, por herramienta, por
  modelo, por origen de la entrada, y latencia media) calculado en el servidor para el rango pedido. No se
  quita ninguna clave.
- **Diseño primero.** La dirección se fija con Impeccable antes de construir, sobre los tokens de
  `packages/ui`, que ganan tema manual (`data-theme`) y colores de estado y de series sin cambiar la web.

Orden: dirección y tokens, agregados del servidor, capa de cliente y lógica con sus tests, interfaz,
servicio y empaquetado, reescritura de los tests de navegador, capturas y documentación, revisión final.

## Contract between the front and the server

Fijado el 2026-12-25 para que los dos frentes trabajen a la vez:

- **Salida construida:** `src/local_delegate/resources/panel/index.html` y el resto de ficheros bajo
  `src/local_delegate/resources/panel/panel/`, con la huella del contenido en el nombre. En el navegador:
  página en `/`, ficheros en `/panel/<nombre>`. Versionada, con `-text` en `.gitattributes`.
- **Datos de arranque:** el `index.html` lleva una vez `<script type="application/json" id="ld-boot">__LD_BOOT__</script>`;
  el servidor sustituye `__LD_BOOT__` por `{"i18n": {"es": {…}, "en": {…}}, "legacy_values": {…}}`.
- **Política de contenido:** sin `eval`, sin manejadores en atributos, sin `unsafe-inline`; como mucho un
  script incrustado corto y estable para el tema, al que el servidor le calcula la huella.
- **Chart.js** desde `/vendor/chart.umd.min.js` y el favicon desde `/favicon.svg`, como hoy.
- **API nueva:** `/api/stats` acepta `tz_offset_min` (minutos al este de UTC) y devuelve además
  `series: {by_day: [{day, net, calls}], by_tool: [{tool, net, calls}], by_model: [{model, calls}],
  by_source: [{source, calls}], latency_avg_ms}`; la suma de `by_day.net` es `tokens_context_net` y la de
  `by_day.calls` es `total.calls`.
- **Convivencia:** el panel viejo (`metrics.HTML`) y sus tests siguen hasta la tarea T10; el servidor sirve
  el nuevo cuando la salida construida existe.
- **Reparto:** front = `frontend/**`, `resources/panel/**`, `resources/i18n/*/panel.json` (solo añadir),
  `tests/test_panel_frontend.py`; servidor = `src/local_delegate/**/*.py`, `pyproject.toml`, `.github/**`,
  `scripts/*.py` y los demás tests.

## Ordered tasks

<!-- One checklist item per task: "- [ ] T<n> — title (REQ-NNN, ...)". Close it with [x]; drop it with
"- [-] T<n> ... dropped: <reason>". Every requirement needs at least one task that is not dropped. -->

- [x] T1 — Dirección de diseño con Impeccable: a quién le habla, orden de la información, tokens, estados y movimiento (REQ-001, REQ-002, REQ-005, REQ-007)
  - Files or modules: `evidence/ui/design-notes.md`, `evidence/ui/PRODUCT.md`
  - Verification: review del responsable antes de construir; el orden «ahora, ahorro, detalle» y los estados de cada sección están escritos
  - Depends on: none
  - Done: `e99f451d`, `evidence/ui/design-notes.md`
- [x] T2 — Tokens compartidos: tema manual y colores de estado y de series, sin cambiar la web pública (REQ-008)
  - Files or modules: `frontend/packages/ui/src/theme.css`, `tests/test_site.py`
  - Verification: test de que los colores de la web construida no cambian; `pnpm build` de la web
  - Depends on: T1
  - Done: `65f17593`, `341efaf0`; sin test automático de colores de la web
- [x] T3 — Agregados del servidor para las gráficas y la latencia (REQ-011, REQ-017)
  - Files or modules: `src/local_delegate/web/metrics.py`, `tests/test_metrics.py`
  - Verification: test con más de 5000 eventos (la suma de cada serie coincide con los totales); los tests de API existentes pasan sin tocar aserciones
  - Depends on: none
  - Done: `278a234a`
- [x] T4 — App del panel y capa de cliente tipada con planificador de sondeo (REQ-008, REQ-009)
  - Files or modules: `frontend/apps/panel/` (`package.json`, `astro.config.mjs`, `src/api/*`), `frontend/pnpm-lock.yaml`
  - Verification: tests de `node --test` del planificador (cadencias, pausa con pestaña oculta, sin acumulación); test de que no hay `fetch(` fuera de `src/api/`
  - Depends on: T2
  - Done: `341efaf0`
- [x] T5 — Lógica en módulos: contabilidad, estados, rangos y formatos (REQ-010)
  - Files or modules: `frontend/apps/panel/src/lib/*`, `tests/test_density.py`, `tests/test_panel_hooks_mod_defects.py`, `tests/test_dashboard_states.py`, `tests/test_dashboard_js.py`
  - Verification: `acct` contra la contabilidad de Python; estados de backend desde `mod/common.js`; cada test de lógica de hoy tiene su equivalente
  - Depends on: T4
  - Done: `070267c6`
- [x] T6 — Interfaz: estructura de la página y secciones con todo el inventario y todos los controles (REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007)
  - Files or modules: `frontend/apps/panel/src/pages/index.astro`, `src/components/*`, `src/sections/*`, `src/styles/*`
  - Verification: un test de navegador por sección con API simulada; capturas a 1440, 1024 y 390 px en claro y oscuro, miradas una a una
  - Depends on: T1, T3, T5
  - Done: `d8938de3`, `2a763ea8`, `evidence/ui/finish-review.md`
- [x] T7 — Textos por catálogo en el panel nuevo y guardia de textos sobre sus fuentes (REQ-021)
  - Files or modules: `src/local_delegate/resources/i18n/{es,en}/panel.json`, `tests/test_no_uncatalogued_text.py`, `frontend/apps/panel/src/lib/i18n.ts`
  - Verification: la guardia falla con un texto literal en un componente (control positivo) y pasa sin él; mismas claves en los dos idiomas
  - Depends on: T6
  - Done: `070267c6`, `0ab4e062`
- [x] T8 — Servicio desde el daemon: página, ficheros bajo `/panel/`, caché, política de contenido, tipografía empaquetada y `LOCAL_DELEGATE_WEB_FONTS` retirada (REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-020)
  - Files or modules: `src/local_delegate/web/metrics.py`, `src/local_delegate/config.py`, `src/local_delegate/deprecations.py`, `tests/test_web_auth.py`, `tests/test_host_guard.py`, `tests/test_panel_stdio_token_and_empty_host.py`, `tests/test_extensions.py`, `tests/test_panel_escaping.py`, `tests/test_panel_xss_ui.py`, `tests/test_vendor.py`
  - Verification: 401 sin credencial en la página y en cada fichero; la ruta de una extensión de prueba responde; ninguna petición sale del origen; cabecera completa de `evidence/plan-review.md`; `scripts/check_vendor.py`; sin salida construida, la raíz responde con un mensaje claro
  - Depends on: none (programa contra el contrato, con ficheros de prueba)
  - Done: `278a234a`
- [x] T9 — Salida construida versionada, en la rueda y el sdist, con chequeo de CI de que coincide con la reconstrucción (REQ-018, REQ-019)
  - Files or modules: `src/local_delegate/resources/panel/`, `.gitattributes`, `pyproject.toml`, `scripts/build_panel.py`, `.github/workflows/ci.yml`, `.github/workflows/publish.yml`, `tests/test_ci_gate.py`
  - Verification: `uv build` y abrir el panel desde la rueda en un entorno limpio sin Node; el chequeo falla si se toca un fichero construido a mano (control positivo)
  - Depends on: T8
- [x] T10 — Corte: integración de front y servidor, retirada de la plantilla vieja con sus tests y su paso de CI, reescritura de los tests de navegador y tabla antes/después (REQ-003, REQ-004, REQ-022)
  - Files or modules: `tests/test_dashboard_ui.py`, `tests/test_dashboard_project_filter.py`, `tests/test_backend_view_shared.py`, `tests/test_hooks_telemetry_api.py`, `tests/test_dashboard_cost.py`, `tests/test_backend_kind_panel.py`, `tests/test_smoke.py`, `tests/test_site.py`, `evidence/tests-map.md`
  - Verification: `evidence/tests-map.md` con cada test de hoy y su equivalente o el motivo de retirarlo; suite completa en verde
  - Depends on: T6, T8
  - Done: `c39e598b`, `evidence/tests-map.md`, `evidence/cut-over.md`
- [x] T11 — Scripts y capturas: captura del panel, recaptura en cada versión, extracción de JS retirada del CI (REQ-023)
  - Files or modules: `scripts/dev/capture_dashboard.py`, `scripts/bump_version.py`, `scripts/extract_dashboard_js.py`, `scripts/check_local.py`, `docs/assets/dashboard*.png`, `tests/test_capture.py`
  - Verification: `uv run python scripts/bump_version.py --boundaries` regenera las capturas; test de la captura
  - Depends on: T9
  - Done: `9204621c`, `bde0be30`
- [x] T12 — Dependencias: versiones exactas y nota de Socket de lo que se añada (REQ-024)
  - Files or modules: `frontend/apps/panel/package.json`, `evidence/dependencies.md`
  - Verification: test de versiones exactas del frontend; notas de Socket anotadas
  - Depends on: T4
  - Done: `10099958`, `evidence/dependencies.md`
- [x] T13 — Revisión final de diseño independiente sobre capturas y sus arreglos (REQ-025)
  - Files or modules: `evidence/ui/finish-review.md`, lo que toquen los arreglos
  - Verification: informe del revisor; capturas posteriores al último cambio
  - Depends on: T10, T11
  - Done: `cec9b4f7`, `2a763ea8`, `evidence/ui/finish-review.md`
- [x] T14 — Versión: CHANGELOG, README, wiki, PR, CI y publicación (REQ-026)
  - Files or modules: `CHANGELOG.md`, `README.md`, `README.es.md`, `docs/wiki/Daemon.md`, `docs/wiki/Savings-and-metrics.md` y sus `.en.md`, `pyproject.toml`
  - Verification: `gh pr checks`; `local-delegate --version`; panel abierto desde la versión instalada
  - Depends on: T13

## Test strategy

- Unit: lógica del panel con `node --test` (contabilidad, estados, rangos, formatos, planificador);
  agregados del servidor con pytest.
- Integration: rutas del daemon (página, ficheros, cabeceras, 401, extensión de prueba) con el cliente de
  pruebas de FastAPI; la rueda construida contiene el panel.
- End-to-end or manual: Playwright contra el daemon con API simulada, por sección y por control, en claro
  y oscuro, a tres anchos; capturas miradas una a una; panel abierto desde la versión instalada.
- Security and secret scanning: tests de XSS y escapado contra el panel nuevo; ninguna petición fuera del
  origen; `gitleaks` y Socket del PR.

## Migration and compatibility

- La URL del panel y todas las rutas de `/api/*` siguen igual; `series` se añade a `/api/stats`.
- `GET /vendor/chart.umd.min.js` y `GET /favicon.svg` se mantienen.
- `LOCAL_DELEGATE_WEB_FONTS` deja de tener efecto; `doctor` la anuncia como nombre retirado.
- Las elecciones guardadas en el navegador (`ld-theme`, `ld-lang`, `ld-tests`) se leen igual.
- Si el panel construido falta (un clon a medio hacer), la raíz responde con un mensaje claro en vez de un
  error interno.
- Vuelta atrás: revertir el PR; la plantilla anterior vive en la historia de git.

## Plan review

Revisado con contexto limpio el 2026-12-25: aprobar con cambios. Los 15 cambios y su decisión están en
`evidence/plan-review.md` y mandan sobre el texto de las tareas donde difieran (dependencias de T8, tarea de
corte T10, job `panel` de CI, cabecera de la política de contenido, entradas de la construcción).

- [x] Every requirement maps to at least one task and verification step.
- [x] Risky or destructive operations have safeguards and rollback.
- [x] Dependencies and configuration changes are explicit.
- [x] The plan does not include unrelated work.
