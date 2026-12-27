# Specification: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

## Summary

Al terminar, `main` publica la 0.58.0 desde un solo PR con el CI en verde, y existe un repo privado
`ZahiriNatZuke/local-delegate-team` (en `D:\Projects\local-delegate-team`) con la primera edición para
equipos. Quedan resueltas las tarjetas del Project 3 que no dependen de una cuenta, de dinero, de la Mac o
de clientes: los cierres pendientes (corte del enfriamiento, envoltorio viejo, `doctor`, plazo del hook,
puente de Desktop en macOS), las mediciones que destraban decisiones (escapes de lectura, control con
instalación limpia, `pinned_tools`, bloque de `CLAUDE.md`, citas), el paquete de confianza y la edición
para equipos (tokens por usuario, auditoría, políticas, panel, despliegue y licencia). Las descartadas
quedan anotadas en su tarjeta con el motivo y con lo que haría falta.

Decisiones del usuario del 2026-12-23 (diálogo de la sesión): código de equipos en repo privado aparte con
licencia comercial y núcleo MIT con puntos de extensión; cada máquina conserva su daemon local y el
servidor del equipo da backend, tokens, recogida central y panel; en modo «aplicar», un fallo de política o
de auditoría cierra y avisa; sin licencia y con más de 5 usuarios no se dan tokens nuevos; se corren las
dos mediciones y se aplica su resultado con la regla fijada aquí.

## Requirements

<!-- One block per requirement. Request quotes the literal fragment of the request, or says
"derived: <reason>". Verify starts with one method: test, cmd, manual or review. -->

### Limpieza

- **REQ-001** — `main` queda sin corridas en rojo: el vigilante de precios vuelve a verde, el PR del
  vigilante de límites (#804) se revisa (y se ajusta lo que dependa del texto cambiado) y se mezcla, y los
  PR de dependencias #799–#803 quedan mezclados o cerrados con su motivo.
  - Request: derived: regla del proyecto «nunca dejar una corrida de CI en falla»; visto al revisar el estado
  - Verify: cmd gh run list --branch main --limit 10 y gh pr list --state open
- **REQ-002** — `test_pending_or_malformed_hash_downloads_nothing` comprueba solo la carpeta de descarga y
  deja de fallar cuando otro hilo escribe en la carpeta de logs aislada.
  - Request: derived: test intermitente que tiñó de rojo el PR #799 en macOS
  - Verify: test tests/test_setup_local.py

### Cierres

- **REQ-003** — El corte de 90 días del enfriamiento queda registrado como «no concluyente» con sus cifras
  en el `verification.md` de `delegacion-precisa-y-fiable`; `docs/wiki/Configuration.md` y `.en.md` dicen
  que los valores por defecto (3 fallos, 120 s, tope 900 s) no están medidos; ese SDD queda cerrado o con
  lo único que le falte anotado.
  - Request: "Todas las que estén bloqueadas por algo que depende más allá de una decisión, las descartamos" (esta no lo está: la fecha ya pasó)
  - Verify: cmd personal-harness sdd check delegacion-precisa-y-fiable
- **REQ-004** — `scripts/medir_enfriamiento.py`, sus dos tests y sus filas de `rename-exceptions.md` ya no
  existen, y `scripts/measure_cooldown.py --json` escribe UTF-8 aunque la consola sea cp1252.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_measure_cooldown.py
- **REQ-005** — `doctor` avisa de un nombre retirado también en el lanzador del daemon y en el
  `.claude/settings.local.json` de cada proyecto conocido, con la ruta del fichero y el nombre vigente.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_doctor_retired_names.py
- **REQ-006** — El plazo del sondeo del hook se puede fijar con una variable de entorno validada (número
  finito dentro de un rango; un valor inválido deja el valor por defecto y `doctor` lo dice); con un backend
  remoto sano a 250 ms el hook no lo da por caído; la latencia TLS medida a tres proveedores queda en
  `evidence/hook-latency.md` y los valores por defecto solo cambian si esa medición lo pide.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_hook_probe_timeout.py
- **REQ-007** — En macOS, `doctor` ofrece el puente de Desktop igual que en Windows, y la wiki (es y en) y
  el docstring de `desktop_bridge.py` dejan de decir que macOS se niega. La prueba en una Mac real queda en
  su tarjeta, con el usuario.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_desktop_config.py

### Mediciones

- **REQ-008** — `scripts/measure_read_escapes.py` mide también las sesiones de Codex y cuenta aparte las
  lecturas que frenó el mod; el informe de 30 y 90 días queda en `evidence/read-escapes.md`. Solo si una vía
  de escape pasa del 5 % de las lecturas grandes se cierra en el clasificador, con sus tests; si ninguna
  pasa, no se toca el clasificador y la tarjeta se cierra con la cifra.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_read_escape_measure.py
- **REQ-009** — `scripts/control_measurement.py` monta un banco real: perfil limpio (`CLAUDE_CONFIG_DIR`,
  HOME y carpeta de logs propios), instalación por defecto de verdad dentro de ese perfil, 15 tareas con
  fichero grande y hecho plantado en proyectos ajenos al repo, y cuatro brazos (sin local-delegate; por
  defecto; sin tools fijas; sin bloque de `CLAUDE.md`). Tiene `--dry-run` con el coste estimado, `--resume`,
  guarda solo ids y métricas, y sale con error si la huella del `~/.claude.json` real cambia.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_control_measurement.py
- **REQ-010** — La medición de control se corre y su resultado (adopción y ahorro «solo producto», por
  brazo, con el método y sus límites) queda en `evidence/control-measurement.md` y en
  `docs/wiki/Savings-and-metrics.md` y `.en.md`.
  - Request: derived: decisión del usuario del 2026-12-23, «Las dos, con esa regla»
  - Verify: manual evidence/control-measurement.md con las cifras por brazo y las corridas válidas
- **REQ-011** — `pinned_tools` y el bloque de `CLAUDE.md` siguen la regla fijada antes de medir: cada uno
  se quita por defecto (lista vacía; bloque de dos líneas) si en su brazo «sin» las tareas con delegación no
  bajan más de 1 de 15 frente al brazo por defecto y las correctas no bajan; con menos de 12 corridas
  válidas en un brazo el resultado es «no concluyente» y no cambia nada. El código, los tests (el del mod y
  uno de la plantilla de memoria) y la documentación reflejan lo que salga, y `evidence/control-measurement.md`
  dice qué regla se disparó.
  - Request: derived: decisión del usuario del 2026-12-23, «se quita por defecto si al quitarlo la delegación no baja más de 1 tarea de 15; si sale no concluyente, se queda»
  - Verify: test tests/test_mod_static.py y tests/test_memory_block.py
  - Recuento (2026-12-26, escrito con 9 de 60 corridas hechas y antes de conocer los totales): la revisión del
    banco vio que «delegó» cuenta también las llamadas fallidas o hechas por el mod, y que «correcta» castiga
    leer un tramo corto después de delegar. `scripts/control_recount.py` recuenta desde las transcripciones:
    delegación pedida por el modelo y que funcionó, y respuesta correcta con un 20 % del fichero o menos en el
    contexto. Un valor por defecto solo cambia si la regla dice «quitar» con el recuento oficial y con los dos
    nuevos; en otro caso, se queda.
- **REQ-012** — El piloto de citas corre con el MCP instalado por HTTP (el banco lleva su propio MCP stdio)
  y su veredicto, con las corridas válidas por variante, queda en `evidence/citations-pilot.md`. Si la
  variante con citas gana con el criterio que ya fija el script, las citas cubren también listas y conteos
  de `local_extract` dentro del tope; si no gana, la tarjeta se cierra como «sin mejora medible» y las citas
  quedan como están.
  - Request: derived: decisión del usuario del 2026-12-23, «Las dos, con esa regla»
  - Verify: manual evidence/citations-pilot.md con el veredicto del script y las corridas por variante
### Paquete de confianza

- **REQ-013** — Cada versión publica un SBOM CycloneDX y attestations de procedencia del wheel y del sdist,
  generados en `publish.yml` sin dependencias nuevas del proyecto, con las acciones fijadas por SHA.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: test tests/test_publish_workflow.py
- **REQ-014** — Hay una página de seguridad en la wiki y en el sitio, en los dos idiomas, con el diagrama
  de qué sale de la máquina y qué no, la política de divulgación y cómo verificar una versión; `SECURITY.md`
  existe en inglés y en español.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: cmd uv run --no-sync python scripts/check_bilingual_docs.py
- **REQ-015** — `docs/trust/` tiene el cuestionario VSAQ respondido y un contrato de datos tipo (DPA),
  marcados como borrador pendiente de revisión del mantenedor, sin datos personales ni afirmaciones que el
  código no cumpla.
  - Request: "El resto las armas todas en un plan de implementación"
  - Verify: review cada respuesta cita el fichero o la página que la respalda

### Puntos de extensión en el núcleo

- **REQ-016** — El núcleo descubre extensiones por el grupo de entry points `local_delegate.extensions` y
  les deja registrar: autenticadores (token → identidad), guardas de llamada (antes de ejecutar una tool),
  sumideros de eventos (después), proveedores de política, rutas web del daemon con los tipos de identidad
  que admiten, y subcomandos de la CLI. Sin extensiones instaladas el comportamiento y la suite no cambian.
  - Request: derived: decisión del usuario del 2026-12-23, «Repo privado aparte»; el núcleo no tiene mecanismo de extensiones
  - Verify: test tests/test_extensions.py
- **REQ-017** — Fallo cerrado en cada camino, con un test por camino:
  (a) con algún autenticador registrado o alguna extensión instalada que no carga, el puerto exige
  credencial aunque no haya token del puerto, en los dos montajes de la web, y una petición sin credencial
  válida recibe 401;
  (b) un autenticador o un proveedor de política que lanza una excepción niega la petición o bloquea la ruta,
  y el error nombra la extensión;
  (c) una guarda de llamada que niega, o que lanza cualquier excepción, impide ejecutar la tool; un sumidero
  que niega al registrar el resultado hace que la respuesta se retenga y se devuelva el error;
  (d) la cookie de sesión del panel solo se entrega al token del puerto: una identidad de extensión nunca la
  recibe;
  (e) una identidad de tipo `user` o `machine` solo llega a las rutas que la declaran (el turno del backend y
  las que una extensión registre para ese tipo); todo lo demás es solo del administrador.
  `doctor` y `local_status` listan cada extensión con su versión y su estado.
  - Request: derived: decisión del usuario del 2026-12-23, «Cierra y avisa»
  - Verify: test tests/test_extensions.py
- **REQ-018** — Cuando un autenticador resuelve la identidad de la petición, la fila de uso lleva `user`,
  también en las llamadas que comparten trabajo con otra idéntica (cada fila con su propio usuario); sin
  identidad el campo no aparece y el panel, las estadísticas y los logs anteriores se leen igual.
  - Request: derived: decisión del usuario del 2026-12-23, «Repo privado aparte»
  - Verify: test tests/test_extensions.py
- **REQ-019** — La política vive en ficheros `.local-delegate-policy.toml`. Para una ruta se evalúan los
  ficheros de todas sus carpetas ancestro, por la ruta escrita y por la ruta real (enlaces resueltos), y gana
  la decisión más restrictiva (`block` > `local_only` > `allow`; `enforce` > `report`). Un fichero de política
  que no se puede leer o interpretar bloquea siempre y el error dice el fichero y la línea. La decisión la da
  el proveedor registrado y se consulta:
  (a) en las tools del MCP al leer un `path`;
  (b) en una puerta propia de los clientes (Claude Code por settings y por plugin, el mod y Codex) que corre
  siempre con el intérprete del entorno instalado, va antes de los filtros del bloqueo de lectura
  (interruptor apagado, tamaño, tipo de fichero, rangos) y mira todas las rutas que el clasificador resuelve
  en la llamada. `install` registra esa puerta, sin depender de `--enable-read-hook`, cuando hay un proveedor
  instalado o la marca de «política exigida»; `doctor` da error si falta.
  `block` niega; `local_only` niega la lectura directa del asistente y solo deja procesar el fichero con un
  backend local o declarado propio; `report` nunca bloquea y deja el evento. Con el mod encendido, un fichero
  `block` no llega al asistente ni como contenido ni como resumen. Cada decisión distinta de `allow` se emite
  como evento `policy` a los sumideros; en `enforce`, si un sumidero lo niega, se bloquea. Si hay fichero de
  política y la consulta falla, lanza una excepción o agota su plazo, se bloquea. Con fichero de política y
  sin proveedor: si existe la marca de «política exigida» se bloquea; si no, se deja pasar con aviso en el
  hook y en `doctor`. `update` conserva los paquetes añadidos al entorno al reinstalar. Sin fichero de
  política, el coste añadido no pasa de un presupuesto fijo comprobado por test. En `enforce`, el asistente
  no puede editar un fichero de política ni crear otro por debajo con `Edit` o `Write`. Lo que la puerta no
  cubre (búsquedas con `Grep`, órdenes de shell cuya ruta no se resuelve, tools de lectura de otros MCP)
  queda escrito como límite en la página de seguridad.
  - Request: derived: decisión del usuario del 2026-12-23, «Daemon local + servidor»: la política se aplica junto al fichero
  - Verify: test tests/test_extension_policy.py
### Edición para equipos (repo privado `local-delegate-team`)

- **REQ-020** — Existe el repo privado `ZahiriNatZuke/local-delegate-team`, clonado en
  `D:\Projects\local-delegate-team`, con licencia comercial, el paquete Python `local-delegate-team`
  (`uv`, versiones exactas), CI con lint y tests, commits firmados, `SECURITY.md`, README y wiki en los dos
  idiomas, su carpeta `.sdd/` y las mismas reglas de trabajo que este repo.
  - Request: derived: mensaje del usuario del 2026-12-23: «en la raíz de la carpeta de projects, y armarlo siguiendo la misma idea en cuanto a filosofía de desarrollo, de implementación, de verificación, de seguridad, de README, de wiki, de idioma»
  - Verify: cmd gh repo view ZahiriNatZuke/local-delegate-team --json visibility,name
- **REQ-021** — Tokens por persona o por máquina en el servidor del equipo: `local-delegate team token
  add|list|revoke`; el token se muestra una sola vez y solo se guarda su hash; cada token tiene dueño, tipo,
  fecha de alta y de último uso; la comparación es en tiempo constante; el token único del puerto sigue
  valiendo como administrador. La revocación vale desde la petición siguiente en todo lo que ese token abría:
  el turno, la recogida de filas y la inferencia (el proxy del backend valida cada petición contra el
  servidor del equipo, y la clave interna de llama-swap nunca sale del servidor).
  - Request: derived: tarjeta «Autenticación por usuario o por máquina en el daemon»
  - Verify: test tests/test_tokens.py (repo de equipos)
- **REQ-022** — Registro de auditoría de solo añadir con cadena de hashes: quién, máquina, tool, ruta,
  backend y decisión de política, nunca contenido. Cada llamada deja una fila de intención antes de
  ejecutarse y otra de resultado después. `local-delegate team audit verify` detecta una fila editada,
  borrada, reordenada o un final truncado (con un ancla exportable). Cuando la política que aplica a la
  llamada está en `enforce`: si la fila de intención no se puede escribir, la tool no se ejecuta; si la de
  resultado no se puede escribir, la respuesta se retiene y se devuelve un error claro. En `report` se avisa
  y se sigue.
  - Request: derived: tarjeta «Registro de auditoría a prueba de borrado» y decisión «Cierra y avisa»
  - Verify: test tests/test_audit.py (repo de equipos)
- **REQ-023** — Políticas «esto nunca sale»: ficheros `.local-delegate-policy.toml` versionados en el repo
  del cliente, con reglas por patrón de ruta y por tipo de fichero que dan `local_only` o `block`, y
  `mode = "report" | "enforce"`. Se combinan los de todas las carpetas ancestro y gana lo más restrictivo. Un
  fichero que no se puede leer o interpretar cierra siempre y dice la línea. `local-delegate team policy
  check <ruta>` explica qué fichero y qué regla deciden; `local-delegate team policy export` da las reglas
  `permissions.deny` equivalentes para Claude Code; cada decisión distinta de `allow`, también las que toma
  la puerta de los clientes, queda en la auditoría. `team join` deja la marca de «política exigida», que solo
  endurece; un rol ausente o inválido en la configuración cuenta como extensión rota.
  - Request: derived: tarjeta «Políticas "esto nunca sale"» y decisión «Cierra y avisa»
  - Verify: test tests/test_policy.py (repo de equipos)
- **REQ-024** — El servidor del equipo recibe las filas de uso y de auditoría de cada máquina por una ruta
  autenticada con el token del usuario: el servidor pone el usuario según el token (ignora el que traiga la
  fila), descarta duplicados por identificador y rechaza cuerpos por encima de un tope. Sirve al
  administrador un panel del equipo con ahorro y uso por persona y por proyecto, exportable a CSV y con hoja
  de impresión para PDF. Es un dashboard (sin prosa), en claro y oscuro.
  - Request: derived: tarjeta «Panel agregado del equipo»
  - Verify: test tests/test_team_dashboard.py (repo de equipos)
- **REQ-025** — `local-delegate team deploy init` genera un Docker Compose con el daemon del equipo,
  llama-swap y Caddy (TLS y validación de cada petición de inferencia contra el daemon), con imágenes
  fijadas por versión y sin secretos en los ficheros; el daemon se niega a escuchar fuera de la máquina sin
  token. `local-delegate team join <url>` baja la configuración central, guarda el token en el almacén del
  sistema y declara el backend del equipo como propio, para que `local_only` lo acepte.
  - Request: derived: tarjeta «Despliegue con un comando en un servidor del equipo»
  - Verify: test tests/test_deploy.py (repo de equipos)
- **REQ-026** — Licencia sin conexión: fichero firmado con Ed25519 (organización, plazas, vencimiento) que
  se verifica con la clave pública incluida. Gratis hasta 5 usuarios; con más de 5 y sin licencia válida, o
  vencida hace más de 30 días, no se crean tokens nuevos, los existentes siguen y el panel y `doctor`
  avisan. La clave privada no está en ningún repo.
  - Request: derived: tarjeta «Clave de licencia sin conexión y uso gratis hasta 5 usuarios» y decisión «No da tokens nuevos»
  - Verify: test tests/test_license.py (repo de equipos)
- **REQ-027** — Cada dependencia nueva tiene nota de Socket de 0,7 o más en todas las categorías y versión
  exacta; si alguna no llega, se sustituye o se implementa a mano.
  - Request: derived: regla de dependencias del usuario
  - Verify: cmd depscore de Socket sobre el manifiesto y los imports del repo de equipos

### Cierre

- **REQ-028** — CHANGELOG, README (es y en) y `docs/wiki/` (es y en) describen todo lo visible para el
  usuario, incluida una página pública que explica la edición para equipos sin su código.
  - Request: derived: regla del proyecto «una release toca tres sitios»
  - Verify: cmd uv run --no-sync python scripts/check_bilingual_docs.py
- **REQ-029** — La 0.58.0 queda publicada desde un solo PR con todos los checks en verde, el entorno local
  actualizado a esa versión y la nota de Socket de la versión nueva comparada con la anterior.
  - Request: "en esta sesión de corrido implementemos todo"
  - Verify: cmd gh pr checks y local-delegate --version
- **REQ-030** — En el Project 3 cada tarjeta resuelta pasa a «Hecho» con su PR o versión, cada descartada
  lleva anotado el motivo y lo que hace falta, y lo que quede (pruebas en la Mac, despliegue en un servidor
  real) tiene su tarjeta.
  - Request: "las descartamos, claro, y me comentas cuáles serían"
  - Verify: cmd gh project item-list 3 --owner ZahiriNatZuke
- **REQ-031** — La memoria se guarda con `session-memory` al cerrar cada punto del plan, hay una nota de
  jornada en el vault con sus punteros, y los dos SDD (este y el del repo de equipos) quedan cerrados.
  - Request: derived: mensaje del usuario del 2026-12-23: «por punto dentro de cada ola, ejecutando session memory para ir guardando»
  - Verify: cmd personal-harness sdd check

## Acceptance scenarios

### Scenario: núcleo sin extensiones

- **Given** una instalación de la 0.58.0 sin `local-delegate-team`
- **When** se usa cualquier tool, hook o el panel
- **Then** todo se comporta como en la 0.57.6 y `doctor` dice que no hay extensiones

### Scenario: fichero marcado como «nunca sale»

- **Given** `local-delegate-team` instalado y un `.local-delegate-policy.toml` en `enforce` que marca `secrets/**` como `local_only`
- **When** el asistente intenta leer `secrets/a.txt` con `Read` o `cat`, y después con `local_summarize(path=…)` contra un backend local
- **Then** la lectura directa se bloquea con un mensaje que nombra la regla aunque el fichero sea pequeño y el interruptor del bloqueo de lectura esté apagado, la tool local responde, y las dos decisiones quedan en la auditoría sin contenido

### Scenario: extensión rota sin token del puerto

- **Given** `local-delegate-team` instalado pero con un error al importar, y el daemon sin `LOCAL_DELEGATE_WEB_TOKEN`
- **When** llega una petición al puerto
- **Then** recibe 401 y `doctor` nombra la extensión y el error

### Scenario: token revocado

- **Given** un usuario con token válido que usa el turno, la recogida y la inferencia del servidor del equipo
- **When** el administrador revoca su token
- **Then** su petición siguiente a cualquiera de las tres recibe 401

### Scenario: política rota

- **Given** el mismo fichero de políticas con un error de sintaxis
- **When** el asistente lee cualquier fichero de ese repo por una vía que consulta la política
- **Then** la lectura se niega con un error que dice el fichero y la línea, y `doctor` lo muestra

### Scenario: sexto usuario sin licencia

- **Given** un servidor del equipo con 5 usuarios activos y sin licencia
- **When** el administrador pide un token para un sexto usuario
- **Then** el alta se niega con un mensaje que explica el límite, los cinco existentes siguen funcionando y el panel muestra el aviso

### Scenario: medición no concluyente

- **Given** la medición de control con menos de 12 corridas válidas en un brazo
- **When** se aplica la regla
- **Then** `pinned_tools` y el bloque de `CLAUDE.md` no cambian y las tarjetas dicen «no concluyente»

## Edge cases and failure behavior

- Una extensión instalada que no importa cuenta como fallo de política y de autenticación (fallo cerrado),
  no como «sin extensiones».
- Fichero de política presente y ningún proveedor instalado (una máquina sin la edición para equipos): no se
  bloquea; el hook y `doctor` lo avisan.
- La puerta no depende del daemon: evalúa en su propio proceso, con el intérprete del entorno instalado; si
  no puede importar el núcleo o agota su plazo con un fichero de política presente, bloquea.
- Un fichero de política nuevo en una subcarpeta no puede relajar al de arriba: se combinan y gana lo más
  restrictivo.
- Un enlace dentro del repo que apunta fuera sigue bajo la política del repo: se evalúa también la ruta escrita.
- Modelo de amenaza: la puerta de política es una barrera contra la salida accidental, no un aislamiento;
  un proceso con los permisos del usuario puede desinstalarla. La auditoría y el control nativo del cliente
  (`permissions.deny`) son las capas que lo complementan, y la página de seguridad lo dice así.
- Varias decisiones de política: gana la más restrictiva (`block` > `local_only` > `allow`).
- `local_only` con un backend de pago: la tool se niega y lo dice; con backend local o propio, procede.
- Token revocado con una petición en curso: la petición termina; la siguiente recibe 401.
- Auditoría con el cerrojo ocupado: espera acotada; si expira, en `enforce` se niega y en `report` se avisa.
- Reloj hacia atrás al verificar una licencia: no alarga el plazo de gracia.
- El banco de control nunca usa la CLI real sobre el perfil del usuario; si la huella de `~/.claude.json`
  cambia, aborta.

## Non-functional requirements

- Seguridad: ningún token, clave ni contenido de ficheros en logs, auditoría, specs o memoria; la clave
  privada de licencias se genera y se guarda cifrada (DPAPI) sin imprimirse; comparación de tokens en tiempo
  constante; entradas no confiables (ficheros de política, licencias, filas recibidas por la red) validadas
  en el borde, sin expresiones regulares con retroceso catastrófico.
- Compatibilidad: sin cambios incompatibles en el núcleo; `LOCAL_DELEGATE_WEB_TOKEN` y las instalaciones
  actuales siguen igual al actualizar.
- Rendimiento: el hook de lectura sin extensiones no se encarece de forma medible (presupuesto en test).
- Idioma: código y nombres en inglés; salidas y documentación en español e inglés.
- Operación: commits firmados, un commit por tarea, CI verde antes de mezclar.

## Non-goals

- Lanzamiento público, marketplaces, Sponsors y Polar, cobro, GPU alquilada, arreglos de la Mac, pilotos
  pagados y todo lo de Enterprise (SSO, flota de GPU, redacción de PII).
- Publicar `local-delegate-team` en un registro: se instala desde su repo privado.
- Un daemon central que lea ficheros de los clientes por la red.
- Validar el despliegue en un servidor Linux con GPU real y el puente de Desktop en una Mac (quedan en tarjetas).
- Diagnosticar la nota de Socket sin el token con `alerts:list`.

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
