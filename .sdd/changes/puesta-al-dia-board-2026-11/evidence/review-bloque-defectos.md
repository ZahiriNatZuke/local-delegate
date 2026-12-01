# Revisión del bloque «defectos» (T44)

Juez de solo lectura (Opus/medium), 2026-11-30, unas 30 lecturas por rangos, sin ejecutar tests.
**Veredicto: conforma con notas; sin bloqueantes.** Tres importantes, del mismo tipo: un control que no
cubre el escenario que dice cubrir. T11 está en `review-bloque-texto.md`.

## Matriz por requisito

| REQ | Tarea | Estado |
|---|---|---|
| REQ-006 | T13 | con notas (H4, H5) |
| REQ-007 | T12 | cumple |
| REQ-008, REQ-009 | T13, T42 | segundo juez |
| REQ-012 | T4 | con notas (H6) |
| REQ-013 | T8 | parcial; resto al segundo juez |
| REQ-014 | T8, T10, T14 | no cumple del todo (H2, H3) |
| REQ-015 | T6 | con notas (H7) |
| REQ-016 | T10 | con notas (H1) |
| REQ-017 | T10 | cumple, con nota (H8) |
| REQ-018, REQ-020 | T2, T6 | segundo juez |
| REQ-019 | T24 | va en T24 (`install --agents`), aún abierta |
| REQ-021 | T14 | con notas (H3, H9) |

## Hallazgos y destino

| Id | Severidad | Hallazgo | Destino |
|---|---|---|---|
| H1 | importante | `is_panel_origin` acepta `localhost`/`127.0.0.1` con cualquier puerto; una página de `localhost:3000` con la cookie del panel pasa | T87: el puerto del Origin debe coincidir con el del `Host`; test 403 |
| H2 | importante | `hook_common._probe` usa `urlopen` con la clave del backend y respeta `HTTP_PROXY` | T87: `ProxyHandler({})`; el guardián cubre también `urlopen` |
| H3 | importante | `cli_tools.py` usa `create_mcp_http_client` del SDK, que puede respetar el proxy con el token del daemon | T87: comprobar y, si hace falta, cliente propio con `trust_env=False`; el guardián ve aliases |
| H4 | menor | el saneado de la causa no reconoce `"api_key": "…"` en JSON ni `?key=` | T86 (está en `server.py`) |
| H5 | menor | el saneado tapa ids de modelo largos y un `]` en la causa rompe el aviso | T86 |
| H6 | menor | `json_state.is_broken` no lo usa nadie; `cooldown._mutate` descarta el roto sin avisar | T86 (junto con I-1) |
| H7 | menor | en Windows puede quedar `<dst>.old` y la siguiente instalación falla; `skills/local-delegate.new/` visible durante la copia | T87: borrar restos con tolerancia y la carpeta temporal fuera de `skills/` |
| H8 | menor | la prueba de identidad del panel se recuerda 30 s y el nonce cae a `Math.random` sin `crypto` | T87: repetir la prueba tras un fallo de conexión; sin `crypto` no se manda el token |
| H9 | menor | la CLI de tools se bloquea con un stdin heredado que no se cierra; el docstring dice 1 y sale 2 | T87: sin `--path` y con stdin de consola o sin datos en un plazo, error claro; docstring |

## Sin revisar (segundo juez)

T2 entero; REQ-008 y REQ-009; en T4 `stop --at`, `remove`, `no_data`, `recompute-cost`, la poda y el arnés;
en T6 `first_at`, token fuera de la línea de comandos, `--agents` no UTF-8, OpenCode y el nombre de la copia
de Desktop; en T8 `checks.py` y el aviso de `http`/proxy; en T10 la banda de `record-read`, la ruta
normalizada, los 8 KB Python/JS, plazos, `./null`, el espejo de `_accounting` y el latido.

## Segundo juez (Sonnet/medium, solo lectura): lo que el primero no revisó

Sin bloqueantes. REQ-020 cumple; REQ-015, REQ-012 y REQ-008 con notas; REQ-018, REQ-016 y REQ-013 parciales.

| Id | Severidad | Hallazgo | Destino |
|---|---|---|---|
| S-7 | importante | el rol `long` se probó con prosa, no con entrada densa | hecho: `uv.lock` de 48 000 caracteres pasa en 48 s (`verification.md`) |
| S-1 | importante | `release.py` inspecciona el sdist después de construir; no se niega a construir con ficheros ignorados por git | T88: comprobación previa con `git ls-files --others --ignored --exclude-standard` sobre lo que empaqueta |
| S-2 | importante | `test-window stop --at` acepta una fecha futura y aparta el uso real posterior | T88: rechazar `--at` posterior a ahora |
| S-3 | menor | `remove` no borra una entrada mal formada; la poda de copias ordena por hora local | T88 |
| S-4 | menor | la copia de la entrada ajena de Desktop tiene nombre fijo y una segunda sustitución pisa la primera (puede llevar un token) | T88: no pisar una copia existente |
| S-5 | menor | `first_at` toma `min()` de cadenas sin validar el formato | T88: parsear y descartar lo que no es una fecha |
| S-6 | menor | el test de troceado con Inkling no comprueba que ninguna función quede partida | T88 |
| S-8 | menor | `LD_HOOK_READ_SUGGEST_KB` admite `nan`/`inf`; redondeo distinto en Python y JS | T88 |

Sin revisar por presupuesto: parte de T4 (`json_state`, arnés, `version` en eventos), T6 (`update --python`),
T10 (espejo JS de `_accounting`, latido, `readNormalize`), T8 (aviso `http`/proxy). Lo cubre T37.
