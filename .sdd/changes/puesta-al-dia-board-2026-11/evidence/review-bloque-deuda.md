# Revisión de resultado del bloque «deuda del Backlog» (T62, REQ-078)

Revisión de solo lectura del código, 2026-11-30 21:01 (hora de Uruguay), rama `chore/puesta-al-dia-0-57-0`
en `05e183da`. Alcance: REQ-055 a REQ-079 (T49 a T61, más el posible defecto que T70 dejó anotado en
`checks.py:3102/3107`). REQ-059 y REQ-079 quedan fuera: los cierra T40.

**Llamadas `local_*`: 0.** Motivo: el encargo lo prohibió porque la GPU la ocupa el laboratorio de
modelos y cargar otro modelo podía dar OOM. Se leyó por rangos (`grep -n`, `git show`, `sed -n`,
`Read` con offset/limit).

**Lo que se corrió** (todo bajo `pesado.sh` o ligero, sin procesos abiertos al terminar):

- Los tests nuevos del bloque en una pasada: `test_no_bare_executables`, `test_path_rules_cache`,
  `test_config_warnings`, `test_caller_kind_mod`, `test_auto_test_window`, `test_measure_adoption_i18n`,
  `test_read_prefilter_heredoc`, `test_hook_telemetry_rotation`, `test_doctor_mac_audit`,
  `test_focus_heading_children`, `test_mod_record_lost` y el caso negativo de `test_fake_llamaswap`:
  **168 pasan**.
- Medida de `path_rules.check` en esta PC (300 llamadas): **0,23 ms** con caché frente a **9,4 ms** sin
  ella.
- Salida en español de `scripts/measure_adoption.py` antes (`d4943f6e~1`) y después (`d4943f6e`) de
  T60, sobre un log de ejemplo de tres filas: **idéntica** (39 líneas).
- Repros del prefiltro en Python (`prefilter_words`) y en JS (`readShellWords`, copia del mod en una
  carpeta temporal) y del `TypeError` de `checks.py:3102` (carpeta temporal, sin tocar el log real).

## Tabla REQ → veredicto → evidencia

| REQ | Tarea | Commit(s) | Veredicto | Evidencia y motivo |
|---|---|---|---|---|
| REQ-055 | T49 | b2e8afe8 | pass (con nota) | `tests/test_fake_llamaswap.py`: la descarga se espera con un tope de 30 s, la cota inferior (`t_unload >= ttl`) sigue y hay caso negativo (`test_a_check_fails_on_an_early_unload_and_on_none`, en verde). Nota: la cota superior no se mide «contra el reloj del fake», se quita y queda solo el tope de 30 s; el caso negativo prueba la función que comprueba con números, no un fake que descargue antes de tiempo. |
| REQ-056 | T49 | 55326dff (solo el plan) | **dudoso** | La única evidencia de «no reproducido» es el mensaje del commit `55326dff` («35 corridas»). El REQ pide la corrida anotada en `verification.md`, y no está; la fila de `verification.md` cita `fca45429` y `b2e8afe8`, que son de REQ-057 y REQ-055. Tampoco consta que se usara orden aleatorio. REQ-079 depende de que T49 deje esto anotado. |
| REQ-057 | T49 | fca45429 | pass (con nota) | El arreglo está en el arnés de prueba, como permite el REQ: stdin se cierra cuando llegan las respuestas 1, 2 y 3 (tope de 30 s), y el daemon de prueba se da por listo cuando contesta un `GET`. No hay test de que un `ConnectionResetError` de una petición ya contestada no pierda respuestas. Tampoco están anotadas las 20 corridas seguidas. Ver la duda D2. |
| REQ-058 | T50 | fd058dad | pass (con nota) | Cinco tests con un `pwsh` simulado: reintento de la caída al arrancar, excepción de .NET, fallo del script sin reintento, informe ya escrito y segunda caída que se informa. `LANG=C.UTF-8` solo en el proceso hijo. Falta la nota que pedía el REQ sobre cuál de las dos vías basta (se aplicaron las dos). Ver la duda D3. |
| REQ-059 | T40 | — | fuera de alcance | Lo cierra T40. |
| REQ-060 | T51 | c5a5b19c, 933e4cf3 | pass | `tests/test_no_bare_executables.py` recorre `src/` con `ast` y tiene control positivo (5 fuentes que deben fallar) y negativo; `autostart.system_exe` no busca en la carpeta actual. Hay un hueco menor en el test (duda D5), pero en el código no queda ningún programa lanzado por nombre suelto (se comprobó con `grep`). |
| REQ-061 | T52 | bd532541, 85534578, 8a136ce5 | pass (con nota) | `tests/test_path_rules_cache.py` (igualdad con y sin caché, caducidad, otro HOME, clave con `deny_paths` y `llamaswap_config`, tope de 16 entradas). La clave no lleva `log_dir`, y está bien: `_absolute_rules` no lo lee (`path_rules.py:314-334`). La medida «< 1 ms» no está anotada en `verification.md`; queda aquí: 0,23 ms frente a 9,4 ms. |
| REQ-062 | T53 | 4b4fb4c7, 9189906e | pass | `tests/test_config_warnings.py` (11 tests, en verde): aviso en `doctor` (`checks.py:_probe_config_warnings`) y en `local_status` (`server._describe_config_warnings`), y el `__main__` de `web/metrics.py` se niega a abrir fuera de loopback sin token. La fila de `verification.md` cita `test_doctor.py` y no este test. Ver la duda D4. |
| REQ-063 | T53 | 4b4fb4c7 | pass | `config.IgnoredVariable` y `_note_ignored`: no muestra el valor si el nombre lleva KEY, TOKEN o PASSWORD, y lo recorta a 40 caracteres. Todas las llamadas a `_env_int` y `_env_float` son de módulo, así que la lista no crece con el uso. |
| REQ-064 | T7 (T54 fundida) | 23c5c0b8 | pass | `tests/test_focus_heading_children.py`: 8 casos, entre ellos subtítulos hijos con texto, subtítulos sin texto, corte en el mismo nivel o en uno superior y dos casos a través de la tool. |
| REQ-065 | T55 | f9d5c7c1 | pass | El mod ya no escribe el fichero: `readRecordLost` pide la línea por `POST /api/hook/record-failure` o con `hook record-failure` (`-I`). Python añade la línea con `append_line`, respeta el tope de tamaño y guarda solo nombres cortos (`_FAILURE_NAME`). `tests/test_mod_record_lost.py::test_two_processes_writing_at_once_lose_no_line` pasa. |
| REQ-066 | T55 | f9d5c7c1 | **falla (parcial)** | Lo que pide el REQ (heredoc de `git commit` y `--body` de `gh pr create`) funciona, y el corpus no pierde nada. Pero el cambio deja de clasificar lecturas reales que antes llegaban al clasificador: es el hallazgo H2. |
| REQ-067 | T56 | c8a875ff | pass | `tests/test_caller_kind_mod.py`: log mixto con las mismas columnas y los mismos precios. `thread_of` lo usan la valoración y el recálculo; `caller_column` y `measure_plugin_adoption` pasan por `is_mod_call`. Ver la sección de efectos laterales de T56. |
| REQ-068 | T57 | 5129ba0d, 20d01dd1 | pass | `tests/test_hook_telemetry_rotation.py` (9 tests): el escritor añade a `telemetry-AAAAMM.jsonl` y comparte el nombre con los lectores. La fila de `verification.md` cita otros tests (`test_hook_step_aside.py`, `test_switch.py`). |
| REQ-069 | T57 | 5129ba0d | pass | Mismo fichero de test: un mes fuera del intervalo no se abre (se cuenta con un `_read_file_cached` simulado), un mes ilegible se salta con aviso, y lo leen `doctor` y `measure_adoption`. `measure_hook_latency.py` no lee la telemetría (solo fija la variable para el hook que lanza), así que no hace falta tocarlo. La fila de `verification.md` cita `tests/hook_telemetry_view.py`, que es un módulo de ayuda y no un test. |
| REQ-070 | T58 | 927436a9 | pass (con nota) | `tests/test_doctor_mac_audit.py` (28 tests): versiones de `mcp-remote` agrupadas y clientes de prueba aparte, sacados de `attribution.TEST_CLIENTS`. La «forma real» del test sale de `clients.record`, no de un `clients.jsonl` de la Mac pedido a Yohan como exigía el plan (la regla del #511). Ver la duda D6. |
| REQ-071 | T58 | 927436a9 | pass | Mismo fichero: el sello viejo avisa y dice el comando, `update` vuelve a sellar aunque nada cambie, y se conserva `first_at`. |
| REQ-072 | T58 | 927436a9, d71357fc | pass | Mismo fichero: avisa con el tamaño y el comando, no avisa si falta el fichero nuevo, el archivado mueve sin borrar ni sobrescribir, y se respeta el log de enfriamiento que lee P-4. |
| REQ-073 | T58 | 927436a9 | pass | Mismo fichero, con el Llavero simulado (valores distintos, solo en el servicio que no lee el daemon, copia idéntica, fuera de macOS). Los logs del LaunchAgent van a `~/Library/Logs/local-delegate` (`service.py:77,211`). |
| REQ-074 | T59 | 1d959678 | pass | `attribution.TEST_CLIENTS` incluye `probe`, `t`, `mcp-remote-fallback-test` y `local-delegate-cli` con su motivo, y `doctor` usa esa misma lista (`checks.py:803`). |
| REQ-075 | T59 | 1d959678 | **dudoso** | `cli.run` firma `doctor`, `benchmark`, `check-llamaswap` y `setup --detect` con `clients.as_client` (una variable de contexto del proceso del CLI). El test solo comprueba esa variable, no que una fila del log salga con `client: local-delegate-cli`. Ver la duda D1. |
| REQ-076 | T60 | d4943f6e, f6183926 | pass | El test comprueba claves en es y en, que no salga ninguna clave suelta y que es y en den salidas distintas. No compara con la salida anterior, como pedía el REQ, así que la comparación se hizo en esta revisión: la salida en español es idéntica antes y después de T60. |
| REQ-077 | T61 | 1aed8d0f | pass (parcial, por diseño) | `evidence/para-yohan-mac.md` existe. Incorporarlo a `para-yohan.md` le toca a T41. |
| REQ-078 | T62 | — | en curso | Esta revisión. Falta la suite completa con `-n 2`, que no se corrió aquí por la regla de no lanzar la suite completa. |
| REQ-079 | T40 | — | fuera de alcance | Lo cierra T40. Depende de REQ-056 (ver la fila de arriba). |

**Recuento** (23 REQ revisados, de REQ-055 a REQ-078 sin contar REQ-059): **19 pass** (6 de ellos con nota),
**1 falla** (REQ-066), **2 dudosos** (REQ-056 y REQ-075) y **1 en curso** (REQ-078, esta revisión).

## Hallazgos confirmados (de más a menos grave)

### H1 — `doctor` pone la comprobación de coste en «unknown» si existe el log viejo sin rotación (media)

- **Dónde**: `src/local_delegate/checks.py:3101-3102`, `_oldest_pending`.
- **Camino**: `recompute._log_files` (`recompute.py:139-144`) añade `config.USAGE_LOG` con mes `None`
  cuando el fichero existe y está en `LOG_DIR`. Sin `LOCAL_DELEGATE_LOG`, `USAGE_LOG` es
  `LOG_DIR/usage.jsonl` (`config.py:351-359`): el nombre que usaban las instalaciones de antes de la
  rotación. Con `LOCAL_DELEGATE_LOG` fijo pasa lo mismo. Entonces `None < "AAAAMM"` lanza `TypeError`,
  `run_checks` lo atrapa (`checks.py:3957-3960`) y la comprobación de coste sale como `unknown` con el
  texto de la excepción, en vez del aviso de relleno pendiente. Solo pasa si existe
  `~/.claude/projects`.
- **Repro**: carpeta temporal como `LOG_DIR`, con `usage.jsonl` y `usage-202611.jsonl`;
  `checks._oldest_pending(d, now=..., period_days=30)` da
  `TypeError '<' not supported between instances of 'NoneType' and 'str'`.
- **Origen**: código anterior al bloque (estaba ya en `0d49cbfc`, 2026-10-13); lo destapó basedpyright
  en T70.
- **Arreglo propuesto**: `if month is not None and month < first_month: continue` (el log viejo se
  lee entero), con un test que reproduzca el caso.
- **Vuelve a**: T37, como pide `pendientes-integracion.md`, o a T70 como commit de arreglo.

### H2 — El prefiltro del mod deja de clasificar lecturas con una opción delante de una ruta con espacios (media)

- **Dónde**: `src/local_delegate/resources/hooks/read_classifier.py`, `prefilter_words` (rama
  `after_flag`), y su gemelo `readShellWords` en `mod/read.js:432-464`.
- **Camino**: un argumento entre comillas que va detrás de cualquier palabra que empiece por `-` y
  lleva espacios se descarta como «valor de opción», aunque la opción no lleve valor. Resultado:
  - `cat -n "My Docs/big.md"` da `['cat']`.
  - `Get-Content -Raw "C:/My Files/big.log"` da `['Get-Content']`.
  - `tail -f "app logs/x.log"` da `['tail']`.

  Python y JS dan lo mismo (se comprobó en los dos). Sin la ruta, `readNamesProse` y
  `readNamesLargeFile` no ven el fichero y la lectura no llega al clasificador: se salta el bloqueo
  y la sugerencia de lectura. Antes del cambio se partía por espacios, `Docs/big.md` terminaba en
  `.md` y la lectura sí se clasificaba. Va contra «no se pierde ninguno» del REQ-066: el corpus no
  tiene este caso. Las rutas con espacios son comunes en Windows.
- **Gravedad**: media en la función de ahorro, nula en seguridad. El clasificador solo decide si se
  bloquea o se sugiere delegar. Las rutas protegidas las aplica el servidor (`path_rules.check` en
  las tools MCP), no este prefiltro.
- **Arreglo propuesto**: descartar el valor entrecomillado solo después de opciones de texto conocidas
  (`-m`, `--message`, `--body`, `--title`, `-b`, `-t`…), no de cualquier `-x`. Añadir al corpus
  `cat -n "a b.md"` y `Get-Content -Raw "a b.md"` en Python y en JS.
- **Vuelve a**: T55.

## Dudosos (sin camino completo comprobado)

- **D1 (REQ-075) — La firma `local-delegate-cli` puede no llegar nunca a una fila.**
  `clients.as_client` fija una variable de contexto en el proceso del CLI. Las filas del log solo las
  escribe `server._log_event` (`server.py:1686`), y no se encontró ningún camino desde `doctor`,
  `benchmark` o `setup` que llame a las tools del servidor dentro del mismo proceso. Tampoco llaman a
  `/mcp` por HTTP, y una variable de contexto no cruza a otro proceso. Si alguno de esos comandos
  delega a través del daemon, su fila no llevará la firma. Falta un test de punta a punta (un comando
  del CLI que deje una fila en un `LOCAL_DELEGATE_LOG` temporal con `client: local-delegate-cli`).
- **D2 (REQ-057) — El arnés puede estar tapando un defecto del puente.** El docstring del test
  reconoce que cerrar stdin antes de tiempo hace que el puente corte lo que aún está en vuelo tras su
  margen de EOF. Un cliente que manda peticiones y cierra stdin enseguida (`echo … | local-delegate
  bridge`) perdería respuestas con la máquina cargada. Claude Desktop mantiene stdin abierto, así
  que el riesgo real es bajo.
- **D3 (REQ-058) — En Windows, el reintento solo se activa por el texto de stderr.** El test simula
  `returncode=-1073741819`, pero en Windows `subprocess` da el código como entero sin signo
  (`3221225477`), así que `returncode < 0` nunca se cumple ahí. El trabajo afectado (`test-lang-es`)
  corre en Linux, donde sí sale negativo.
- **D4 (REQ-062) — Tres fuentes de token distintas.** El `__main__` del panel usa
  `token_source.daemon_token()`, que es el que exige `_require_web_token`, y eso está bien. Pero
  `local_status` usa `web_token()` (en Windows, primero el registro) y `doctor` usa
  `ctx.bridge_token()`. Si el registro tiene un token que el daemon en marcha no heredó, `local_status`
  y `doctor` callarían el aviso con el panel abierto. Es un caso raro y no se reprodujo.
- **D5 (REQ-060) — Hueco del test.** Una lista cuyo primer elemento es una variable con un nombre
  suelto (`CMD = "nvidia-smi"; subprocess.run([CMD, …])`) pasa el escáner
  (`test_no_bare_executables.py:90`). Hoy no hay ningún caso así en `src/` (se comprobó con `grep`).
- **D6 (REQ-070) — La forma de `clients.jsonl` no viene de la Mac.** El test usa líneas
  construidas como las escribe `clients.record`. El plan pedía la forma real de la Mac antes de darlo
  por bueno (la regla del #511), y eso no consta en `para-yohan-mac.md` ni en `verification.md`.
- **D7 (REQ-067) — Bajar de versión.** Una versión anterior a T56 que lea un log con
  `caller_kind: mod` no lo reconoce como hilo: el coste usa el hilo de respaldo y `caller_column` lo
  cuenta como `mod` por el prefijo. Solo afecta a quien baje de versión.

## Revisión adversarial de seguridad (T52 y T55)

**T52 (caché de `path_rules`): nada explotable.**

- **La caché no deja pasar nada que antes se bloqueara.** Solo guarda las formas ya resueltas de las
  rutas base. La ruta pedida se resuelve en cada llamada (`check` llama a `_forms(raw)` siempre), así
  que un enlace nuevo que apunte a una zona protegida se ve al instante.
- **La clave cubre todo lo que lee `_absolute_rules`**: `home`, `appdata`, `programdata`,
  `deny_paths` y `llamaswap_config`. `log_dir` y `allowed_dirs` no entran en las reglas cacheadas y se
  evalúan en cada llamada.
- **Lo único que se cachea es la forma real de la base.** Si una carpeta protegida (`~/.ssh`) pasa a
  ser un enlace a otro sitio durante la vida de la entrada (15 s), la ruta destino no se reconoce como
  protegida hasta que la entrada caduca. Eso exige que alguien reemplace la carpeta del usuario, y las
  reglas por nombre (`id_rsa`, `credentials`…) siguen aplicándose. Es la ventana que el REQ acepta
  («vida corta»).
- **Concurrencia en el daemon**: lo peor que puede pasar es recalcular de más. No se devuelve una
  entrada de otra clave.
- **Directorio actual**: las bases relativas dependerían de él, pero el daemon no hace `chdir`.

**T55 (endpoint `record-failure` y prefiltro): nada explotable.**

- **El endpoint nuevo pide lo mismo que `record-read`** (`_HOOK_CHECKS`: token, loopback y cliente de
  hook). Del `payload` solo toma el nombre de la decisión, filtrado con `^[a-z0-9_]{1,40}$`. Respeta el
  tope de tamaño del fichero y no lee el entorno de la petición. Quien tenga el token puede llenar el
  fichero hasta el tope, pero con el token ya tiene más que eso.
- **El mod lanza Python con `-I`**, así que no se puede plantar un módulo en la carpeta actual.
- **El prefiltro no es un control de seguridad.** Saltárselo (H2, y también un heredoc que alimenta
  `xargs cat` o `while read`) solo evita el bloqueo o la sugerencia de ahorro. El control de rutas
  protegidas está en el servidor.

## Efectos laterales de T56: ninguno confirmado

- **Todos los lectores del hilo pasan por la regla única**: la valoración (`valuation.py:58`), el
  recálculo y `cost.THREADS` usan `thread_of` o `attribution.THREADS`. Las columnas (`caller_column`,
  `_CALLER_FIELDS` del panel) y `scripts/measure_plugin_adoption.py` pasan por `is_mod_call` antes de
  mirar `caller_kind`.
- **No queda nadie comparando con el literal.** En `src/` y en `scripts/` no hay otra comparación con
  `"main"` o `"subagent"` sobre `caller_kind`. El `transcripts.py` del relleno solo escribe
  `main`/`subagent`, y solo rellena campos vacíos, así que no pisa un `mod`.
- **El JS del panel** (`LABELS.thread`, `THREAD_TXT`) recibe el hilo ya traducido por la valoración,
  que nunca da `mod`.
- **Bajar de versión** queda como la duda D7.

## Veredicto sobre `checks.py:3102` y `:3107`

- **`:3102`: confirmado** (es H1). Se dispara con un `usage.jsonl` sin rotar en `LOG_DIR` (el nombre
  por defecto de las instalaciones antiguas) o con `LOCAL_DELEGATE_LOG` fijo en la misma carpeta, más
  `~/.claude/projects` presente. Entonces sale `TypeError` y la comprobación de coste queda en
  `unknown`.
- **`:3107`: descartado.** Es un falso positivo del tipado. Solo se llega con
  `segment(...) == "pending"`, y `segment` devuelve `pending` únicamente si `_instant(ts)` no es `None`
  (`cost.py:292-294`). `_instant` es determinista, así que en `:3107` nunca es `None`. Si se quiere
  callar a basedpyright, basta con guardar el valor en una variable y comprobarlo.

## Lo que hace falta antes de cerrar el bloque

1. **H1**: arreglo de una línea en `checks.py:3102` más un test (va a T37 o T70).
2. **H2**: acotar el descarte de valores entrecomillados a las opciones de texto y ampliar el corpus
   en Python y en JS (va a T55).
3. **REQ-056**: anotar en `verification.md` la corrida de «no reproducido» (cuántas, con `-n 2` y si
   hubo orden aleatorio) y corregir los commits de su fila. Sin eso, T40 no puede pasar la tarjeta a
   «Hecho» (REQ-079).
4. **Corregir en `verification.md` los tests citados** de REQ-062, REQ-068, REQ-069, REQ-070,
   REQ-071 y REQ-073: deben apuntar al test que pide su Verify. Anotar también la medida de REQ-061 y
   la nota de qué vía basta en REQ-058.
5. **Suite completa con `-n 2`** (REQ-078), fuera de esta revisión.
