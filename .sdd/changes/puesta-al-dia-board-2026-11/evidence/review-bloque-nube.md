# Revisión del bloque «nube y setup» (T45)

Juez de solo lectura (Opus/medium), 2026-11-30, lecturas por rangos, sin ejecutar tests.
**Veredicto: no conforma; un bloqueante (H1).** La custodia de `apiKeys` en servidor y cliente está bien.

## Matriz por requisito

| REQ | Estado | Base |
|---|---|---|
| REQ-029 | cumple con notas | 429 con tope y `Retry-After`, 402 sin reintento, `usage.cost`, sin `/running` ni cabecera de origen contra una API de pago, retención cero por defecto; H1 |
| REQ-030 | cumple con notas | DPAPI por `ctypes`, `secret-tool` y `security -i` por stdin; migración desde `HKCU\Environment` sin revisar a fondo |
| REQ-031 | no cumple | H1, H2, H7, H9, H12 |
| REQ-032 | cumple | panel y `local_status` según el tipo, sin peticiones para clasificar; capturas sin verificar (T29) |
| REQ-033 | cumple | plazo por origen, sonda sin proxy, test a 250 ms |
| REQ-034 | sin revisar | queda para T37 |
| REQ-035 | cumple con notas | hash obligatorio, https o loopback, reanudación, extracción contenida, DLL de CUDA; H6, H10 |
| REQ-036 | cumple con notas | clave `0600` generada en el servidor, unidad sin secreto, `--join` guarda solo tras emparejar; H3, H4, H5, H8, H11 |
| REQ-038 | con notas | ruta de macOS con tests; Llavero y `update`/`doctor` con HOME de macOS sin revisar |

## Hallazgos y destino

| Id | Severidad | Hallazgo | Destino |
|---|---|---|---|
| H1 | bloqueante | una sola entrada del almacén (`local-delegate-remote`) para todos los backends: `--provider` reutiliza sin preguntar la clave de otro host (`cli.py:127-129`) y `auth_headers` la manda a cualquier `BASE_URL`; tras `setup --join` a un servidor propio, `install --provider openrouter` manda esa clave a OpenRouter | T91: clave atada al host; con host distinto se pide otra; test de cambio de proveedor |
| H2 | importante | `doctor` mira solo su entorno; tras `install --provider` no avisa de que el contenido sale de la máquina | T91: `doctor` lee el `env` de la entrada instalada |
| H3 | importante | `setup --join` a un dominio público queda clasificado como API de pago (sin `/running`, panel de gasto, sin turno) | T91: `--join` declara `LOCAL_DELEGATE_BACKEND_KIND=llama-swap` |
| H4 | importante | `serve_models_yaml` no lleva los flags de `write_swap_config` (T90) | T91: reutilizar los mismos flags |
| H5 | importante | `tls-caddy.sh.tmpl` pisa `/etc/caddy/Caddyfile` sin copia | T91: no pisar un Caddyfile existente (copia y fichero aparte con `import`, o rechazar) |
| H6 | importante | el camino todo local no tiene el paso del token del puerto | T91 |
| H7 | importante | `vision` en `providers.py` es Gemma 4 26B, no Qwen3.6 como dice la decisión 7; Scaleway usa Gemma 4 26B en `mechanical` | T91: corregir o justificar con el catálogo |
| H8 | menor | `urllib` sigue redirecciones y reenvía `Authorization` a otro host o a `http://` (`catalog_ids`, `pair_check`) | T91: opener sin redirecciones que lleven la clave |
| H9 | menor | `--provider custom` acepta `http://` a un host público | T91: misma regla que `normalize_join_url` |
| H10 | menor | `tarfile.extractall(filter="data")` falla en Python 3.11.0–3.11.3 con `TypeError` | T91: comprobar si existe `filter` |
| H11 | menor | imagen del servidor con etiqueta móvil | T91: fijar por digest o por la etiqueta de la v255 |
| H12 | menor | `custom` siempre se marca como API de pago | T91: tipo solo para `openrouter` y `scaleway` o con flag |

## Cierre en T91 (2026-11-30, rama `wt/t91`)

| Id | Estado | Cómo y test |
|---|---|---|
| H1 | cerrado en f163fc4f → 62fb194c y 66cad91d → 08c66301 | `install --provider` y `setup --join` guardan la clave en `local-delegate-remote@<esquema://host:puerto>` (`keychain.api_key_service`); `auth_headers` y `token_source` solo leen la del host de `BASE_URL`; `--provider`/`--join` hacia otro host piden la suya y solo reutilizan la atada a ese host. Migración: la entrada vieja sin host se ata al `BASE_URL` con que la usa el MCP la primera vez, escribiendo su origen en `local-delegate-remote-host` (aviso en stderr); no se mueve, porque la wiki de la Mac la lee y la rota con `security -s local-delegate-remote`. Atada a otro host no se envía y se avisa. `--provider`/`--join` apartan la que sigue sin atar a `local-delegate-remote-unbound`, que nada lee. `tests/test_backend_key_host.py` (dos servidores en loopback, cambio de proveedor, atado, rotación a mano, retiro) |
| H2 | cerrado en 6306143e → b3c120a9 | `doctor` lee el `env` de la entrada de Claude Code (o Codex); `tests/test_install_provider.py::test_doctor_reads_the_installed_entry_after_install_provider` con HOME simulado |
| H3 | cerrado en 6306143e → b3c120a9 | `install --backend-kind {auto,llama-swap,other}`; `setup --join` pasa `llama-swap`; `test_setup_serve.py::test_join_pairs_stores_key_and_installs_without_key_in_argv`, `test_install_provider.py::test_backend_kind_llama_swap_is_written_for_a_plain_base_url` |
| H4 | cerrado en 7109d32e → ee95e443 | `_swap_models` común a `write_swap_config` y `serve_models_yaml`; `test_setup_serve.py::test_serve_models_carry_the_same_flags_as_the_local_config` |
| H5 | cerrado en 7109d32e → ee95e443 | sitio en `/etc/caddy/local-delegate.caddy` importado; el Caddyfile se copia y se repone si `caddy validate` falla; `test_caddy_never_overwrites_an_existing_caddy_config` (y probado a mano en bash con un Caddyfile previo, dos pasadas idempotentes) |
| H6 | cerrado en 6306143e → b3c120a9 | paso `token` (`install --web-token-env`) antes de `service`; `test_setup_local.py` (orden en `--dry-run` y en la cadena real simulada) |
| H7 | cerrado en 6306143e → b3c120a9 | `vision` en Qwen3.6 35B A3B: OpenRouter `GET /models` público lo lista con entrada `image`; Scaleway (`scaleway/docs-content`, `supported-models.mdx`) lista `qwen3.6-35b-a3b` como «Text, Code, Vision». Scaleway no tiene Gemma 3 4B (solo la 27B, fin de vida 2026-08-01): `mechanical` sigue en Gemma 4 26B, justificado en el comentario de `providers.py`; `test_vision_is_qwen36_in_every_provider_profile` |
| H8 | cerrado en c1db4134 → b3be553f | `providers.key_safe_opener`: sin proxy, redirección solo al mismo origen y `Authorization` no redirigible; `test_backend_key_host.py::test_catalog_redirect_to_another_origin_does_not_carry_the_key`, `…pair_check…`, `…same_origin_keeps_the_key` |
| H9 | cerrado en c1db4134 → b3be553f | `providers.resolve` rechaza `http://` fuera de loopback; `test_custom_refuses_plain_http_to_another_machine` |
| H10 | cerrado en c1db4134 → b3be553f | `tarfile.data_filter` existe desde 3.11.4; sin él se extraen los miembros validados (solo ficheros y carpetas) sin setuid; `test_setup_local.py::test_tar_extracts_on_a_python_without_the_filter_argument` |
| H11 | cerrado en 7109d32e → ee95e443 | imagen `v277-cuda-b12843@sha256:718c…a3f` (la v255 lleva llama.cpp b10991, sin los flags de b12845; consultado en ghcr.io); `test_server_image_is_pinned_by_tag_and_digest` |
| H12 | cerrado en 6306143e → b3c120a9 | `custom` sin tipo salvo `--backend-kind`; `test_custom_is_not_marked_as_a_paid_api_unless_declared` |

Ya arreglado antes de esta revisión: descargas, sonda y `pair_check` sin proxy; `LOCAL_DELEGATE_IMAGE` llega a la unidad.

## Sin revisar

REQ-034 (`service.py`); migración desde `HKCU\Environment`; capturas del panel y `cloud-prices.json`;
`setup --detect` y `hardware.py`; `install --base-url` en modo http dentro de `--join`; Llavero y
`update`/`doctor` en macOS; parte de `server.py` de T15. Lo cubre T37.
