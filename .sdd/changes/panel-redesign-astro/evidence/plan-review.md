# Revisión del plan (2026-12-25)

Agente `personal-sdd-plan-reviewer`, contexto limpio, lectura estática. Veredicto: **aprobar con cambios**.
Cada punto, con lo que se decidió:

| N.º | Observación | Decisión |
| --- | --- | --- |
| 1 | `pnpm build` solo construye la web (`frontend/package.json:8`) | El script `build` construye web y panel; `pages.yml` sigue publicando solo la web (T4) |
| 2 | `bump_version.py --boundaries` no regenera capturas | T11 usa `scripts/dev/capture_dashboard.py` y comprueba los dos temas; incluye las capturas de la wiki |
| 3 | T8 dependía de T6: los dos frentes no podían ir a la vez | T8 depende solo del contrato, con ficheros de prueba; la integración es la tarea de corte T10; los textos por catálogo van dentro de T6 |
| 4 | Quitar `metrics.HTML` en T8 dejaba la suite en rojo | Conviven: el servidor sirve el panel nuevo si la salida existe; la plantilla vieja, sus tests, `extract_dashboard_js.py` y su paso de CI se retiran juntos en T10 |
| 5 | El contrato no estaba escrito; marca y aviso sin JavaScript no caben en un marcador de datos | Contrato escrito en `plan.md`. La marca y el aviso sin JavaScript se hornean al construir: la construcción lee `resources/brand/favicon.svg`, `resources/i18n/*/panel.json`, `resources/vendor/vendor.json` y `mod/common.js`, y esas entradas cuentan en el chequeo de reconstrucción |
| 6 | `default-src 'self'` bloquea estilos y recursos incrustados | Cabecera: `default-src 'self'; script-src 'self' <huellas>; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'`. Astro con `inlineStylesheets: 'never'` y Vite con `assetsInlineLimit: 0`; ningún `style=` en el marcado. Test de navegador que falla ante cualquier violación |
| 7 | Node en CI sin resolver; los tests se saltan en silencio sin Node | Job nuevo `panel` en `ci.yml` con Node 24 y pnpm, lockfile congelado: `node --test`, construcción y chequeo de reconstrucción, sin saltos. Entra en `EXPECTED_JOBS` del `ci-gate` (T9) |
| 8 | La reconstrucción puede no ser reproducible entre Windows y Linux | `.gitattributes`: `frontend/** text eol=lf` (binarios aparte) y las entradas de fuera de `frontend/` se leen normalizando finales de línea; Tailwind con fuentes explícitas; el chequeo compara también ficheros sobrantes y faltantes; se prueba en el job de Linux contra lo versionado desde Windows antes de exigirlo |
| 9 | `test_site.py:590-591` exige exactamente 3 `package.json` | Se actualiza en T4 |
| 10 | Las series por día necesitan la zona horaria | `tz_offset_min` en `/api/stats`; test de cambio de día; test de interfaz con más de 5000 eventos (T3, T6) |
| 11 | `/vendor/chart.umd.min.js` con nombre fijo y caché de un día | La ruta pasa a revalidar (`no-cache` con `ETag`); los ficheros del panel, `private, max-age` largo con huella en el nombre (T8) |
| 12 | Nada excluye la carpeta; el riesgo es que falte y la rueda salga sin panel | T9 comprueba el contenido de la rueda y del sdist (como el plugin) y que ningún fichero construido caiga en `.gitignore` |
| 13 | Verificaciones que faltaban | Añadidas a T6, T8, T9 y T10: primera pantalla sin desplazarse, un test por control y por elección recordada, contraste y foco, sin barra horizontal, movimiento reducido, sin JavaScript, sin Chart.js, API que falla, pestaña oculta, peso; la variable retirada se documenta en la wiki (T14). Firefox y Safari: no hay cómo probarlos aquí; queda dicho como «sin comprobar» |
| 14 | Requisitos ambiguos | REQ-017: «tests de API» = los que piden `/api/*`. REQ-020: huella en el nombre. Peso: los ficheros del panel sin fuentes no superan 2 × los 190 KB del HTML de hoy. REQ-007: se comprueba que no hay animaciones en bucle ni `animation-iteration-count: infinite`. REQ-003: cada condición de aparición, en positivo y en negativo. REQ-013: tipografía Jost de `packages/ui` y mono del sistema |
| 15 | El plan no decía la rama base ni la precondición | Se implementa en la rama `feat/panel-redesign`, salida de la rama de la 0.58.0, en paralelo con ella; se mezcla después de publicar la 0.58.0 y de traer `main` |
