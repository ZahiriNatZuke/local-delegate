# Revisión adversarial 2 del plan ampliado (REQ-055 a REQ-101, 34 olas, T82)

- Puerta: `plan` (ampliación con la deuda y las funciones del Backlog).
- Fecha: 2026-11-30 00:18 (hora de Uruguay).
- Revisor: Opus/medium, solo lectura; los cambios sin commitear de T3, T6 y T8 no se miraron.
- Insumos: `plan.md` (681 líneas en el commit 20cc6955, que añadió T83 mientras se revisaba), `spec.md`,
  `evidence/backlog-deuda.md`, `evidence/backlog-funciones.md`, `scripts/ci_gate.py`,
  `tests/test_ci_gate.py`, `.github/workflows/`, `src/local_delegate/install.py`, `turn.py`.
- Veredicto propuesto: **cambios pedidos**. Un bloqueante (el job de tipos de T70 rompe la suite y
  el `ci-gate`) y cuatro importantes; el resto del plan (olas, dependencias, cobertura) aguanta.

## Hallazgos

| # | Gravedad | Dónde | Qué pasa (comprobado) | Cambio concreto que lo arregla |
| --- | --- | --- | --- | --- |
| 1 | Bloqueante | T70 (`plan.md:558-564`), REQ-092 (`spec.md:475-480`) | El job nuevo va en `ci.yml`. `tests/test_ci_gate.py:394-402` exige que los jobs de `ci.yml` sean **exactamente** `ci_gate.EXPECTED_JOBS` (por conjuntos iguales, sin lista de exclusión): añadir el job sin tocar `EXPECTED_JOBS` pone la suite en rojo, y añadirlo lo convierte en bloqueante a través de `ci-gate`, que es justo lo que Yohan no quiere. «Fuera de `needs` de `ci-gate`» no describe nada: el gate no usa `needs`, pregunta por la API por una tupla explícita (`scripts/ci_gate.py:17-19`, `:93-101`). Además, un job con `continue-on-error` que falla sale en rojo en `gh pr checks`, y T38 exige `gh pr checks` sin rojos (regla «CI nunca en rojo»). | Sacar el job a un workflow propio, `.github/workflows/typecheck.yml` (`on: pull_request`, `permissions: contents: read`, `uvx basedpyright@1.40.2` fijado), que ni `ci-gate` ni `test_ci_gate.py` miran y que no entra en el ruleset. Que el paso **no falle**: escribe el recuento en `$GITHUB_STEP_SUMMARY` y compara con la línea base de `evidence/typecheck-once.md`, saliendo con 0 (informa, no bloquea, nunca rojo). En T70: `Files` cambia `ci.yml` por `typecheck.yml` y añade «`scripts/ci_gate.py` y `tests/test_ci_gate.py` intactos» a la verificación, como ya hace T50 (`plan.md:435`). En REQ-092: «un workflow aparte» en vez de «un job nuevo de `ci.yml`» (la intención de la decisión 26 se mantiene). |
| 2 | Importante | T83 (`plan.md:635-640`) y tabla de olas (`plan.md:79-114`) | T83 (#743, `cli.py`) no está en ninguna ola. | Meterla en la ola 8 (T13, T27: ninguna toca `cli.py`) o en la 9 (T15, T44), como tarea de código; depende de T8 (ola 3), así que cualquiera de las dos vale. Añadirla a las dependencias de T37 y de T70. |
| 3 | Importante | Restricción 1 (`plan.md:35-38`) frente a T54 (`plan.md:457-462`) | T54 es un parche suelto del aviso de foco de `local_summarize` (`_without_bare_headings`), de la misma familia que el grupo C (T7: «foco que el texto no trata»). La restricción dice que un fallo de esa familia es evidencia para su grupo, no una tarea aparte. | Fundir REQ-064 en T7 (mismo fichero, misma función de foco; T7 aún no empezó) y borrar T54 de la ola 24; si T7 ya hubiera cerrado, que T54 diga explícitamente que extiende la capa de T7 y la revise T43, no T62. |
| 4 | Importante | T67 (`plan.md:537-543`) | Añade tools nuevas (`local_job*`), pero su lista de ficheros solo tiene `mcp.json`. El nombre de cada tool aparece hoy también en `resources/i18n/{es,en}/tools.json`, `panel.json`, `doctor.json`, `skills/local-delegation/SKILL.md` y `SKILL.en.md`, `mod/read.js`, `mod/i18n/{es,en}.json` y `register.js` (comprobado buscando dónde aparece hoy el nombre `local_describe_image`); `tests/test_smoke.py` ata la tabla de `SKILL.md` a `list_tools()`. Con la lista actual el agente se sale de su propiedad o deja la suite en rojo. | Completar `Files` de T67 con esas superficies; en la ola 17 no chocan con T64 ni T72, pero sí con el mod si alguna tarea del mod cae en la misma ola en una replanificación: anotarlo en la columna de choques. |
| 5 | Importante | `evidence/backlog-funciones.md:13-30` y `evidence/backlog-deuda.md:16-34` | Los ids de tarea de los borradores no son los del plan: en funciones van de T65 a T79 y el plan usa T63 a T77 (p. ej. «Comprobador de tipos» es T72 en el borrador y T70 en el plan); en deuda, las tres tarjetas ya arregladas apuntan a T62 y el plan las cierra en T40. Como se delega por referencia a ids, un agente que lea el borrador trabaja la tarea equivocada. | Añadir al principio de cada borrador una línea «superado por `plan.md`; ids del plan: …» con la tabla de equivalencias, o renumerar las columnas «Tarea». |
| 6 | Menor | Ola 7 (`plan.md:87`) | T43 depende de T42 y van en la misma ola. | Pasar T43 a la ola 8 (es de solo lectura, no cuenta para el tope) o escribir «T43 tras T42» en la fila. |
| 7 | Menor | Approach (`plan.md:14-17`) frente a la tabla | El párrafo pone la deuda del Backlog después de la revisión final y de la repetición en vivo; la tabla la pone antes (olas 24-30) y T37/T47 después. Manda la tabla, pero el párrafo confunde. | Reescribir la frase en el orden de la tabla: … prueba en vivo completa, documentación, deuda del Backlog, pasada de tipos y su revisión, revisión final, repetición en vivo, CHANGELOG … |
| 8 | Menor | T47 (`plan.md:415-420`) | Es la única prueba en vivo después de la deuda y de T70, pero solo dice «los casos de T29 que toquen lo cambiado». T70 cambia muchos ficheros de `src/` y T51, T53 y T54 tocan `server.py` y `doctor`. | Añadir a T47: «y lo que cambiaron T49-T61, T70 y T83» con un caso por cada uno (GPU en panel y `doctor` para T51, aviso de config en `local_status` para T53, `doctor > fichero` para T83). |
| 9 | Menor | T70 depende de T30, T49-T60, T63-T69, T71-T77 | Le falta T83 (hallazgo 2) y los arreglos de T79 (ola 21, ya antes por orden, pero no escrito). Los arreglos de T37 (ola 32) llegan después de la pasada y no se vuelven a pasar. | Dependencias: añadir T79 y T83. En T37/T47: correr el workflow de tipos sobre los arreglos y comparar con la línea base. |
| 10 | Menor | T60 (`plan.md:493-498`) y REQ-076 | Crea `resources/i18n/{es,en}/scripts.json`, pero los textos del script ya viven en `cli.json` bajo `cli.script.measure_adoption.*` (`scripts/measure_adoption.py:335-375`), y el script importa `local_delegate.i18n`, no `script_i18n` como dice el REQ. Un fichero nuevo de catálogo dentro del paquete solo para un script de `scripts/` roza la regla «nada solo-dev en `src/`». | Usar el espacio `cli.script.measure_adoption.*` de `cli.json` que ya existe (en la ola 25 nadie más toca `cli.json`) y corregir REQ-076 a `local_delegate.i18n.t`. |
| 11 | Menor | T82 (`plan.md:641-647`) | El `FUNDING.yml` «en un commit aparte» tras la release no puede ir directo a `main` (protegido, commits firmados, CI). Y no está comprobado que el alta en el directorio oficial de plugins de Claude Code se haga por GitHub y no por un formulario con la cuenta de Yohan. | T82: «`FUNDING.yml` por un PR propio con CI en verde». Antes de T82, comprobar el canal de alta del directorio de plugins; si es un formulario con su cuenta, pasa a T41 como «alta en el directorio de plugins». |
| 12 | Menor | `spec.md:652` frente a T41 (`plan.md:379-384`) | El non-goal deja a Yohan la «fecha de lanzamiento», que no está en la lista cerrada de T41. | Meterla dentro del punto «publicar Show HN y Reddit» de T41 («cuándo publicarlos»), sin punto nuevo. |
| 13 | Menor | Tabla de olas frente a lo que corre | T3 (ola 2), T6 (ola 1) y T8 (ola 3) corren juntas ahora; no chocan en ficheros (comprobado en el árbol: `server.py`, `lint_patterns.py` y `runner_totals.py` solo en T3; instalador solo en T6), pero la tabla ya no describe lo que pasa. | Anotar en la tabla o en `state.json` las olas reales cuando se aparten del plan. |
| 14 | Menor | `verification.md` | `sdd check` avisa de que ningún REQ (tampoco REQ-055 a REQ-101) tiene fila en `verification.md`. Es esperable antes de `verifying`, pero el check del 2026-11-30 lo marca. | Sembrar una fila por REQ con su `Verify` al pasar a `implementing`, o asumirlo como aviso conocido en `state.json`. |

## Choques de ficheros por ola (comprobado contra el código)

Se cruzaron las listas `Files or modules` de cada tarea con las de su ola, y se miró en el código los
casos en que una tarea podría necesitar un fichero que no lista (`turn.py` lo usan `remote_turn.py`,
`turn_leases.py` y `daemon.py`, no `server.py`: T26 no choca con T3; el registro de hooks vive en
`install.py:79-96`, que en la ola 6 no toca nadie más que T22 si lo necesitara).

| Ola | Resultado |
| --- | --- |
| 1-14 | Sin choques en `server.py`, `cli.py`, `config.py`, `install.py`, `hook_common.py`, `web/metrics.py`, mod ni i18n. |
| 15 | T63 (mod, `register.js`), T65 (`server.py`, `mcp.json`), T69 (`measure_adoption.py`): sin choques. |
| 16 | T73 (`server.py`, `mcp.json`), T74 (script), T76 (`hooks.json`, `install.py`, `hook_common.py`, `attribution.py`, `config.py`): sin choques. |
| 17 | T67, T64, T72: sin choques con la lista actual; ver hallazgo 4. |
| 18-19 | T75 (`server.py`, `attribution.py`) con T66 y T71; T68 (`server.py`) con T77 y T81: sin choques. |
| 24-28 | Deuda: `server.py` solo en T54 (24), T53 (26) y T51 (27); `cli.py` solo en T59 (26) y T58 (28); `config.py` en T53 (26) y T57 (27); `web/metrics.py` en T56, T53, T57 y T55, una por ola; `checks.py` en T53, T57 y T58, una por ola: sin choques. |
| 29 | T70 sola con T61 (solo `evidence/`): bien colocada; ver hallazgos 1, 2 y 9. |

## T70: posición

Va en la ola 29, después de todas las tareas de código del plan (salvo T83, sin ola, y los arreglos de
T37) y antes de T62, T37 y la prueba en vivo final T47: la posición es la correcta. Lo que falla es el
mecanismo del job (hallazgo 1).

## Cobertura del Backlog

- Deuda, 19 tarjetas: las 16 vigentes tienen REQ y tarea (T49 a T61); las 3 ya arregladas («El panel no
  separa…», «El job lint se cancela…», «Jobs de macOS que arrancan sin ejecutar…») se cierran en T40
  con evidencia citada. Comprobé dos citas: `web/metrics.py:261` (`main_calls`) y `:2616`, y
  `scripts/ci_gate.py:171` (`_never_ran`); cuadran.
- Funciones, 15 tarjetas: 13 con tarea (T63 a T77), «Clasificador que decide la tool» cerrada en T40
  con evidencia (`suggest_delegate_prompt.py` existe) y «Encender y apagar la GPU alquilada» en «Fuera
  de este PR» (`spec.md:663-664`). Las 12 de enterprise y cobro, en «Fuera de este PR» con su motivo.
- Huecos: ninguno de cobertura; sí de numeración (hallazgo 5).

## T41 y T82

T41 lista solo lo pedido: Sponsors y Polar, posts de Show HN y Reddit, clave y saldo de OpenRouter,
servidor con GPU, gasto de cuota (mediciones y piloto de citas) y pruebas en la Mac (T61 y T81), y dice
expresamente que los envíos por GitHub los hace T82. T82 tiene las listas awesome, Cline, el
marketplace de Claude Code y `FUNDING.yml`, en la ola 34 tras T39 y antes de T41. Ver hallazgos 11 y 12.

## Restricciones

- Modelo y esfuerzo: ninguna tarea pasa de `medium`.
- `pesado.sh`: T70 lo usa; las tareas nuevas heredan la restricción 2; las corridas con backend y las
  descargas van a T78 en la sesión principal.
- Dependencias: ninguna nueva en `pyproject.toml`; basedpyright va por `uvx` fijado (Socket 0,99 en
  `backlog-funciones.md:22`); el YAML de T73 se indexa sin dependencia (REQ-096).
- Solo-dev en `src/`: mediciones y laboratorios en `scripts/` y `benchmarks/`; ver hallazgo 10.
- Secretos: T72 lee la clave de entorno y no crea cuentas; T19 y T23 van por el almacén de T16.
- Causa común: ver hallazgo 3.

## Dependencias frente a olas

Se comprobaron todas las `Depends on` contra la ola de cada tarea: ninguna depende de una tarea de una
ola posterior. Única excepción de misma ola: T43 con T42 (hallazgo 6).

## Evidencia recomendada para aprobar

Tras los cambios: la fila de T70 con `typecheck.yml` y la verificación «`test_ci_gate.py` intacto»;
T83 en una ola; REQ-064 dentro de T7; `Files` de T67 completo; nota de equivalencia de ids en los dos
borradores; y `personal-harness sdd check puesta-al-dia-board-2026-11` sin errores.

## Aplicación de los hallazgos (2026-11-30)

| # | Estado | Dónde |
| --- | --- | --- |
| 1 | Aplicado | REQ-092 y T70: workflow aparte `.github/workflows/typecheck.yml`, informa en `$GITHUB_STEP_SUMMARY` y sale con 0; `tests/test_ci_gate.py` y `scripts/ci_gate.py` intactos |
| 2 | Aplicado | T83 en la ola 3 junto a T5 (T8 ya hecha; T5 no toca `cli.py`); añadida a las dependencias de T37 y T70 |
| 3 | Aplicado | T54 fundida en T7 (REQ-064 pasa a T7 y a la revisión T43); fuera de la ola 24 y de las dependencias de T62 |
| 4 | Aplicado | T67: añadidos `tools.json`, `panel.json`, `doctor.json`, las dos `SKILL`, `mod/read.js`, `mod/i18n` y `register.js`, y nota de choque en la ola 17 |
| 5 | Aplicado en parte | Nota bajo la tabla de olas: mandan los ids del plan. No aplicado: la línea y la tabla de equivalencias dentro de `evidence/backlog-*.md`, porque quedan fuera de los tres ficheros que se podían tocar |
| 6 | Aplicado | T43 pasa a la ola 8 |
| 7 | Aplicado | Frase de Approach reescrita en el orden de la tabla |
| 8 | Aplicado | T47 repite lo que cambiaron T49 a T61, T70 y T83 |
| 9 | Aplicado | T70 depende también de T79 y T83; T37 corre el workflow de tipos sobre sus arreglos |
| 10 | Aplicado | T60 y REQ-076 usan `cli.script.measure_adoption.*` de `cli.json` y `local_delegate.i18n.t` |
| 11 | Aplicado | T82: `FUNDING.yml` por PR propio y comprobación previa del canal de alta del directorio de plugins |
| 12 | Aplicado | «Fecha de lanzamiento» dentro de «publicar Show HN y Reddit» en T41 y en el non-goal |
| 13 | Aplicado | Nota bajo la tabla de olas |
| 14 | No aplicado | Sembrar `verification.md` pasa al entrar en `implementing`; es un aviso conocido de `sdd check` y no se toca `state.json` |
| Extra | Aplicado | T9 recoge la evidencia del 2026-11-30 de `local_extract` con `…_con_lineas` y un test con checklist anidado |
