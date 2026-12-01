# Revisión adversarial del plan: puesta al día del board (0.57.0)

- Gate: `plan` (spec.md, plan.md, research.md, evidence/).
- Revisor: un juez, solo lectura, sobre `main` en `14cab532` (0.56.0), el 2026-11-29.
- Veredicto propuesto: **aprobable con cambios**. Dos bloqueantes, con arreglo pequeño y sin
  rehacer el plan.
- `personal-harness sdd check puesta-al-dia-board-2026-11`: ok (estado `understanding`, `standard`).

## 1. Cobertura pedido → requisito → tarea

- **Issues abiertos**: `gh issue list --state open` da #733–#739, los mismos de la investigación.
  Todos están en un requisito.
- **PR abiertos y alertas de CodeQL**: `gh pr list` da 0 y `code-scanning/alerts?state=open` da 0,
  en `main` y en todo el repo. Cuadra con research.md. El pedido «todos los PR» y el de CodeQL no
  piden trabajo hoy. REQ-050 vigila CodeQL tras mezclar.
- **Project 3**: 59 «Por hacer» y 3 «Bloqueado», 62 en total, como dice la investigación. Revisé
  las 62 contra spec.md: cada una tiene un requisito o está en «Fuera de este PR». Las tres ya
  hechas («Guardar el proyecto…», «Las mediciones de adopción… apartan el propio repo…» y
  «Test intermitente …[role-repeated]») están en REQ-048.
- **Huecos**: no falta ningún pendiente. Hay dos promesas que pueden quedar sin cumplir (hallazgos
  I-1 e I-2).

## 2. Comprobación de causas contra el código (8 al azar)

| Causa de research | Comprobación | Veredicto |
| --- | --- | --- |
| A: el prompt de lint pide recuentos | `server.py:7679-7685` pide «la cantidad por tipo de error/regla cuando se pueda saber» | cuadra |
| A: unittest sin lector | `runner_totals.py:134-152` solo reconoce cargo, jest y pytest | cuadra |
| B: plan imposible, «1 palabra» | `sections.py:926-929`, `max(1, base + …)` y `base = 0` cuando no llega el mínimo | cuadra |
| C: `_focus_missing` solo mira lo que falta | `server.py:7841-7864` | cuadra |
| C: `grounding.check` no mira nombres propios | `grounding.py:97-113`: solo siglas, cifras y palabras extranjeras | cuadra |
| D: `cross_fill` calla con valores repetidos y no lee JSONL | `cross_fill.py:16-24` («A repeated value stays quiet») y `:224-238`: solo un objeto JSON de nivel superior, un JSONL cae al parser de etiquetas | cuadra |
| `json_state`: temporal por pid y «roto» igual a «vacío» | `json_state.py:21-28` devuelve `{}` ante `OSError`/`ValueError`; `:36` usa solo el pid | cuadra |
| «En curso» escribe sin cerrojo | `server.py:424-429`, la rama `Timeout` escribe sin cerrojo | cuadra |
| Comparación de tokens con `str` no ASCII | `web/auth.py:113` y `:160`, `secrets.compare_digest` con `str` | cuadra |
| Un 400 se reintenta sin schema sin mirar el cuerpo | `server.py:3830-3836`, solo `result.error == "http_400"` | cuadra |
| `install --agents` y un agente que no es UTF-8 | `agents.py:244-246`, solo captura `OSError` | cuadra |
| 8 KB: Python y JS no clasifican igual | `mod/read.js:1123` usa `>=`; `read_classifier.py:680` usa `>` | cuadra |
| `LOCAL_DELEGATE_LOG=""` cuenta como puesta | `config.py:230-232`, `LOG_ROTATION_ENABLED = _log_env is None` | cuadra |
| La copia de hooks borra antes de copiar | `install.py:2616-2621`, `rmtree` y luego `copytree` | cuadra |

Las líneas de la investigación se desvían como mucho de 1 a 3 líneas. No encontré ninguna causa
inventada.

## 3. Olas y ficheros: dos tareas de la misma ola en el mismo fichero

Crucé contra el código las listas de ficheros de las 20 olas. La cadena de `server.py` (T3, T5,
T7, T9, T11, T13, T15, T17 y T20) va de verdad una tarea por ola, y los catálogos `mcp.json`,
`install.json`, `doctor.json` y `cli.json` no se repiten dentro de una ola. Hay una excepción
(B-1) y varias listas incompletas (I-3, I-4, M-2).

## 4. Hallazgos

### Bloqueantes

- **B-1. T3 y T4 (ola 2) tocan los dos `server.py`.** REQ-012 obliga a T4 a separar «no se pudo
  leer» de «vacío» en `inflight.json`. Pero `inflight.json` se lee y se escribe en `server.py`
  (`server.py:397` con `_read_inflight_data = json_state.read_json`, y `server.py:401-431`). Si
  `read_json` cambia de contrato, `_inflight_mutate` tiene que cambiar también, y T3 es la dueña de
  `server.py` en esa ola. **Arreglo**: pasar la parte de `inflight.json` de REQ-012 a T11, que ya
  toca `_inflight_mutate` por el cerrojo de REQ-011, y dejar en T4 solo `json_state.py` y
  `cooldown.py`, con un contrato nuevo que no rompa a quien llama hoy (por ejemplo, una función
  aparte que avisa si el fichero está roto). La otra salida es añadir `server.py` a T4 y moverla a
  una ola sin otra tarea de `server.py`.
  - **Resolución (2026-11-29): aplicado: la parte de `inflight.json` pasó de T4 a T11; T4 deja solo `json_state.py` y `cooldown.py` con una función aparte que avisa si el fichero está roto.**
- **B-2. El turno común contradice su propia migración y amenaza la medición P-4.**
  - La sección «Migration and compatibility» dice que el turno común lleva «valores por defecto que
    no cambian el comportamiento de quien no los use».
  - La decisión 1, que es la recomendada, lo enciende por defecto (como mucho 2 adelantos seguidos).
  - Además, adelantar llamadas del modelo ya cargado cambia justo lo que mide P-4 (el enfriamiento
    entre modelos). La ventana de 90 días se corta el 2026-12-14, y con unas 115 horas de reloj la
    0.57.0 y la rama instalada en el daemon en T29 pueden llegar antes de ese corte.
  - **Arreglo**: fijar en spec.md (REQ-028) que el turno común va apagado por defecto hasta después
    del corte del 2026-12-14, o que el corte excluye las filas de la versión 0.57.0 y de la rama.
    Corregir la contradicción en un sentido u otro. Añadir a REQ-047 que el comando del corte
    filtra por versión.
  - **Resolución (2026-11-29): aplicado: decisión de Yohan del 2026-11-29, turno común ENCENDIDO por defecto con tope; REQ-028 y la migración corregidos; REQ-054 y T48 filtran el corte de P-4 por versión (< 0.57.0).**
### Importantes

- **I-1. #737 no tiene camino si se repite con Inkling.** REQ-006 solo añade la causa al aviso y
  cierra el issue «si no se repite». Si con Inkling 2 Mini sigue el 500, el issue queda abierto y
  REQ-048 (cerrar #733–#739) falla. **Arreglo**: añadir a REQ-006 una rama «si se repite»: o se
  arregla la causa del 500 (por ejemplo, el tamaño del trozo o el `ctx_size` del rol `code`) en una
  tarea con dueño, o se deja el issue abierto con evidencia y se lista en «Fuera de este PR».
  - **Resolución (2026-11-29): aplicado: REQ-006 y T13 llevan la rama «si se repite» (arreglo dentro del PR con criterio observable) y la rama de cierre con evidencia; la reprueba se hace en T42.**
- **I-2. REQ-009 no tiene dueño de código.** Si la llamada al rol long falla, hay que bajar el tope
  de `config.py` y atarlo con un test. Pero T29 solo toca `verification.md` y `evidence/`.
  **Arreglo**: decir que esa rama va a T13 (que ya toca `config.py`), o adelantar la llamada real a
  una ola temprana.
  - **Resolución (2026-11-29): aplicado: la llamada real al rol long se adelanta a T42 y la rama de arreglo (bajar el tope de `config.py` con test) es de T13 (REQ-009).**
- **I-3. REQ-014 no nombra todos los clientes HTTP hacia el backend.** La decisión 10 dice
  `trust_env=False` «en todos los clientes». REQ-014 solo nombra `server.py`, `llamaswap_api.py`,
  `probes.py` y `concurrency.py`. Quedan fuera:
  - `web/metrics.py:1081` y `:1113`, que mandan `config.backend_headers()` a `/running` y a
    `/api/metrics/stats` del backend;
  - `benchmark.py:391` y `:1340`;
  - los clientes hacia el daemon: `daemon.py:508-583`, `cli.py:1071-1146`, `autostart.py:32` y
    `desktop_bridge.py:138`.

  **Arreglo**: que REQ-014 diga «todo `httpx2.Client`/`httpx2.get|post` del paquete», con un test
  que recorra el código (estilo `test_ci_gate`) para que el siguiente cliente no se escape. Añadir
  `web/metrics.py` y `benchmark.py` a T8 (o a T11).
  - **Resolución (2026-11-29): aplicado: REQ-014 nombra todos los clientes (incluidos `web/metrics.py` :1081/:1113, `benchmark.py` :391/:1340, `daemon.py`, `cli.py`, `autostart.py`, `desktop_bridge.py`, `llamaswap_api.py` :423, `probes.py` y `server.py`) con test que recorre el código; T8 los asume salvo `server.py` (T11).**
- **I-4. A T15 le falta `web/metrics.py`.** REQ-029 pide no sondear `/running` ni mandar la clave a
  un backend que no es llama-swap, y ese sondeo también está en `web/metrics.py:1081-1082`, fuera
  de la lista de T15. No choca en la ola 8, pero la tarea quedaría a medias. **Arreglo**: añadir
  `web/metrics.py` a T15. Ojo: T17 lo toca en la ola 9, y está bien así.
  - **Resolución (2026-11-29): aplicado: `web/metrics.py` añadido a T15; no choca en su ola (9) con T44 (solo lectura) y T17 lo toca en la 10.**
- **I-5. La revisión T37 llega después de T36 (CHANGELOG y subida de versión).** Cada hallazgo
  confirmado «vuelve a su tarea» y obliga a rehacer CHANGELOG y la versión. Además, lo que T37
  arregle en `server.py` no vuelve a pasar la prueba en vivo de T29. **Arreglo**: hacer que T36
  dependa de T37, y añadir una repetición acotada de T29 (solo los casos de lo que tocó la
  revisión) antes de T38.
  - **Resolución (2026-11-29): aplicado: la revisión final es T37 y va antes de T36 (CHANGELOG y versión); T47 repite la prueba en vivo tras sus arreglos.**
- **I-6. Riesgo del PR único sin mitigación suficiente.**
  - La prueba en vivo (T29) solo llega en la ola 15. Un fallo de las capas de texto (olas 2 a 6)
    aparece tras nueve olas de cambios encima en `server.py`.
  - T37 revisa de una vez un diff de 41 tareas, cosa que no cabe bien en el contexto de dos jueces.

  **Arreglo**: un punto de control en vivo tras la ola 6, con la batería en vivo y los casos de
  #733–#739, que la sesión principal hace con `test-window`, como ya se hizo con la rama local de
  integración. Y una revisión de resultado `standard` por bloque (texto, defectos, nube, producto),
  dejando a T37 la vista global y la de seguridad.
  - **Resolución (2026-11-29): aplicado: T42 (prueba en vivo tras la ola 6) y T43 a T46 (revisión por bloque); T37 queda con la vista global y la seguridad.**
- **I-7. REQ-036 no dice dónde vive la clave de `apiKeys`.** El script de `setup --serve` y
  `setup --join` manejan una clave del backend, y el plan no dice que no quede en claro: ni en una
  unidad systemd o un `docker run -e` en el servidor, ni en la máquina cliente. **Arreglo**: que
  REQ-036 diga que en el cliente la clave va al almacén de REQ-030, y que en el servidor va en un
  fichero con permisos `0600` (o un `EnvironmentFile` de systemd) y nunca en la línea de comandos.
  Y que T23 dependa de T16.
  - **Resolución (2026-11-29): aplicado: REQ-036 y T23: clave en el almacén de T16 en el cliente, fichero 0600 o `EnvironmentFile` en el servidor; T23 depende de T16.**
- **I-8. Las decisiones «no reversibles» aún no tienen respuesta.** `decisiones.md` está entera en
  «pendientes». El usuario quiere entregar lo aprobado y que se trabaje «sin parar». Si las
  decisiones 1, 2 y 3 siguen abiertas, T25, T26 y la parte de cierre de T22 se apartan, y REQ-048
  no se cumple. **Arreglo**: dejar respondidas las 17 decisiones como parte de la aprobación de
  este gate, y que `review.md` las registre.
  - **Resolución (2026-11-29): aplicado: las 22 decisiones están decididas (opción 1) en `evidence/decisiones.md`; falta que `review.md` las registre al aprobar el gate.**
### Menores

- **M-1. La ola 20 se contradice.** Dice «en serie, sesión principal», pero T40 y T41 nombran un
  agente Haiku. Hay que unificarlo.
  - **Resolución (2026-11-29): aplicado: la ola 24 es toda de la sesión principal (T40 y T41 también).**
- **M-2. Listas de ficheros incompletas, sin choque dentro de su ola.**
  - T25 necesita `server.py` (la decisión 2 dice que el servidor mire `enabledPlugins`),
    `read_switch.py`, que ya existe, y el catálogo `cli.json`.
  - T26 necesita `config.py` para el ajuste que lo apaga.
  - T19 y T25 tocan textos de la CLI sin listar `cli.json`.
  - **Resolución (2026-11-29): aplicado: T25 con `server.py`, `read_switch.py` y `cli.json`; T26 con `config.py`; T19 con `cli.json`.**
- **M-3. `hook_common.py:1948` lee `cooldown.json` por su cuenta** (stdlib). REQ-012 no dice si
  esa lectura cambia. Hay que decidirlo en T4 o dejarlo escrito.
  - **Resolución (2026-11-29): aplicado: la lectura de `hook_common.py` queda como está (stdlib) y se anota en el commit de T4 (REQ-012).**
- **M-4. T30 depende de T29 sin necesidad.** El check bilingüe no necesita la prueba en vivo; se
  puede adelantar para acortar el camino crítico.
  - **Resolución (2026-11-29): aplicado: T30 depende de T2 y no de T29; pasó a la ola 17.**
- **M-5. `uv tool install --force .` en T29 es un comando pesado** y no lleva `pesado.sh`. Lo mismo
  pasa con `uv build --sdist` en T2.
  - **Resolución (2026-11-29): aplicado: `uv build`, `uv tool install` y `release.py` van con `pesado.sh` (T2, T29, T39, T42, T47, T31).**
- **M-6. REQ-017 se verifica con `tests/test_mod_static.py`.** Si la decisión 5 acaba en «aceptar
  el riesgo», ese test no comprueba la página de la wiki. Hace falta una verificación `review
  docs/wiki` para esa rama.
  - **Resolución (2026-11-29): no aplicado: motivo, la decisión 5 salió en la opción 1 (el mod pide prueba de identidad), así que la rama «aceptar el riesgo» y su verificación de la wiki ya no existen; `tests/test_mod_static.py` basta.**
- **M-7. El GIF de REQ-040 y `docs/launch/` no se pueden colar en el sdist ni en la rueda.** T31 lo
  comprueba para `docs/launch/`; hay que añadir `docs/assets/`.
  - **Resolución (2026-11-29): aplicado: T2, T31 y T32 comprueban que `docs/launch/` y `docs/assets/` quedan fuera del sdist y de la rueda.**
- **M-8. El check bilingüe de T30 es un job nuevo en `ci.yml`.** Hay que confirmar que no cambia
  los checks exigidos del ruleset, ni que pasa a exigido sin quererlo.
  - **Resolución (2026-11-29): aplicado: T30 compara los checks exigidos del ruleset antes y después.**
## 5. Restricciones del plan

| Restricción | Estado |
| --- | --- |
| Causa común, no parches sueltos | Se cumple: los grupos A a D son una tarea cada uno, y #734 y #737 no son de esa familia |
| Como mucho 2 agentes con código a la vez | Se cumple: olas de 2, y la 15 y la 20 las hace la sesión principal |
| Esfuerzo como mucho `medium` | Se cumple en las 41 tareas |
| Comandos pesados con `pesado.sh` | Casi: falta en `uv tool install` y `uv build` (M-5) |
| Secretos con DPAPI | Se cumple en REQ-030 (Administrador de credenciales); hueco en REQ-036 (I-7) |
| Dependencia nueva solo con Socket | Se cumple: sin dependencias nuevas (`ctypes` y `secret-tool`) |
| Nada solo-dev en el producto | Se cumple: la batería, las mediciones y el banco van a `scripts/`; REQ-045 no sale en el panel |

## 6. Evidencia que falta

- Las respuestas de `decisiones.md` (I-8).
- Tras arreglar B-2, el comando del corte P-4 filtrado por versión.

## 7. Evidencia recomendada para el gate si se aprueba

- Estos hallazgos B-1, B-2 e I-1 a I-8 resueltos en spec.md y plan.md, o con su resolución
  anotada en `review.md`.
- Las 17 decisiones respondidas.
- `personal-harness sdd check puesta-al-dia-board-2026-11` en verde tras los cambios.

## Llamadas `local_*` de esta revisión

- `local_extract(path=evidence/research-defectos.md, fields=[secciones_con_lineas])`: localizó
  las secciones por programa, sin llamar al modelo.
- Los resúmenes automáticos de los hooks sobre spec.md, research.md y la salida de `cat`: no los
  pedí yo; luego leí esos ficheros por rangos con `offset`/`limit`.
- `server.py` se leyó solo por rangos (`sed -n` y `Read` con `offset`), nunca entero.

## 8. Resolución (2026-11-29)

Cada hallazgo lleva su resolución, marcada «aplicado» o «no aplicado: motivo». Las referencias T
de las secciones 3 y 4 son de la numeración del plan antes de la revisión. Cambios de numeración: la
revisión final sigue siendo T37 y el CHANGELOG T36, pero T37 corre antes; tareas nuevas T42
(punto de control en vivo), T43 a T46 (revisión por bloque), T47 (repetición en vivo) y T48 (corte
P-4 por versión); T35 queda solo con el SDD suelto. Olas: 24. REQ: 54 (nuevo REQ-054). Estimación:
237 horas de agente, unas 132 de reloj.
