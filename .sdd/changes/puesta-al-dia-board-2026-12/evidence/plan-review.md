# Revisión adversarial del plan

## Ronda 1 (2026-12-24, 00:10 hora de Uruguay)

Revisor: agente `personal-sdd-plan-reviewer` (solo lectura, contexto limpio). Resultado: `revise`, con
6 bloqueantes, 8 importantes y 1 menor. Todo sale de leer el código; no se ejecutaron tests.

| # | Gravedad | Hallazgo | Cómo se cerró |
| --- | --- | --- | --- |
| 1 | Bloqueante | El hook corre con el Python del PATH en la entrega por settings (`install.py:218-225`) y no puede importar la extensión | La puerta de los hooks no importa nada: pregunta al daemon y, si no responde, a la CLI del entorno instalado; si nadie responde, bloquea (contrato, T10, REQ-019) |
| 2 | Bloqueante | La mayoría de las lecturas no llegaría a la política: interruptor apagado (`hook_entry.py:354`), rangos, código y ficheros pequeños (`suggest_delegate_read.py:341-383`), prefiltros del mod y de Codex, excepciones que salen con 0, una sola ruta por orden (`read_classifier.py:611-624`) | Puerta propia antes de todos los filtros, sobre todas las rutas resueltas, que bloquea ante excepción si hay fichero de política; ficheros añadidos a T10; lo que no cubre queda como límite escrito (REQ-019, T24) |
| 3 | Bloqueante | El índice de extensiones fallaba abierto y vivía en una carpeta que el asistente puede escribir | Sin índice ni caché que decida; la presencia del fichero de política dispara la consulta (contrato) |
| 4 | Bloqueante | Sin token del puerto, `protect()` devuelve la app sin envolver (`web/auth.py:366`) y hay un segundo montaje (`web/metrics.py:1735-1737`) | El puerto se envuelve siempre que haya autenticador o extensión rota, en los dos montajes; test «extensión rota y sin token → 401» (REQ-017a, T9) |
| 5 | Bloqueante | La auditoría obligatoria no podía negar: `healthy()` mira antes y la fila se escribe después; `_log_event` se traga el `OSError` (`server.py:1930`); `required` se fijaba al registrar | Guardas antes de ejecutar (fila de intención) y sumideros después (fila de resultado) con `Denied`, que retiene la respuesta; la obligatoriedad se decide por llamada según el modo de la política (REQ-017c, REQ-022, T9, T14) |
| 6 | Bloqueante | La cookie de un año firmada con el token del puerto se entregaría a un token personal y sobreviviría a su revocación (`web/auth.py:337-340`) | La cookie solo se entrega a `admin`; las identidades de extensión van siempre por `Bearer` (REQ-017d, T9) |
| 7 | Importante | `Identity.kind` no limitaba nada: un token de usuario abriría `/mcp` y `/api/events` | Permisos por tipo, denegados por defecto; `user` y `machine` solo llegan al turno y a las rutas que los declaren (REQ-017e, T9) |
| 8 | Importante | `_check_path` no recibe directorio de trabajo (`server.py:1064`) | La política se busca hacia arriba desde la ruta real del fichero (REQ-019, REQ-023) |
| 9 | Importante | `local_only` rechazaría el servidor del propio equipo, que con dominio público cuenta como API de pago (`config.py:268-276`) | `team join` declara el backend como propio; caso en la tabla de T10 (REQ-025, T21) |
| 10 | Importante | La identidad podía faltar o ser de otro en llamadas compartidas (`coalesce.py:173-180`) y en la recogida | Identidad en el contexto de la petición; el servidor pone el usuario según el token, sin duplicados y con tope (REQ-018, REQ-024, T9, T20) |
| 11 | Importante | Revocar un token no cortaba la inferencia | Caddy valida cada petición de inferencia contra el daemon; la clave de llama-swap es interna (REQ-021, T13, T21) |
| 12 | Importante | Los agentes A y B chocaban en `checks.py`, `doctor.json` y `hook_common.py` | Propiedad de ficheros de la ola 1 escrita en «Approach»; T6 declara `checks.py`; el registro de T9 y todo T10 esperan a la integración de A |
| 13 | Importante | Verificaciones que saldrían verdes sin cumplir (REQ-011, REQ-012) y prueba en vivo sin tarea | Test de la plantilla de memoria, evidencia obligatoria del piloto y T33 nueva |
| 14 | Importante | Dependencias que faltaban (T14 y T19, T20 y T15) y nadie fijaba el repo de equipos a la 0.58.0 | El modo viene del contrato de T8; T20 depende de T15; T34 nueva |
| 15 | Menor | Listas de ficheros incompletas en T4 y T25 | Rutas añadidas |

## Ronda 2

Segunda pasada del mismo revisor (2026-12-24, 00:40 hora de Uruguay): 14 de los 15 hallazgos cerrados, el 2
abierto por el hallazgo A. Resultado: `revise`, con 1 bloqueante, 4 importantes y 1 menor.

| # | Gravedad | Hallazgo | Cómo se cerró |
| --- | --- | --- | --- |
| A | Bloqueante | En la entrega por settings los hooks de lectura solo se registran con `--enable-read-hook` (`install.py:2866-2869`) y no hay entrada para `Edit\|Write` | `install` registra la puerta, con o sin esa opción, cuando hay proveedor de política o marca de «política exigida»; `doctor` da error si falta; test de instalación por defecto que bloquea (T35) |
| B | Importante | El hook creería un «permitido» de cualquiera que escuche en el puerto, le mandaría el token y lanzaría la CLI por nombre suelto; plazos sin acotar | La puerta ya no pregunta al daemon ni lanza la CLI: corre con el intérprete del entorno instalado (ruta absoluta) y evalúa en su proceso; plazo total menor que el del hook y bloqueo al agotarlo (contrato, T35) |
| C | Importante | `update` reinstala sin los paquetes añadidos (`install_origin.py:159-167`) y sin proveedor la política quedaba en `allow` | `update` conserva los paquetes añadidos; `team join` deja la marca de «política exigida», con la que la falta de proveedor bloquea; un rol inválido cuenta como extensión rota (T35, T19, T21) |
| D | Importante | Las decisiones de la puerta no llegaban a la auditoría | `decide` emite el evento `policy` a los sumideros; en `enforce`, si no se puede escribir, bloquea (T10, T14) |
| E | Importante | Enlaces que apuntan fuera, fichero de subcarpeta que tapa al de arriba y fichero roto sin modo legible | Se evalúan los ficheros de todos los ancestros por la ruta escrita y por la real y gana lo más restrictivo; no se puede crear uno por debajo en `enforce`; ilegible bloquea siempre (REQ-019, REQ-023, T10, T35) |
| F | Menor | El contrato citaba `config.backend_kind()`, que no existe | Cita `config.backend_is_llamaswap()` |

## Ronda 3

Tercera pasada (2026-12-24, 01:00 hora de Uruguay): A a F cerrados y el hallazgo 2 de la ronda 1 también.
Supuestos comprobados en el código: el hook del plugin y los de Codex corren con el intérprete del entorno
instalado (`hooks.json:92-103`, `claude_plugin.py:130-150`, `install.py:3097-3118`); settings usa hoy
`python`/`python3` y T35 lo cambia para la puerta; sin `uv tool` no hay intérprete estable y `doctor` debe
decirlo. Resultado: `approve`, 0 bloqueantes, 1 importante, 0 menores.

| # | Gravedad | Hallazgo | Cómo se cerró |
| --- | --- | --- | --- |
| 1 | Importante | Tras `team join` la máquina podía quedar sin puerta: solo se registraba al correr `install` o `update` | `team join` registra la puerta en los clientes detectados y falla si no puede; test en T21 |

Aclaraciones aplicadas al contrato: al combinar políticas se compara primero el modo y después la acción;
el bloqueo va como respuesta JSON de denegación (`hook.py:21-38` nunca sale con 2); T8 nombra `policy_files`.
