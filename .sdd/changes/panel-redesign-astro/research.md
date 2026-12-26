# Research: Rediseño del panel del daemon sobre Astro y Tailwind

Investigación de solo lectura del 2026-12-25 (agente `personal-sdd-researcher`, rama
`chore/puesta-al-dia-2026-12`). Todo leído en el código salvo donde dice **Inferencia**. `M:` es
`src/local_delegate/web/metrics.py`.

## Current behavior

- **Una sola plantilla en una cadena de Python**, `HTML = r"""…"""` (`M:1753-4321`), con el CSS
  (`M:1780-2221`), un script de tema en `<head>` (`M:1763-1775`) y el script principal (`M:2469-4319`)
  incrustados. No hay plantillas ni estáticos propios.
- **Sustituciones.** Al importar, `__BACKEND_VIEW__` se rellena con un bloque de
  `resources/claude-plugin/local-delegate/mod/common.js` (`M:4324-4350`). En cada petición `render_index()`
  (`M:1645-1656`) pone `__WEB_FONTS__`, `__BRAND_MARK__`, `__LEGACY_VALUES__` e `__I18N__`.
- **Rutas que no son API:** `GET /` (`M:1711-1714`), `GET /favicon.svg` (`M:1586`) y
  `GET /vendor/chart.umd.min.js` (`M:1602-1619`, caché de un día). Única biblioteca vendorizada: Chart.js
  4.5.1 (`resources/vendor/`, `vendor.json`). Único recurso externo: Google Fonts (Inter y JetBrains Mono,
  `M:1626-1628`), apagable con `LOCAL_DELEGATE_WEB_FONTS=0`.
- **Montaje:** en el daemon, `Mount("/", app=metrics.app)` (`daemon.py:634`); en stdio, `run_in_thread`
  (`M:1717-1750`).
- **Sin SSE:** todo es sondeo. Los de 2 s y 5 s se pausan con la pestaña oculta; los de 15 s y 60 s no.

### API que consume el panel (todas GET y de lectura)

`from`/`to` en ISO (sin ellos, 30 días); `lang` `es|en`; `include_tests`; `project` (hash de 16 hex o `none`).

| Ruta | Claves principales | Cadencia |
| --- | --- | --- |
| `/api/events` (`M:686-713`) | `meta{chars_per_token, log_dir, count, files_read, …}`, `events[]` (máx. 5000) | 15 s si «auto» |
| `/api/stats` (`M:716-773`) | `total{}`, `tokens_context_saved/_returned/_net`, `tokens_generated_local`, `tokens_local_input`, `backend_calls`, `estimated_events`, `fallback_events`, `by_client`, `by_project`, `cost`, `images`, `backend_spend`, `quota`, `excluded_tests`, `open_test_windows` | 15 s |
| `/api/hooks` (`M:902-958`) | `enabled, total, suggested, rate, by_category, by_reason, read_total` | 15 s |
| `/api/inflight` (`M:961-998`) | `inflight[], count, last_event_ts, last_event{…}, now` | 2 s encadenado |
| `/api/backend` (`M:1001-1035`) | `available, running, models[], role_models, cause, label, detail, origin, host, backend_kind` | 2 s encadenado |
| `/api/status` (`M:1197-1260`) | `version, base_url, catalog[], fallback[], tools[], clients, log_dir` | 60 s |
| `/api/backend/stats` (`M:1119-1158`) | `stats{total_requests, gen_histogram, prompt_histogram, total_*_tokens}` | 60 s |
| `/api/system` (`M:1263-1283`) | `ram, vram, processes[], origin, host, panel_url, platform` | 5 s |

Rutas que el panel no usa y **no se pueden romper**: `/api/identity`, `/api/llamaswap/*`,
`/api/hook/{classify,classify-config,record-read,record-failure}`, `/api/turn/*`, `/daemon/status`.
`FastAPI(title=…)` no desactiva `/docs` ni `/openapi.json` (**inferencia:** existen y cargan de un CDN).

### Lógica que hoy vive en el navegador

- `acct()` es un espejo de la contabilidad de Python (`M:3794-3862`) y está probada contra ella.
- `modelState` y compañía deciden el estado de cada modelo (`M:3271-3401`); `initialView` y `visibleState`
  vienen del bloque compartido de `common.js` (`M:3267-3270`): el cliente nuevo debe tomarlos de esa fuente.
- La latencia media y las cuatro gráficas se calculan sobre `events`, **topados a 5000**, mientras los KPI
  salen de `stats` (`M:3871`, `M:2681-2683`). La API ya entrega `by_tool` y `by_model` y el panel no los usa.

### Controles

Rango (hoy, 7, 30, mes anterior, todo, personalizado; en hora local del navegador), interruptor de pruebas
(`ld-tests`), selector de proyecto, auto y recargar, idioma (`ld-lang`), tema (`ld-theme`, sigue al sistema
o a la elección), diálogos de ayuda, información y detalle de una delegación, tooltips y paginación de 10.
No hay exportaciones.

## Inventario de contenido (lo que el rediseño no puede perder)

| Sección | Dato | Ruta y clave |
| --- | --- | --- |
| Cabecera | versión | status `version` |
| Cabecera | indicador en curso / en vivo / en reposo | inflight `inflight, last_event_ts, now` |
| Cabecera | opciones de proyecto | stats `by_project[]` |
| Backend | insignia de estado y causa; local, remoto o de pago | backend `available, cause, label, detail, origin, host, backend_kind`; status `base_url` |
| Backend | filas de modelos: estado, chip, rol y respaldo | backend `models[], running[], running_ok, models_stale`; status `catalog[], fallback[]`; inflight |
| Backend (llama-swap) | peticiones, t/s p50/p95, tokens y caché | backend/stats `stats.*` |
| En curso | grupos procesando / esperando / en cola, con chips y tiempos | inflight `tool, model, state, phase, chunk(s), part(s), wait_s, elapsed_s, queue_position, backend, host, job, chars_in` |
| Última terminada | hace cuánto, ok, tool, modelo, origen, duración | inflight `last_event{…}` |
| Tools | chips y contador, resaltando las ocupadas | status `tools[]`; inflight `tool` |
| Sistema | RAM, carga de GPU, VRAM; backend remoto; procesos | system `ram, vram, processes[], origin, host, panel_url` |
| KPI | ahorro neto (bruto, devuelto, minigráfica), delegaciones, generados, coste local, latencia, errores | stats `tokens_context_*`, `total.calls/errors`, `backend_calls`, `fallback_events`, `tokens_generated_local`, `tokens_local_input`; events |
| Coste equivalente | cota baja, estimación, tabla por modelo; diálogo con supuestos | stats `cost.*` |
| Gasto del backend (solo de pago) | total, reportado, estimado, sin precio, por modelo | stats `backend_spend{…}` |
| Cuota (si calibrada) | medidor de 5 h y 7 días, motivos, deriva, reinicio | stats `quota.*` |
| Imágenes (si hay) | número, bytes, caracteres devueltos | stats `images{…}` |
| Gráficas | en el tiempo, por herramienta, por modelo, origen de la entrada | events |
| Actividad | tabla de delegaciones con chips; detalle en diálogo | events |
| Quién delegó | por cliente: delegaciones, llamadas, neto, % | stats `by_client[]` |
| Por proyecto | proyecto, delegaciones, neto, % | stats `by_project[]` |
| Hooks (si activos) | n/total/%, por categoría, motivos del hook de lectura | hooks `…` |
| Pruebas | excluidas o incluidas, ventanas abiertas | stats `excluded_tests, tests_in_range, open_test_windows` |
| Pie | carpeta de logs, eventos, ficheros, chars por token, zona horaria | events `meta.*` |

## Impact map

| Area | Current responsibility | Expected impact | Evidence |
| --- | --- | --- | --- |
| `web/metrics.py` | Plantilla, `render_index`, estáticos y API | Cambian la plantilla y el servicio de estáticos; la API no | `M:1645-1714`, `M:1753-4321` |
| `frontend/` | Web pública y tokens compartidos | App nueva del panel; los tokens necesitan tema manual, colores de estado y de series | `frontend/packages/ui/src/theme.css:33-54` |
| Textos | 475 claves `panel.*` por idioma, inyectadas en el HTML | Deben seguir llegando al cliente (inyección o ruta nueva) | `M:1631-1642`, `i18n.py:70-75` |
| Seguridad | `host_guard` por fuera, token por dentro; CSP solo en `GET /` con hash de cada script incrustado | No cambian; los ficheros nuevos deben quedar bajo la puerta y servirse desde `metrics.app` | `auth.py:446-506`, `host_guard.py:143-157`, `M:1693-1714` |
| Extensiones | `add_web_router`; una ruta del núcleo siempre gana | Los estáticos no pueden montarse en `/` | `auth.py:336-343,389-394` |
| Empaquetado | Rueda = `src/local_delegate` + `artifacts`; el sdist excluye `/frontend` | La salida construida debe acabar dentro de `src/local_delegate/` y viajar en el sdist | `pyproject.toml:91-131`, `hatch_build.py:40-51` |
| Publicación | `publish.yml` solo tiene uv y Python | Sin Node en publicación salvo que se añada | `publish.yml:66-95` |
| Tests | 21 ficheros, 439 tests; muchos extraen funciones de `metrics.HTML` y las corren con `node` | Reescritura del arnés; no perder la guardia de textos sin catálogo ni la de XSS | lista abajo |
| Scripts | `extract_dashboard_js.py` (CI), `capture_dashboard.py`, `bump_version.py:142-224` (recaptura), `check_vendor.py` | Adaptar | |
| Otros consumidores | Banda del mod (`mod/status.js:679-681`), `doctor`, CLI de llama-swap | Dependen de rutas y claves de `/api/*`: por eso no cambian | `status.js:236-251`, `checks.py:370,431` |

## Existing conventions

- Sin recursos externos en lo que se sirve (la web pública ya lo cumple; el panel hoy carga Google Fonts).
- Textos solo por catálogo (`i18n.t`), con guardia en `tests/test_no_uncatalogued_text.py`, que hoy escanea
  `metrics.py`: hay que apuntarla a las fuentes nuevas o se pierde en silencio.
- El panel es un tablero: sin prosa, la información larga en diálogos, tipografía cuidada y modo oscuro.
- pnpm endurecido, versiones exactas y nota de Socket por dependencia (`frontend/pnpm-workspace.yaml`).

## Dependencies and integrations

- Chart.js 4.5.1 vendorizado con auditoría (`vendor-audit.yml`, `scripts/check_vendor.py`).
- Node ≥ 22.23.4 y pnpm 11.17.0 para construir (`frontend/package.json`); `pages.yml` ya los monta.
- CI: `lint` tiene Node 20 sin pnpm; el job del mod tiene Node 22 y pnpm; `install-smoke` hace `uv build`
  sin Node.

## Tests a adaptar

- **Reescribir:** `test_dashboard_ui` (47, Playwright), `test_dashboard_states` (44), `test_dashboard_js`
  (33), `test_backend_view_shared` (2).
- **En parte:** `test_metrics` (103, sobre todo API), `test_dashboard_cost`, `test_panel_hooks_mod_defects`,
  `test_hooks_telemetry_api`, `test_density`, `test_backend_kind_panel`, `test_dashboard_project_filter`,
  `test_metrics_project_filter`, `test_panel_escaping`, `test_panel_xss_ui`, `test_panel_role_aliases`,
  `test_no_uncatalogued_text`, `test_smoke`, `test_site`, `test_code_role_inkling`, `test_daemon`,
  `test_ci_gate`, `test_capture`.
- **Según decisión:** `test_vendor`.
- **Verdes sin tocar (ampliar con los ficheros nuevos):** `test_web_auth`, `test_host_guard`,
  `test_panel_stdio_token_and_empty_host`, `test_extensions`.

## Risks and unknowns

Confirmado:

1. **Un mount de estáticos en `/` taparía las extensiones** (`/team/dashboard`): `_core_routes` solo
   reconoce apps con `routes`. Los estáticos van bajo un prefijo propio o como rutas explícitas.
2. Perder cobertura en silencio: el arnés de extracción de JS y la guardia de textos dependen de
   `metrics.HTML`.
3. Los tokens compartidos solo siguen `prefers-color-scheme` (sin tema manual), borran la paleta de
   Tailwind y no traen colores de error, aviso ni de series.
4. El HTML sigue necesitando inyección en servidor (idiomas, alias, marca) o una ruta que la sustituya.
5. Un bundle con nombre fijo y caché de un día quedaría viejo tras actualizar.
6. Si `acct` se traslada, debe seguir probada contra Python.

Por decidir en la especificación:

- Salida construida **versionada en el repo** (con check en CI de que coincide con la reconstrucción) o
  **generada en CI y en publicación** (Node y pnpm en `publish.yml`; un clon sin construir queda sin panel).
- Chart.js: mantener vendorizado con auditoría o como dependencia de pnpm.
- Fuentes empaquetadas y qué pasa con `LOCAL_DELEGATE_WEB_FONTS`.
- Una página o varias.
- Si las gráficas y la latencia pasan a salir de agregados del servidor en vez de eventos topados a 5000.
- Si el panel de equipos depende de algún estático del núcleo (`/vendor/chart.umd.min.js`, `/favicon.svg`).

Frontera mínima segura (**inferencia**): cambian la plantilla, `render_index` y los estáticos de
`metrics.py`, una app nueva en `frontend/apps/`, los tokens de `packages/ui`, el empaquetado, CI y
publicación, y los tests y scripts citados. No cambian las rutas ni las claves de `/api/*`, `auth.py`,
`host_guard.py`, la semántica de la CSP, `ExtensionRoutes`, el bloque compartido de `common.js` ni la URL
raíz.
