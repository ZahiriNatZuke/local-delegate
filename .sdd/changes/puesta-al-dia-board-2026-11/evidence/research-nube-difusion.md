# Investigación: nube, setup y difusión para un PR grande (0.57.0)

Hecho el 2026-11-29 22:32 (hora de Uruguay), sobre `main` en 0.56.0 (14cab532). Solo lectura.
0 llamadas `local_*`: MCP desactivado en esta sesión por el encargo.

## Hallazgos que cambian el plan

1. **Una tarjeta ya está hecha en el código**: «Las mediciones de adopción y el panel apartan el
   propio repo por defecto…». El SDD `usage-log-project-and-own-repo-exclusion` está `closed`
   (2026-11-10, PR #637): `--exclude-self` por defecto en `scripts/measure_adoption.py:18,332` y
   `scripts/measure_plugin_adoption.py:16,370`, columnas `main/subagent/mod` en
   `scripts/measure_adoption.py:60` y `scripts/measure_plugin_adoption.py:70`, y la regla única
   `attribution.caller_column`. La parte del panel se rehízo en #661 (filtro por proyecto, sin
   conmutador del propio repo, por la regla «producto para todos»). Solo queda moverla a «Hecho»
   (y de paso «Guardar el proyecto en cada fila del log», también hecha en #637,
   `attribution.py:68`, `hook_entry.py:216`).
2. **El token del puerto en Windows vive hoy en claro en `HKCU\Environment`**
   (`token_source.py:8-15,126-135`). Choca con la regla de oro de secretos cifrados con DPAPI. La
   tarjeta del token debe pasarlo al Administrador de credenciales (DPAPI de usuario) y dejar el
   registro solo como lectura de compatibilidad, con aviso de `doctor`.
3. **El token y la clave en el almacén del sistema destraban `service install` en Windows**: la wiki
   (`docs/wiki/Daemon.md:275-300`) dice que con un secreto DPAPI hace falta un lanzador de PowerShell
   que reintroduce la ventana. Si el daemon lee sus credenciales del almacén por sí mismo, la tarea
   programada puede ser `pythonw` directo, sin lanzador.
4. **429 y 402 caen hoy en el error HTTP genérico, sin reintento** (`server.py:2632-2644`); `usage`
   solo lee `prompt_tokens`/`completion_tokens` (`server.py:2571-2578`), así que `usage.cost` se
   pierde. No hay nada de `zdr`, `data_collection`, `openrouter` ni `scaleway` en `src/`.
5. **El plazo de 0,3 s del hook está en `resources/hooks/hook_common.py:706`** y sondea
   `GET {base}/models` con la clave (`hook_common.py:686-695`); con caché de 60 s. Un backend en la
   nube con TLS a 250 ms queda muy cerca del límite (TLS + DNS de un arranque en frío).
6. **No existe ningún comando `setup` ni `service`**; los nombres del servicio sí existen
   (`update.py:66-70`) y `update` ya sabe detectar y reiniciar los tres mecanismos
   (`update.py:984-1010`, `1082`).

## Tabla por tarjeta

Tamaños: S < 1 h, M medio día, L 1 día, XL más.

### Bloque A, nube y setup

| Tarjeta | Criterios de aceptación (una línea) | Qué existe ya | Tamaño | Depende de | Necesita a Yohan |
| --- | --- | --- | --- | --- | --- |
| Backend por API de pago (429/402, gasto, privacidad) | 429 con `Retry-After` se reintenta con tope; 402 da aviso claro de «sin saldo»; `usage.cost` va al log; si el backend no es llama-swap no se sondea `/running` ni se le manda la clave; `remote_panel_url` no inventa `https://openrouter.ai:9393/`; preferencias de proveedor con retención cero por defecto (`provider: {zdr, data_collection: deny, require_parameters}`) | POST y errores en `server.py:2545-2660` (sin 429/402); `usage` en `server.py:2571`; `remote_panel_url` en `config.py:199-215` (solo mira loopback); sondeo de `/running` en `concurrency.py:12,54-57` y `server.py:10814`; `backend_origin` en `config.py:180`; clasificador `failures.classify` | M (tres S y un SDD para todo el frente nube) | Nada; es la base del frente | Cuenta y saldo de OpenRouter para la prueba en vivo (sin ella, se prueba con un servidor simulado; hay `relevos/2026-10-23-investigacion-nube/probe_cloud_mock.py`). Relacionada: tarjeta «El cliente del backend usa el proxy del entorno y le pasa la clave (`trust_env`)», conviene meterla en el mismo lote porque con clave de pago el riesgo es mayor |
| `install --provider openrouter\|scaleway\|custom` | El perfil escribe URL, clave por variable de entorno (o almacén), un modelo por rol equivalente en la nube, y `doctor` avisa de que el contenido sale de la máquina y de si la retención cero está activa | `install --base-url` y `--api-key-env` en `cli.py` (bloque `install`, ~1684-1775); `models_by_role` en `config.py:371`; comprobaciones `service.role_models` y `service.credential` en `checks.py:3472,3478`; `backend.topology` en `checks.py:3510` | M | API de pago (detección «no es llama-swap» y preferencias de proveedor); token/almacén si la clave se guarda ahí | Decisión de producto: qué modelo concreto va en cada rol por proveedor (propuesta: los equivalentes de Gemma 3 4B, Gemma 4 26B, Qwen3.6 35B / Inkling si hay); Scaleway necesita cuenta para comprobar ids |
| El panel y `local_status` se adaptan al tipo de backend y muestran el gasto | Se detecta una vez si es llama-swap; si no, se ocultan VRAM, residencia y estadísticas de llama-swap; bloque «gasto del backend» junto al «valor en Claude»; tabla de precios remotos estilo `prices.json` | `local_status` en `server.py:10962` (VRAM local en `_vram_info` `server.py:10599`, mostrada siempre en ~11084-11087); origen local/remoto en `server.py:10974-10982`; contabilidad en `valuation.cost_block` (`valuation.py:155`) y `cost.merge`; `resources/data/prices.json` | M | API de pago (`usage.cost` en el log y la detección) | Ninguna decisión; capturas del panel en claro y oscuro (las hace el agente) |
| Guía en la wiki: local, API o GPU alquilada | Página nueva de `docs/wiki/` con la decisión (cuota frente a dinero, cuándo compensa cada camino, umbral 150–300× para GPU dedicada), proveedores y pago, privacidad | Nada en la wiki (no hay «openrouter» en `docs/wiki/`); el material está en `C:/Users/Yohan/.claude/relevos/2026-10-23-investigacion-nube/` (cuatro informes) | S | Mejor al final, cuando `--provider` exista, para enlazar comandos reales | Nada; repasar cifras con los precios del día |
| Medir la latencia de un backend lejano y ajustar plazos | El hook no calla con un backend sano a 250 ms; plazo medido contra 2–3 proveedores y un VPS por la tailnet; revisar conexión/lectura del cliente (RunPod corta a 100 s) | Plazo 0,3 s en `resources/hooks/hook_common.py:706`; sondeo en `hook_common.py:680-703`; cliente con conexión 10 s y lectura `HTTP_TIMEOUT` 180 s (`server.py:220-230`, `config.py:82-92`); script `scripts/measure_hook_latency.py` | S (medir primero) | API de pago (para saber a qué URL sondear) | Medición real contra proveedores necesita claves (OpenRouter, Scaleway) o un VPS; sin ellas, se deja la medición preparada y un plazo derivado del origen (local 0,3 s, remoto mayor) o preguntarle al daemon |
| `local-delegate service install\|uninstall\|status` | El CLI crea, quita y consulta la tarea programada (Windows, `pythonw`), el LaunchAgent (macOS) y la unidad `systemd --user` (Linux), con los mismos nombres que busca `update` | Nombres en `update.py:66-70`; detección `update.detect_mechanism` `update.py:984`; arranque y parada `update.py:1000-1010`, `restart_daemon` `update.py:1082`; plantillas solo en `docs/wiki/Daemon.md:259-425`; comprobación `service.daemon` en `checks.py:3469` | M | Token/almacén para el caso con secretos en Windows (si no, hace falta el lanzador PowerShell con ventana) | Prueba en la Mac (la actualiza Yohan); Linux sin máquina: tests con `runner` simulado |
| Generar y guardar el token del puerto en el almacén | `install --web-token-env` crea el token si falta (`secrets.token_urlsafe`) y lo guarda en Llavero / Administrador de credenciales / `secret-tool`; lectura en Linux y en Windows también para la clave del backend | Lectura del Llavero en `keychain.py` (solo macOS, `keychain.py:51-98`); en Windows solo `HKCU\Environment` para el token (`token_source.py:59-86,126-135`); Linux solo entorno (`token_source.py:31`); `install` solo escribe la referencia `${LOCAL_DELEGATE_WEB_TOKEN}` (`install.py:1440,1484-1492,1938-1960,3189-3202`); ningún comando genera el token | M (L si se migra el registro con aviso de `doctor`) | Nada | Decisión de producto: Windows usa el Administrador de credenciales (DPAPI de usuario, sin dependencia nueva con `ctypes` sobre `advapi32` `CredWriteW/CredReadW`) en vez de `keyring` (dependencia nueva que habría que pasar por Socket). Recomendación: `ctypes`, sin dependencia |
| Asistente `setup`, camino todo local | `setup --detect` de solo lectura (GPU, VRAM, RAM, SO, backends y puertos) con tabla de perfiles por VRAM; luego descarga fijada y verificada de llama.cpp y llama-swap, modelos, `init-llamaswap`, `service install`, token, `install`, `doctor` y una llamada real | Piezas sueltas: `init-llamaswap` (`cli.py:1482-1549`), estimación de VRAM `llamaswap_config.estimate_model_vram` (`llamaswap_config.py:299`), `nvidia-smi` en `server.py:10599` y `benchmark.py:556-567`, `doctor` por rol (`checks.py:3472`); no hay comando `setup` ni descargador | L (XL si incluye la descarga verificada de binarios y modelos en los tres SO) | `service install`, token, `doctor` por rol (ya existe) | Decisión de producto: tabla de perfiles por VRAM (qué modelos y cuantizaciones por 8/12/16/24/48 GB) y fuentes de descarga fijadas (versión de llama.cpp, hashes); probar en una máquina limpia |
| Asistente `setup`, servidor propio y nube | `setup --serve` (script Linux: Docker sobre imágenes CUDA oficiales o cloud-init, systemd, `apiKeys` de llama-swap, TLS con Caddy o Tailscale) y `setup --join` (emparejar con URL + clave, luego código); incluye «nube por API» (`--provider`) | Nada de `setup`; topología PC↔Mac documentada en `docs/wiki/Remote-backend.md` y comprobada por `backend.topology` (`checks.py:2374`) | L (XL con el emparejamiento por código) | `--provider`, token/almacén, `service install`, setup todo local (comparte armazón) | Servidor Linux con GPU o VPS para probar `--serve` (coste de alquiler); decisión: Caddy o Tailscale como camino por defecto. Sin él: script y tests de generación |

### Bloque B, difusión y producto

| Tarjeta | Criterios de aceptación (una línea) | Qué existe ya | Tamaño | Depende de | Necesita a Yohan |
| --- | --- | --- | --- | --- | --- |
| GitHub Sponsors y plan «Supporter» en Polar | Sponsors activo (0 % comisión) y un plan de 5–10 USD/mes en Polar con extras pequeños | Nada: no hay `.github/FUNDING.yml` | S en el repo | Nada | Sí, casi todo: alta en Sponsors y Polar con su cuenta, datos fiscales y de cobro (Uruguay), precio del plan. En el PR se deja `.github/FUNDING.yml` y el texto del plan |
| Lanzamiento público (Show HN, r/LocalLLaMA, awesome) | Publicado en los tres canales y medido a los 14 días (estrellas, instalaciones de PyPI) | Nada en el repo; sitio en `site/index.html` | S en el repo (borradores) + fuera | Requisitos de la tarjeta: defectos de «Base fiable» y `setup` todo local; además README en inglés, GIF y cifras medidas | Sí: publicar con sus cuentas (HN, Reddit), elegir fecha. No es parte del PR: en el PR van los borradores de los textos y la lista de listas awesome con su formato de envío |
| Marketplace de plugins de Claude Code y de Cline | Plugin listado en los marketplaces oficiales y en `cline/mcp-marketplace` (envío por issue) | `.claude-plugin/marketplace.json` en la raíz y `src/local_delegate/resources/claude-plugin/.claude-plugin/marketplace.json`; `server.json` del registro MCP (0.56.0) | S | README en inglés (lo leerán revisores en inglés) | Sí: enviar el issue a Cline y el formulario oficial con su cuenta. En el PR: revisar metadatos del plugin (descripción en inglés, icono, categorías) y dejar redactado el issue de Cline |
| Página de servicios: implantación de LLM local para equipos | Página con paquetes de 1.500–5.000 USD, alcance y contacto, sobre todo en español/LatAm | Nada; sitio estático en `site/` (es/en) | S–M | Nada técnico | Sí: precios cerrados, qué incluye cada paquete, canal de contacto (no poner su correo sin permiso), si se ofrece factura. Ojo con «Claude» en el nombre (términos de Anthropic) |
| README y página: propuesta en una frase, GIF de 30 s, cifras | Se entiende en 10 s qué hace y cuánto ahorra; GIF de 30 s; cifras de ahorro medidas; sin «Claude» en el nombre ni «saltarse límites» | README abre con una frase (`README.md:5`) y captura del panel (`docs/assets/dashboard*.png`); sitio con `.hero` (`site/index.html:266-274`) | M | Medición de control (cifras honestas «solo producto»); README bilingüe | Decisión: la frase final; el GIF se puede grabar en local (HyperFrames local o captura del panel con Playwright), pero si se usa HyperFrames con nube hay que preguntarle por coste |
| README y wiki completos en español e inglés | README y todas las páginas de `docs/wiki/` en los dos idiomas con selector arriba, regla de release que obliga a actualizar las dos y check de CI que avisa si cambia una sola | Solo español: `README.md` (530 líneas) y `docs/wiki/*.md` (15 páginas, 6.587 líneas); el producto ya es bilingüe (i18n en `resources/i18n/en/`, `memory/local-delegate.en.md`, `skills/.../SKILL.en.md`); sitio es/en; `scripts/sync_wiki.py`, `scripts/release.py` | XL (traducir ~7.100 líneas y revisar a mano; el check de CI es S) | Nada; va antes del lanzamiento y del marketplace | Decisión: qué idioma es el `README.md` principal (PyPI muestra ese); propuesta: inglés en `README.md` y `README.es.md`. Revisión final de tono |
| Medición de control con instalación limpia en proyectos ajenos | HOME simulado o usuario aparte, `install` por defecto, sin CLAUDE.md personal, ~20 tareas reales fuera de local-delegate; cifra de adopción y ahorro «solo producto» publicada con método | `simulated_home.py` (ojo `use_cli=False`, memoria `options-a-mano-use-cli.md`); `scripts/adoption_experiment.py` (banco con `claude -p`, cerrado en 2026-09 pero reutilizable); `scripts/measure_plugin_adoption.py` y `measure_adoption.py` con `--exclude-self` | L (preparar el banco M + correr y analizar) | «Marcar instrucciones ajenas» (para separar) y que el log ya lleve proyecto (hecho) | Sí: gasta cuota de su suscripción (~20 sesiones `claude -p` o una semana con perfil limpio con `CLAUDE_CONFIG_DIR`); elegir los proyectos ajenos. Sin él: dejar el banco y el script listos |
| Marcar si la sesión tenía instrucciones de delegación ajenas | Cada fila del log lleva si CLAUDE.md/AGENTS.md mencionan las `local_*` fuera del bloque gestionado y si el agente es personal con esas tools | Nada; el bloque gestionado se detecta con `install.managed_block` (`install.py:519,578`); el proyecto ya se resuelve desde `transcript_path` en `hook_entry.py:216`; los agentes los toca `agents.py` | M | Nada | Nada; cuidado de privacidad: solo un booleano, nunca texto ni rutas. Por la regla «producto para todos», no aparece en el panel: el campo va al log y lo leen los `scripts/` |
| Las mediciones y el panel apartan el propio repo… | (Ver hallazgo 1) | **Hecho**: SDD `usage-log-project-and-own-repo-exclusion` cerrado, #637 y #661 | 0 (cerrar tarjeta) | — | Nada |
| Decidir si se recorta el bloque de CLAUDE.md y de los agentes | Decisión con los datos de la medición del 2026-11-05: si las piezas del plugin hacen el trabajo, el bloque baja a dos líneas | Bloque en `resources/memory/local-delegate.md` (32 líneas) y `.en.md` (33); regla en agentes por `agents.py:90-93` | S (si se recorta) | Mejor después de la medición de control (la del 2026-11-05 fue no concluyente) | Sí: decisión de producto. Recomendación: no recortar a ciegas; medir con la instalación limpia y decidir con esa cifra |

### Bloque C, en espera (qué se puede preparar)

| Tarjeta | Qué falta | Qué se puede dejar listo sin Yohan | Necesita a Yohan |
| --- | --- | --- | --- |
| Puente de Claude Desktop en macOS | Ruta `~/Library/Application Support/Claude/`, token del Llavero, `install`/`doctor`/`update` | Ruta por SO en `desktop_config.py:69-70` (hoy solo `%APPDATA%`), lectura del token ya existe en `keychain.py`; tests con HOME simulado de macOS. Encaja con la tarjeta del token. Tamaño M | Prueba en vivo en la Mac (la actualiza él) |
| Medición P-4, corte de 90 días | Corte el 2026-12-14 con `scripts/measure_cooldown.py --since 2026-09-15T19:26:41 --until 2026-12-14T19:26:41 …` | Comprobar ya que la versión instalada escribe `cooldown-events.jsonl`; dejar el comando y la plantilla de la nota | Nada; es fecha (no entra en este PR) |
| Retirar `scripts/medir_enfriamiento.py` (Bloqueado) | Borrarlo con sus filas de `rename-exceptions.md` y dos tests de `tests/test_measure_cooldown.py` tras el corte | Nada que preparar; es un borrado de 5 min después del 14-12 | Nada |
| Nota de cadena de suministro de Socket baja (Bloqueado) | Ver la causa | Leer la página de alertas con navegador (Playwright) en vez del token | Token de Socket con `alerts:list`, o aceptar la lectura por navegador |
| Comprobar las dos skills `-chat` de Claude Desktop (Bloqueado) | Reiniciar Desktop y mirar | Nada (fuera del producto) | Sí, reiniciar Desktop en su sesión |

## Grafo de dependencias

```
API de pago (429/402, cost, no-llama-swap, ZDR) ──┬─> install --provider ──┬─> setup servidor/nube
  (+ trust_env)                                   ├─> panel/local_status   │
                                                  ├─> latencia y plazos    │
                                                  └─> guía wiki <──────────┘
token/clave en almacén ──┬─> service install ──┬─> setup todo local ──> setup servidor/nube
                         └─> puente Desktop Mac └───────────────────────┘
marcar instrucciones ajenas ──> medición de control ──> cifras README/GIF ──> lanzamiento
                                                   └──> decidir recorte del bloque
README/wiki bilingüe ──> marketplace, README/GIF, lanzamiento
setup todo local ──> lanzamiento
Sponsors/Polar, página de servicios: sueltas
```

## Propuesta de lotes (un PR, mezclados en este orden)

Con la regla de máximo 2 agentes con código a la vez; los lotes 1 y 2 pueden ir en paralelo porque
no comparten ficheros salvo `cli.py` (bloque `install`) y `CHANGELOG.md`.

1. **Lote 1, backend en la nube (M+M)**: API de pago + `trust_env` + panel/`local_status`.
   Ficheros: `server.py` (`_post_chat` 2545-2660, `local_status` 10962-11120, `_vram_info`,
   `_llamaswap_running`), `failures.py`, `config.py` (`remote_panel_url`, detección de backend),
   `concurrency.py`, `cost.py`/`valuation.py`, `resources/data/prices.json` (o un `cloud-prices.json`),
   `resources/i18n/{es,en}/*.json`, dashboard (panel), tests nuevos con servidor simulado.
2. **Lote 2, credenciales (M–L)**: token generado y guardado; lectura en Windows (Administrador de
   credenciales por `ctypes`) y Linux (`secret-tool`); migración del registro con aviso de `doctor`.
   Ficheros: `keychain.py` (pasa a ser multiplataforma), `token_source.py`, `config.py`
   (`auth_headers`, `web_auth_headers`), `install.py` (1440-1500, 1938-1960, 3189-3202), `checks.py`
   (`service.credential`), `docs/wiki/Daemon.md` (§ Autenticación del puerto).
3. **Lote 3, `--provider` y latencia (M+S)**: perfil de proveedores con modelos por rol y aviso de
   privacidad en `doctor`; plazo del hook según origen. Ficheros: `cli.py` (install), `install.py`,
   nuevo `providers.py` (tabla de perfiles), `checks.py` (comprobación de privacidad/ZDR),
   `resources/hooks/hook_common.py:680-730`, `config.py`, `scripts/measure_hook_latency.py`.
4. **Lote 4, `service` (M)**: subcomando en `cli.py`, nuevo `service.py` que reutiliza
   `update.TASK_NAME/LAUNCH_LABEL/SYSTEMD_UNIT` y `detect_mechanism`; `docs/wiki/Daemon.md`
   pasa de plantillas a mano a «usa `local-delegate service install`».
5. **Lote 5, `setup` (L+L)**: `setup --detect`, camino todo local, `--serve` y `--join`.
   Ficheros: nuevo `setup.py` (+ `hardware.py` para detectar GPU/VRAM/RAM), `cli.py`,
   `llamaswap_config.py` (perfiles por VRAM), plantillas Docker/cloud-init/systemd/Caddy en
   `resources/`, `docs/wiki/Integration-install.md`.
6. **Lote 6, medición (M)**: marca de instrucciones ajenas en el log (`hook_entry.py`,
   `attribution.py`, `server._log_event`), lectura en `scripts/measure_*_adoption.py`; banco de la
   medición de control en `scripts/` (sin empaquetar). Cerrar en el board las tarjetas ya hechas.
7. **Lote 7, documentación (XL)**: guía de la wiki nube/local/GPU, README y wiki bilingües con
   selector y check de CI (`scripts/ci_gate.py` o uno nuevo, `scripts/release.py`), README con la
   frase nueva, `.github/FUNDING.yml`, metadatos del marketplace, página de servicios en `site/`,
   borradores del lanzamiento (fuera del paquete). Va al final porque documenta los comandos nuevos.

Cada lote toca `CHANGELOG.md`, README y `docs/wiki/` (regla de las tres superficies): mejor
escribir el CHANGELOG una vez al final del PR para evitar conflictos en serie.

## Lista «necesita a Yohan»

- **Cuentas y dinero**: clave y saldo de OpenRouter (y Scaleway si entra) para la prueba en vivo y
  la medición de latencia; VPS o GPU alquilada para probar `setup --serve` (tiene coste).
- **Decisiones de producto**: modelos por rol en cada proveedor; tabla de perfiles por VRAM;
  Administrador de credenciales por `ctypes` frente a `keyring`; Caddy o Tailscale por defecto;
  idioma del `README.md` principal; frase de la propuesta; recortar o no el bloque de CLAUDE.md;
  precios y paquetes de la página de servicios; precio del plan de Polar.
- **Publicar fuera con su cuenta**: alta en GitHub Sponsors y Polar; envío a Cline y al marketplace
  oficial; Show HN, r/LocalLLaMA y PR a listas awesome; fecha del lanzamiento.
- **Cuota**: la medición de control gasta sesiones de su suscripción.
- **Pruebas en su Mac**: `service install` (LaunchAgent) y el puente de Desktop en macOS.
- **Socket**: token con `alerts:list` o permiso para leer la página con navegador.

## Riesgos del PR único

- Tamaño: suma de L/XL; con el bilingüe es varios días. Conviene que el PR se arme por lotes en una
  rama de integración con commits por lote, para poder revisar y revertir por partes.
- El lanzamiento, el marketplace, Sponsors y Polar no se «hacen» en un PR: el PR deja lo del repo y
  los borradores; la publicación queda para Yohan.
- La regla «producto para todos»: la marca de instrucciones ajenas y la medición de control no
  deben salir en el panel ni en `local_status`; solo log + `scripts/`.

No quedó ningún proceso, shell ni espera abierta: solo lecturas con `grep`, `sed`, `jq` y `git log`.
