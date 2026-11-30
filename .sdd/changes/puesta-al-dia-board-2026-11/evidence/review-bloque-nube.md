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

Ya arreglado antes de esta revisión: descargas, sonda y `pair_check` sin proxy; `LOCAL_DELEGATE_IMAGE` llega a la unidad.

## Sin revisar

REQ-034 (`service.py`); migración desde `HKCU\Environment`; capturas del panel y `cloud-prices.json`;
`setup --detect` y `hardware.py`; `install --base-url` en modo http dentro de `--join`; Llavero y
`update`/`doctor` en macOS; parte de `server.py` de T15. Lo cubre T37.
