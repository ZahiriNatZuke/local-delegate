# Specification: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Summary

El puerto del daemon pide siempre token y todos los clientes lo mandan sin que el usuario haga nada ni quede en una
variable en claro. El daemon escucha en IPv6, la orden responde rápido, el backend abierto a la red se avisa, `setup`
pregunta y configura, y los dos fallos vistos en la Mac quedan cerrados.

## Requirements

- **REQ-001** — `--version`, `install`, `setup` y `doctor` terminan sin haber importado `local_delegate.server` ni `mcp`.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Arranque rápido de la orden»)
  - Verify: test que corre cada orden en un proceso y mira `sys.modules`; tiempos antes y después anotados
- **REQ-002** — Con `LLAMASWAP_LISTEN` fuera de loopback y el backend sin clave, `doctor` da aviso, `local_status` lo
  dice y el arranque del backend lo escribe en stderr; con clave en la config de llama-swap no dice nada.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Backend abierto a la red»)
  - Verify: test por combinación de host, clave y config ilegible
- **REQ-003** — El daemon escucha en `::1` y en `::`, y sus URL llevan corchetes; `doctor`, `service`, el puente y el
  CLI lo encuentran ahí.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «IPv6»)
  - Verify: test con un daemon real en `::1` y en `::` y tests de las URL
- **REQ-004** — En loopback, un daemon o panel sin token genera uno, lo guarda en el almacén del sistema y lo exige; la
  misma petición sin token recibe 401.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Token también en loopback»)
  - Verify: test con un daemon real sin token previo
- **REQ-005** — Sin almacén utilizable, el token se guarda en un fichero que solo lee el usuario; si tampoco se puede,
  el daemon no escucha y dice por qué.
  - Request: derived: Linux sin escritorio no tiene almacén y la tarjeta pide los tres sistemas
  - Verify: test de permisos y de la negativa
- **REQ-006** — Al arrancar con el token guardado por el programa, el daemon pone la credencial en las entradas HTTP de Claude Code, Codex y opencode
  que apuntan a él y no llevaban ninguna; una entrada ajena, con otra URL o con credencial propia no cambia.
  - Request: derived: «una actualizada queda con token sin que el usuario haga nada» (tarjeta 4)
  - Verify: test con un HOME simulado por cliente y caso
- **REQ-007** — `install` en modo HTTP registra Codex y opencode por el puente stdio cuando el ejecutable es estable,
  y conserva plazos y `omit_tools_from`.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Token en claro»)
  - Verify: test de la entrada escrita y comprobación con la CLI de Codex
- **REQ-008** — En Windows, `update` pasa al puente las entradas que leen la variable y borra la variable de usuario
  solo cuando el almacén devuelve el mismo valor y ningún cliente la lee; entonces `doctor` no avisa.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Token en claro»)
  - Verify: test y `doctor` en esta PC
- **REQ-009** — El mod obtiene el token sin variable en los tres sistemas, y no lo manda a un puerto que no lo conoce.
  - Request: derived: borrar la variable dejaría al mod de Windows sin token
  - Verify: test del mod
- **REQ-010** — `local-delegate panel` abre el panel ya autenticado con un código de un solo uso que caduca en 60 s; el
  token no aparece en la URL.
  - Request: derived: con token siempre, el navegador pediría un secreto que el usuario nunca vio
  - Verify: test de caducidad, reutilización y código falso
- **REQ-011** — Hay un motor con cuatro verbos (`detect`, `plan`, `apply`, `verify`) que habla JSON; `apply` avisa paso
  a paso y se niega si algo cambió desde el plan.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Instalación interactiva»)
  - Verify: test de cada verbo y de la negativa
- **REQ-012** — `setup` sin opciones en una terminal hace cuatro preguntas como mucho, enseña el resumen, aplica y
  termina con el diagnóstico; sin terminal se comporta como en la 0.59.0.
  - Request: "trabaja todas las que no necesiten del mcp" (tarjeta «Instalación interactiva»)
  - Verify: test con respuestas simuladas y prueba real con HOME simulado
- **REQ-013** — En macOS, `service start` con una configuración que se niega dice la causa primero, no aconseja
  reinstalar, no deja un daemon suelto y termina con error.
  - Request: derived: issue #826, del resultado de la Mac que el dueño pidió analizar
  - Verify: test
- **REQ-014** — `install --desktop` conserva el modo del fichero y las copias quedan en 0600; `doctor` avisa de una
  copia con token que otros pueden leer.
  - Request: derived: issue #827
  - Verify: test en POSIX
- **REQ-015** — `service status` dice si el daemon responde, además de si el servicio está registrado.
  - Request: derived: prueba P7 de la Mac, «pasa a medias»
  - Verify: test
- **REQ-016** — CHANGELOG, README y wiki, en los dos idiomas, cuentan el cambio incompatible, la migración y lo nuevo;
  la versión es 0.60.0.
  - Request: derived: regla del repositorio para cada versión
  - Verify: cmd `scripts/bump_version.py --check` y suite
- **REQ-017** — Cada tarjeta trabajada está en su columna del Project 3 con su avance escrito.
  - Request: "recuerda mover las tareas del board de github"
  - Verify: manual, lectura del tablero

## Acceptance scenarios

### Scenario: actualización sin tocar nada

- **Given** una 0.59.0 sin token, con Claude Code y Codex por HTTP
- **When** se actualiza y el daemon arranca
- **Then** el puerto pide token, las dos entradas lo mandan y `doctor` no avisa

### Scenario: otro usuario de la máquina

- **Given** el daemon en loopback
- **When** alguien sin el token llama a `/mcp` o a `/api/stats`
- **Then** recibe 401

## Edge cases and failure behavior

- Token en el entorno: manda como hasta ahora; no se genera nada.
- Dos procesos que arrancan a la vez sin token acaban con el mismo.
- Ejecutable inestable (`uvx`, checkout): no se escriben entradas que apunten a él; el log y `doctor` nombran al cliente.
- Config de un cliente ilegible o con comentarios: no se toca y se dice.
- Un daemon solo cambia las entradas que apuntan a donde él escucha; uno aislado no cambia ninguna ni toca el almacén.
- Almacén que falla (bloqueado, sin respuesta): nunca se sustituye el token que pueda haber dentro.
- Fuera de loopback sin token: sigue negándose con 78.

## Non-functional requirements

- El token no sale en logs, errores, argumentos ni URL. Sin dependencias nuevas. Textos en es y en.

## Non-goals

- Piloto de citas, delegaciones reales, publicación, multiusuario, TLS propio.

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
