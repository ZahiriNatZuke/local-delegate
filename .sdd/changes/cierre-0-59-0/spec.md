# Specification: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Summary

La 0.59.0 sale con el puerto cerrado fuera de la máquina cuando no hay token, con textos del sitio y del
panel que valen para cualquier backend y cualquier cliente, con el issue 825 resuelto, con las decisiones
del plan ante incidentes aplicadas y sin nada abierto en los tres repositorios.

## Requirements

- **REQ-001** — `local-delegate serve` con un host que no es de loopback y sin token del puerto termina con
  el código 78 (configuración; 0 si lo lanza launchd, REQ-020), dice en la consola y en el log de errores qué variable poner, y no abre el puerto ni releva a
  otro daemon; da igual que haya extensiones o no. Con un host IPv6 (`::`, `::1`), que el daemon todavía
  no soporta, sale con el mismo código diciendo eso mismo y no «puerto ocupado», con token o sin él.
  - Request: «el daemon y la web del modo stdio se niegan a escuchar fuera de loopback sin token del puerto, siempre»
  - Verify: test `tests/test_daemon.py` (sin extensiones, con `::` y `::1` sin sustituir la comprobación del puerto, y con un daemon colgado que no se releva)
- **REQ-002** — En modo stdio, con un host que no es de loopback y sin token, la web no arranca y el MCP por
  stdio sigue atendiendo; `local_status` y `doctor` dicen que el puerto no se sirve y cómo arreglarlo,
  haya extensiones o no, y lo deciden con el mismo token que mira el daemon.
  - Request: «el daemon y la web del modo stdio se niegan a escuchar fuera de loopback sin token del puerto, siempre»
  - Verify: test de `web.metrics.run_in_thread`, de `server._describe_config_warnings` y de `checks._probe_config_warnings`, con el caso «token solo donde el daemon no lo lee»
- **REQ-003** — La entrada de desarrollo `python -m local_delegate.web.metrics` se niega a escuchar fuera de
  loopback siempre, con token o sin él, porque no monta la puerta del puerto.
  - Request: derived: la revisión del plan halló que con token esa entrada servía el panel fuera de la máquina sin pedirlo
  - Verify: test `tests/test_config_warnings.py` con host abierto y token
- **REQ-004** — En loopback sin token y fuera de loopback con token, el daemon arranca como antes.
  - Request: derived: el arreglo no debe romper la instalación por defecto ni la que ya tiene token
  - Verify: test `tests/test_daemon.py` (los dos casos) y la suite completa
- **REQ-005** — `doctor` avisa cuando, según la configuración de este entorno o el host del daemon
  registrado, el puerto escucha fuera de loopback con token y `LOCAL_DELEGATE_ALLOWED_DIRS` está vacía; no
  avisa en loopback ni con carpetas permitidas, y el texto dice que mira este entorno.
  - Request: «`doctor` avisa si se escucha fuera sin carpetas permitidas»
  - Verify: test del sondeo de avisos de configuración, con los tres casos
- **REQ-006** — Cuando `update` reinicia el daemon y este no sube porque se niega a escuchar, `update` lo
  dice con la causa y con qué variable poner.
  - Request: derived: quien publicaba en la red local sin token se queda sin daemon al actualizar y tiene que saber por qué
  - Verify: test de `update.restart_daemon` con host abierto y sin token
- **REQ-007** — `SECURITY.md`, `SECURITY.es.md`, la wiki (Daemon, Architecture, Configuration, Security,
  Integration-install y Troubleshooting, en los dos idiomas), la tabla de variables de los README y
  `docs/trust/vsaq.md` dicen el comportamiento nuevo; ninguno conserva «sigue permitido», «stays allowed» ni
  una frase que diga que `0.0.0.0` publica el puerto sin token; y dicen que servir la aplicación del panel a
  mano con `uvicorn` no está soportado.
  - Request: derived: una versión toca también la documentación
  - Verify: test de documentación bilingüe y cmd de búsqueda de esas frases en `README*`, `SECURITY*` y `docs/`
- **REQ-008** — El titular del sitio es «Lo mecánico no tiene por qué gastar tu cuota» y su equivalente en
  inglés; ni el sitio, ni la imagen para compartir, ni la primera frase de los README, ni la descripción de
  `pyproject.toml`, ni las fichas del plugin y del registro MCP dicen que el trabajo solo corre en la
  máquina propia ni que nunca va a un proveedor.
  - Request: «cambiar el eslogan «lo mecánico no tiene por qué ir a la nube» por «Lo mecánico no tiene por qué gastar tu cuota»»
  - Verify: test `tests/test_site.py` y capturas del sitio y de la imagen, miradas
- **REQ-009** — El sitio deja de decir que la medición de control está pendiente y dice lo que midió, con
  sus límites, sin dar una cifra general de ahorro de cuota.
  - Request: «Cada cosa que se identifique por el camino se corrige antes de la versión.»
  - Verify: review del texto contra `docs/wiki/Savings-and-metrics.md` y test del sitio
- **REQ-010** — Ningún texto del panel atribuye a Claude lo que vale para cualquier cliente, y cada cifra
  que solo se calcula para Claude lo dice; en español y en inglés. Las claves que pueden nombrar a Claude
  forman una lista cerrada con su motivo (`evidence/panel-texts.md`), y cualquier otra clave que lo nombre
  hace fallar el test. Las delegaciones de OpenCode, como las de Codex, no se valoran a precio de la API de
  Claude.
  - Request: «el panel atribuye a Claude todo el ahorro y también se usa con Codex y OpenCode: 13 textos»
  - Verify: test de la lista cerrada en los dos idiomas, test de `attribution.exclusion_reason` con OpenCode y capturas en claro y en oscuro con delegaciones de otro cliente
- **REQ-011** — El issue 825 tiene causa identificada con una corrida que cambia solo esa variable, y un
  arreglo con test de regresión; si la causa está fuera del programa, queda documentada y el issue cerrado
  con esa explicación.
  - Request: «issue 825: un resumen de 76 KB por stdio pasa de 7 minutos y por el daemon tarda 67 s»
  - Verify: cmd corrida en vivo antes y después, y test de regresión
- **REQ-012** — `docs/trust/` dice: versión libre sin compromiso de aviso; clientes de pago, aviso en 72 h
  por contrato; plazos del plan aceptados como objetivos; y que nadie sustituye al mantenedor, como
  carencia. El plan, el cuestionario y la plantilla de acuerdo de datos no se contradicen.
  - Request: «plan ante incidentes: versión libre sin compromiso de aviso, clientes de pago 72 h por contrato, plazos aceptados como objetivos, «nadie me sustituye» escrito como carencia»
  - Verify: test de documentación y review de los tres documentos
- **REQ-013** — Una regla activa del repositorio impide crear, cambiar o borrar etiquetas `v*` a quien no sea
  el dueño; el plan ante incidentes deja de listarlo como carencia y sigue listando que no hay aprobación
  manual; y está escrito cómo desactivar la regla si bloquea una publicación.
  - Request: «solo el dueño crea etiquetas `v*`»
  - Verify: cmd `gh api repos/ZahiriNatZuke/local-delegate/rulesets/<id>` (activa, `refs/tags/v*`, crear, cambiar y borrar, el dueño entre quienes la saltan), sin probar con una etiqueta `v*` real
- **REQ-014** — No hay alertas abiertas de CodeQL ni de dependencias en el PR después del último push ni en
  `main` después de mezclar.
  - Request: «comprobar que la alerta 379 de CodeQL desapareció»
  - Verify: cmd consulta de alertas en los dos momentos
- **REQ-015** — Antes de sacar el PR de borrador pasan dos jueces del resultado, un revisor de seguridad y
  uno de regresiones, con contexto limpio, y sus hallazgos quedan resueltos.
  - Request: «revisión final con contexto limpio antes de sacar el PR de borrador»
  - Verify: review `review.md`
- **REQ-016** — La versión es 0.59.0 en el paquete, el CHANGELOG, el README y la wiki, y la suite completa
  pasa después de subirla.
  - Request: «subir a 0.59.0 con CHANGELOG, README y wiki, suite completa después»
  - Verify: cmd suite completa y `ruff`
- **REQ-017** — El PR se mezcla con el CI en verde y, antes de publicar, los tres repositorios no tienen
  issues, alertas ni PR abiertos; un aviso privado solo puede seguir abierto si su publicación espera a la
  versión corregida y el dueño ya aprobó el texto de la respuesta.
  - Request: «mezclar, cero issues, alertas, avisos y PR abiertos en los tres repos»
  - Verify: cmd consultas de `gh` en los tres repositorios
- **REQ-018** — La 0.59.0 está en PyPI con la Release y el SBOM firmados, la nota de Socket está mirada, y
  esta PC la tiene instalada con `local_status` respondiendo.
  - Request: «publicar y comprobar la versión publicada»
  - Verify: cmd `gh attestation verify`, nota de Socket y `local_status`
- **REQ-019** — Después de publicar no queda ningún aviso privado de seguridad sin responder ni cerrar en
  los tres repositorios.
  - Request: «cero issues, alertas, avisos y PR abiertos en los tres repos»
  - Verify: cmd `gh api repos/<dueño>/<repo>/security-advisories` en los tres
- **REQ-020** — El servicio que escribe `local-delegate service install` no vuelve a arrancar un daemon que
  se niega por su configuración: la unidad de systemd aparta el código 78 y el LaunchAgent solo repone
  tras un fallo, con el daemon terminando bien cuando lo lanza launchd. Un daemon que muere por otro
  motivo se sigue reponiendo, y `doctor` dice cuándo el servicio instalado es anterior y lo relanzaría.
  - Request: «El servicio en Mac y en Linux. Creo que habría que trabajar para solucionar eso. Hacer la implementación correcta para cada uno»
  - Verify: test `tests/test_service.py`, `tests/test_daemon.py`, `tests/test_config_warnings.py`; cmd prueba real con `systemctl --user` en WSL (`evidence/service-refusal-live.md`); manual macOS por el dueño

## Acceptance scenarios

### Scenario: red local sin token

- **Given** `LOCAL_DELEGATE_WEB_HOST=0.0.0.0`, sin token en el entorno ni en el almacén, y sin extensiones
- **When** se ejecuta `local-delegate serve`
- **Then** sale con 78, el mensaje nombra `LOCAL_DELEGATE_WEB_TOKEN` y `LOCAL_DELEGATE_WEB_HOST=127.0.0.1`, y
  nada escucha en el puerto

### Scenario: instalación por defecto

- **Given** el host por defecto `127.0.0.1` y sin token
- **When** se ejecuta `local-delegate serve`
- **Then** el daemon arranca y atiende igual que en la 0.58.2

### Scenario: red local con token

- **Given** un host que no es de loopback y un token del puerto
- **When** arranca el daemon y se ejecuta `doctor` sin `LOCAL_DELEGATE_ALLOWED_DIRS`
- **Then** el daemon escucha, pide el token, y `doctor` avisa de que no hay carpetas permitidas

### Scenario: entrada de desarrollo con token

- **Given** `LOCAL_DELEGATE_WEB_HOST=0.0.0.0` y un token del puerto
- **When** se ejecuta `python -m local_delegate.web.metrics`
- **Then** sale sin escuchar y dice que use `local-delegate serve`

### Scenario: panel con otro cliente

- **Given** delegaciones de Codex u OpenCode en el rango del panel
- **When** se abre el panel en español y en inglés
- **Then** ningún texto las atribuye a Claude y cada cifra dice a qué cliente corresponde

## Edge cases and failure behavior

- Una variable `LOCAL_DELEGATE_WEB_HOST` vacía vale `127.0.0.1` (ya era así): no hay negativa.
- Token solo en el almacén de credenciales: cuenta como token para el daemon y para los avisos.
- `localhost` y `127.0.0.1` no se niegan. Un host IPv6, también `::1`, no arranca: el daemon todavía no
  escucha en IPv6 (la sonda del puerto y las URL que entrega solo hablan IPv4), y se dice así en `serve`,
  `doctor` y `local_status`. El soporte de IPv6 queda fuera de este cambio.
- En modo stdio la negativa de la web no detiene el MCP ni lanza una excepción al cliente.
- El mensaje de la negativa sale también en el log de errores: `pythonw` no tiene consola.
- Con un daemon ya en marcha, `serve` sigue diciendo «ya está en marcha» y sale con 0.

## Non-functional requirements

- Seguridad: fallo cerrado; ninguna opción para saltarse la negativa.
- Compatibilidad: cambio incompatible solo para quien escucha fuera de loopback sin token; el CHANGELOG
  dice cómo seguir.
- Los textos nuevos existen en español y en inglés.
- Nada de lo que entra en el repositorio antes de publicar (commits, PR, CHANGELOG, esta carpeta) lleva el
  identificador, el autor ni la prueba de concepto de un aviso privado; se comprueba antes de cada push.

## Non-goals

- Exigir token en loopback.
- Hacer obligatoria `LOCAL_DELEGATE_ALLOWED_DIRS`.
- Aprobación manual en el entorno `pypi` y releases inmutables.
- Dar al panel cifras de precio para clientes que no son Claude.
- Poner la puerta del puerto a quien sirve la aplicación del panel a mano con `uvicorn`.

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
