# Changelog

Todos los cambios notables de este proyecto se documentan aquí.
El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).

## [Unreleased]

## [0.60.0] - 2026-12-27

### Cambiado

- **Incompatible: el puerto exige un token siempre, también en loopback.** Sin él, cualquier programa
  de la máquina podía delegar con tu credencial y leer el panel. Si lo instalaste con `uv tool install`, no hay que hacer nada: el daemon
  genera el token si falta, lo guarda en el almacén del sistema (en un Linux sin llavero, en un
  fichero que solo lees tú) y da la credencial a las entradas de Claude Code, Codex y opencode que no la tenían.
  Reinicia los clientes que tengas abiertos. Un programa tuyo que llamaba al puerto sin nada recibe
  `401`: `local-delegate token --header` da la cabecera. Si el token no se puede guardar, el daemon no
  escucha y lo dice. Un daemon arrancado con `uvx` o `pip` no puede arreglar las entradas, porque su
  ruta no dura: lo dice en su log, y se resuelve instalándolo con `uv tool install local-delegate-mcp`.
- **El token solo se manda a quien demuestra que ya lo tiene.** La CLI, `doctor`, el puente y el hook de Codex
  preguntan antes quién ocupa el puerto: un programa que lo tome con el daemon parado no lo recibe por
  estar ahí. Un daemon con token
  anterior a la 0.57.0 no sabe responder a eso y se da por ajeno: páralo antes de actualizar. El comando
  de cabeceras de Claude Code queda fuera, porque ahí la petición la hace el propio cliente.
- **Codex y opencode ya no necesitan el token en una variable en claro.** Van por el puente stdio
  (`local-delegate desktop-bridge`), que lo lee del almacén, y conservan sus plazos y `omit_tools_from`.
  En Windows, `local-delegate update` pasa las entradas que leían la variable y la borra cuando ya
  nadie la usa.
- `local-delegate --version`, `install --help`, `setup --help` y `doctor --help` tardan unos 0,3 s en vez de 1 s: ya
  no cargan el servidor.
- **La Release de GitHub se publica al final**, ya con sus ficheros firmados: antes salía vacía y se
  completaba después.

### Añadido

- **`local-delegate setup` pregunta.** Sin opciones y en una terminal, detecta lo que hay, hace cuatro
  preguntas como mucho (clientes, dónde corren los modelos, servicio y confirmar el resumen), aplica y
  termina con el diagnóstico. Sin terminal se comporta como antes. `setup --engine` da lo mismo en
  JSON para otros programas, y se niega a aplicar un plan si algo cambió desde que se hizo.
- **`local-delegate panel`** abre el panel en el navegador con la sesión iniciada, sin enseñar el
  token: usa un código que vale una vez y durante un minuto.
- **El daemon escucha en IPv6** (`LOCAL_DELEGATE_WEB_HOST=::1` o `::`), y el puente, `doctor`, `update` y
  el resto lo encuentran ahí.
- **Aviso si el backend queda abierto a la red**: con `LLAMASWAP_LISTEN` fuera de loopback y llama-swap
  sin clave, lo dicen `doctor`, `local_status` y el arranque.
- `local-delegate service status` dice también si el daemon responde.
- `LOCAL_DELEGATE_CREDENTIAL_STORE=file` para contenedores y pruebas: no toca el almacén del sistema ni
  la configuración de los clientes.

### Corregido

- **`doctor` ya no avisa de la afinidad de un modelo que ninguna tarea usa.** Era un aviso fijo sobre un
  modelo de respaldo, sin nada que hacer para quitarlo.
- **En macOS, `service start` con una configuración que el daemon rechaza dice la causa** (#826), en vez
  de aconsejar reinstalar, y termina con error.
- **Las copias de la configuración de Claude Desktop quedan solo para tu usuario** (#827): podían llevar
  un token y otros usuarios de la máquina podían leerlas. `install --desktop` conserva los permisos del fichero, y
  `doctor` avisa de las copias viejas que quedaron abiertas.
- Lo que el daemon escribe al arrancar llega a su log aunque lo paren de golpe.

## [0.59.0] - 2026-12-27

### Añadido

- **SBOM del panel web en cada versión**: la rueda lleva el panel construido, y sus paquetes de npm,
  Chart.js y la tipografía no salían en ninguna lista. Ahora van en
  `local-delegate-mcp-panel-X.Y.Z.cdx.json`, firmado y adjunto a la GitHub Release.

- **Plan de respuesta ante incidentes** (`docs/trust/incident-response.md`): qué se hace si se publica una
  versión maliciosa, se filtra una cuenta o alguien avisa de una vulnerabilidad. Sus plazos son
  objetivos, y no lo ha revisado nadie externo.

### Corregido

- **Los segundos del panel avanzan de uno en uno.** El tiempo de una delegación en curso o en espera
  solo cambiaba con cada respuesta del daemon (dos segundos más lo que tardara), y saltaba de dos en
  dos o de tres en tres. El panel cuenta ahora con su propio reloj entre respuestas, y «hace 8 s» ya
  no puede retroceder.
- **El panel marca el trozo que se está procesando.** Con «Trozo 2/3» salía un icono lleno y dos vacíos,
  como si el segundo no hubiera empezado. Ahora los hechos van llenos, el que se procesa a medias y
  latiendo, y los que faltan vacíos; una delegación en espera no tiene ninguno latiendo.
- **Los gráficos del panel ya no se quedan en blanco al cambiar de rango, de proyecto o «Pruebas».**
  Pasar el ratón por una barra hacía fallar su animación, y desde ahí ningún gráfico volvía a pintarse
  hasta recargar. También se pintan de nuevo si el navegador los vacía al reiniciarse la tarjeta gráfica.
- **El wheel y el sdist de la GitHub Release son los firmados.** Hasta la 0.58.2 eran otra
  construcción, hecha en local, y `gh attestation verify` fallaba con ellos; los de PyPI siempre
  estuvieron bien.
- El cuestionario de seguridad (`docs/trust/vsaq.md`) se contrastó respuesta a respuesta con el código:
  dice las conexiones salientes, lo que se guarda del error de un backend, qué ficheros no se borran
  solos y qué no cubren la firma ni el análisis estático.

- **El 401 del puerto habla el idioma en uso.** Con el programa en inglés, la respuesta a una petición
  sin token seguía en español.
- **Con un host IPv6 (`::`, `::1`) se dice lo que pasa.** `local-delegate serve` contestaba «puerto
  ocupado» y el panel del modo stdio no arrancaba sin decir nada: el daemon todavía no escucha en IPv6.
  Ahora lo dicen `serve`, `doctor` y `local_status`, con qué poner.
- **Un resumen largo en prosa ya no se eterniza dividiendo trozos** (#825). Sin el resumen por
  secciones (`LOCAL_DELEGATE_STRUCTURED_SUMMARY`, apagado por defecto), `local_summarize` pedía a cada
  trozo todas las palabras de `max_words`, y otra vez a cada parte cuando dividía un trozo cortado:
  dividir no acortaba nada. Un Markdown de 76 KB con `max_words=600` tardó 228, 321 y 442 s en tres
  corridas, con hasta dos divisiones; ahora cada trozo pide su parte según su tamaño y tardó 134, 153 y
  168 s, sin dividir. El resumen final puede seguir cortándose si el modelo escribe mucho más de lo
  pedido, como antes. `local_status` dice qué camino de resumen usa el proceso.
- **Las delegaciones de OpenCode ya no se valoran a precio de la API de Claude.** Solo se apartaban las
  de Codex; las de OpenCode entraban en el equivalente en dólares con el modelo de respaldo de Claude.
  Siguen contando como uso.

### Cambiado

- La rueda deja de llevar las piezas sueltas del mod y sus tests (unos 350 KB): solo se usa el
  `register.js` que sale de ellas. El sdist las conserva.
- **El mod del plugin de Claude Code ya no deja ninguna tool fija por defecto.** La opción
  `pinned_tools` viene vacía: en una medición de control de 60 corridas, sin las cuatro tools fijas el
  modelo delegó y acertó lo mismo que con ellas (con esas, el coste fue menor: 2,08 frente a 2,56 USD,
  algo que la regla fijada antes de medir no mira). Si nunca guardaste la opción, al actualizar pasa a
  estar vacía; si guardaste una lista, se conserva. El método y sus límites, en
  [Ahorro y métricas](docs/wiki/Savings-and-metrics.md#medición-de-control-de-una-instalación-limpia).

- **Eslogan nuevo: «Lo mecánico no tiene por qué gastar tu cuota».** El anterior («…ir a la nube») dejaba
  fuera a quien delega en un modelo de un proveedor que paga aparte. El sitio, su imagen para compartir,
  la primera frase de los README y la descripción del paquete dicen ahora «un modelo en tu máquina, o en
  un proveedor que pagas tú». El sitio también dice lo que dio la medición de control, que antes daba
  por pendiente.
- **El panel deja de atribuir a Claude lo que vale para cualquier cliente.** Con Codex u OpenCode decía
  «No viajó a Claude» y «Devuelto a Claude»; ahora dice «tu asistente». Las cifras que sí son de Claude
  lo dicen: «Equivalente a precio de la API de Claude», «Cuota de la suscripción de Claude», y que los
  tokens se estiman con las densidades de Claude sea cual sea el cliente. OpenCode sale con su nombre en
  «Quién delegó».
- **Plan ante incidentes** (`docs/trust/incident-response.md`): la versión libre no promete aviso
  directo; a los clientes de pago de la edición para equipos, 72 horas por contrato; los plazos quedan
  aceptados como objetivos, y que nadie sustituye al mantenedor queda escrito como carencia.
- **Solo el administrador del repositorio crea, mueve o borra etiquetas `v*`**, que son las que publican
  (ruleset `protect-release-tags`). La aprobación manual para publicar en PyPI sigue sin ponerse.

### Eliminado

- **El panel lateral del mod en Claude Desktop.** Repetía lo que dice la banda de encima del prompt y se
  abría en cada sesión. La banda sigue igual, y delegar se apaga y se enciende con
  `local-delegate off` y `local-delegate on`.

### Seguridad

- **El daemon y el panel se niegan a escuchar fuera de la máquina sin token del puerto.** Con
  `LOCAL_DELEGATE_WEB_HOST=0.0.0.0` (u otra interfaz que no sea de loopback) y sin
  `LOCAL_DELEGATE_WEB_TOKEN`, `local-delegate serve` sale con el código 78 y dice qué poner, y el
  panel del modo stdio no arranca. Hasta ahora eso solo pasaba si una extensión pedía autenticación; sin ella, el
  puerto quedaba en la red sin credencial, con las tools que leen ficheros detrás. No hay opción para
  saltárselo. **Cambio incompatible** si publicabas el puerto en la red local sin token: define
  `LOCAL_DELEGATE_WEB_TOKEN` (`local-delegate install --web-token-env` lo guarda en el almacén del
  sistema) o vuelve a `LOCAL_DELEGATE_WEB_HOST=127.0.0.1`. La instalación por defecto, en loopback, no
  cambia. Si el daemon no vuelve tras `local-delegate update` o `local-delegate service start` por
  este motivo, lo dicen. El servicio instalado no lo vuelve a arrancar mientras se niegue: la unidad
  de systemd aparta ese código (`RestartPreventExitStatus=78`) y el LaunchAgent pasa a
  `KeepAlive` con `SuccessfulExit` en falso y le dice al daemon quién lo lanza, para que termine
  bien tras dejar el motivo en su log. Un servicio instalado antes de esta versión todavía lo
  relanza: `doctor` lo dice y `local-delegate service install` renueva la definición. Cuando la
  causa no está a la vista de la terminal (el host solo en el entorno del servicio), `update` y
  `service start` enseñan lo último que el daemon dejó en su log de errores
  ([Solución de problemas](docs/wiki/Troubleshooting.md#el-daemon-no-arranca-tras-actualizar-a-la-0590-o-posterior)).
  Para escuchar sin token solo valen `localhost` y una dirección de loopback literal: otro nombre,
  como `localhost.localdomain`, depende de lo que conteste el resolvedor.
- **`python -m local_delegate.web.metrics` solo escucha en loopback.** Esa entrada de desarrollo no
  monta la puerta del puerto: con token puesto servía el panel fuera de la máquina sin pedirlo.
- **`doctor` y `local_status` dicen que el puerto no se sirve** (fuera de loopback sin token), como
  error y no como aviso, también con extensiones instaladas; y distinguen el caso de un token guardado
  que el proceso todavía no tiene.
- **`doctor` avisa si el puerto escucha fuera de loopback, con token, y `LOCAL_DELEGATE_ALLOWED_DIRS`
  está vacía**: quien tenga el token lee con las tools cualquier fichero que no esté en la lista
  protegida. También avisa de un token de menos de 16 caracteres y de un daemon registrado fuera de
  loopback cuando el entorno no tiene token (un daemon anterior sigue abierto hasta reiniciarlo).
- **Una referencia a una variable sin expandir no vale como token**: `$LOCAL_DELEGATE_WEB_TOKEN` y
  `%LOCAL_DELEGATE_WEB_TOKEN%` se descartan igual que `${…}` y `{env:…}`; tomadas como token
  serían un texto que cualquiera adivina.

## [0.58.2] - 2026-12-26

### Corregido

- **`service stop`, `service uninstall` y el reinicio de `update` paran el daemon aunque otro programa
  escuche en el mismo número de puerto por otra interfaz** (un túnel o una VPN, por ejemplo). En la
  0.58.1 la comprobación nueva miraba solo al primero de la lista y se negaba a terminar el daemon.
  Lo mismo para llama-swap en `update --restart-backend` (#822).
- El aviso de que el daemon se niega a escuchar sin token salía dos veces en la consola al correr en
  primer plano.

### Cambiado

- `doctor` dice que el daemon no arrancará cuando una extensión exige credencial en el puerto, no hay
  token y `LOCAL_DELEGATE_WEB_HOST` está fuera de loopback, y lo marca como error.
- La firma del SBOM usa `actions/attest`: `actions/attest-sbom` quedó obsoleta.

## [0.58.1] - 2026-12-26

### Añadido

- **`local-delegate service stop` y `service start`**: paran y arrancan el daemon de verdad, y lo
  confirman. Úsalo antes de reinstalar la herramienta: en Windows, apagar solo la tarea programada
  dejaba el proceso vivo y la reinstalación fallaba con «Acceso denegado». `service uninstall`
  también para el daemon antes de quitar el servicio, y no lo quita si sigue en marcha. Sin servicio
  registrado también para un daemon lanzado a mano, y si el puerto lo ocupa otro programa sale con 1
  (#820).

### Cambiado

- **Panel**: la sección «Máquina» sube justo debajo del bloque principal de ahorro, lo que venía
  después pasa a una sección «Desglose», y los desplegables tienen flecha propia con aire a la derecha.
- **Chart.js 4.6.4** en el panel (antes 4.5.1), bajado del paquete oficial de npm y con su
  integridad comprobada.

### Seguridad

- El panel no se puede incrustar en un marco de otra página (`frame-ancestors 'none'`).
- **El daemon no arranca fuera de la máquina sin token del puerto cuando una extensión exige
  autenticación** (o no cargó). Antes escuchaba, y solo entraba quien traía un token de la
  extensión. Si usas una extensión así con `LOCAL_DELEGATE_WEB_HOST` fuera de loopback, define
  `LOCAL_DELEGATE_WEB_TOKEN` antes de actualizar; `doctor` lo avisa. Vale también para la web del
  modo stdio. Sin una extensión así, publicar en la red local sin token sigue permitido, con su
  aviso.
- **`service stop`, `service uninstall` y `update` solo terminan el proceso que de verdad tiene el
  puerto del daemon**: el pid que contesta se comprueba antes de mandarle ninguna señal.
- Todas las acciones del flujo de publicación van fijadas por commit, también `checkout` y
  `setup-uv`, y un test lo exige.
- El daemon ya no sirve las páginas de documentación automática (`/docs`, `/redoc` y
  `/openapi.json`): cargaban ficheros de un tercero y no llevaban la política de contenido del panel.
- La caché de un año del panel queda solo para los ficheros con huella de contenido en el nombre; el
  resto se vuelve a pedir.

### Documentación

- El cuestionario de seguridad (`docs/trust/vsaq.md`) se contrastó respuesta por respuesta con el
  código: se corrigieron dos respuestas falsas y siete incompletas.

## [0.58.0] - 2026-12-25

### Añadido

- **Puntos de extensión**: otros paquetes instalados en el mismo entorno pueden añadir
  autenticación por persona o máquina, guardas de llamadas, receptores de eventos, políticas de
  ficheros, rutas web y subcomandos, con el grupo de entry points `local_delegate.extensions`
  ([Extensiones](docs/wiki/Extensions.md)). Una identidad que no es administradora solo llega a las
  rutas registradas para su tipo.
- **Políticas de ficheros**: un `.local-delegate-policy.toml` puede bloquear rutas (`block`) o
  limitarlas a un backend propio (`local_only`), en modo `enforce` o `report`. El núcleo no trae
  evaluador de políticas: lo pone una extensión.
- **Puerta de política en los clientes**: cuando hay un evaluador instalado, una extensión que no
  cargó o la política es obligatoria en la máquina, `install` y `update` registran un hook en Claude
  Code y Codex que consulta la política antes de leer un fichero; el mod de lectura tampoco resume lo
  bloqueado. En Codex hay que aprobarlo en `/hooks`. Sus límites están en
  [Seguridad](docs/wiki/Security.md).
- **`doctor` comprueba las extensiones y la puerta de política** (ya son 45 comprobaciones), y
  `local_status` lista las extensiones instaladas.
- **`LOCAL_DELEGATE_PROBE_TIMEOUT_S`** fija cuánto espera el hook de lectura al backend antes de
  darlo por caído (de 0.1 a 10 segundos). `doctor` avisa si el valor no sirve.
- **Página de seguridad** en la wiki y `SECURITY` en inglés y español: qué sale de la máquina,
  modelo de amenaza y cómo verificar una versión.
- **Página de seguridad en la web pública**, en español e inglés: un dibujo de qué sale de la máquina
  y qué no, las órdenes para verificar una versión y cómo avisar de un fallo. El enlace «Seguridad»
  del pie y de la barra lleva ahora a ella, y ella a la página completa de la wiki.
- **SBOM CycloneDX y attestations de procedencia** en cada versión publicada, para comprobar con
  `gh attestation verify` de dónde salió el paquete.
- **`/api/stats` trae `series`** (por día, por herramienta, por modelo, por origen del input y la
  latencia media) y acepta `tz_offset_min`, el desfase de la zona en minutos, para agrupar por día.

### Cambiado

- **Una política `local_only` exige declarar el backend como propio**, con
  `LOCAL_DELEGATE_BACKEND_KIND=llama-swap` o, si está en esta máquina,
  `LOCAL_DELEGATE_BACKEND_ORIGIN=local`. Que la dirección parezca local no basta.
- **`update` conserva los paquetes añadidos al entorno de `uv tool`** (`--with`), como las
  extensiones. Si alguno no se puede escribir en un comando, lo dice en vez de proponer uno que lo
  perdería.
- **La web pública está rediseñada**: dibuja el ahorro con hojas que se pueden contar (133 de un
  fichero de 40 000 tokens frente a la única que vuelve), en claro y oscuro, y se lee completa sin
  JavaScript. Las páginas de servicios comparten encabezado y diseño con la portada.
- **La web se construye con Astro y Tailwind** desde `frontend/`, un workspace de pnpm con los
  estilos compartidos en `packages/ui`; sustituye a la carpeta `site/`. La versión sigue saliendo
  de `pyproject.toml`, y la cifra en dólares, de la tabla de precios del paquete.
- **El panel del daemon está rehecho con Astro y Tailwind**, con un orden nuevo: ahora, ahorro,
  detalle y máquina. Las gráficas se calculan en el servidor sobre todo el rango, la política de
  contenido es más estricta y se sirve sin conexión, con su tipografía empaquetada. Si la salida
  construida falta, la raíz responde 503 y dice cómo arreglarlo; `/api/*` sigue respondiendo.

### Retirado

- **`LOCAL_DELEGATE_WEB_FONTS`** ya no tiene efecto: el panel no carga fuentes de fuera. `doctor`
  avisa si sigue puesta.

### Corregido

- **Una tool de texto que entra en bucle ya no entrega el bucle.** Si el final de la respuesta del
  modelo repite la misma línea, frase o bloque cuatro veces o más, se recorta a la primera copia y,
  cuando la salida se cortó por `max_tokens` o el bucle ocupa más de un tercio, se reintenta una vez
  con freno a la repetición. El resultado lleva un aviso que lo dice. Vale para `local_summarize`,
  `local_explain_code`, `local_lint_summary`, `local_translate`, `local_delegate`,
  `local_commit_msg` y cada trozo de una entrada troceada (#807). La entrada dice cuánta repetición
  es legítima: lo que ella repite se conserva tantas veces como lo repite, y una traducción puede
  llevar tantas filas iguales seguidas como su original. En `local_boilerplate` y
  `local_describe_image`, donde filas iguales pueden ser lo pedido, solo cuenta como bucle la
  respuesta que agotó `max_tokens` repitiendo.
- **`doctor` lee bien el lanzador del daemon en Windows.** La tarea programada se consulta sin
  depender de la página de códigos de la consola (una ruta con tilde ya no se pierde ni tumba el
  chequeo) y una línea comentada con `@rem` no cuenta como activa.
- **En macOS, `doctor` ofrece el puente de Claude Desktop** y avisa de un token escrito en su
  configuración aunque el fichero sea privado: `install --desktop` ya lo quitaba, pero el
  diagnóstico lo daba por bueno.
- **`doctor` avisa de nombres retirados también en el lanzador del daemon** (tarea programada,
  LaunchAgent o unidad de systemd y sus scripts) y en el `settings.local.json` de cada proyecto.
- **En Codex, un `tail`, `head` o `Get-Content` que trae el 80 % o más de un documento grande cuenta
  como lectura completa** y recibe el mismo trato que un `cat`, en vez de pasar como lectura parcial.
- **El resumen local ya no cambia en silencio el número de filas de una tabla.** El programa cuenta
  las filas de datos, se las da ya contadas al modelo y, si el resumen dice otro total, avisa con el
  correcto. Las cifras escritas con letra (de cero a cien, en español y en inglés) se comprueban como
  las de dígitos (#817).
- **El plural de una sigla ya no se marca como término inventado**: «GPUs» con «GPU» en la entrada no
  lleva aviso (#818).
- **`local_extract` ya no corta un campo que pide una tabla o una lista.** Un campo cuyo nombre pide
  filas, tabla o lista recibe más presupuesto de salida y, si aun así la respuesta se corta por
  `max_tokens`, se repite una vez con el tope; si sigue cortada, lo dice el resultado (#819).

### Seguridad

- **El frontend deja fuera `svgo`** (lo trae Astro para una optimización de SVG que la web no usa) y con
  él `css-select`, `css-what` y `domutils`, que tenían nueve avisos de seguridad abiertos y cuyas
  versiones corregidas `svgo` aún no acepta. La web construida no cambia.
- **Una extensión instalada que no carga no se ignora**: el puerto exige credencial, los ficheros de
  política bloquean y `doctor` lo marca como error.
- **El modelo no puede escribir un fichero de política** con las tools de local-delegate, y la puerta
  impide que el asistente lo cambie o que desactive la puerta desde los ajustes del cliente.
- **La puerta protege también lo que una extensión guarda en la carpeta de datos** (`<nombre>/` y
  `<nombre>.toml`, con el nombre de su punto de entrada): el asistente no puede borrar ni rehacer su
  registro de auditoría ni cambiarle el rol. Tampoco puede mover ni borrar la carpeta de datos,
  `local_boilerplate` no escribe ahí (lo comprueba antes de la inferencia y otra vez justo antes de
  escribir), y la carpeta se reconoce por lo que es y no por cómo se escribe su ruta (`\\?\C:\…`,
  nombres cortos de Windows, un enlace o una unión, otra combinación de mayúsculas).
- **Con una política en uso, la puerta niega lo que no entiende.** Una orden que no se pudo analizar
  entera se niega salvo que lo que falte sea solo lectura. La carpeta de datos no admite copias
  encima, enlaces ni otro nombre de unidad, y tampoco se mueve ni se borra por tubería, `xargs`,
  `find`, un bucle, `robocopy`, `rsync`, `git` u otro servidor MCP. Las rutas escritas con variables
  del sistema (`$HOME`, `$env:LOCALAPPDATA`, `%APPDATA%`) y las órdenes que llegan a un intérprete
  por tubería también se analizan. Límite que queda: la puerta analiza órdenes, no aísla el sistema;
  un programa propio o un enlace duro la esquivan.
- **La puerta sigue la orden aunque no nombre la carpeta ni el programa.** Entrar en la carpeta de
  datos y extraer, descargar o borrar «aquí» cuenta como escribir en ella; también lo que `git` hace
  en la carpeta de `-C`, `GIT_DIR` o `GIT_WORK_TREE`, la edición en masa desde una carpeta superior y
  una orden guardada en una variable o entregada a `eval`, `Invoke-Expression`, `Start-Process` o un
  `scriptblock`. `cmd /c "cd /d …"`, el prefijo `FileSystem::` y las comillas tipográficas de
  PowerShell ya no abren la lectura de un fichero bloqueado. Las tools `Monitor`, `MultiEdit` y
  `NotebookEdit` pasan por la puerta: tras actualizar, `local-delegate update` la reinstala. Con una
  política en uso, un programa o una ruta que no se pueden resolver se niegan. Límite que queda,
  escrito en la wiki: un programa con lenguaje propio (`python -c`, `awk`, `sed` con su orden `w`),
  un script que se escribe y luego se ejecuta, `ssh` y `docker`.
- **Quien no usa políticas no ve bloqueos nuevos:** sin política en uso, la puerta ya no niega por
  agotar su plazo ni por no poder mirar una carpeta superior, ni al leer `nul` o `/dev/null`, y no
  consulta el disco para rutas de red (una ruta de red inexistente tardaba más de un segundo).

### Interno

- Bancos de medición en `scripts/` (escapes de lectura, medición de control y citas),
  `medir_enfriamiento.py` retirado en favor de `measure_cooldown.py` (con `--json` en UTF-8) y el
  vigilante de precios decide por el check `ci-gate`.
- **La puerta de política no carga lo que no usa**: sin política en uso ya no importa `dataclasses`,
  `inspect`, `pathlib` ni el clasificador de lecturas. En Linux una orden de consola pasa de 2,0 a 0,6
  arranques de Python, y un test fija la lista de módulos.
  La huella de telemetría de los hooks de lectura cubre también `command_words.py`, donde viven
  ahora parte de sus reglas.
- **Los tests de navegador vuelven a correr en Windows**: desde la 0.57.0 la suite aislaba
  `LOCALAPPDATA`, Playwright dejaba de encontrar su navegador y los 67 tests del panel se saltaban sin
  avisar. La suite recuerda ahora dónde está el navegador.

### Dependencias

- `mcp` 2.4.1, `fastapi` 0.168.4, `httpx2` 2.18.1, `filelock` 4.7.0, `uvicorn` 0.58.0,
  `opentelemetry-api` 1.46.1 y `platformdirs` 4.14.10; de desarrollo, `pytest-xdist` 3.9.0,
  `playwright` 1.66.1 y `ruff` 0.17.8 (#787, #788, #789, #790, #797, #809, #810, #811, #812, #813).

## [0.57.6] - 2026-12-16

### Corregido

- **`doctor` y `update` proponen en macOS el servicio del Llavero atado al backend actual**
  (`local-delegate-remote@<origen>`) y avisan si la entrada vieja está atada a otro host. Antes
  proponían reescribir `local-delegate-remote`, que seguía atada al backend anterior y no
  arreglaba el aviso (#791).
- **La línea de estado y el panel de Claude Desktop dicen cuántas delegaciones son de imagen**,
  cuyo ahorro no se mide: «29 delegaciones (29 de imagen, sin ahorro medido) · 0 tokens
  ahorrados» en vez de un 0 a secas. `/api/stats` lo expone en `total.image_calls` (#793).
- **La suite del mod pasa también con Claude Code 2.1.348**, que dibuja su propia banda debajo de
  la del mod (#794).

### Cambiado

- **El paso de delegación de cada subagente depende de un hecho comprobable**: solo se añade si el
  encargo exige leer un fichero de más de ~200 líneas o una salida larga. Cambian el bloque de
  memoria, la skill `local-delegation` y los textos de los hooks de subagente (#792).

## [0.57.5] - 2026-12-11

### Corregido

- **`local_summarize` reconoce cifras equivalentes** como `80`, `80,00` y `80.00`, sin asumir
  qué significa un separador ambiguo (#772).
- **`local_extract` comprueba los recuentos de un array en la raíz del JSON.** Corrige los totales
  inequívocos y avisa si no puede verificar un recuento más específico en vez de adivinarlo (#773).
- **`local_describe_image` pide evidencia visual antes de afirmar que la interfaz es oscura o
  que hay texto recortado**, y avisa cuando esas conclusiones no se han verificado (#774).
- **Las delegaciones esperan turno antes del envío si el modelo local declara una sola plaza.**
  Una llamada exitosa de al menos 20 minutos incluye un aviso de duración incluso si se
  desconoce la capacidad del backend (#775).
- **Los HTTP 401 del backend distinguen una cabecera de autorización ausente de una petición
  que el backend rechazó pese a llevarla**, sin exponer la credencial (#776).
- **El panel depura llamadas locales terminadas que quedaron en el archivo por contención**
  y el daemon descarta entradas huérfanas al arrancar (#777).

### Dependencias

- `httpx2` 2.17.1 (con `httpcore2` 2.17.1), `uvicorn` 0.55.0, `opentelemetry-api` 1.45.3 y
  `platformdirs` 4.14.9; de desarrollo, `playwright` 1.65.3 (#778, #779, #780, #781, #782).

## [0.57.4] - 2026-12-01

### Corregido

- **`install` reinicia el daemon de servicio que sigue sirviendo la versión anterior.** Si el daemon (LaunchAgent, tarea programada o systemd) corre otra versión que el paquete, `install` lo reinicia como hace `update`, sin tocar el backend; con `--dry-run` solo lo dice, y no arranca un daemon que no estaba en marcha (#769).

## [0.57.3] - 2026-12-01

### Corregido

- **`install` deja el autocompletado ya instalado en la versión del paquete.** Sin pedir
  `--shell-completion` otra vez ni mandar a `update`; no lo instala en un shell que no lo tenía (#765).
- **El cotejo de precios ya no marca fuera de banda las sesiones antiguas de Sonnet 5.5.** Claude Code cobró la lectura de caché a 0,20 USD/MTok en las sesiones que empezaron antes del 2026-10-09 y a 0,10 desde el 2026-10-12; `prices.json` admite ahora precios con vigencia por fecha (`history`), elegidos por el inicio de la sesión de cada fila. Entre el 2026-10-09 y el 2026-10-11 no se sabe cuál aplicó y la banda admite las dos tarifas; una fila sin fecha también. La tabla actual no cambia, así que las filas recientes se juzgan igual que antes (#761).

## [0.57.2] - 2026-12-01

### Corregido

- **`install` actualiza el plugin de Claude Code ya instalado.** Si el plugin está en otra versión,
  `install` refresca el marketplace y lo actualiza, como hace `update` (#758).
- **`service install` en macOS espera al `bootout` y reintenta el `bootstrap`.** El error 5 justo tras
  descargar el servicio ya no deja el daemon parado (#759).
- **`doctor` aparta los clientes de prueba que llegan por `mcp-remote` y cuenta `mcp-remote` una sola
  vez** con el número de versiones anteriores (#760).
- **`recompute-cost` enseña el coste y la banda de las primeras filas fuera de banda**, para distinguir
  un precio viejo de un recargo sin abrir los transcripts (#761).

## [0.57.1] - 2026-12-01

Versión de parche: arreglo de la etiqueta de los modelos de respaldo en el panel y retirada de la
demo animada (PR #757).

### Corregido

- **El panel ya no marca «sin rol» a los modelos de respaldo de un rol.** `/api/status` lleva ahora
  `fallback` (los modelos de cada cadena de respaldo) y la sección «Backend» los etiqueta como
  «respaldo de <rol>» (#756).

### Eliminado

- **Se quita la demo animada de la web y del README.** El GIF de 30 s (`docs/assets/demo.gif`) y
  su grabador (`scripts/record_demo.py`) salen del repo; la web ya no copia el GIF al publicarse y
  el README conserva la captura fija del panel.

## [0.57.0] - 2026-12-01

Versión menor: el rol `long` cambia de modelo por defecto y llegan los backends de pago y propios,
el servicio del daemon, las citas con línea y los trabajos en segundo plano. Cierra #733 a #739,
#743 y #747 a #753 (PR #742).

### Cambiado

- **El rol `long` usa por defecto Qwen3.8 27B (`qwen38-27b`), con `gemma4-26b-a4b` como primer
  respaldo.** Un paso de la cadena que el backend no sirve ya no la corta: se sigue al rol `code`.
  Si tu catálogo de llama-swap no tiene la entrada, vuelve al modelo anterior con la variable de
  modelo del rol `long`.
- **`code` en Inkling 2 Mini también en el perfil de OpenRouter.**
- **Turno común con tope de equidad** entre clientes (apagable en la config) y **llamadas idénticas
  en vuelo fusionadas** en una sola; la clave de fusión lleva el interruptor de la delegación del
  cliente.
- **Telemetría de hooks por meses** (`telemetry-AAAAMM`), con lectura del fichero único anterior.
- **El mod ya no reescribe `hook-failures.jsonl`** y su prefiltro ignora heredocs y textos
  entrecomillados.
- **`doctor` pasa a 43 comprobaciones**: avisos de host fuera de loopback sin token, números mal
  escritos, nombres retirados en `settings.local` y `~/.claude.json`, y auditoría de la Mac (clientes
  de prueba aparte, sello viejo, restos con nombres antiguos, clave en dos servicios).
- **README en inglés con selector a `README.es.md`**, web del proyecto en `site/` (con servicios en
  es y en) y GIF de demo de 30 s.

### Añadido

- **Backends de pago y propios** (`install --provider`, OpenRouter, Scaleway o custom): 429 con
  `Retry-After`, 402 claro, `usage.cost` en el log, sin sondeo ni nombre de máquina a lo que no es
  llama-swap, retención cero y plazo de conexión; el panel y `local_status` según el tipo de backend,
  con gasto real y precios remotos.
- **`setup --detect`, `setup --local`, `setup --serve` y `setup --join`**: camino todo local con
  descarga fijada y verificada por SHA-256 (también las DLL de CUDA en Windows), y servidor propio
  con la clave en un fichero `0600` y en el almacén del sistema.
- **`local-delegate service install|uninstall|status`** en Windows, macOS y Linux.
- **`local-delegate on|off`**: interruptor general de la delegación.
- **Credenciales en el almacén del sistema** (token del puerto y claves) y
  **`local-delegate token --header`** con `headersHelper` para retirar el token en claro.
- **Subcomandos `summarize`, `commit-msg` y `lint-summary`** que llaman al daemon.
- **Citas con su línea** en `local_summarize` y `local_extract`, calculadas por programa; el
  transcript JSONL de Claude Code y Codex se condensa por programa antes de resumir (#749).
- **Trabajos en segundo plano** para las tools de lectura con `local_job`.
- **Prefiltro estructural de JSON y YAML de bloque** en `local_extract`.
- **Hooks**: aviso al terminar un subagente, sugerencia de volcar tests y lint a fichero, medición
  de lecturas que escapan, y empujón al subagente por `PreToolUse` sobre `Agent` (apagable y marcado
  en el log). `install --agents` elige subagentes con tools explícito.
- **`install --desktop` también en macOS** y panel de dashboard para Claude Desktop con inventario
  de superficies.
- **Atribución**: ventana de prueba automática para clientes de prueba conocidos, `caller_kind mod`,
  versión y marca de instrucciones ajenas en cada fila del log.
- **Laboratorios y medición** (para quien desarrolla): batería de fidelidad de las tools de texto,
  laboratorios de modelos por rol, del verificador y de commits a ciegas, tabla de delegaciones
  ofrecidas, aceptadas y rechazadas, y corte de P-4 por versión.
- **Check de documentación bilingüe** (`scripts/check_bilingual_docs.py`) y regla de release.

### Corregido

- **`local_summarize` con `focus`** (#733, #752): ya no presenta como hechos del documento términos
  que solo están en el foco, y avisa si el foco pedía omitir cifras y salen igualmente, o si hay
  secciones solapadas o sin datos.
- **`local_summarize` troceado** (#739): respeta `max_words`, no cuela «No se ha proporcionado ningún
  fragmento» ni degrada secciones a palabras sueltas.
- **`local_extract`** (#735, #736, #748): valores cruzados entre campos de un JSONL, elección del
  candidato que no corresponde al campo y subárboles aplanados a listas de claves; ahora lo avisa o
  lo evita. Las citas no citan cifras de un dígito ni campos de recuento.
- **`local_lint_summary`** (#738): los recuentos por módulo de `unittest -v` los da el programa.
- **`local_explain_code`** (#737): el 500 del rol `code` con un `.py` de unos 31 KB ya no cae al
  respaldo desde el primer trozo.
- **`local_translate`** (#750): un README de unos 46 KB ya no agota el plazo en el primer trozo.
- **`doctor`** (#743): ya no termina con `UnicodeEncodeError` si la salida va a una tubería cp1252 en
  Windows. El aviso de `read_timeout` nombra los procesos de cómputo ajenos en la misma GPU.
- **`benchmark`** (#734, #747): `--n-cpu-moe` cambia la configuración medida y `--probe-process`
  sin `.exe` encuentra el proceso.
- **Codex en Windows** (#751): la CLI no corre dentro del sandbox de Codex («uv trampoline failed to
  canonicalize script path»); `doctor` lo explica y se usan las tools MCP.
- **El perfil de 24 GB** da a `long` más contexto que el de 16 GB.

### Seguridad

- **Las citas y el cuerpo del resumen tapan los valores con forma de secreto** (#753): se conserva el
  nombre y la línea, y el valor ya no se repite en el texto del resumen de un fichero leído por
  `path`.
- **Las llamadas fusionadas ya no se comparten entre clientes** con distinto interruptor del plugin.
- **Credenciales**: token y claves en el almacén del sistema y `setup --serve` con la clave en un
  fichero `0600`; sin sondeo ni nombre de máquina hacia backends que no son llama-swap.

### Limitaciones conocidas

- **Perfiles de 8 y 12 GB de `setup`**: los roles `long` y `code` los sirve el modelo pequeño del
  perfil mediante alias de llama-swap con los nombres por defecto, así que el log y el panel
  muestran `qwen38-27b` e `inkling2-mini` aunque responda `gemma3-4b` o `gemma4-12b`. Además,
  `local_describe_image` no está disponible en esos perfiles (ver la wiki, «Local, API o GPU
  alquilada»).

### Documentación

- Wiki bilingüe al día (`setup`, backends de pago, `service`, citas, trabajos) y versiones de
  llama.cpp recomendadas.

## [0.56.0] - 2026-11-29

### Cambiado

Versión menor: cambia el modelo de código por defecto (#740).

**Cómo actualizar.** El rol `code` pasa a `inkling2-mini`, que necesita **llama.cpp b12828 o
posterior** y la entrada `inkling2-mini` en el catálogo de llama-swap (`config.yaml`). Si no la
tienes, vuelve al modelo anterior con `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`; `doctor` lo
propone en «modelo de cada rol» cuando tu backend sirve `qwen36-35b-a3b` y no el nuevo. La versión
de llama.cpp recomendada por `doctor` pasa de b10909 a b12845.

- **El rol `code` usa por defecto `inkling2-mini` (Inkling 2 Mini), en lugar de `qwen36-35b-a3b`**
  (SDD `code-role-inkling`). Medido el 2026-11-29 con llama.cpp b12845: explicar código, 10 de 11
  frente a 3 de 11; generar funciones y JSON con schema, igual. Es unas 4 veces más lento al
  explicar (~38 s frente a ~9 s) y necesita llama.cpp ≥ b12828. **Si tu catálogo no tiene esa
  entrada**, vuelve al anterior con `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`; `doctor` lo propone
  si tu backend lo sirve. `qwen36-35b-a3b` sigue permitido en `local_delegate`, la afinidad y las
  cadenas de respaldo.
- **Valores de modelo** (origen `model`): un modelo que razona siempre trae los suyos, por debajo del
  fichero y de la variable. `inkling2-mini` trae `enable_thinking on`, `reasoning_budget_tokens
  4096`, `reasoning_effort minimal` y `temperature 1.0`; el presupuesto se suma al tope de cada
  llamada (`local_explain_code` pasa de 700 a 4 796), viaja con el modelo destino (el respaldo no
  lo recibe; `long` → `code` sí) y no se apaga por el control de contexto. `backend-params show`,
  `doctor`, `local_status` y el panel muestran el origen.

- **El ruleset de `main` ya no exige `test (macos-latest)` por nombre**: lo cubre `ci-gate`, que lo
  da por bueno con aviso solo cuando GitHub no le asigna máquina. `scripts/setup_repo_security.sh`
  deja de añadirlo por defecto.
- **El CI deja de dar rojos sin fallo de código** (SDD `ci-root-cause`). Sale del análisis de 400
  corridas del 2026-11-03 al 2026-11-23; una regla por causa, no un parche por test:
  - `ci-gate` da por bueno, con aviso, una pata de macOS `cancelled` **sin runner asignado y sin pasos**
    (macOS sin máquina: 31 de los 90 rojos del gate). Un cancelado que llegó a correr, o un
    `timed_out`, sigue fallando.
  - Los tests de coste miden **crecimiento** entre dos tamaños con `tests/perf.py`
    (`perf_counter_ns`, 50 ms por lado, techo `size_ratio ** 1.5`), llevan `@pytest.mark.perf` y
    corren en un job `perf` propio, en Ubuntu, sin `-n` y con un reintento. Se acabaron los topes en
    segundos y `process_time`.
  - Los tests que esperan a daemons, sockets o plazos reales llevan `@pytest.mark.real_io` y corren
    en un paso propio de los tres sistemas, en serie y con un reintento. El job `test` sube a 25 min
    (firma de un cuelgue fantasma: 30:00).
  - `tests/test_timing_marker_guard.py` falla si un test compara un reloj con un tope sin `perf`
    o `real_io`, o si aparece `process_time` en `tests/`.
  - Un pwsh que aborta al arrancar (imagen del runner) salta sus tests con su versión y la guarda
    de shells exigidas avisa en vez de fallar.
  - `scripts/check_local.py` en pre-commit: huellas de los hooks, versión de la captura, nombres en
    español y catálogo de textos fallan en local. `bump_version.py X` regenera siempre huellas y
    capturas (`--no-capture` para saltarlo) y `release.py` no publica con ellas viejas.
  - La descarga del navegador de Playwright se reintenta (`scripts/ci_retry.sh`).
  - `scripts/check_main.py`, tras mezclar: checks del último commit de `main` y alertas abiertas de
    CodeQL en `main`.

## [0.55.0] - 2026-11-23

### Cambiado

Versión menor: cambia el modelo de visión por defecto (#699, #721).

**Cómo migrar.** Si tu catálogo de llama-swap no tiene la entrada `qwen36-35b-a3b-vision`, pon
`LOCAL_DELEGATE_MODEL_VISION=gemma4-12b` (o añade la entrada: ver `docs/recipes/llama-swap-vision.md`).
`local-delegate doctor` lo avisa en «modelo de cada rol» cuando tu backend sirve `gemma4-12b` y no
el modelo nuevo.

- **El modelo de visión por defecto pasa a `qwen36-35b-a3b-vision`** (Qwen3.6 35B-A3B con
  `--mmproj`). En la medición de #699, ante una pregunta sugerente sobre capturas de UI, inventó 0
  de 9 defectos de layout; `gemma4-12b`, 5 de 9. Cuesta ~14 GB de RAM y ~11 GB de VRAM (frente a
  ~10 y ~9) y unos 30 s de carga en frío. `gemma4-12b` queda como alternativa ligera documentada
  para máquinas con menos VRAM. `local_describe_image` sigue sin medir: una captura no es una
  medición.
- **`doctor` propone la alternativa ligera** (`service.role_models`): si el modelo de visión no
  está en `/models` y `gemma4-12b` sí, da un aviso con el remedio; sin ningún modelo de visión, el
  rol sigue siendo opcional y la nota nombra el mismo remedio.
- **Panel: un modelo sin rol lo dice.** En la tarjeta «Backend», un modelo del backend que no usa
  ninguna tool lleva la etiqueta apagada «SIN ROL» («NO ROLE» en inglés) en vez de ir sin etiqueta.

### Corregido

- **Codex: el guard de escritura ve las escrituras de PowerShell, cmd y bash** (#724, de #670). En
  la prueba real con Codex CLI 0.171 en Windows, tras leer resumido un `.md`, el modelo lo editó con
  `[System.IO.File]::WriteAllText(...)` y la ruta en una variable (`$p = '….md'`) dentro de
  `exec_command`, y el guard no lo vio. Ahora `codex-tool-guard` rechaza con el mismo aviso que
  `apply_patch` la API de .NET (`WriteAllText`, `WriteAllLines`, `AppendAllText`, `Copy`, `Move`…,
  con la ruta literal, en variable o en `(Resolve-Path …)`), una ruta en una variable con un solo
  valor literal, `New-Item -Value`, `Clear-Content`, `Tee-Object`, las órdenes dentro de un bloque
  `{ … }` y las envueltas en `cmd /c`, `bash -c` o `powershell -Command`; las de antes (`>`, `>>`,
  `tee`, `sed -i`, `cp`, `mv`, `Set-Content`, `Out-File`…) siguen. Una lectura, una escritura a otro
  fichero o una ruta que no se puede saber sin ejecutar pasan, como siempre; la lista de lo que no
  ve está en la wiki («Resumen de lecturas y guard de escritura en Codex»). Del clasificador que
  comparten los hooks de Claude Code solo cambia cómo encuentra los here-strings (`@'…'@`): la
  expresión regular perezosa era cuadrática con muchos `@'` sin cerrar (unos 70 s con 200 000
  caracteres); ahora es lineal y encuentra lo mismo.
- **`local_lint_summary`: los recuentos por fichero y por código los da el programa** (#717). En la
  prueba de humo de la 0.54.0, con 4 avisos de ruff en dos ficheros, el resumen le puso a un
  fichero el F401 del otro y sus recuentos por fichero sumaban 5, sin aviso. Para los formatos que
  dicen el fichero de cada código (ruff/flake8 conciso, ruff completo, tsc), la respuesta termina
  ahora con una línea del programa («Recuentos del log…») con el total y los códigos de cada
  fichero y el recuento por código del log entero, y con un aviso cuando el resumen da otra cifra
  para un fichero o un código, o le pone a un fichero un código que el log no le da. Otros formatos
  (eslint stylish, pytest, logs de CI) salen como antes.
- **`local_lint_summary` y `local_summarize`: las líneas del programa van juntas y sin avisos de
  más** (revisión del #717). La línea de totales de tests (#715) iba detrás de los avisos y la de
  recuentos del lint delante; ahora las dos van tras el resumen, en ese orden, y los avisos cierran
  la respuesta. Y un párrafo sin sangría bajo un título de fichero (`### a.py`) ya no se compara
  con el total del log entero (con un código repartido en varios ficheros daba un aviso de más);
  una línea que nombra ficheros del log a media línea solo avisa si su cifra no es ni la de esos
  ficheros ni la del log.
- **`local_summarize` troceado: una sección vacía dos veces ya no deja su título en el cuerpo**
  (#691). Si una sección salía vacía en su trozo y otra vez en el reintento, su título se quedaba
  vacío en el cuerpo y además se nombraba en el aviso. Ahora sale una sola vez, en el aviso.
- **Codex en Windows: los hooks de local-delegate por fin arrancan** (#718). Codex lanza cada hook
  con la shell de la sesión (PowerShell en Windows) y nuestra línea empezaba por la ruta del
  intérprete entre comillas, que PowerShell rechaza con `ParserError`: ninguno de los cuatro hooks
  se ejecutaba. Ahora la ruta va sin comillas (sirve en PowerShell, cmd y bash); si lleva espacios,
  su nombre corto 8.3, y si la unidad no los tiene, `& '…'` para PowerShell. `doctor` avisa de una
  línea con la forma vieja. Tras `local-delegate update` hay que aprobar los hooks otra vez en
  `/hooks`, porque la línea cambió. El plazo de las tools MCP de Codex ya es de 300 s por defecto,
  así que `install` sigue sin escribir `tool_timeout_sec`.
- **Test inestable en Windows: `test_a_hostile_line_costs_linearly` mide el coste, no el reloj**
  (#727). Comparaba el tiempo de pared de una línea hostil corta y otra larga, y en Windows el
  reloj y la caché lo hacían fallar de vez en cuando. Ahora mide tiempo de CPU, cada ronda dura al
  menos 0,2 s, alterna pequeño y grande, se queda con el menor cociente y la línea va de 20 000 a
  200 000 caracteres. Solo cambia el test.

### Documentación

- La matriz de capacidades de Codex (`docs/wiki/Codex-capabilities.md`) pasa a «probado» en las
  filas de hooks, atribución por sesión y resumen de lecturas con guard de escritura, tras la prueba
  con Codex CLI 0.171 real en Windows (#669, #670, #718, #724).
- Cerrados los SDD que quedaban abiertos de jornadas anteriores (`codex-session-attribution` y tres
  más) y los de esta versión; `delegacion-precisa-y-fiable` sigue abierto hasta el corte de P-4
  (#725, #726).

## [0.54.0] - 2026-11-23

### Cambiado (incompatible)

Versión menor con un cambio incompatible: cambia la forma de un valor de `local_extract`.

**Cómo migrar.** Si tu código lee un campo de líneas de `local_extract` (un nombre como
`funciones_con_lineas`, `secciones_con_lineas`, `heading_line` o `ficheros_y_hunks_con_lineas`),
deja de parsear la cadena «X: líneas a-b» y recorre la lista: cada elemento trae `name`, `start` y
`end` (y `hunks` en un diff), y el valor puede ser `null`. Lo que no se pudo ubicar ya no llega como
línea dudosa: está en `_local_delegate.unlocated` con su motivo. Si mirabas
`_local_delegate.lines_unverified`, `outline_copies` o `diff_files`, usa `located` y `unlocated`,
que los sustituyen. Los demás campos no cambian de forma, salvo que ahora respetan su tipo (ver
#692 más abajo).

- **`local_extract`: las líneas de un campo de ubicación las calcula siempre el programa, con
  una forma nueva** (#694, #696, #697, #698). Con `path`, un campo que pide líneas
  (`funciones_con_lineas`, `secciones_con_lineas`, `heading_line`, `ficheros_y_hunks_con_lineas`)
  ya no devuelve la cadena «X: líneas a-b» escrita por el modelo, sino una lista de
  `{"name", "start", "end"}` (con `hunks` en un diff cuando se piden), en orden de fichero, o
  `null`. Un índice del fichero (Python, TS/JS, Markdown, diff, ids `REQ-NNN`) contesta solo, sin
  llamar al modelo, cuando el nombre dice qué quiere; si no, el modelo elige nombres de ese índice
  o copia un trozo literal de una línea y el programa lo busca exacto. Ningún número del modelo
  llega al valor. Antes y después:

  ```json
  "funciones_con_lineas": "StepsPanel.onSaveOrder: líneas 317-321"
  "funciones_con_lineas": [{"name": "StepsPanel.onSaveOrder", "start": 317, "end": 321}]
  ```

  Claves nuevas en `_local_delegate`: `located` (cómo se contestó cada campo) y `unlocated` (los
  elementos sin ubicar, con su motivo y, si hay varias, sus líneas candidatas). Se retiran de
  extract `lines_unverified`, `outline_copies` y `diff_files`. El modelo ya no ve números de
  línea; un campo de ubicación que necesita modelo va al rol `code` o `long`, nunca al mecánico
  (`role_reason` con `"reason": "location"`). Arregla líneas equivocadas sin aviso y rangos
  buenos marcados como dudosos (#694, #696), un `null` en un parche con un nombre de campo no
  previsto (`lista_de_ficheros_con_sus_lineas`, #697) y el JSON cortado o los rangos sin nombre
  en un `.ts` grande (#698).
- **`local_extract`: cada campo tiene su tipo en el esquema JSON** (#692). Un campo que pide
  varias cosas (`tres_reglas_desactivadas`) ya no admite un booleano; solo una pregunta
  (`tiene_tests`) es sí/no. Un valor que no cuadra tiene un reintento; si sigue sin cuadrar,
  queda `null` y va en `_local_delegate.type_mismatch_keys`, con aviso. El tope de salida se
  calcula por campo (de 512 a 4096 tokens) en vez de 512 fijo.

### Añadido

- **Claude Fable 5.2 tiene precio en la tabla del paquete (#689).** El vigilante semanal de precios
  vio el modelo nuevo en la página oficial; `prices.json` recoge sus cifras (8 USD por millón de
  tokens de entrada, 40 de salida, 10 y 16 de escritura de caché a 5 min y 1 h, y 0,20 de lectura),
  con la familia de tokenizador nueva y soporte de `effort`, comprobados en la ficha del modelo.

### Corregido

- **Resumen de salidas de tests: totales y versión por programa, y sin avisos falsos de totales**
  (#714). `local_summarize` y `local_lint_summary` terminan con una línea escrita por el programa
  con los totales del runner (pytest, jest, cargo) tal como los da, y la versión de Python y de
  pytest de la cabecera: en vivo el modelo escribió «Python 3.11.5» por 3.11.15 y «Veintiocho»
  pruebas por 216. Si el resumen nombra otra versión de Python, sale un aviso. El aviso del #684
  deja de saltar sobre resúmenes fieles: la coma y una cifra en letras cortan la negación, y
  «errores» solo se compara con los `error`/`errors` del runner («1 falló, sin errores» sobre
  `1 failed` ya no avisa); el aviso cita la línea del runner que cuenta la categoría negada.
- **Codex: una lectura literal levanta siempre el guard de escritura** (#707). Con el interruptor
  de lectura apagado (`LD_HOOK_READ_BLOCK=0`, `~/.claude/local-delegate-block-off`), el backend
  marcado caído o una escritura en el mismo comando, `codex-tool-guard` dejaba pasar la lectura sin
  apuntarla, y `apply_patch` sobre un fichero resumido se rechazaba en bucle. Además: solo se
  deniega un comando que sea solo lecturas de un fichero (con varios ficheros o una tubería como
  `| cat` o `| grep` pasa con la nota); todos los tramos de un comando compuesto suman al 80 %;
  `| Select-Object -Skip N -First M` cuenta las líneas N+1..N+M (también en Claude Code); el plazo
  de 150 s del resumen es total y no por petición; una lectura MCP no levanta el guard (ahora lo
  dice la wiki); y el estado de `codex-read/` sin uso en 30 días se borra. De la revisión de
  seguridad: una cabecera de parche con espacios delante sigue guardada, una lectura cuya salida
  acaba en un fichero (`| head > out`, `| Out-File`) no levanta el guard, y el troceado de comandos
  (compartido con Claude Code) ya no tarda minutos con miles de `\"` fuera de comillas.
- **Codex: las rutas de un parche se sacan en tiempo lineal** (#706). Una cabecera de `apply_patch`
  con decenas de miles de espacios tardaba segundos (cuadrático); ahora son milésimas.
- **`local_summarize` troceado reintenta las secciones que faltan en vez de rellenarlas con
  «(sin resumir)»** (#691). Con el resumen por secciones y un documento que se trocea, las secciones
  que el modelo se saltó o dejó vacías se piden otra vez, una sola vez y juntas, en la misma
  operación (paso `sections_retry` del log), y entran en su sitio. Lo que siga faltando ya no sale
  en el cuerpo, ni repetido: el aviso lo cuenta y nombra cada título una vez. Si el reintento falla
  en el backend, se devuelve el resumen de antes con ese aviso. Con una sola llamada nada cambia.
- **`doctor` avisa si `local-delegate` está deshabilitado para el proyecto en Claude Code** (#705).
  Antes daba todo `OK` aunque `/mcp` lo hubiera deshabilitado y la sesión no tuviera las `local_*`.
  Ahora `MCP en Claude Code` da `[WARN]` si el servidor figura en `disabledMcpServers` o
  `disabledMcpjsonServers` del proyecto del directorio actual (o del ancestro más cercano con
  entrada) en `~/.claude.json`, con el remedio `/mcp` → `local-delegate` → habilitar. Solo lee esas
  dos listas; no escribe el fichero y `update` no lo toca.
- **Las tools de texto rechazan un fichero binario antes de llamar al modelo** (#693). Con `path` a
  una imagen, `local_extract` avisaba de que no era UTF-8, la leía como Latin-1, la partía en 6
  trozos y devolvía todos los campos a `null`. Ahora el lector común de `path` (summarize, extract,
  lint_summary, commit_msg, translate y explain_code) mira los bytes primero: una firma conocida
  (PNG, JPEG, GIF, WebP, PDF, ZIP, gzip, 7z), más de un 1 % de bytes nulos o más de un 10 % de bytes de control dan
  un error claro sin ninguna llamada al modelo; para una imagen, el error remite a
  `local_describe_image`. Los textos UTF-8, UTF-16 con BOM, Latin-1 y los logs con colores se
  siguen leyendo igual, también un log largo con un byte nulo suelto. Un UTF-16 **sin** BOM, que antes salía como basura, ahora da error y pide
  guardarlo como UTF-8.
- **`local_lint_summary` ya no cuenta dos veces el mismo fichero ni toma una URL por fichero**
  (#688). En la salida de pytest, la ruta relativa de la cabecera de `warnings summary` y la
  absoluta del mensaje cuentan como un fichero (con la ruta relativa); lo que está dentro de una
  URL (el enlace a la documentación del pie) no es un fichero, y los ficheros que pytest solo nombra
  en líneas de progreso sin fallos (también con colores, con `-v` y con `-v -n N`) ya no se le dan
  al modelo ni salen como «sin mencionar». Y si el modelo, que los lee en el propio log, aun así les
  da una entrada, el programa lo avisa debajo del resumen y dice qué ficheros sí reporta el log.
- **`local_lint_summary` avisa cuando el resumen inventa carpetas** (#690). El aviso de ficheros
  inventados aceptaba cualquier fichero cuyo nombre base estuviera en el log, así que agrupar
  `knowledge/glossary.md` bajo `projects/knowledge/` pasaba sin aviso. Ahora una ruta con carpetas
  tiene que estar en el log tal cual, y también una carpeta que el resumen nombre sola.

### Documentación

- La matriz de capacidades de Codex (`docs/wiki/Codex-capabilities.md`) está al día con la 0.53.0:
  la fila de hooks nombra los cuatro (`codex-prompt`, `codex-subagent-start`, `codex-tool-guard`,
  `codex-mcp-call`), y la atribución por sesión y el resumen de lecturas con guard de escritura
  pasan de «no disponible todavía» a «implementado, configurado», con «probado» pendiente de la
  prueba con Codex real (#669, #670, #671).
- Capturas del panel en claro y oscuro regeneradas con la columna «Codex» de «Quién delegó» (#669).

## [0.53.0] - 2026-11-16

Codex recibe la delegación casi como Claude Code y `local_extract` desconfía mejor de sus propias
respuestas. `install` pone en `~/.codex/hooks.json` cuatro hooks: el aviso de tarea mecánica, la
pista de cada subagente, el resumen de lecturas grandes con guard de escritura, y la nota que une
cada delegación a su sesión de Codex (columna «Codex» en el panel). `install --codex-direct-tools`
saca las tools de detrás de `tool_search`, y la wiki trae la matriz de lo que Codex tiene y no del
mod. `doctor` gana dos checks de Codex, `codex.hooks` y `codex.plugin` (37 en total), este último
para avisar del plugin de Claude Code importado en Codex, que no lo puede leer. `local_extract`
calcula por programa los ficheros y los hunks de un diff (`diff_files`, sin llamar al modelo si no
hace falta), rehace en mitades una respuesta de líneas cortada y avisa cuando un valor invierte la
negación de la fuente (`polarity_flipped_keys`); `local_summarize` avisa si el resumen niega los
fallos o saltos que contó un runner de tests. Un `path` que no es UTF-8 se lee sin perder caracteres y avisa;
`local_describe_image` dice que no sirve para medir; y un subagente con lista cerrada de tools ya no
recibe órdenes de delegar que no puede cumplir.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.53.0"` (con
  tus extras). **Reinicia el daemon** para que sirva las tools de esta versión, y haz `/mcp` en
  Claude Code (o abre una sesión nueva): las sesiones abiertas siguen con el servidor MCP de la
  0.52.0 hasta entonces.
- **Con Codex:** tras `install` o `update`, abre `/hooks` en Codex y aprueba los cuatro hooks nuevos de
  `local-delegate` (`codex-prompt`, `codex-subagent-start`, `codex-tool-guard` y `codex-mcp-call`); Codex no los ejecuta hasta entonces, y `local-delegate` no escribe esa
  aprobación. `doctor` (check `codex.hooks`) dice si están configurados, aprobados y vistos
  despachar. Si importaste a mano el plugin de Claude Code en Codex, `doctor` (check
  `codex.plugin`) te da el `codex plugin remove` que lo quita.
- No hace falta cambiar la configuración.

### Añadido

- **Codex: matriz de capacidades y tools directas (#671, #686).** Página nueva de la wiki
  ([Codex: qué tiene y qué no del mod](docs/wiki/Codex-capabilities.md)) con lo que hace el mod de
  Claude Code y lo que hay en Codex 0.169.0, fila por fila y con su evidencia: los comandos sin
  modelo y la banda de estado no tienen equivalente (Codex solo ofrece `!comando` y una
  `/statusline` de campos fijos). Lo que sí lo tiene son las tools fijadas: Codex deja toda tool MCP
  tras `tool_search`, y `install --codex-direct-tools` pone `omit_tools_from = ["deferred"]` en la
  entrada de Codex para que las once vayan en la lista inicial del modelo (unos 15,8 KB más por
  turno, medido con `codex debug prompt-input`). Va apagado por defecto; `--no-codex-direct-tools`
  quita solo `"deferred"`, y sin flag `install` y `update` conservan la lista tal cual, también una
  lista escrita a mano. `doctor` lo enseña en la línea de la entrada MCP de Codex.

- **Codex: resumen de lecturas y guard de escritura (#670, #686).** Un tercer hook de Codex,
  `codex-tool-guard` (`PreToolUse` sobre Bash, `apply_patch` y lecturas MCP), hace lo del mod de
  lectura de Claude Code: una lectura entera por shell de prosa grande se deniega con el resumen de
  `local_summarize` como motivo, así que la lectura no se ejecuta y el texto no entra al contexto;
  los tramos suman y el que llevaría lo leído al 80 % también se resume; código, configuración y
  ficheros pequeños o cortos pasan literales; y `apply_patch` o una escritura por shell sobre un
  fichero leído solo resumido se rechaza hasta leer literal un tramo. El estado es por sesión y por
  agente (principal y cada subagente aparte) y solo guarda rutas y tramos. Falla en abierto: sin
  daemon, con el backend caído o con un resumen vacío, cortado o movido a segundo plano, la lectura
  pasa. Codex no deja sustituir la salida de Bash después de ejecutarla (`PostToolUse`) ni da
  diálogo a un hook: la wiki explica la vía, los límites y la prueba en vivo con un centinela.
  Hay que aprobarlo en `/hooks`.

- **Cada delegación de Codex, con su sesión (#669, #686).** `install` añade a
  `~/.codex/hooks.json` un cuarto hook, `codex-mcp-call` (`PreToolUse` sobre
  `^mcp__local[-_]delegate__`), que no avisa ni bloquea: deja una nota con el modelo de Codex, si la
  llamada es de un subagente (y su tipo) y la clave de un solo sentido de la sesión. El servidor la
  une a la línea del log por el `_meta.callId` que manda Codex, y lee `_meta.sessionId` (solo de
  `codex-mcp-client`, y solo en hash) para que la fila tenga sesión aunque no hayas aprobado el hook.
  Las filas de Codex ya no se cruzan con los transcripts de Claude en el relleno a posteriori (antes
  una llamada de Codex del mismo segundo y la misma tool podía heredar el modelo de una de Claude),
  siguen fuera del coste («no es Claude») y tienen columna propia «Codex» en «Quién delegó» y
  `codex_calls` en `/api/stats` (también con `?session=<id de Codex>`); las filas viejas de Codex
  pasan de «Sin dato» a «Codex». `measure_adoption.py` las cuenta como `codex`. Codex pide aprobar
  el hook nuevo en `/hooks`; los de antes conservan su aprobación, y `doctor` cuenta cuatro hooks
  (avisa hasta que `update` añade el que falta).

- **Hooks de Codex (#669, #682).** Con Codex instalado (o `--clients codex`), `install` añade a
  `~/.codex/hooks.json` dos hooks consultivos: `UserPromptSubmit` (el aviso de tarea mecánica) y
  `SubagentStart` (cómo usar las `local_*` con `path` en cada subagente). No tocan ni mueven tus
  grupos, así que no pierden su aprobación; Codex no los ejecuta hasta que los apruebas en
  `/hooks`, y `local-delegate` no escribe esa aprobación. Fallan en abierto: con el backend caído
  o un error, Codex sigue igual. `update` los repone si no son los de esta versión (hay que
  aprobarlos otra vez), `uninstall` quita solo los nuestros sin tocar tus aprobaciones de `config.toml`, y el check
  nuevo `codex.hooks` de `doctor` (37 en total) dice por separado si están configurados, aprobados
  y vistos despachar. Las llamadas MCP (y las de *code mode*) tienen su hook en la entrada de
  arriba; shell y `apply_patch`, todavía no.

- **`doctor` avisa si el plugin de Claude Code está importado en Codex, que no lo puede leer
  (#668, #677).** Codex lee los marketplaces de Claude Code, así que el plugin se puede importar a mano
  (`codex plugin marketplace add` + `codex plugin add`). Pero Codex 0.169.0 solo admite
  `description` y `hooks` arriba del todo en `hooks/hooks.json`, y el `modules` del mod hace que
  rechace el fichero entero con un simple aviso al arrancar: el plugin sale habilitado y en caché y
  el proceso termina bien, pero no carga ningún hook. El check nuevo `codex.plugin` (en el grupo
  `scaffold`, solo lee `~/.codex`) lo dice con `warn` y da `codex plugin remove
  local-delegate@<marketplace>`, que quita el plugin y su caché y deja la entrada MCP. Avisa
  también si falta `modules` pero quedan `args` y `${user_config.ld_bin}`, que Codex tira o no
  expande sin decir nada. Deshabilitado o sin plugin es `ok`, y sin Codex, `unknown`; con el
  formato de Codex, `ok`, sin afirmar que cargue. Las reglas copian el parser de Codex 0.169.0 (`openai/codex`, etiqueta
  `rust-v0.169.0`) y las fixtures de `tests/fixtures/codex_plugin` se cargaron en un Codex real
  con un `CODEX_HOME` temporal. `install` sigue sin poner el plugin en Codex: allí da la entrada
  MCP y `AGENTS.md`. Con este check y `codex.hooks`, `doctor` pasa de 35 a 37 checks.

### Corregido

- **`local_extract` ya no llama al modelo cuando el programa resuelve todos los campos de un diff**
  (#687, #686). Con campos como `files_with_lines` o `ficheros_y_hunks_con_lineas` sobre un `.patch`, el
  programa ya daba los ficheros y sus líneas (#665), pero el modelo se llamaba igual y su respuesta
  se descartaba: un parche de ~151 KB pasó por 7 trozos y tardó 129 s para nada. Ahora, si todos
  los campos pedidos son de ese tipo, la respuesta se arma solo por programa, en milisegundos y sin
  ocupar el turno del backend, con el mismo resultado y el mismo `_local_delegate` (`diff_files`,
  `read_server_side`). La llamada sigue escribiendo su fila en el log de uso, para que salga en el
  panel y cuente el contexto ahorrado: lleva `program_only: true` y `model: "program"`, 0 tokens
  locales y la latencia real, y el panel la cuenta como delegación con 0 llamadas al backend. Con
  cualquier otro campo en la lista, el modelo se llama como antes.
- **`local_summarize` avisa cuando el resumen niega lo que contó un runner de tests** (#684, #686).
  Sobre una salida corta de `pytest -q` que termina en `750 passed, 2 skipped`, el resumen decía
  «omitiendo 2» y en la frase siguiente «No se reportaron fallos ni saltos», sin aviso: la cifra
  sí estaba en la entrada, así que la revisión de datos inventados (#630) no tenía nada que marcar.
  Ahora el programa lee la línea de totales de pytest, jest, `cargo test` o `go test -v` y, si una
  frase del resumen niega una categoría (fallos o errores, saltos) que el runner cuenta por encima
  de cero, en español o en inglés («sin saltos», «no failures or skips»), añade un aviso con la
  frase y la línea del runner, y recuerda que para salida de tests está `local_lint_summary`. El
  resumen no cambia. Un resumen que dice bien «2 saltados» o que niega solo lo que el runner no
  contó no avisa.
- **`local_extract` sobre un diff grande ya no devuelve solo el primer fichero** (#665, #676). Con `path`
  a un `.patch` de varios ficheros y un campo como `ficheros_con_lineas`, la respuesta traía
  `package.json: líneas 1-21` y nada más, sin aviso. La unión de los trozos estaba bien; el fallo
  era que el modelo nombraba solo el primer `diff --git` de lo que leía. Ahora un campo que solo
  pide los ficheros y sus líneas lo calcula el programa desde el parche (`ruta: primera-última`,
  uno por fichero) y `_local_delegate.diff_files` lo dice.
- **`local_extract` sobre un diff da también los ficheros con sus hunks y no deja un `null` mudo**
  (#665, #686). Dos informes con `.patch` grandes y troceados (14 ficheros con hunks
  `@@ -0,0 +1,N @@` largos; unas 6000 líneas) volvieron con `null` en todos los trozos: corrían la
  0.52.0, anterior al arreglo de arriba, y además `main` seguía mandando al modelo, trozo a trozo,
  tres casos. Ahora un campo que pide los ficheros y sus hunks (`ficheros_y_hunks_con_lineas`,
  `files_and_hunks_with_lines`) recibe por programa `ruta: primera-última (hunks: a-b, c-d)`, en
  líneas del parche; `changed_files_with_lines` y `modified_files_with_lines` cuentan como campos
  de ficheros (no como recuentos de líneas), y un `.patch`/`.diff` con un preámbulo antes del
  primer `diff --git` se lee como diff. Si un `.patch` no tiene cabeceras de fichero, o un campo de
  líneas que el programa no responde queda en `null` en todos los trozos de un diff, `warning` lo
  dice y nombra los campos que sí se responden por programa.
- **`local_extract` con un campo de líneas ya no devuelve un JSON cortado en silencio** (#666, #676). Si
  la llamada única se cortaba por `max_tokens`, el resultado era el error «respuesta no parseable
  como JSON» y las líneas inventadas no se comprobaban. Ahora esa llamada se rehace en mitades y
  los campos de líneas se unen por programa; si aun así no hay JSON, el error dice que el corte fue
  por `max_tokens`, y las líneas que no casan con el fichero van en `lines_unverified` también
  cuando salen de un trozo cortado.

- **Un subagente con lista cerrada de tools ya no recibe órdenes de delegar que no puede cumplir
  (#664, #681).** Un agente con `tools: Read, Grep, Glob` en su definición no tiene `ToolSearch` ni las
  `local_*`, pero el recordatorio de `SubagentStart`, la pista de `Read` en código grande y el
  bloqueo de la prosa grande (en `Read` y en el shell) lo mandaban a ellas. La entrada del hook no
  trae la lista de tools y el transcript no la distingue (uno de lista cerrada no tiene ningún
  `deferred_tools_delta`, nombre las `local_*` o no), así que los hooks leen ahora la definición
  del agente por su `agent_type` en `.claude/agents/` (del proyecto, de `cwd` hacia arriba, y del
  usuario): un `tools:` sin comodín y sin ninguna `mcp__local-delegate__*` cuenta como
  `mcp_absent`. Ante la duda (sin definición, agente de plugin o integrado, `tools:` ausente) todo
  sigue como antes. El bloque de `CLAUDE.md` y la skill dicen qué hacer en ese caso: quien lanza el
  agente delega antes y le pasa el resultado, o elige un tipo que herede las tools o nombre las
  `local_*`; el subagente lee por rangos y lo dice en su informe.
- **`local_describe_image` avisa de que no mide (#663, #679).** El modelo de visión afirmó que un botón
  estaba desalineado entre dos barras de una captura y que un valor se partía en dos líneas, y las
  medidas del DOM lo desmintieron; un agente con solo la imagen habría informado de dos defectos
  que no existen. Ahora la descripción de la tool, la skill `local-delegation` y la wiki dicen que
  sirve para el contenido y la composición, no para verificar alineación, tamaños, distancias ni
  saltos de línea, y que eso se mide. Y cuando la pregunta o la respuesta hablan de eso (en
  español o en inglés), la respuesta termina con un aviso por programa: el prompt del rol `vision`
  no cambia y la respuesta del modelo se devuelve tal cual.

- **`local_extract` avisa cuando un valor dice lo contrario que la entrada (#667, #680).** El modelo
  mecánico (gemma3-4b) devolvió «Do not review code real of the mod and adapters…» donde el
  documento pedía revisar ese código: la negación de la frase siguiente («no inferir la respuesta
  desde las skills») pasó a la primera al traducirla. El programa no cambia ninguna palabra de un
  valor (lo comprueban los tests), así que el giro es del modelo. Ahora `local_extract` compara
  cada frase de cada valor con la frase de la entrada que le corresponde, también traducida entre
  español e inglés, y si una lleva una negación que la otra no tiene, la clave va en
  `_local_delegate.polarity_flipped_keys` (`{clave: {"value", "source", "flip"}}`) con aviso. El
  valor no se toca. No salta en ninguna de las 177 respuestas guardadas en `tests/data/cross_fill/`
  ni con ninguna frase de la wiki y del CHANGELOG copiada contra su propio fichero. El prompt no
  cambia.
- **Un fichero que no es UTF-8 ya no pierde caracteres en silencio ni da falsos «datos inventados»
  (#672, #678).** Con `path`, el servidor leía todo como UTF-8 sustituyendo lo que no entendía: un texto
  en Latin-1 (la salida de `pdftotext` en Windows) perdía sus `²`, `³` y tildes sin aviso, y la
  revisión de #630 tomaba por inventados los `m²`/`m³` que el resumen copiaba del fichero. Ahora se
  prueba UTF-8 estricto; un fichero con BOM de UTF-16 se lee como UTF-16, y el resto como
  Windows-1252 (o Latin-1 con los cinco bytes que Windows-1252 no define). Las seis tools que leen
  `path` (`local_summarize`, `local_extract`, `local_explain_code`, `local_lint_summary`,
  `local_commit_msg` y `local_translate`) lo avisan delante de la respuesta, y `local_extract` en
  `_local_delegate.warning` e `input_encoding`. La revisión de #630 compara las dos partes en la
  misma forma Unicode (NFC) y solo mira las letras de cada palabra, así que `m²` ya no es «una
  palabra de otro idioma». Un fichero UTF-8 se lee igual que antes.
- **Un mirror de apt lento o sin DNS ya no deja el CI de main en rojo (#662).** Tras la 0.52.0, `lint`
  agotó los 5 minutos de `playwright install --with-deps` y `test-lang-es` salió con el código 100
  de apt, sin ningún cambio de código: el runner no resolvía los mirrors de Ubuntu. Ahora, en los
  dos trabajos, el navegador sale de una caché atada al sistema y a la versión exacta de playwright
  del lock y solo se descarga si la caché falla; y apt solo se toca si Chromium no arranca con las
  librerías que ya trae la imagen. En ese caso hay tres intentos de 2 minutos como mucho cada uno,
  con el tope corriendo como root para que un `apt-get` colgado no deje el lock tomado
  (`scripts/ci_playwright_system_packages.sh`). `tests/test_ci_gate.py` ata esa forma. Sin efecto
  para quien usa el paquete.

### Dependencias

- **Al día (#673–#675, de Dependabot):** `fastapi` 0.162.5 y `filelock` 4.2.10; de desarrollo,
  `ruff` 0.17.5 y `playwright` 1.65.1. Socket da 0,98 o más a las tres primeras; a `playwright`,
  0,70 de licencia y 0,75 de cadena de suministro (solo se usa en el CI y en las capturas).

## [0.52.0] - 2026-11-11

El panel se filtra por proyecto, menos valores cambiados de fila sin aviso y un diagnóstico que ve
el modelo que falta. El panel trae la tarjeta «Por proyecto» y un filtro de proyecto con nombres
legibles sacados de un mapa local (el log sigue sin nombres), y pierde el conmutador «Propio repo»
de la 0.51.0, que solo servía a quien desarrolla local-delegate (#661). `local_extract`
avisa cuando el valor de una clave sale de la fila de otra clave pedida (`cross_filled_keys`, #650);
la regla de la tabla ve también CSV, TSV, GFM sin tuberías externas, el separador `|-|-|` y las
tablas de ARIA, y `role_reason` dice qué formato vio; `local_summarize` manda al modelo de contexto
largo una entrada pequeña con tabla, igual que `local_extract`; `doctor` comprueba que el modelo de
cada rol esté en la lista del backend; y el `cmd` de llama-swap se lee con un solo lector que
entiende comillas y `--flag=valor`, así un `--ctx-size=32768` o una ruta con espacios ya no se leen
mal.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.52.0"` (con
  tus extras). **Reinicia el daemon**: el check nuevo de `doctor` toma los roles del daemon, y uno
  de la 0.51.0 no los manda (`doctor` usa entonces los de la consola y lo dice en el detalle). Haz
  `/mcp` en Claude Code (o abre una sesión nueva): las sesiones abiertas siguen con el servidor MCP
  de la 0.51.0 hasta entonces.
- No hace falta cambiar la configuración. Opcional: `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG=0` para
  que `local_summarize` vuelva al enrutado por tamaño (el de `local_extract` sigue siendo
  `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0`).
- **Panel:** las cifras vuelven a incluir el uso del propio repo (ya no hay conmutador). Las filas
  de la 0.51.0 se nombran solas la primera vez que abres el panel; las anteriores salen en «Sin
  proyecto». Quien use la API con `include_self` puede quitarlo: ya no hace nada.

### Añadido

- **`local_extract` avisa de un valor que solo está en la fila de otra clave pedida (#650, #659).** Si el
  valor de una clave (texto, número, o los textos y números de una lista o un objeto) sale de una
  sola fila o línea etiquetada de la entrada (fila de tabla HTML, Markdown, CSV o TSV, clave de un
  JSON o línea `etiqueta: valor`), ni el valor ni esa celda se repiten en otra parte, y otra clave
  pedida casa con la etiqueta de la fila mejor que la propia, la clave va en
  `_local_delegate.cross_filled_keys` (`{clave: {"row", "other_key"}}`) con aviso. Es el modelo
  repartiendo las filas por posición: `licensed_user_limits` con la fila «Custom domains». Solo
  avisa: el valor no se toca ni pasa a null. Para no avisar en falso: el valor tiene que ser la
  celda (con o sin unidad, `49` o `49 USD`) o estar hecho de celdas de esa fila, nunca un trozo
  de celda (`currency` = `USD` de «Price: 49 USD») ni prosa alrededor de una celda (un
  `product_summary` que cita el peso); la otra clave tiene que casar de verdad (dos palabras en
  común, o una si una contiene a la otra: `shipping_cost` no casa con «Retail cost (USD)») y la
  fila tiene que ser la suya (`ram` = `16 GB` de «Memory» no avisa si `memory_speed` tiene su fila
  «Memory speed»); y calla con valores repetidos (el `39` de «Retail cost (USD)» y de «Noise level (dB)»), con
  empates, con filas que no son de ninguna clave pedida, con valores triviales (booleanos, sí/no,
  una cifra) y con los campos de ubicación (`…_con_lineas`). Medido sobre 36 tablas nuevas y los 24
  casos a ciegas del #586 con respuestas escritas a mano, y sobre 58 respuestas reales grabadas de
  los modelos locales: 0 avisos en falso y 75 cruces detectados, los dos del #586 entre ellos. Los
  cruces con valores repetidos, empates o etiquetas en otro idioma siguen sin aviso.
- **`doctor` comprueba que cada rol tenga su modelo servido (#656)**: el check nuevo `service.role_models`
  («modelo de cada rol») compara el id de modelo de `mechanical`, `long`, `code` y `vision` con la
  lista de `BASE_URL/models`, sea llama-swap o un backend en la nube. Si falta el de un rol de
  texto da `[WARN]` con el id que falta y la variable `LOCAL_DELEGATE_MODEL_*` que lo cambia; si
  solo falta el de visión queda en `[OK]` con la nota, porque solo lo usa `local_describe_image`.
  Un alias cuenta si `/models` lo lista, y un id de Ollama sin etiqueta cuenta si sale como
  `<id>:latest`. Los roles son los del daemon, que ahora los manda en `/api/backend`
  (`role_models`), porque las variables pueden estar solo en su lanzador; con un daemon de una
  versión anterior se usan los de la consola y el detalle lo dice. Con el backend caído o sin la
  lista, sale `unknown`. Usa el mismo sondeo que `backend`: `doctor` sigue preguntando una sola vez
  al backend.

### Cambiado

- **El panel se filtra por proyecto y ya no aparta el propio repo (#661).** Fuera el conmutador «Propio
  repo» de la 0.51.0: solo le servía a quien desarrolla local-delegate. **Por defecto el panel lo
  enseña todo.** En su lugar, la tarjeta nueva **Por proyecto** (delegaciones, tokens netos y
  reparto de cada repo, de mayor a menor) y un selector de **proyecto** en la barra de filtros que
  filtra todo el panel: KPIs, gráficos, tablas, actividad, coste equivalente y tarjeta de hooks. El
  filtro no se recuerda al recargar. `/api/stats`, `/api/events` y `/api/hooks` aceptan
  `project=<hash>` o `project=none` (las filas sin proyecto) y dicen el filtro aplicado en
  `project`; `/api/stats` trae `by_project`. Se retiran `include_self`, `excluded_self`,
  `self_in_range` y `unknown_project` de la API, y la línea «del propio repo» de `local_status`.
  Las mediciones de `scripts/measure_*.py` siguen apartando el propio repo (`--include-self` lo
  deja), por eso el log conserva `caller_project_kind`.
- **Nombres legibles con un mapa local aparte, `LOG_DIR/project-names.json`.** Traduce el hash del
  proyecto a un nombre legible: la última carpeta de su ruta real (`webshop`, `local-delegate`), no
  el nombre codificado de `~/.claude/projects` (`C--work-webshop`). La ruta sale del `cwd` del hook
  o de la llamada si corresponde a la carpeta del proyecto, o del campo `cwd` de la primera línea
  que lo traiga del transcript (como mucho 64 KB leídos, sin guardar nada más); si no se consigue,
  se usa el nombre codificado sin el prefijo de unidad. Si dos proyectos dan el mismo nombre, el
  panel enseña también la carpeta padre (`work/webshop`), y el `title` lleva la ruta completa. Se
  escribe donde y cuando se calcula el hash (daemon, servidor
  stdio, hooks y `recompute-cost`, cada uno en el `LOG_DIR` de su propio entorno), con cerrojo de
  fichero y reemplazo atómico, sin perder nombres con varios procesos a la vez. Tope de 1000
  proyectos y 2 MiB; ausente o corrupto, se lee vacío y se rehace. El log de uso sigue **sin**
  nombres y el mapa nunca sale de la máquina. Las filas de la 0.51.0, que ya traen el hash, se
  nombran solas la primera vez que el panel las ve: recorre una vez los nombres de las carpetas de
  `~/.claude/projects` con la sal local, y de cada una que coincide lee solo el campo `cwd` del
  transcript más reciente (64 KB como mucho), con tope de directorios y de tiempo; sin sal no hace
  nada. Un hash sin nombre sale como «Proyecto sin nombre»; las filas sin
  proyecto, como «Sin proyecto». El nombre de una carpeta es texto no confiable: el panel lo escapa
  siempre.
- **La regla de la tabla ve más formatos y `role_reason` dice cuál vio (#650, #658).** Además de HTML
  (`<table`/`<tr`) y de Markdown con su línea `--`, ahora cuentan como tabla una tabla GFM sin
  tuberías externas (`Seats | Domains` sobre `--- | ---`), el separador compacto `|-|-|`, un
  `role="table"`, `"grid"`, `"treegrid"` o `"row"` de ARIA, y tres o más filas seguidas de CSV
  (dos o más comas o puntos y coma por fila) o de TSV, con el mismo número de separadores fuera de
  comillas y sin pinta de prosa ni de código (ni sangría, ni marca de lista o comentario, ni
  `{ } [ ] ; =`, ni `: `, ni llamadas, ni celdas de más de 8 palabras). En un CSV, el modelo
  mecánico rellenaba una celda vacía con la vecina. `_local_delegate.role_reason` de
  `local_extract` lleva ahora `format` (`html`, `aria`, `markdown`, `csv` o `tsv`). Sobre todas las
  fuentes Python y Markdown del repo y los ficheros de sus SDD, la regla nueva no ve CSV ni TSV en
  ningún `.py`, `.md`, `.json`, `.log` ni `.yaml`, y no pierde ninguna tabla que viera la de antes.
  Una coma entre dos dígitos (coma decimal, miles, milisegundos de un log) no cuenta como estilo
  de CSV, así la prosa con cifras no pasa por tabla. Sigue sin ver un CSV de dos columnas, filas
  con celdas entre comillas que ocupan varias líneas, una fila TSV que empieza con la celda vacía,
  una tabla GFM detrás de `> ` o del `+` de un diff, tablas alineadas con espacios y rejillas de
  `<div>` que solo lo dicen con clases (`row`, `cell`, `grid`, que también maquetan páginas sin
  tabla); del lado de subir de más, una enumeración corta en prosa en tres líneas seguidas puede
  pasar por CSV, y una página que solo nombra `role="row"` por ARIA. La regla sigue siendo lineal
  y sin expresiones regulares. El aviso de cifras de `local_summarize` (#630) se queda en las
  tablas HTML, ARIA y Markdown (también GFM): un CSV o un TSV, como un log de CI con tabuladores,
  no lo abre.
- **`local_summarize` manda al modelo de contexto largo una entrada pequeña con tabla (#650, #658).**
  La misma regla y el mismo detector que `local_extract`. El resumen termina con un
  `[local-delegate warning: …]` que nombra el formato visto, la fila del log de uso lleva
  `role_reason: "table"` (también las de una llamada cortada) y ese resumen no toma el camino por
  secciones aunque `LOCAL_DELEGATE_STRUCTURED_SUMMARY=1`, que lo abre solo el tamaño. Cuesta lo
  mismo que en `local_extract`: más latencia y quizá cargar el modelo largo en el backend
  compartido. `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG=0` lo apaga (se lee al arrancar); cada tool
  tiene su interruptor. El prompt no cambia.

### Corregido

- **Un `session_id` con un salto de línea al final ya no pasa por UUID (#655)** al buscar el proyecto de
  una sesión (`hook_common.project_of_session`): el `$` de la expresión también aceptaba la línea
  partida; ahora se compara el identificador entero.
- **El contador de fidelidad de `local_lint_summary` (`scripts/score_lint_fidelity.py`) ya no
  tarda segundos en un log con un tramo largo sin espacios (#655)**: buscaba ficheros y nodos de pytest
  con expresiones de coste cuadrático (5 s y 11 s con 5 000 puntos seguidos); ahora usa la
  búsqueda lineal de `lint_patterns` y un recorrido propio desde cada `::`, con el mismo resultado.
- **Las líneas y opciones nuevas de exclusión del propio repo de `scripts/measure_adoption.py` y
  `scripts/measure_plugin_adoption.py` salen del catálogo (#655)**, en español y en inglés según el idioma
  del proceso. El resto de los textos de `measure_adoption.py` sigue solo en español.
- **Un solo lector del `cmd` de llama-swap (#654).** El contexto del modelo, la ruta del GGUF y los tipos
  de caché se leían partiendo el `cmd` por espacios, sin entender comillas ni `--flag=valor`, y no
  coincidían con lo que leía la huella del modelo. Con `--ctx-size=32768` el contexto se daba por
  supuesto (8192) y las llamadas que no cabían en 8192 tokens iban sin razonamiento aunque el modelo
  tuviera 32K; con `-m "D:/Mis modelos/x.gguf"` o `-m 'D:/m/x.gguf'`, `init-llamaswap`,
  `check-llamaswap` y `residency --pin` decían «archivo no encontrado» con la ruta cortada. Ahora
  todo pasa por el mismo lector, que también ve las formas cortas `-ctk`/`-ctv` en la estimación
  de VRAM y, si el flag sale en su forma corta y en la larga, se queda con la última, como
  llama-server. Un `-c ${macro}` (o un valor que no sea solo dígitos) sigue contando como contexto
  supuesto, sin inventar un número; `doctor` y `local_status` ya lo avisan cuando el rol tiene
  razonamiento con presupuesto configurado.
- **Tests más estables en el CI de Windows (#657).** La búsqueda del transcript de una sesión
  (`hook_common.project_of_session`) tiene un tope de 50 ms que un runner de Windows cargado gasta
  en un solo directorio, y `test_the_salt_and_the_list_come_from_the_process_log_dir` fallaba al
  azar. El tope por defecto se lee ahora al llamar, los tests lo ensanchan y el test del tope cuenta
  las entradas recorridas en vez de cronometrar. Sin cambio de comportamiento: el tope de
  producción sigue en 50 ms.

## [0.51.0] - 2026-11-10

Mediciones más honestas y menos respuestas equivocadas en silencio. Cada fila del log de uso guarda
desde qué proyecto se delegó (un hash con sal, nunca el nombre), y el panel y las mediciones de
adopción apartan por defecto el uso del propio repo, con el conmutador «Propio repo» para verlo;
`local_extract` manda las entradas pequeñas con tabla al modelo de contexto largo (#586, sin cerrar
el caso grande) y ya no da por dudoso el rango de un apartado; `local_summarize` avisa de datos que
la entrada no trae; `local_commit_msg` troceado ya no invierte el sentido del cambio sin aviso;
`local_explain_code` acepta citas de línea en prosa y avisa de una premisa sin apoyo en el código;
`local_lint_summary` cuenta los fallos reales de pytest; un `local_extract` con error ya no consta
como acierto; y la banda del mod distingue un modelo que carga de un backend caído.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.51.0"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.50.0 hasta entonces. El mod de lectura y su
  banda toman los cambios al reiniciar Claude Code.
- **Lanza `local-delegate recompute-cost` una vez** para dar proyecto a las filas viejas que aún
  tienen transcript; sin esa pasada, el histórico del propio repo sigue dentro de las cifras.
- **Las cifras del panel bajan** en una máquina donde se desarrolla local-delegate: es el uso del
  propio repo, que ahora se aparta. Para verlo, el conmutador «Propio repo» o `include_self=1`.
- No hace falta cambiar la configuración. Opcional: `LOG_DIR/self-projects.json` para marcar otros
  proyectos como propios, y `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0` para volver al enrutado por
  tamaño de `local_extract`.

### Añadido

- **Cada fila del log de uso guarda desde qué proyecto se pidió la delegación**:
  `caller_project`, 16 hexadecimales de un hash con sal del directorio de proyecto de Claude Code
  (nunca el nombre ni la ruta), y `caller_project_kind`, `self` (el propio repo) u `other`. Salen
  de la misma nota del hook `record-call` que los demás `caller_*`; un hook instalado de una
  versión anterior ya sirve. Cada evento de la telemetría de hooks lleva `project` y
  `project_kind` con la misma regla: los hooks, del `transcript_path` de su entrada; la línea del
  mod de lectura, del `session_id` que ya manda. La respuesta de `hook classify` no cambia. El campo
  `path` de la fila sigue en claro, como antes.
- **La sal vive en `LOG_DIR/project-salt`**: 64 hexadecimales aleatorios, solo del usuario, creada
  la primera vez. Quien tenga el log **y** ese fichero puede confirmar un nombre de proyecto por
  fuerza bruta: no lo compartas junto a un log.
- **`LOG_DIR/self-projects.json` (opcional)** añade proyectos propios: `{"names": [...]}`, con
  nombres o, mejor, rutas completas. La coincidencia es por tramo completo del nombre del
  directorio, no por subcadena (`app` no marca `webapp`); hasta 64 KiB; las entradas de menos de 3
  caracteres se ignoran. **Reinicia el daemon tras editarlo**, y cuenta con que solo afecta a filas
  nuevas. Todos los procesos (daemon, hooks, scripts) tienen que resolver el mismo `LOG_DIR`, o la
  sal y la lista difieren entre filas y eventos.
- **«Quién delegó» separa hilo principal, subagentes y mod.** El total de `/api/stats` y cada
  cliente de `by_client` traen `main_calls`, `subagent_calls`, `mod_calls` y
  `unknown_caller_calls`, que suman `calls`; la tarjeta enseña «Sin dato» solo cuando no es cero.
  Las respuestas del panel traen además `excluded_self`, `self_in_range` y `unknown_project`.
  `measure_adoption.py` gana `delegations_by_caller`, `delegations_by_project_kind` y `--projects`;
  `measure_plugin_adoption.py`, `excluded_self_sessions`, `with_subagent_delegation`,
  `with_mod_delegation` y `delegations_by_caller` (`pct` sigue saliendo solo del hilo principal).

### Cambiado

- **El panel y las mediciones de adopción apartan por defecto el uso del propio repo: las cifras
  bajan al actualizar.** Desarrollar local-delegate delega mucho, y ese uso no dice si la
  herramienta sirve fuera del repo. Ahora el panel (KPIs, tablas, gráficos, coste equivalente y
  tarjeta de hooks), `scripts/measure_adoption.py` y `scripts/measure_plugin_adoption.py` dejan
  fuera, como ya hacían con las pruebas, las delegaciones y los eventos de hooks pedidos desde
  `local-delegate`, desde un worktree suyo o desde un proyecto de `LOG_DIR/self-projects.json`. En
  una máquina donde se desarrolla el repo, los KPI y los porcentajes bajan mucho. **Para recuperar
  la cifra anterior**: el interruptor «Propio repo» del panel, `include_self=1` en `/api/stats`,
  `/api/events` y `/api/hooks`, o `--include-self` en los dos scripts. La barra de estado del mod
  (`/api/stats?session=`) cuenta su sesión entera, sea o no del propio repo, y `local_status`
  conserva sus cifras y añade una línea con cuántos eventos del mes son del propio repo. Lo
  desconocido (filas y eventos sin proyecto) se sigue contando. La cuota no cambia.
- **Lanza `local-delegate recompute-cost` tras actualizar.** Las filas escritas antes no llevan
  proyecto y cuentan como desconocidas hasta que el relleno se lo da a las que aún tienen
  transcript, incluidas las del mod por su clave de sesión. Sin esa pasada, el histórico del propio
  repo sigue dentro de las cifras.
- **El corte de 90 días de la medición abierta el 2026-09-15 (2026-12-14) se saca con las dos
  cifras** de `measure_adoption.py`: la comparable con los cortes de 14 y 30 días es la de
  `--include-self`, porque la de por defecto mezcla eventos viejos sin transcript (se quedan) con
  eventos recientes del propio repo (se apartan).
- **`local_extract` manda al modelo de contexto largo una entrada pequeña que trae una tabla
  (#586).** Con una tabla HTML (`<table`/`<tr`) o Markdown (con su línea separadora) por debajo de
  `LOCAL_DELEGATE_LONG_INPUT_CHARS`, el modelo mecánico contestaba con el valor de otra fila: en 8
  de las 16 tablas pequeñas medidas, y también con un solo campo pedido (7 de 8 claves). El rol
  `long` no cruzó en ninguna de esas 8 por el propio `local_extract` (0 de 8 casos, 0 de 44 claves
  falladas en las limpias). Va también con un solo campo. La respuesta lo dice en
  `_local_delegate.role_reason` (`{"role": "long", "reason": "table", "notice": …}`, también en
  una respuesta de error y nunca en `warning`) y la fila del log de uso lleva
  `role_reason: "table"`, también las de una llamada cortada (plazo propio, cola saturada,
  excepción). El prompt no cambia; la llamada toma los parámetros y el respaldo del rol `long`.
  - **Lo que cuesta.** Mediana de inferencia de 2,944 s medida con el modelo largo frente a 0,84 s
    con el mecánico; de 10 a 13 s más si el modelo largo no estaba cargado, y el p90 histórico de
    la espera con cambio de modelo es de 31,9 s. Si el modelo largo falla, el respaldo es el de su
    cadena, el modelo de `code` (el de carga más cara), no el del mecánico. Mientras el backend
    cambia de modelo, los demás clientes que lo comparten (otra máquina, otras sesiones) lo ven
    arrancando, y la siguiente llamada mecánica paga la vuelta. La regla la aplica el proceso MCP
    de cada cliente: una máquina remota con esta versión también provoca el cambio en el backend
    compartido.
  - **Cómo se apaga.** `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0` en el entorno del servidor (se lee al
    arrancar; hay que reiniciarlo) devuelve el enrutado de antes, solo por tamaño.
  - **Lo que la regla no ve.** CSV, TSV, una tabla GFM sin tuberías externas (un solo `|` por
    línea), el separador `|-|-|` y las rejillas hechas con `<div>` se quedan en el modelo
    mecánico y pueden cruzar. Un `<tr` dentro de un JSON, un bloque de código o un diff sí sube.
  - **Lo que queda fuera.** El caso que abrió el #586 (una página de 33 KB, que ya iba al rol
    `long`, con el valor de una fila que nadie pidió) **no queda arreglado**, y no hay aviso de
    valor cruzado: el detector dio un aviso en falso en su prueba y vuelve a diseño. Un cruce que
    quede sigue saliendo en silencio.

### Corregido

- **`local_summarize` avisa cuando el resumen trae datos que la entrada no tiene (#630).** Con un
  Markdown corto con tablas, el modelo mecánico expandió «SDD» como «Sistema de Diagnóstico
  Dinámico» (el fichero no la expande) y escribió «deviações» en un resumen en español, sin aviso.
  Ahora el servidor compara el resumen con la entrada entera, en todos los caminos, y avisa con
  `[local-delegate warning: …]` de las siglas expandidas que la entrada no expande así, de las
  palabras con letras ajenas al idioma del resumen que la entrada no trae y, si la entrada tiene
  una tabla, de las cifras que no trae en ninguna grafía (`2 862` = `2862`, «tres» = `3`). El
  resumen no se cambia. Sobre 90 resúmenes reales guardados en el repo no avisa en ninguno; sin la
  condición de la tabla, las cifras avisaban en 36 (cuentas propias del resumen de un log). No
  detecta una causa cambiada ni una cifra que existe en la tabla pero puesta en otra fila: eso
  queda para el enrutado de las entradas con tablas al modelo largo, que se medirá aparte.
- **`local_extract` ya no da por dudoso el rango correcto de un apartado, y avisa cuando un campo
  que pide elementos solo trae ese rango (#633).** Con `path` sobre un Markdown, un campo como
  `tareas_con_lineas` volvía como «Tareas: líneas 24-63», sin las tareas, y además salía en
  `lines_unverified`: el rango empieza tras el título y su línea en blanco, y la palabra
  «Tareas» solo está en el título. Ahora el título del apartado donde empieza el rango también
  vale como prueba; si un campo pide elementos (nombre en plural que no es una tabla ni un
  apartado: `tareas`, `requisitos`, `preguntas`) y el valor solo cita rangos de apartados enteros,
  va en `_local_delegate.section_only_keys` con aviso: lee ese rango. El valor nunca se reescribe
  y la instrucción del modelo no cambia (pedirle cada elemento con su línea lo dejaba sin tokens
  a mitad de la lista y sin JSON válido).
- **Un `local_extract` que responde con error ya no consta como acierto en el log de uso (#649).**
  Cuando el modelo contestaba algo que no era un objeto JSON (cortado por `max_tokens`, prosa o una
  lista), la tool devolvía `_local_delegate.error`, pero la fila decía `ok: true` porque se escribía
  antes de parsear; el panel y `local_status` la contaban como acierto y su entrada leída por `path`
  como contexto conservado. Ahora la tool retiene su fila hasta saber el resultado y, si es un
  error, la escribe con `ok: false`, `error: "invalid_json"` y `error_class: "model"`: entra en
  «Errores» y no suma ahorro. Un fallo del backend conserva su propio error. Las demás tools no
  tienen este hueco: devuelven el texto del modelo (con aviso si salió cortado), no un error propio.
- **`local_commit_msg` ya no entrega sin aviso un mensaje troceado que invierte el sentido del
  cambio (#636).** Con un diff de ~27 KB en 3 partes, la condición cambiada solo estaba en una
  parte, y el paso que redacta el mensaje veía las notas de las partes y la lista de ficheros, ni
  una línea literal de la condición: el mensaje decía «consultar /running en errores de red»,
  justo el caso en que el cambio deja de consultarlo, y tipaba como `feat` un arreglo. Ahora ese
  paso recibe las líneas `-`/`+` de las condiciones cambiadas, copiadas del diff (el código antes
  que sus tests), y el tipo que marca el propio diff: una rama `fix/…`, un diff de solo tests o
  solo documentación, o la sección del CHANGELOG donde entra la entrada (`### Corregido`,
  `### Added`…), cuando el encabezado sale en el diff. Si el mensaje trae otro tipo, se cambia y se
  avisa. Y todo mensaje redactado por partes termina con un aviso que lo dice y lista esas
  condiciones, para revisarlo sin tener el diff delante. Un diff que cabe en una llamada no cambia.
- **`local_explain_code` avisa de una premisa de la pregunta afirmada junto a código real
  (#538).** Preguntado dónde un script «parte por hilo principal y subagente», respondió que esa
  partición se hace en `by_side` y citó las líneas de `by_side`; el script nunca habla de
  subagentes y no salió ningún aviso. Dos causas, confirmadas ejecutando la comprobación:
  «subagente» no era una palabra que se comparara (solo las nominalizaciones como «retención»), y
  una frase con un identificador o una línea citada reales contaba como apoyada. Ahora se comparan
  también los sustantivos en -ente/-ante que conservan sus primeras letras en inglés (subagente,
  cliente, componente), sin los adverbios en -mente ni palabras como «siguiente» o «durante»; y
  un sustantivo así que el fichero no contiene y la respuesta da por hecho solo junto a código
  real recibe una nota que pide comprobarlo en esas líneas (no el aviso: el código citado puede
  tratarlo con otro nombre). Un proceso («partición», «retención») no la recibe: el código suele
  hacerlo con otro nombre, y en la prueba en vivo marcaba una respuesta correcta. La respuesta que niega la premisa no lleva nada. De paso, «sesión» ya se
  reconoce en un fichero con `session` (la `s` simple del español es doble en inglés).
- **`local_lint_summary` ya no da como fallo propio el fichero que cita el mensaje de un test de
  pytest, ni gasta la salida en los ficheros sin fallos (#641).** Con la salida de pytest de 24
  ficheros (1 fallo, 660 pasados) el resumen sumaba un segundo fallo en un fichero que solo salía
  citado en el `AssertionError` del único fallo, y luego una línea «sin errores» por cada fichero
  limpio hasta cortarse por `max_tokens`. La causa estaba en lo que le daba el programa: la lista
  de todos los ficheros que nombra el log, con el citado primero por ser el más nombrado. Ahora el
  programa lee los fallos reales del log (las líneas `FAILED`/`ERROR` del resumen de pytest, con el
  `fichero:línea` de cada traza, y solo si cuadran con la línea de totales) y se los da al modelo
  en lugar de esa lista. Además comprueba la respuesta contra ellos y, si da entrada a un fichero
  sin fallos, deja fuera un fichero con fallos o cuenta mal sus fallos, añade un aviso con los
  fallos reales. Una respuesta correcta y los logs de otras herramientas (ruff, ESLint) quedan
  igual que antes.
- **El mod de lectura ya no entrega como resumen el aviso de Claude Code de que la llamada pasó a
  segundo plano (#631).** Cuando `local_summarize` espera más de 2 min (el turno común ocupado, por
  ejemplo), Claude Code la pasa a segundo plano y contesta a quien la llamó con un texto suyo
  («MCP tool … is still running after 120s. It was moved to the background as task …»), como un
  resultado normal y sin marca de error; el mod lo ponía bajo la cabecera de resumen. Ahora lo
  trata como un resumen que falló: la lectura pasa literal y queda registrada como
  `summary_failed`, igual que con un error de la tool. El resumen que termina después lo notifica
  Claude Code a la sesión, no al mod.
- **La cabecera de un resumen cuenta las líneas que el fichero tiene ahora (#631).** El mod
  guardaba el total de líneas de la primera lectura real del fichero y lo reutilizaba toda la
  sesión: un Markdown leído cuando tenía 25 líneas y resumido después con 356 salía como «puedes
  leer literal hasta 19 de sus 25 líneas». El mismo total viejo decidía si un tramo llegaba al
  80 % del fichero, así que un tramo corto de un fichero que había crecido podía volver resumido.
  Ahora se cuenta al momento; lo que dijo una lectura anterior solo vale si el fichero no se puede
  leer.
- **La banda del mod dice «cargando» mientras llama-swap arranca un modelo, no «modelo local
  caído» (#628).** Con el backend en otra máquina y otra sesión cambiando de modelo, la banda pasó
  minutos en ` ○ CAÍDO ` con el backend vivo: `/api/backend` daba `available: false` y, como
  `/running` solo se pedía si `/v1/models` había respondido, el modelo en `starting` ni se veía.
  Ahora el daemon pide `/running` también cuando `/v1/models` falla con el backend atendiendo la
  conexión (sin respuesta a tiempo, error HTTP o un cuerpo que no es la lista), y la banda pinta un
  modelo en `starting` como ` ◔ CARGANDO ` (` ◔ LOADING `; en la línea, `◔ <modelo> cargando`; en
  Desktop, «Cargando modelo») con el modelo que arranca, salvo que esta sesión esté delegando.
  «Caído» queda para un backend que no responde: apagado, sin ruta, sin DNS o con la credencial
  rechazada, `/running` no se pide y la banda pasa a ` ○ CAÍDO ` en los mismos dos sondeos que
  antes. `available` sigue diciendo solo si `/v1/models` respondió con su lista.
- **`local_explain_code` ya no da por falsa una cita de línea correcta descrita en prosa (#627).**
  Con `path` y `question`, una respuesta en párrafos («los logs de uso (línea 65)») llevaba el
  aviso «no te fíes de esos números» sobre líneas buenas: cada cita se comprobaba contra los
  identificadores de todo el párrafo, es decir, los que nombraban las demás citas. Ahora cada cita
  se comprueba contra lo que nombra su frase (una frase acaba en `.`, `!` o `?` seguidos de algo
  que no empieza en minúscula, así que ni un `;` ni «p. ej.» la cortan). Una cita entre paréntesis
  se comprueba contra su cláusula: lo que anotan sus paréntesis y lo que les sigue hasta la
  primera coma, `;`, `:` o conjunción («El filtro de pruebas (línea 165) usa `test_reason`, y el de
  ventanas (línea 162) usa `windows.find`»). Una cita que no nombra ningún identificador de código,
  con una pregunta que tampoco nombra ninguno, queda sin comprobar: ni buena ni mala. La palabra
  que precede a una cita entre paréntesis solo cuenta como nombre si el fichero la escribe pegada a
  un `(`, como una llamada («measure (línea 152)» con `def measure(`; no «los ficheros (línea 64)»
  ni una palabra que solo sale en un comentario). Y el nombre de un fichero entre comillas
  invertidas (`measure_adoption.py`) ya no da un identificador, aunque sí una llamada
  (`user_data.json()`) o un atributo (`worker_pool.lock`). Una cita que nombra un identificador que
  no está en su línea sigue saliendo en el aviso cuando ese nombre está en su frase o en su
  cláusula; ya no sale si el nombre está en otra frase («`hook_side` decide el tramo. Lo hace en la
  línea 118.»), y los identificadores de la pregunta se siguen comprobando en todas las citas.
- **Tests más estables y una alerta de CodeQL menos (#626, #629, #652).** El test del plazo de
  `questions` compara el tiempo de espera con el plazo y no con una resta; el del TTL de llama-swap
  falso cuenta las muestras desde que llega la petición; y la regex de referencia del contador de
  hallazgos de `lint_patterns.py` pasa al test que la usa (alerta `py/unused-global-variable`). Sin
  cambio de comportamiento.

## [0.50.0] - 2026-11-09

Menos trabajo perdido y menos bloqueos. `local_summarize` da más margen al resumen de una entrada
grande y ya no avisa de un enfoque que sí trató; `local_commit_msg` con un diff enorme acaba a
tiempo en vez de cancelarse; `local_explain_code` repite una combinación de notas cortada y acepta
una cita hecha con una constante o un alias; `local_lint_summary` ya no bloquea el daemon con una
línea de puntos; los hooks dejan pasar cuando la sesión no tiene el MCP; el mod de lectura reutiliza
el resumen de un fichero que no cambió y su banda ya no marca el backend como caído por un solo
sondeo lento; la telemetría de los hooks escribe con cerrojo y ya no pierde líneas; y
`recompute-cost` no reescribe lo que no pudo leer. El cruce de claves de `local_extract` (#586)
sigue abierto: viene del modelo, y el cambio de prompt que lo intentaba (#621) se revirtió (#624)
por regresiones en la prueba en vivo.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.50.0"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.49.0 hasta entonces. El mod de lectura y su
  banda toman los cambios al reiniciar Claude Code.
- No hace falta cambiar la configuración.

### Corregido

- **`local_summarize` da más margen al resumen de una entrada grande con el `max_words` por
  defecto (#580).** Con más de 16 000 caracteres el modelo escribe bastante más que las palabras
  pedidas, y el tope de 3·w+64 tokens (514 con 150) lo cortaba a menudo. Ahora el tope crece con la
  entrada a partir de ahí (884 tokens para 23 400 caracteres), sin pasar de
  `LOCAL_DELEGATE_CHUNK_MAX_TOKENS` ni de lo que el contexto del modelo deja tras la entrada;
  también en el resumen por secciones. Si aun así se corta, sigue acabando en la última frase
  completa y con aviso.
- **`local_summarize` con `focus` ya no avisa de que falta el enfoque cuando el resumen le dedica
  una sección (#593).** Un título del resumen que lleva el término cuenta como mención si debajo
  tiene contenido propio; un título copiado sin nada debajo, o solo con «(sin datos)», sigue sin
  contar.
- **`local_commit_msg` con un diff muy grande acaba dentro del plazo de la tool (#596).** Si leer
  todas sus partes no cabe en un presupuesto de 95 s (el cliente corta hacia los 120 s), deja de
  leer partes (y de repetir trozos cortados o reagrupar notas cuando no da tiempo), redacta el
  mensaje con lo leído y el inventario completo de archivos, y avisa de cuánto se leyó.
- **`local_explain_code` troceado con una pregunta repite la combinación de notas cortada (#598).**
  Un paso de combinar notas cortado por `max_tokens` que no se puede partir ya no se da por bueno:
  se repite una vez con el doble de margen de salida, dentro de lo que acepta el backend; si sigue
  cortado, el aviso dice que fue al combinar notas y que una afirmación de que algo no ocurre puede
  deberse al corte.
- **`local_explain_code` ya no da por falsa una cita correcta porque la línea use una constante o
  un alias del nombre (#616).** Si el fichero liga otro nombre al citado (`TOOL =
  'local_summarize'`, `summarize_fn = readSummarize`, `import … as`), una línea que usa ese nombre
  confirma la cita. Una línea sin el nombre ni sus alias sigue avisando, y una comparación o una
  expresión más larga no crean alias.
- **`local_extract` ya no deja en silencio el esquema de encabezados copiado en el campo de un
  título (#594).** Se recorta al encabezado que nombra solo si no hay duda (nombre en singular y un
  único encabezado); si la hay, se deja como vino. Los dos casos van en
  `_local_delegate.outline_copies`, con aviso. «Título: línea 1» sobre un encabezado ya no se marca
  como línea dudosa.
- **`local_lint_summary` ya no bloquea el daemon con un log que tiene líneas largas sin espacios
  (#607).** La línea de progreso de `python -m unittest` (un punto por test) hacía que la búsqueda
  de ficheros del inventario tardara un tiempo cuadrático, con la CPU tomada: 8 000 puntos costaban
  6 s y 20 000, unos 40. Ahora la búsqueda es lineal y encuentra exactamente los mismos ficheros;
  también la de contadores de hallazgos en las claves de un informe JSON.
- **Los hooks ya no piden una tool `local_*` a una sesión que no tiene el MCP (#595).** Los hooks
  de `Read` y de shell dejan pasar la lectura si el transcript dice que esas tools no están, y lo
  anotan como `mcp_absent`; ante la duda, avisan como antes.
- **El mod de lectura ya no deja pasar sin mirar un comando compuesto que empieza por `cd`, `ls` o
  `echo` (#595).** Un comando de varias líneas o con `$(…)`, comillas invertidas o `(…)` ahora se
  clasifica, y la lectura entera de un fichero grande de prosa recibe su resumen o su aviso.
- **Un fallo pasajero al leer `test-windows.json` o `backend-params.json` ya no se queda en caché
  (#595).** Con un antivirus que tiene el fichero abierto, la siguiente llamada lo vuelve a leer, y
  las pruebas marcadas y los parámetros del backend vuelven solos, sin esperar a que el fichero
  cambie.
- **El mod de lectura ya no vuelve a resumir un fichero cuyo texto no ha cambiado (#608).**
  Mientras Claude Code siga abierto reutiliza el resumen que ya hizo, también desde un subagente,
  y lo registra en la telemetría de hooks como `summary_reused`: sin delegación nueva, sin fila en
  el log de uso y sin nota de bloqueo, así que ni el panel ni la medición de adopción lo cuentan
  como ahorro nuevo. Si el texto cambia, aunque sea con el mismo tamaño, se vuelve a resumir.
- **La banda del mod ya no marca el backend como CAÍDO por un solo sondeo lento (#612).** Aplica la
  misma regla que el panel web, con el mismo código: un fallo tras un sondeo bueno conserva lo que
  se veía y solo el segundo fallo seguido es caído. Tras un fallo, el sondeo siguiente llega al
  segundo y no a los 30, así que un pico suelto apenas se nota; con la caída ya confirmada, vuelve a
  mirar cada 30 s.
- **La telemetría de los hooks ya no pierde ni parte líneas cuando escriben varios a la vez
  (#605).** Cada hook, los hilos del daemon y el CLI añaden su línea bajo un cerrojo de fichero (en
  Windows `msvcrt.locking`, en macOS y Linux `flock`) y de una sola escritura. Antes, en Windows,
  seis procesos con 300 líneas cada uno perdían entre el 10 y el 16 % y dejaban líneas partidas.
  Pasa lo mismo con el log de fallos de los hooks y con las notas de bloqueo, donde dos bloqueos a
  la vez ya no se quitan la nota el uno al otro. En el camino del mod, una decisión que llega a la
  vez por dos vías se escribe una sola vez. Si la línea anterior quedó partida, la nueva ya no se le
  pega detrás, y el panel y la medición de adopción se saltan un trozo de línea que sea JSON válido
  sin ser un evento, en vez de fallar. El cerrojo espera como mucho un segundo: un hook no se cuelga
  por la telemetría.
- **`recompute-cost` ya no reescribe el relleno de atribución ni `cost-aggregates.json` con menos
  de lo que tenían (#604).** Si el fichero existe y no se pudo leer (un antivirus o un indexador que
  lo tiene abierto un instante), lo reintenta; si sigue sin poder, se para sin reescribirlo y lo
  dice («no se pudo leer…»), en vez de tomarlo por vacío y perder lo que ya no se puede
  reconstruir. Uno dañado se guarda aparte (`<nombre>.damaged-<fecha>`) antes de reemplazarlo, y el
  resumen lo cuenta. Dos `recompute-cost` a la vez ya no se pisan: el segundo espera al primero.
- **La medición de adopción del plugin ya no cuenta como exclusiones del periodo base las filas de
  después (#597).** `scripts/measure_plugin_adoption.py` sacaba `excluded_rows` de la búsqueda de
  delegaciones, que no tiene final a propósito, y el periodo base mostraba `plugin: 146` antes de
  que existiera el plugin. Ahora el desglose cuenta solo las filas de `[since, until)`; el
  porcentaje y las delegaciones tardías de una sesión del periodo no cambian. El periodo «después»
  tampoco cuenta ya las filas de pasados sus 14 días.
- **Tests que ya no dependen del orden, del reloj ni de correr acompañados (#617, #619, #620,
  #623).** `tests/test_read_classifier.py` cargaba el clasificador sin la carpeta de los hooks en el
  `sys.path` y fallaba al correrlo solo; el test del escáner lineal de `local_summarize` compara
  cómo crece el tiempo, alternando las mediciones, en vez de un número fijo de segundos; y el de la
  sonda del plazo de lectura ya no depende del orden ni del reloj. Solo cambian los tests.

### Dependencias

- **Al día (#599–#602, de Dependabot):** `anyio` 4.16.0, `filelock` 4.2.9 y `platformdirs`
  4.14.5; de desarrollo, `ruff` 0.17.4. Socket les da 0,96 o más en todas.

## [0.49.0] - 2026-11-04

Más fiable bajo carga y con datos dudosos. `local_extract` puede dar números de línea reales
con `path` y ya no toma un «N/A» por dato; con el turno de la otra máquina sin responder, las
delegaciones van de una en una y se cortan pronto en vez de competir a ciegas por el backend; el
daemon ya no se queda vivo sin escuchar; un plazo agotado dice dónde se fue el tiempo y en qué trozo;
`local_summarize` no corta a mitad de palabra ni deja fuera la sección del enfoque;
`local_explain_code` da el índice completo de un diff troceado; `local_commit_msg` toma el idioma de
los commits de HEAD; `recompute-cost` y el vigilante de precios entienden Claude Haiku 5.5; y la lectura de caché de
Claude Sonnet 5.5 se valora a 0,10 USD por millón de tokens.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.49.0"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.48.0 hasta entonces.
- No hace falta cambiar la configuración. La variable nueva `LOCAL_DELEGATE_REMOTE_TURN_CUT`
  (`1` por defecto; `0` lo apaga) es opcional.

### Añadido

- **`local_extract` puede dar números de línea con `path` (#568).** Un campo de localización
  (`secciones_con_lineas`) sobre un Markdown grande volvía `null` en los 8 trozos: el modelo nunca
  veía un número de línea. Ahora, con `path` y un campo cuyo nombre pide líneas (una palabra
  `lines`, `lineas`, `lineno`, o `line`/`linea` junto a `number`, `start`, `end`, `range`,
  `heading`, `section`, `título` o `sección`: `sections_with_lines`, `start_line`, `heading_line`;
  no `location`, `price_range`, `line_items` ni una cantidad como `lines_added`, `total_lines` o
  `lines_of_code`), el modelo ve cada línea como `N| línea` con su número absoluto del fichero, también
  en cada trozo (las piezas de #460); en un Markdown (`.md`, `.markdown`, `.mdx`) recibe además el
  esquema de encabezados con su línea, calculado por programa, si cabe en el 15 % del trozo. El
  prefijo que el modelo copie en los demás campos se quita, y las líneas citadas en los campos de localización
  se comprueban contra el fichero: las que no casan van en `_local_delegate.lines_unverified` con
  un aviso (añadido a los anteriores). Al trocear, los campos de localización los une el programa
  a partir de los trozos, en orden, así que un reduce cortado por el tope de salida no pierde las
  secciones. Sin un campo así, o con `text=`, nada cambia. La skill y el bloque de memoria dicen
  ahora que el nombre del campo tiene que pedir líneas.

### Cambiado

- **La lectura de caché de Claude Sonnet 5.5 cuesta 0,10 USD por millón de tokens, no 0,20 (#567).**
  El vigilante semanal de precios vio la cifra nueva en la página oficial y la tabla del paquete
  (`prices.json`) la recoge; los costes de Sonnet 5.5 con lecturas de caché salen a la mitad en esa
  parte.

### Corregido

- **`local_extract` ya no pasa por dato un «N/A» ni inventa la cuenta de una lista vacía (#586).**
  Un valor que es entero un marcador de «sin dato» (`N/A`, `unknown`, `desconocido`, `no consta`,
  `-`, cadena vacía…) se devuelve como `null`, entra en `missing_keys`, su texto original queda en
  `_local_delegate.placeholder_keys` y hay aviso; `none`, `NA`, `0`, `--`, `...` o un texto que
  solo contiene un marcador no se tocan. Si la entrada es un objeto JSON, se pide la cuenta de una
  de sus listas de primer nivel (`number_of_comments` con `"comments": []`) y el modelo no da nada
  o da una cifra mayor que la lista, la cifra la pone el programa (`recounted_keys`, con aviso),
  salvo que el JSON ya traiga un total de esa lista (`total_comments`, `meta.file_count`,
  `total_count`).

- **El error de plazo agotado dice también la espera sin turno (#575 + #579).** La nota «esperó N s
  el turno o una plaza» de #575 salía de las fases `turn` y `slot` de la traza, pero la espera de la
  plaza ciega de #579 (sin turno porque su daemon no responde, de una en una) solo sumaba a
  `turn_wait_ms`, y el intento de turno contra un daemon inutilizable no quedaba en ninguna parte
  de la traza: justo en el caso del #577 (~55 s de espera) el error no la mencionaba. Ahora las dos
  quedan en la traza como fases internas (`turn_unusable` y `blind`) que la explicación suma; un
  daemon que tarda en fallar sale en la nota aunque no en `turn_wait_ms`. El log de uso no cambia:
  esas fases no salen en `concurrency.phases` (sin fase `turn` con el daemon inutilizable, como
  antes), y `turn_wait_ms` cuenta lo mismo.

- **La comprobación del corpus de afinidad ya no falla porque `main` crezca.** La ventana de 400
  commits de la regla de selección se contaba desde la punta de `main`: cada commit posterior a la
  fecha límite (2026-10-06) sacaba un candidato de la ventana y, desde `fea54181`, el constructor
  salía por el paso 1 en vez del 0 guardado, así que
  `test_affinity_check_is_ok_with_any_environment_language` fallaba en un checkout completo (en el
  CI se omite). Ahora la ventana empieza en el primer commit anterior a la fecha límite, como ya
  decía la regla escrita; el corpus versionado no cambia (los mismos 38 commits, paso 0, en `main`
  y en `v0.48.0`).

- **`local_summarize` ya no corta el resumen a mitad de palabra con el `max_words` por defecto
  (#580).** La llamada única pedía `max_tokens = 2 × max_words + 64` (364 con 150) y, medido contra
  el backend real, el modelo gasta 1,5–1,7 tokens por palabra en español y escribe hasta 1,5 veces
  las palabras pedidas: todos los cortes del log caían justo en ese tope. Ahora el tope es
  `3 × max_words + 64` (514 con 150), el mismo factor que ya usaba el resumen por secciones, también
  en cada paso del map/reduce. Y si aun así el modelo se queda sin tokens, la respuesta acaba en su
  última frase completa (o en su última línea completa), sin dejar un título, una etiqueta
  `**…:**`, una lista sin elementos ni un bloque de código abierto, y el aviso dice «salida
  truncada por max_tokens; se recortó hasta la última frase completa». El recorte es de la
  llamada única: el reduce del map/reduce no se recorta y sigue con el aviso de siempre. Las
  llamadas que acaban bien devuelven lo mismo que antes.

- **Los tests de la cola saturada ya no dependen de la velocidad del runner (#584).** En Windows,
  `test_slot_wait_past_the_limit_fails_fast_and_is_logged` vio terminar bien la llamada que debía
  saturar: los dos huecos volvían 5 s después del inicio del test, y un runner cargado llegaba a
  esperar el hueco a los 4,98 s (medido con 16 procesos quemando CPU, una vez de cada 40). Ahora los
  huecos vuelven 5 s después de que la llamada empieza a esperar. Con el mismo defecto,
  `test_a_queue_that_does_not_move_saturates` usaba un trozo de 5 s contado desde su inicio; ahora
  el trozo no termina hasta que acaba el test. Las cotas superiores de tiempo pasan a ser guardas
  contra cuelgues: que la cola saturó lo dice el error, no el reloj. Solo cambian los tests.
- **Con el turno remoto sin responder, las delegaciones ya no compiten a ciegas por el backend
  (#577).** Desde la Mac, con el turno de la PC caído y su backend ocupado, cinco
  `local_describe_image` esperaron ~55 s el turno, fueron igualmente al backend dos a la vez y
  cada una agotó sus 180 s (dos de ellas tras 180 s más en cola: ~415 s). Ahora, sin turno porque
  su daemon no responde, las operaciones van de una en una en cada proceso (en orden de llegada;
  una troceada larga suelta el sitio entre trozos si hay otra esperando, y una espera que no avanza
  falla con «cola saturada»); si una agota su plazo de lectura en el backend (un 5xx al momento no
  cuenta) se
  abre el **corte de turno remoto** (`LOCAL_DELEGATE_REMOTE_TURN_CUT`, 120 s doblando hasta 600 s)
  y las que esperaban, y las nuevas, fallan al momento con un aviso claro («el turno remoto no
  responde; el backend puede estar ocupado por otra máquina; reintentar ahora no sirve») y
  `error: "remote_turn_unreachable"` en el log. El error de una llamada que fue sin turno lo dice,
  y varias esperas de turno a la vez dejan de sondear en cuanto una decide que el daemon no
  responde. Con el daemon parado y el backend sano (#512) todo sigue funcionando, en serie.

- **`local_explain_code` sobre un diff troceado da el índice completo con las líneas del parche
  (#582).** Preguntado por los ficheros de un diff de 32 con sus líneas, daba 5 y un rango 242–257
  para uno que está en 1–23. La numeración `N| ` de cada trozo era correcta: el 242–257 es el
  `+242,16` de una cabecera `@@`, que el modelo tomó por líneas del parche. Y faltaban ficheros
  porque el map pedía una viñeta por función (un diff no tiene definiciones en la columna 0) y el
  reduce tenía prohibido enumerar. Ahora, con `path` y un diff unificado, el system dice que los
  números de las cabeceras `@@` no son líneas del parche; al trocear, cada trozo sabe por programa
  qué ficheros tiene y en qué líneas, el map toma una nota por fichero, el reduce recibe el índice
  completo y la respuesta termina con ese índice, calculado sin modelo: hasta 200 ficheros si la
  pregunta pide ficheros o líneas, 50 si no. El índice sigue las cuentas de cada hunk y entiende
  `diff -ru`, SVN (`Index:`), series de `format-patch` y rutas entre comillas o con
  `diff.mnemonicPrefix`. Con el recibo apagado, una respuesta troceada con pregunta o sobre un diff
  dice de cuántos trozos sale; la explicación simple de un fichero sin pregunta no cambia.

- **El daemon ya no se queda vivo sin escuchar ni bloquea al siguiente (#576).** En Windows, un
  `accept` que falla hace que asyncio cierre el socket de escucha para siempre y solo lo cuente a su
  manejador de errores. Basta un cliente que resetea su conexión antes de que se acepte, y eso es lo
  que hacen los clientes del turno remoto que se cansan de esperar por la red (#577): en una prueba,
  40 de ellos tumbaron el puerto de un daemon de prueba en un segundo. El proceso seguía vivo, con el
  lock y `daemon.json`, y `Start-ScheduledTask` no podía arrancar otro. Ahora ese `accept` se vuelve
  a lanzar en vez de cerrar el socket (el mismo daemon aguantó 60 s y unas 44 000 peticiones
  cortadas). Como red de seguridad, el daemon vigila su socket cada segundo y, si aun así lo
  pierde, sale con código 75 (`EX_TEMPFAIL`) y suelta el lock; su apagado tiene un plazo de 10 s
  (antes esperaba sin límite a que cerraran los streams MCP abiertos). Un `serve` que encuentra el
  lock retenido por un daemon registrado con más de un minuto de vida y cuyo puerto **rechaza** las
  conexiones lo detiene y arranca en su lugar; uno que acepta la conexión aunque tarde no se toca.
  Es la única vez que el paquete señala a un pid leído de un fichero (la regla de `update` es no
  hacerlo nunca), y por eso solo con guardas: además, el proceso tiene que haberse creado antes de
  registrarse, para no tocar uno que reutilizó el pid; donde no se puede saber (macOS), no hay
  relevo. Los avisos y errores del daemon, y el motivo de cada salida o relevo, quedan en `daemon-errors.log` (como
  máximo dos ficheros de 256 KB), y `doctor` distingue «proceso vivo sin escuchar» de «no hay
  daemon».

- **Los tests de precios de Claude Haiku 5.5 ya no tumban el PR del vigilante (#567).** Fijaban a
  mano las cifras de la tabla, así que cualquier cambio legítimo de precio que propusiera el
  vigilante dejaba su CI en rojo. Ahora la lógica se prueba contra una copia congelada de los
  precios que cobraron las filas reales, y a la tabla del paquete solo se le exigen invariantes
  (cinco precios positivos por entrada, tramos con umbral y de un modelo con precio). Cambio
  interno de la suite; el producto no cambia.

- **El test del plazo de una llamada ya no depende de la velocidad del runner (#570).** En un runner
  de Windows cargado, `test_deadline_cancels_the_call_and_logs_it_once` vio `chunks` 0: el plazo de
  1 s cuenta desde el inicio de la llamada y ese runner lo gastó entero antes de la primera llamada
  al backend. El registro decía la verdad (ninguna llamada había llegado al backend); lo que fallaba
  era la suposición del test. Ahora el reloj del plazo arranca cuando la llamada ya hizo dos
  llamadas al backend, así que el corte sigue saliendo de `CALL_MAX_S`, a mitad de la operación,
  sea cual sea la velocidad del runner. La cota superior de tiempo (4 s) pasa a ser una guarda
  contra cuelgues (20 s): que el plazo cortó lo dicen el evento (`cancel_reason`, `pieces >
  chunks`) y el error, no el reloj. Solo cambia el test.
- **Un `read_timeout` dice dónde se fue el plazo y en qué trozo (#572).** Un `local_commit_msg` de
  ~58 KB falló con «estaba cargado pero no respondió en 180 s», y el log mostraba otra cosa: sin
  cola en el daemon, el modelo cargándose a los 3 s y el primero de varios trozos agotando él solo
  el plazo. El plazo de 180 s es por envío (no cuenta el turno del daemon, sí la carga del modelo
  en llama-swap) y no se cambia. Ahora el mensaje, en español e inglés, dice si el modelo se estaba
  cargando y a los cuántos segundos quedó listo (en vez de «estaba cargado»), si hubo espera de
  turno antes del envío y, si la entrada iba troceada, qué trozo de cuántos falló. El evento de uso
  lleva `read_timeout_load_ms`, `read_timeout_piece` y `pieces`.
- **`local_commit_msg` toma el idioma del historial del repo, no del reflog (#548).** Desde un
  worktree de agente anidado en la copia principal, con el diff en su raíz o en una subcarpeta, el
  mensaje salía en el idioma del producto con el aviso «los commits recientes del repo no dejan claro
  su idioma», aunque los últimos commits de `main` estaban en inglés. La causa no era el worktree:
  el reflog de la copia principal recibe `main` con `git pull` (líneas `pull: Fast-forward`, sin
  asunto) y sus pocas líneas `commit:` eran antiguas, de cuando el repo escribía en español. Ahora
  se leen los asuntos de los 20 últimos commits de HEAD directamente del almacén de objetos de git
  (sueltos o en packs, también como deltas), sin lanzar `git` y con topes de tamaño y un
  presupuesto por llamada (32 MiB y 1,5 s, para que un pack manipulado no la alargue); el reflog
  completa los votos cuando el historial no se puede leer o da muy pocos. De un merge cuenta el
  título del PR (primera línea del cuerpo), no «Merge pull request #N from…». Cambio de criterio: el
  idioma sale de los commits de la rama actual, no de los que se teclearon en esa copia, así que un
  clon completo recién hecho, un submódulo o una rama de un fork toman el idioma de su historial. El
  aviso de «muy pocos commits» ahora habla del historial leído (repo nuevo o clon con `--depth`).

- **El vigilante semanal de precios vuelve a funcionar** (#564). Desde el 2026-10-19 paraba con
  «celda de precio ilegible en claude-haiku-5-5 / input»: la página da dos filas a Claude Haiku
  5.5, una por cada tramo de longitud del prompt. Ahora lee las dos, propone la entrada del modelo
  y su tramo `long_prompt`, y avisa de los cambios del tramo en el PR. Una celda ilegible, una
  segunda fila que falta o un umbral que no casa siguen parando el job con un mensaje que nombra
  el modelo (y el campo, si es una celda). También acepta la frase nueva del precio de la búsqueda web («$10 USD per
  1,000 searches») y deja fuera, como antes, a Claude Mythos 5.1 y 5, que la página marca ahora
  «Verification required».

- **`recompute-cost` ya no da el cotejo de precios por fallido porque un modelo no esté en la
  tabla, y la tabla trae Claude Haiku 5.5** (#563). Con un solo modelo sin precio
  (`claude-haiku-5-5`) todo el cotejo salía «falla» y `doctor` dejaba un `[WARN] coste y relleno`
  que no se iba nunca. Ahora las filas de un modelo sin precio salen del juicio y se cuentan aparte
  («Sin precio: X, N fila(s) fuera del cotejo»); el veredicto lo deciden solo las filas con precio,
  y `doctor` da `OK` nombrando los modelos sin precio. El cotejo guardado dice además cuántas filas
  fuera de banda tiene cada modelo (`outside_by_model`), y el resumen las lista. La tabla (fecha
  2026-11-04, de la página oficial de precios) añade Claude Haiku 5.5 con sus dos tramos: hasta
  100 000 tokens de prompt, 0,10 / 0,125 / 0,20 / 0,01 / 0,50 USD por millón; por encima,
  0,50 / 0,625 / 1 / 0,05 / 2,50. El tramo se decide por petición (entrada + escrituras +
  lecturas de caché): así lo aplica el coste por petición de los puntos de cuota, y como una fila
  del cotejo suma peticiones de los dos tramos, su banda va de todo al tramo bajo a todo al alto.
  Los demás modelos no cambian. Un `cost-aggregates.json` escrito por la 0.48.0 sigue avisando
  hasta que se vuelva a lanzar `local-delegate recompute-cost`.

- **`local_summarize` con `focus` ya no deja fuera en silencio la sección que trata el enfoque**
  (#558). El enfoque llegaba al modelo, pero solo como una cláusula general, y en un informe de
  ~16 KB el resumen se quedó con la introducción y la lista final sin nada de la sección cuyo
  título tenía la palabra pedida. Ahora el mensaje al modelo nombra las secciones Markdown cuyo
  título o cuerpo contiene alguna palabra significativa del enfoque (en cada trozo, solo las
  suyas), y si el resumen no menciona ninguna de esas palabras aunque la entrada sí las tiene, la
  salida lleva un aviso `[local-delegate warning: …]` que las nombra. Una palabra que el modelo
  traduciría solo cuenta si la entrada está en el idioma del resumen; las que se copian tal cual
  (`cp1252`, `utf8`, `config.json`, `readFile`, `API`) cuentan siempre. Un título copiado no
  cuenta como mención. Sin `focus` nada cambia.

- **En Windows, los hooks instalados por `settings.json` leían la entrada en cp1252.** Claude Code
  manda UTF-8, pero el `python` del PATH abre sus tuberías con la página de códigos del sistema:
  una ruta con `ñ` o tildes llegaba deformada y el hook de lectura se callaba (sin bloquear y sin
  telemetría); «Resume el diseño del panel» recibía el aviso de delegar que no le tocaba; y una
  `Á` hacía fallar la lectura de la entrada. Ahora los hooks de lectura, shell, prompt y subagente
  leen y escriben UTF-8 por sí mismos (`hook_common.utf8_stdio`), así que basta con
  `local-delegate update`: el comando registrado no cambia. Además, cuando el hook de lectura no
  puede medir el fichero deja su línea con `reason: "no_file"`, como el de shell, y la medición
  de adopción (`scripts/measure_adoption.py`) no cuenta esas líneas como lecturas (las muestra
  aparte, en `not_reads`). La entrega por plugin ya estaba bien.

- **Una decisión del mod de lectura que no se pudo escribir ya no se da por escrita.** Si el destino
  de la telemetría (`LD_HOOK_TELEMETRY_LOG`) no se podía abrir (una carpeta con ese nombre,
  permisos, disco lleno, antivirus), `hook record-read` se comía el error: el daemon contestaba 204,
  el proceso salía con 0 y el mod no reintentaba ni dejaba `ModRecordLost`, así que la decisión
  (`summarized`, `read_whole`…) se perdía sin rastro. Ahora, solo en esa vía, el daemon contesta 500
  y `python -m local_delegate.hook record-read` sale con 1 (también con una entrada rota), y el mod
  sigue su camino de reintento. `hook classify` sale con 1 si falla. La línea de
  `hook-failures.jsonl` dice además la decisión y la vía (nombres cortos; nunca la ruta). Los hooks
  normales de `hooks.json` no cambian: siguen saliendo con 0 aunque no puedan escribir telemetría.

## [0.48.0] - 2026-11-03

Más avisos donde antes había silencio. `local_extract` devuelve exactamente las claves pedidas
(rellena las que faltan, empareja las mal escritas y aparta las que sobran) y rechaza un `fields`
vacío; `local_explain_code` avisa cuando la respuesta confirma una premisa de la pregunta que el
código no sostiene; `local_summarize` ya no toma las cadenas de un fichero de código por sus
secciones; `local_commit_msg` avisa cuando no pudo tomar el idioma del repo y lo lee también desde
un worktree; una llamada que esperó mucho el turno común lo dice; `local_boilerplate` ya no pisa un
archivo creado mientras genera; los errores de validación de las tools llegan al cliente con su
mensaje; y el panel muestra mejor las filas en cola y se lee en modo claro.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.48.0"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.47.3 hasta entonces.
- No hace falta cambiar la configuración. La variable nueva `LOCAL_DELEGATE_TURN_WAIT_NOTICE_S`
  (60 s por defecto; `0` desactiva el aviso) es opcional.

### Añadido

- **`scripts/release.py` avisa de los cambios SDD sin cerrar (#535).** Antes de publicar, también con
  `--dry-run`, lista cada carpeta de `.sdd/changes/` cuyo `state.json` no está en `closed`
  («SDD sin cerrar: <slug> (<estado>)») y sugiere cerrarlos. Es un aviso, no bloquea. Varios SDD
  se habían quedado en `verifying` con su trabajo ya mezclado y publicado.
- **`local_commit_msg` avisa cuando no pudo tomar el idioma del repo (#546).** Con `path`, si el
  fichero del diff no está dentro de un repo git (lo habitual al volcarlo a una carpeta temporal)
  o los commits recientes del repo no dejan claro su idioma, el mensaje sale en el idioma del
  producto y ahora lleva detrás un bloque `[local-delegate warning: …]` que dice qué idioma se usó
  y cómo cambiarlo: guardar el diff dentro del repo o poner `LOCAL_DELEGATE_COMMIT_LANGUAGE`. Sin
  `path` no hay aviso (nunca hay repo que mirar). El docstring de la tool lo explica. El prompt
  que recibe el modelo no cambia. Un clon o un submódulo recién hechos, cuyo reflog aún no tiene
  commits, llevan su propio aviso («muy pocos commits»), distinto del de un historial mezclado.
  El comando `/local-commit` del mod guarda ahora el diff dentro del git dir del repo donde se
  ejecuta (nunca se commitea y se borra al terminar), así que toma el idioma del repo; si no hay
  repo o no puede escribir ahí, usa la carpeta de datos como antes. Las rutas de red (UNC) en
  los ficheros `.git` y `commondir` no se siguen.
- **Aviso de espera larga del turno común.** Si una llamada esperó el turno al menos
  `LOCAL_DELEGATE_TURN_WAIT_NOTICE_S` (60 s; `0` lo desactiva), su respuesta lleva un aviso
  `[local-delegate warning: …]` (junto a los demás avisos, antes de las líneas de ahorro) que dice
  cuánto esperó, que fue cola de otras delegaciones y no lentitud del modelo, y que agrupar las
  llamadas por tool lo reduce; en `local_extract` va en `_local_delegate.turn_wait` (y en
  `warning` si no había otro aviso). Vale para todas las tools salvo `local_classify`, cuya
  respuesta es la etiqueta exacta, y no se añade a una respuesta de error
  (`[local-delegate error]`), que ya dice qué falló; la espera sigue en el log (`turn_wait_ms`).
  Una ráfaga que alterna tools de modelos que no caben juntos puede esperar minutos: un resumen
  tardó 343 s, 292 de ellos en el turno, y parecía un modelo lento. README y wiki
  (Troubleshooting, Configuration) explican el caso (#537).

### Corregido

- **Los errores de validación de las tools llegan al cliente con su mensaje (#552).** Una llamada
  sin `text` ni `path`, con `fields=[]`, a un `target` que ya existe, a una ruta protegida o fuera
  de `LOCAL_DELEGATE_ALLOWED_DIRS`, o con una imagen inválida llegaba solo como `Error executing
  tool <nombre>`, sin decir qué corregir. El SDK MCP solo pasa al cliente el texto de un
  `ToolError` y enmascara cualquier otra excepción; esas comprobaciones lanzaban un `ValueError`
  normal. Ahora lanzan `InputError`, que es `ToolError` y sigue siendo `ValueError`, y el mensaje
  llega tras `Error executing tool <nombre>: `, igual por stdio que por el HTTP del daemon. Un
  fallo interno sigue enmascarado. No es una regresión: la 0.47.3 ya lo hacía.
- **`local_commit_msg` detecta el idioma del repo también desde un worktree recién creado
  (#548).** El reflog propio de un `git worktree add` nuevo no tiene ningún commit, así que la
  detección del #461 no tenía votos y caía al idioma del producto. Ahora, si ese reflog no da
  votos suficientes, se lee también el del git dir común (el que indica `commondir`, solo si está
  donde git lo pone: dos carpetas por encima del git dir del worktree).

- **`local_boilerplate` ya no pisa un archivo creado mientras genera (#542).** Con `overwrite=False`
  se comprobaba que `target` no existía antes de la inferencia, pero se abría con `"w"` después:
  si el archivo aparecía en ese intervalo (que puede durar minutos), se truncaba y el recibo decía
  «[escrito]» sin aviso. Ahora la escritura es de creación exclusiva y ese caso da el mismo error
  de «ya existe», con el archivo del usuario intacto. Con `overwrite=True` no cambia nada: se
  sigue escribiendo sobre el destino (respeta symlinks, permisos y enlaces duros).
  Si la escritura falla, la fila del log de uso ya no marca `output_to_file`, así que el panel no
  cuenta como ahorro una salida que no llegó a disco.

- **`local_summarize` ya no saca la estructura del resumen de las cadenas de un fichero de
  código (#539).** Con un `.mjs` de tests de más de 6000 caracteres que montaba un documento
  Markdown dentro de un template literal (`## Specs`, `## Tasks`, `campo: ${variable}`), el
  resumen por secciones tomaba esas líneas por las secciones del fichero, se las daba al modelo
  como lista a seguir y reponía las que faltaban: el resumen salía con el fixture como encabezados
  y los tests colgados de `## Verify`, sin aviso. Ahora un `path` con extensión de código nunca va
  por el resumen estructurado, y si un título del resumen copia una línea de un literal de cadena
  multilínea que es dato (asignado, pasado como argumento o devuelto; o, en código, una línea con
  `${…}` sin resolver), la respuesta lo avisa con `[local-delegate warning: …]`. No avisan los
  docstrings de Python ni los títulos que el documento también tiene como títulos reales, así que
  un resumen correcto de un `.md` no lleva ese aviso.

- **`local_extract` devuelve exactamente las claves pedidas, como dice su contrato (#541).** En modo libre
  (`LOCAL_DELEGATE_JSON_SCHEMA=off`, o `auto` cuando el backend rechaza el schema y se reintenta
  sin él) el modelo podía omitir una clave pedida o inventar otra, y la tool lo entregaba tal cual
  y sin aviso. Ahora la clave que falta vuelve como `null`; la que el modelo escribió de otra
  forma (mayúsculas, `_`, `-`, espacios: `Name` ~ `name`, `endDate` ~ `end_date`) se empareja si
  el emparejamiento es único (`renamed_keys`), y la que sobra sale de los datos pero conserva su
  valor en `_local_delegate.dropped` (nombres en `dropped_keys`). También en el camino troceado,
  con `missing_keys` y un `warning` legible (si ya había un aviso de truncado o de trozos, ese
  conserva su texto). Con todas las claves en orden no aparece ningún aviso nuevo. Y
  `fields` vacío o solo con blancos da un error claro sin llamar al backend.

- **`local_explain_code` ya no confirma sin aviso la premisa de la pregunta.** Preguntado «¿cómo
  gestiona los backups y su retención?» sobre un módulo que nunca borra un backup, respondió que
  había una «retención implícita», sin aviso. Ahora, con `path` y pregunta, si la respuesta afirma
  una palabra de la pregunta que el fichero no contiene (comparando sus primeras letras, sin
  acentos ni mayúsculas, también como cognado inglés: rotación/`rotat`, inicialización/`init`) en
  una frase que no la niega ni se apoya en el código (una línea citada
  que contiene lo que cita, o un identificador que está en el fichero), lleva un aviso que dice
  que puede ser la premisa de la pregunta. La respuesta que niega la premisa («no hay retención:
  nunca borra») no avisa. Es una guarda por programa; el prompt no cambia (#538).
- **El aviso de premisa de `local_explain_code` ya no salta si la respuesta la niega en otra
  frase (#553).** En la prueba en vivo, la respuesta correcta («el código no implementa ninguna
  política de eliminación automática… La retención es ilimitada…») avisó por la segunda frase.
  Ahora la negación cuenta por palabra: si alguna frase que la nombra la niega, esa palabra no
  avisa en ninguna. «No solo», «sin embargo» y «not only» no cuentan como negación, y la palabra
  se reconoce también en inglés en la respuesta («no rotation» niega «rotación»). Además, el texto
  del aviso tenía los dos puntos sin espacio detrás («respalde:puede»).
- **Panel: una delegación troceada «En cola» ya no parece estar mandando su trozo.** Entre trozo y
  trozo la llamada vuelve a esperar plaza y el panel la mostraba en «En cola» con «Trozo 2/3», la
  misma etiqueta que un trozo que se está procesando, y solo con el tiempo total. Ahora lleva un
  solo chip de estado, «Espera 2/3 · 41 s» (o «Espera combinar 3 · …»), y el motivo
  (plaza libre en el backend, turno del daemon con el modelo en uso y su puesto, o que aún no ha
  empezado), los trozos hechos y el tiempo total van en los títulos. Salen de la vista el chip de
  prosa «esperando turno del daemon (en uso: …)» y el «#n» del puesto, que ya existían. Para eso
  `/api/inflight` añade `wait_s` a las entradas con `local_wait`; los campos de antes no cambian.
  Además, cada fila de «En curso» ocupa una sola línea en escritorio, con el tiempo y los
  caracteres a la derecha. La herramienta se muestra sin el prefijo `local_` (nombre completo en el
  título) y el chip del modelo tiene el mismo ancho en todas las filas, el del nombre más largo del
  catálogo entero (`gemma4-26b-a4b`). En una tarjeta estrecha todas las filas pasan a dos líneas
  iguales (#547).
- **Panel en modo claro: el texto de los chips se lee.** Los chips de herramienta, modelo, trozo y
  cómputo usaban el color de acento como texto sobre su propio tinte (unos 2,1–2,3:1 en claro), y
  las filas en cola bajaban además a `opacity: .72` (1,4–1,8:1). Ahora el texto usa tokens
  `--*-tx` que en claro oscurecen el acento (6:1 o más) y en oscuro no cambian, la columna de tiempo
  usa `--mut-tx`, y las filas en cola se distinguen por el círculo discontinuo y los chips
  perfilados, sin bajar la opacidad del texto. Afecta a los mismos chips en «Actividad reciente»,
  también a los apagados (entrada `inline`, cómputo desconocido), que ahora usan `--mut-tx` (#551).

## [0.47.3] - 2026-11-02

Arreglo de `local_explain_code`: con `path`, la respuesta podía empezar con el prefijo de línea
del código numerado (`98| Sí, la función…`). Ahora el servidor lo quita de la prosa antes de
verificar las líneas citadas y de devolver la respuesta, en la llamada única y en la troceada; se
conserva dentro de los bloques de código cercados y en una línea que reproduce tal cual la línea N
del fichero, porque ahí es una cita (#531).

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.47.3"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.47.2 hasta entonces.
- No hace falta cambiar la configuración.

### Corregido

- **`local_explain_code` devolvía la respuesta con el prefijo de línea `98| ` delante** (#531): con
  `path`, el modelo ve cada línea del código como `N| línea` y a veces copiaba ese prefijo al
  principio de una línea de prosa (`98| Sí, la función…`). Ahora el servidor lo quita antes de
  verificar las líneas citadas y de devolver la respuesta, en la llamada única y en la troceada.
  Se conserva dentro de los bloques de código cercados y en una línea que reproduce tal cual la
  línea N del fichero, porque ahí es una cita que la verificación comprueba.

## [0.47.2] - 2026-11-02

Versión de **seguridad** y arreglos. Lo principal: las tools que leen `path` o escriben `target`
desde el servidor ya no tocan rutas sensibles aunque un comodín las permita. Las credenciales
(`~/.ssh`, `.env`, `.npmrc`, `.claude.json`…) nunca se leen ni se escriben; las carpetas de
arranque automático y la configuración que ejecuta código nunca se escriben; y en Windows se
rechazan las rutas UNC y de dispositivo (#526). Además, el panel y la banda dicen cuánto lleva un
trozo que se divide («Trozo 3/4 · dividido en 3 · parte 2», #516); `doctor` deja de contar como
sin expandir la `${AUTH_HEADER}` que `mcp-remote` sustituye desde el `env` de la entrada de Claude
Desktop en la Mac (#511); y `local_explain_code` troceado avisa cuando responde «no hay
información» mientras la búsqueda exacta encuentra el nombre preguntado (#527). Y
`local_lint_summary` ya no inventa diagnósticos con una entrada vacía o limpia: responde «Sin
hallazgos» sin llamar al modelo y avisa si el resumen nombra ficheros que no están en la entrada
(#525). También entran
actualizaciones de dependencias (`fastapi` 0.162.0, `platformdirs` 4.14.0, `opentelemetry-api`
1.45.2 y las de desarrollo) y arreglos de tests sin efecto para quien lo usa (#518, #524).

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.47.2"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.47.1 hasta entonces.
- **Conviene actualizar las dos máquinas** por la parte de seguridad. No hace falta cambiar la
  configuración. Si alguna vez delegabas a propósito un fichero de la lista protegida (un `.env`,
  por ejemplo), ahora se rechaza: léelo tú. La variable nueva `LOCAL_DELEGATE_DENY_PATHS` es
  opcional y sirve para añadir rutas propias a la lista.

### Seguridad

- **Las tools ya no leen ni escriben rutas sensibles, aunque estén permitidas con comodín**: las
  tools leen `path` y escriben `target` desde el servidor, fuera de los diálogos de permisos de
  Claude Code, y `LOCAL_DELEGATE_ALLOWED_DIRS` viene vacía. Una instrucción escondida en cualquier
  fichero leído podía pedir un `local_summarize` de `~/.npmrc` (y el resumen del secreto volvía al
  contexto) o un `local_boilerplate` que dejara un `.cmd` en la carpeta de inicio de Windows. Ahora
  hay una lista protegida que se aplica siempre, con o sin `ALLOWED_DIRS`, y rechaza **antes** de
  leer o de llamar al modelo: credenciales (`~/.ssh`, `~/.aws`, `.env`, `*.pem`, `.npmrc`,
  `.claude.json`, `claude_desktop_config.json`…) ni se leen ni se escriben, y las carpetas de
  arranque automático y la configuración que ejecuta código (Startup, LaunchAgents, `.bashrc`,
  perfiles de PowerShell, `.gitconfig` y los `hooks/` y `config` de `.git/`, `.claude/settings*.json`,
  `.mcp.json`, `*.pth`, la config de local-delegate) no se escriben. En Windows se rechaza además
  toda ruta UNC o de dispositivo (`\\localhost\C$\…`, `\\?\UNC\…`, `\\.\…`) fuera de
  `ALLOWED_DIRS`: llegaba a cualquier fichero local con otro nombre, y abrir un equipo remoto
  entrega el hash NTLM. Compara tras resolver enlaces y *junctions*, y sin distinguir mayúsculas en
  Windows y macOS. Los hooks de lectura usan la misma lista, así que un fichero protegido no se
  bloquea para `Read` ni se manda a `local_summarize`, que lo rechazaría. La variable nueva
  `LOCAL_DELEGATE_DENY_PATHS` añade rutas propias (se lee al arrancar). Lista completa y límites
  conocidos (enlaces duros, la ventana entre comprobar y usar) en la wiki, *Configuration*, «Rutas
  protegidas».

### Cambiado

- **Un trozo que se vuelve a partir dice cuánto lleva la división** (#516): el panel («En curso»)
  y la banda mostraban «Reintentando trozo 3/4» o «reintentando» mientras un trozo cortado, o que
  no cabía, se procesaba en partes más pequeñas, sin decir cuántas ni por cuál iba. Ahora dicen
  «Dividiendo trozo 3/4» y, en cuanto se conocen las partes, «Trozo 3/4 · dividido en 3 · parte 2»
  (en inglés, «Chunk 3/4 · split in 3 · part 2»), con el porqué en el título del chip. El total de
  trozos sigue siendo el del documento; si una parte se vuelve a partir, sube el número de partes
  y la parte nunca retrocede. `/api/inflight` lo expone en dos campos nuevos, `part` y `parts`, que
  se borran al acabar la división; `phase: "retry"` y el estado `retrying` no cambian, y el log de
  uso tampoco. Con turno remoto el latido manda `part`/`parts` al daemon de la PC; si ese daemon es
  anterior y los rechaza, el cliente repite el latido sin ellos y no vuelve a mandarlos.

### Corregido

- **`local_lint_summary` inventaba errores cuando no había nada que resumir** (#525): con la salida
  de un linter limpio (`[]` de 3 bytes, un fichero vacío, solo espacios, `{}`) el modelo mecánico
  devolvía errores y avisos en ficheros que no existen (`src/main.js`, `tests/main.test.js`), sin
  ningún aviso; con un pytest donde todo pasó inventaba «Regla 101: 80 instancias». Ahora el
  programa reconoce antes del modelo la entrada sin diagnósticos (vacía, informes JSON vacíos o sin
  mensajes de ESLint, stylelint, Biome, Semgrep, Bandit y RuboCop, las líneas de «sin problemas» de
  ruff, ESLint, tsc, pyright y mypy, y un pytest con todo en verde) y responde «Sin hallazgos…» con
  su recibo, sin llamar al backend ni registrar una delegación. Para lo que sí llega al modelo, la
  respuesta lleva un `[local-delegate warning: …]` cuando el resumen nombra ficheros que no
  aparecen en la entrada, en los dos roles y también troceado. Los prompts no cambian: el de
  sistema es la huella de las celdas de afinidad de lint ya medidas.
- **`doctor` seguía avisando del token de Claude Desktop en la Mac con la forma de `mcp-remote`**
  (#511, segunda parte): la entrada lleva el token en `env.AUTH_HEADER` y
  `--header Authorization:${AUTH_HEADER}` en los argumentos. Esa `${AUTH_HEADER}` la sustituye el
  propio `mcp-remote` desde el `env` de la entrada, pero `doctor` la contaba como «variable sin
  expandir» y el aviso del fichero `0600` de la 0.47.1 nunca llegaba a salir. Ahora una `${VAR}`
  cuya `VAR` tiene valor en el `env` de la misma entrada no cuenta como sin expandir; una que no lo
  tiene sigue avisando.
- **`local_explain_code` troceado decía «no hay información suficiente» con el nombre preguntado en
  el fichero** (#527): con `path` y una pregunta, todos los trozos podían anotar «Nada relevante en
  este fragmento», incluido el que define la función preguntada, y la respuesta final afirmaba que
  el código no bastaba mientras las apariciones exactas del final sí encontraban el nombre. La
  pregunta partía de una premisa que el código no cumple y nada impedía al trozo descartarse.
  Ahora cada trozo recibe, calculadas por programa, las líneas donde aparecen los identificadores
  de la pregunta y la orden de anotarlas (también cuando el código muestra que algo *no* ocurre);
  la reducción recibe esas líneas de todo el fichero; y si la respuesta aún dice que no hay
  información mientras la búsqueda exacta encuentra el nombre, lleva un aviso
  `[local-delegate warning: …]` en vez de presentarse como válida. Sin pregunta, o con `code=`, los
  prompts no cambian.

## [0.47.1] - 2026-10-30

Versión de arreglos para la pareja PC+Mac, los dos visibles sobre todo en la Mac: `doctor` deja de
avisar del token de Claude Desktop cuando el fichero solo lo lee su dueño, y el turno remoto toma
un 502, 503 o 504 de un proxy con el daemon caído por lo que es, un daemon inalcanzable. Además, el
cambio SDD `concurrencia-pc-mac` recoge la verificación en vivo PC+Mac del turno compartido con la
0.47.0 (#513), y el CI de Linux queda fijado a `ubuntu-26.04` (#515), sin efecto para quien lo usa.

### Cómo actualizar

- **En la PC y en la Mac:** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.47.1"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.47.0 hasta entonces.
- **Conviene actualizar la Mac:** los dos arreglos se notan allí (`doctor` fuera de Windows y el
  turno remoto contra el daemon de la PC). No hay cambios de configuración ni variables nuevas.

### Corregido

- `doctor` fuera de Windows ya no avisa del token escrito en la entrada de Claude Desktop cuando
  el fichero es tuyo y solo tú puedes leerlo (`0600`): allí no hay puente y eso es lo que pide la
  pista. Si el grupo u otros pueden leerlo, sigue el aviso (#511).
- El turno remoto trata un 502, 503 o 504 sin respuesta del protocolo (un proxy inverso como
  `tailscale serve` o nginx con el daemon de detrás caído) como daemon inalcanzable, no como
  respuesta inválida: usa su caché y en `doctor` con `auto` queda como nota (#512).

## [0.47.0] - 2026-10-30

El turno compartido entre la PC y la Mac queda completo (cambio SDD `concurrencia-pc-mac`, lotes 3
a 5): el daemon de la máquina con el backend da turno con arrendamiento a las operaciones de la
otra, la Mac lo pide sola cuando su backend está en la tailnet, y `doctor` comprueba la pareja. Se
corrigen además el reagrupado del map/reduce que repetía rondas sin avanzar, un diff resumido
como si fuera un Markdown con secciones, `local_explain_code` troceado que no contestaba la
pregunta o citaba líneas corridas, y la fase «reintentando» que tapaba la espera al backend.

### Cómo actualizar

- **En la PC (daemon):** ejecuta `local-delegate update` o, si instalaste con versión fija,
  reinstala con `uv tool install --force --no-cache "local-delegate-mcp[llamaswap]==0.47.0"` (con
  tus extras). Reinicia el daemon y haz `/mcp` en Claude Code (o abre una sesión nueva): las
  sesiones abiertas siguen con el servidor MCP de la 0.46.0 hasta entonces.
- **El endpoint de turno se activa solo en el daemon** (`LOCAL_DELEGATE_TURN_SERVER`, encendido por
  defecto) y **necesita un secreto** en su entorno: la clave del backend (`LOCAL_DELEGATE_API_KEY`)
  o el token del puerto (`LOCAL_DELEGATE_WEB_TOKEN`). Sin ninguno responde `403 turn_needs_secret`
  y nadie de fuera puede pedir turno; las operaciones locales no cambian.
- **En la Mac:** actualiza igual. Si su `LOCAL_DELEGATE_BASE_URL` apunta a la PC por la tailnet
  (`*.ts.net`, `100.x` o un nombre corto), el turno común se activa solo con
  `LOCAL_DELEGATE_TURN_URL=auto` (el valor por defecto) y usa como credencial `Bearer` la clave del
  backend que ya tiene (o `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` si existe). A un backend público no se
  le pide turno. Para apagarlo, `LOCAL_DELEGATE_TURN_URL=off`.
- **Para volver atrás sin bajar de versión:** `LOCAL_DELEGATE_TURN_URL=off` en el cliente y
  `LOCAL_DELEGATE_TURN_SERVER=off` en el daemon (y reiniciarlo). Detalle en
  `docs/wiki/Remote-backend.md`.
- **Cambios que se notan:**
  - una salida troceada cuyo reagrupado no converge sale marcada con `finish_reason: "length"` y
    `truncated_out: true`, así que las métricas de truncado del panel pueden subir sin que haya
    más cortes reales;
  - `local_explain_code` con `path` y `question` añade la línea «Apariciones de … (búsqueda
    exacta)» y, si alguna línea citada no cuadra con el fichero, un aviso de líneas dudosas;
  - `doctor` deja notas nuevas sobre el turno remoto (secreto del endpoint, credencial, nombres de
    modelo con `:` o `/`), sin cambiar el veredicto a quien no usa la pareja PC+Mac.

### Añadido

- **El daemon puede dar turno a las operaciones de otra máquina** (concurrencia PC+Mac, lote 3,
  #500). Nuevo endpoint `/api/turn/*` (`acquire`, `heartbeat`, `release`): una operación de la Mac
  entra en la misma cola que las de la PC, con un arrendamiento que caduca a los 30 s sin latido
  (`LOCAL_DELEGATE_TURN_LEASE_S`), se ve en «En curso» con su máquina y cede el turno entre trozos
  igual que una local. Exige `Authorization: Bearer` con el token del puerto o la clave del backend;
  como mucho 16 arrendamientos (`LOCAL_DELEGATE_TURN_MAX_LEASES`), 8 por máquina. Solo lo sirve el
  daemon, y `LOCAL_DELEGATE_TURN_SERVER=off` lo apaga. `/api/daemon` y `daemon.json` llevan
  `daemon_id`, nuevo en cada arranque.
- **La Mac pide turno al daemon de la PC** (concurrencia PC+Mac, lote 4). Un proceso cuyo backend
  es el de otra máquina pide turno al daemon de esa máquina antes de cada operación
  (`LOCAL_DELEGATE_TURN_URL`, por defecto `auto`: el host de `LOCAL_DELEGATE_BASE_URL` con el
  puerto web, solo si ese host es privado, como el de la tailnet; a un backend público no se le
  pide nada), lo mantiene con un latido, lo cede entre trozos cuando se lo piden y lo suelta al
  terminar, también si la llamada se cancela. Mientras espera, el progreso dice «esperando turno en
  <máquina>» y su «En curso» lo marca en cola. Si ese daemon no responde, es de una versión
  anterior o rechaza la credencial, la operación sigue sin turno, como antes, y el evento lo dice
  (`remote_turn`); `local_status` añade la línea «Turno remoto». La credencial es la clave del
  backend o, si existe, `LOCAL_DELEGATE_REMOTE_WEB_TOKEN`. Con un backend local no cambia nada: no
  se hace ninguna petición. `LOCAL_DELEGATE_TURN_URL=off` lo apaga.
- **`doctor` comprueba el turno remoto** (concurrencia PC+Mac, lote 5), dentro del check «turno del
  daemon», sin añadir otro, y sin cambiar el veredicto ni el código de salida a quien no usa la
  pareja PC+Mac. En la máquina sin backend propio pregunta al daemon de la otra si acepta su
  credencial: `ok` con el turno activo; `warn` con el motivo y qué hacer si hay un daemon nuestro
  mal configurado (credencial rechazada, sin secreto, respuesta ilegible), si una
  `LOCAL_DELEGATE_TURN_URL` explícita no responde o no es válida, o con texto plano hacia un host
  que no es privado. Con `auto`, un backend privado que no responde como daemon (ollama, un
  llama-swap suelto) queda en una nota con la pista `LOCAL_DELEGATE_TURN_URL=off`, y con un
  backend público la línea no cambia. En la del backend, una nota si su daemon no tiene secreto
  para el endpoint (cómo ponerlo, o apagarlo con `LOCAL_DELEGATE_TURN_SERVER=off`) y, si lo tiene,
  un aviso de los modelos cuyo nombre lleva `:`, `/` u otro carácter que el endpoint quita, porque
  una operación de otra máquina con ese modelo iría sin turno (`no_turn`); un alias sin esos
  caracteres lo resuelve. La prueba es un `release` de un arrendamiento que no
  existe: no ocupa turno ni toca nada. La wiki documenta el turno común, su configuración por
  máquina, la seguridad, la degradación y el rollback (`docs/wiki/Remote-backend.md`).

### Corregido

- **`local_explain_code` comprueba los números de línea que cita** (#460). Con `path`, el modelo ve
  cada línea con su número y aun así citaba líneas corridas: para un `focus()` llamado en 233, 270,
  328 y 336 respondió 228/233/236/270. Ahora, con `path` y `question`, el servidor revisa al final
  la respuesta contra el fichero entero: las líneas citadas (`línea N`, `líneas N-M`, `L123`,
  `nombre: 123`, `228/233/236`) que no tienen, ni en ellas ni una línea antes o después, nada de lo
  que nombra la línea de la respuesta que las cita (sus identificadores, sus palabras de 4 letras o
  más, sus números de 2 cifras o más) ni los identificadores de la pregunta salen en un aviso;
  sobre 26 respuestas correctas de prueba avisa en una y detecta los 5 errores reales. Una
  respuesta cortada por `max_tokens` no comprueba su última línea. Cada identificador de código de
  la pregunta (entre comillas invertidas, con `()`, camelCase o snake_case, de 3 caracteres o más,
  sin los comunes como `this` y sin nombres de fichero como `App.tsx`) recibe una línea «Apariciones de `focus` en el fichero (búsqueda exacta): 233, 270, 328,
  336», con un tope de 20 y «…y N más». La prosa del modelo no se toca. Vale igual para un fichero
  troceado: la comprobación va después del paso final. Con `code` o sin `question`, la salida no
  cambia.
- **`local_explain_code` con `question` contesta la pregunta también en un fichero troceado**
  (#504). Con un fichero de ~72 KB devolvía un índice del fichero sin contestar: cada trozo pedía
  una viñeta por cada definición, el reagrupado repetía esa orden y el paso final decía «explica el
  fichero completo», así que la pregunta solo llegaba a una cláusula del paso final. Ahora cada
  paso la lleva: cada trozo anota solo lo que sirve para responderla (o «Nada relevante en este
  fragmento»), y el paso final la responde o dice claramente que las notas no bastan. Con
  pregunta, la respuesta ya no lleva añadida la línea de nombres registrados no mencionados. Sin
  pregunta, los prompts y el resultado no cambian.
- **El reagrupado de un documento troceado ya no repite rondas sin avanzar** (#497).
  `local_explain_code` con un fichero de ~48 000 caracteres tardaba unos 18 minutos y 65 llamadas:
  cada paso de reagrupado salía cortado, se partía y se reintentaba con el mismo tope, así que la
  ronda devolvía casi tanto texto como recibía y la siguiente volvía sobre lo mismo, tres veces,
  para acabar sin el paso final. Ahora un paso de reagrupado cortado solo se parte si las partes
  aún pueden reducir el grupo a la mitad; si una ronda no reduce el material al menos un 20 % y
  las notas siguen sin caber en el paso final, se para y devuelve las notas agrupadas y en orden
  con un aviso (`finish_reason: "length"`, `truncated_out: true`; `local_extract` lo da con
  `truncated` y el aviso en `_local_delegate`). Los reintentos partidos del
  map y del reagrupado comparten un tope de 4 llamadas por trozo, y la partición de un reintento
  ya no deja un tercer pedazo de pocas decenas de caracteres que costaba una llamada más. En la
  simulación del caso del issue: de 53 llamadas a 16.
- **Al agotar los tres niveles de reagrupado, la salida sale marcada como truncada** (#497). Antes
  devolvía las notas unidas como `stop` y sin aviso; ahora sale con `finish_reason: "length"`,
  `truncated_out: true` y el aviso. Las métricas de truncado del panel subirán por esto, sin que
  haya más cortes reales.
- **`local_summarize` sobre un diff ya no reparte los cambios por las secciones de un Markdown**
  (#499). Con el resumen estructurado encendido, las líneas de contexto de un `CHANGELOG.md`
  dentro del diff (` ## [0.46.0]`, con un espacio delante) se tomaban por títulos, y el modelo
  recibía la orden de resumir «por secciones»: los hunks del fichero siguiente (constantes y
  funciones de un `.py`) salían descritos como contenido de `[0.46.0]`, sin aviso. Lo mismo con
  los comentarios de nivel superior de un `.py` en el contexto (` # …`): salían como títulos y con
  el aviso de «secciones sin resumir». Ahora un diff
  unificado (la salida de `gh pr diff`, `git diff`, `git show`, `git format-patch`, `diff -u`,
  `diff -r` o `svn diff`, con su hunk `@@` o `@@@`; un `--- ` o un `Index:` sueltos al principio de
  un Markdown no bastan) nunca tiene estructura de documento: se resume en
  prosa, y el prompt le explica al modelo cómo leerlo (cabecera de cada fichero, `+`/`-` frente al
  contexto). El prompt del resto de entradas no cambia.
- **Una delegación que espera a que llama-swap cambie de modelo ya no sale como «reintentando»**
  (#508). Si un trozo se había re-partido por salida cortada, la banda del mod y el panel decían
  «reintentando» aunque lo que pasaba era la espera del cambio de modelo: `retry` tenía prioridad
  sobre `waiting_backend`. Ahora la espera va primero (`queued` > `waiting_backend` > `retrying` >
  `running`), y la fase `retry` se limpia en cuanto termina la re-partición del trozo, no cuando
  empieza el siguiente.
- **La captura del README vuelve a ser oscura y tiene versión clara.** Desde la 0.39.0 el panel
  sigue el tema del sistema y Chromium headless se presenta como claro, así que la captura salía
  clara. `scripts/dev/capture_dashboard.py` acepta `--theme dark|light` (por defecto `dark`), que
  fija `color_scheme` y borra la elección guardada; `docs/assets/dashboard.png` es la oscura de
  siempre y `docs/assets/dashboard-light.png` la clara, y el README las sirve con `<picture>` según
  el tema de quien lo lee. Cada manifiesto guarda su `theme` y `tests/test_capture.py` comprueba las
  dos.

## [0.46.0] - 2026-10-29

Primeros pasos del turno compartido entre la PC y la Mac (cambio SDD `concurrencia-pc-mac`, lotes 1
y 2): una delegación troceada larga ya no acapara el turno y cede entre trozos a la que choca con
ella, y la llamada que espera a que llama-swap cambie de modelo se ve como tal en el panel, en la
banda del mod y en el progreso MCP. Cuando una llamada se corta por `read_timeout`, el mensaje
nombra el modelo que lo bloqueaba.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP y el mod de la 0.45.1 hasta que se reinician.
- **Ejecuta `local-delegate update` y reinicia el daemon si lo usas**, como en cada versión: la
  cesión del turno y la vigilancia de la espera al backend viven en el proceso del daemon.
- **Si instalaste con una versión fija** (`uv tool install "local-delegate-mcp[llamaswap]==X.Y.Z"`),
  `uv tool upgrade` no sube nada: reinstala sin fijación con
  `uv tool install "local-delegate-mcp[llamaswap]@latest"` (con tus extras).
- **En la Mac no hay que cambiar nada de la configuración MCP** tras actualizar: la entrada que ya
  tienes sigue valiendo tal cual.
- **Variable nueva, opcional:** `LOCAL_DELEGATE_TURN_YIELD_S` (120 s; `0` apaga la cesión del turno
  entre trozos y deja el comportamiento anterior). Detalle en `docs/wiki/Configuration.md`.

### Añadido

- **Una operación larga cede el turno a otra que choca con ella** (cambio SDD
  `concurrencia-pc-mac`, lote 2). Si la primera de la cola lleva `LOCAL_DELEGATE_TURN_YIELD_S`
  (120 s) esperando un modelo que choca con el de una operación que ya tiene el turno desde hace al
  menos ese tiempo, esa operación lo suelta entre dos trozos y vuelve a pedirlo al final de la cola.
  Así una delegación troceada de muchos minutos ya no deja esperando a otra hasta que acaba: la
  espera queda acotada por ese tiempo más el trozo en curso. El evento de la operación que cedió
  lleva `turn_yields` (cuántas veces cedió) y la espera de después suma en `turn_wait_ms`.
  Si una operación cedió con la afinidad puesta, al volver se decide de nuevo (vuelve al alternativo
  si sigue cargado). Coste: cuando dos operaciones largas chocan, como mucho una pareja de cargas de
  modelo cada `LOCAL_DELEGATE_TURN_YIELD_S`; `LOCAL_DELEGATE_TURN_YIELD_S=0` lo apaga
  (comportamiento anterior). Por dentro, el turno del
  daemon gana una API sin bloqueo (`enqueue`, `poll`, `expire`, `remote_flight`, `wait_change`)
  que usará el turno compartido con la Mac, y al soltar o abandonar el turno se reevalúa la cola en
  el acto (la misma concesión que antes, sin esperar al siguiente tic).
- **Estado `waiting_backend` en `/api/inflight`, el panel y la banda del mod** (concurrencia
  PC+Mac, lote 1): una llamada cuyo envío lleva más de 3 s esperando a que llama-swap cambie de
  modelo ya no sale como «procesando». `/api/inflight` lleva `state: "waiting_backend"` y
  `backend_wait` con los modelos que tenía cargados; «En curso» la agrupa en «Esperando al backend»
  con el modelo cargado; la banda dice «esperando backend» con el modelo **pedido**, y el progreso
  MCP dice «esperando a que el backend cambie de modelo (cargado: X)». Cada envío se vigila aparte,
  también los trozos 2 y siguientes y los que van en paralelo. Un envío que contesta en menos de 3 s
  no consulta nada a llama-swap.

### Cambiado

- **El `read_timeout` nombra al culpable** (concurrencia PC+Mac, lote 1): con la foto de `/running`
  que ya toma la sonda de carga, el mensaje dice qué modelo tenía cargado llama-swap y, si se sabe,
  desde qué máquina lo usaban («llama-swap tenía cargado qwen… y no llegó a cambiar de modelo»), o
  que el modelo pedido estaba cargado pero ocupado. Sin foto, el texto de siempre. `error` y
  `error_class` no cambian; el log gana `read_timeout_cause` (`model_swap` o `busy`).

## [0.45.1] - 2026-10-29

Versión de correcciones: el reintento partido de un trozo cortado ya no vuelve a cortarse en
`local_explain_code`, el aviso de salida truncada cuadra con los pasos del log y el consejo de
actualizar funciona también cuando el paquete se instaló con una versión fija.

### Cómo actualizar

- **Si instalaste con una versión fija** (`uv tool install "local-delegate-mcp==X.Y.Z"`, por
  ejemplo `[llamaswap]==0.45.0`), `uv tool upgrade local-delegate-mcp` responde «Nothing to
  upgrade» y no sube nada; tu versión todavía da ese consejo viejo. Reinstala sin fijación, con tus
  extras: `uv tool install "local-delegate-mcp[llamaswap]@latest"` (o `local-delegate-mcp@latest`
  sin extras). Desde esta versión `local-delegate update` y `doctor` lo detectan solos.
- **Ejecuta `local-delegate update` y reinicia el daemon si lo usas**, como en cada versión: la
  corrección del reintento vive en el proceso del servidor.
- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP de la 0.45.0 hasta que se reinician.
- No hay variables nuevas ni cambios de configuración.

### Corregido

- **Los trozos de `local_explain_code` ya no se cortan otra vez al reintentarlos** (#487). En
  ficheros de código densos de unos 30 KB, el reintento partido de la 0.43.0 seguía acabando en
  `finish_reason: "length"`: el tope de salida del map de esta tool crece con el trozo, así que al
  partirlo se partía también el tope y las mitades volvían a quedarse cortas. Ahora cada parte
  conserva al menos el tope del paso cortado del que viene. Las demás tools troceadas mandan el
  mismo tope que antes.
- **El aviso de salida truncada cuadra con los pasos del log** (#487). «N de M llamadas» solo
  contaba los cortes que quedaban en el resultado, mientras `steps` mostraba también los que se
  reintentaron («1 de 13» frente a 4 pasos en `length`). El aviso añade ahora «aparte, R llamadas
  cortadas se repitieron partiendo su trozo», y `local_extract` lo da en el campo `retried_calls`
  sin cambiar el texto de `warning`.
- **El consejo de actualizar sirve también con una instalación de `uv tool` fijada a una versión**
  (issue #488). Si se instaló con `uv tool install "local-delegate-mcp==X.Y.Z"`, `uv tool upgrade`
  responde «Nothing to upgrade» con código 0 y no mueve nada. Ahora `local-delegate update` y
  `doctor` leen el `uv-receipt.toml` del entorno de la tool y, si la fijación es exacta, dicen que
  está fijada y recomiendan `uv tool install "local-delegate-mcp[<extras>]@latest"`, conservando los
  extras con los que se instaló (p. ej. `[llamaswap]`). Si el receipt falta, no se lee o no se
  reconoce, el consejo sigue siendo `uv tool upgrade local-delegate-mcp`.

## [0.45.0] - 2026-10-29

Esta versión hace visibles las delegaciones que se atascan o se pierden: las abortadas cuentan como
errores, una llamada tiene plazo propio en el daemon, la cola saturada avisa en vez de colgar, cada
llamada viva manda progreso para que Claude Code no la corte a los 300 s, y el panel y la banda del
mod separan la que procesa el backend de las que esperan. Además, el log de uso apunta desde qué
máquina vino cada delegación y cuánto esperó en cada fase, primer paso para medir la concurrencia
entre la PC y la Mac.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP y el mod de la 0.44.2 hasta que se reinician.
- **Ejecuta `local-delegate update` y reinicia el daemon si lo usas**, como en cada versión: el
  plazo por llamada, la cola saturada y el progreso viven en el proceso del daemon.
- **Si la Mac (u otro equipo) usa una entrada MCP `http` contra el `/mcp` del daemon de la PC**,
  añádele la cabecera `"headers": {"X-Local-Delegate-Host": "mac"}` si quieres que sus llamadas se
  distingan en el log de la PC: detrás de `tailscale serve` el daemon ve todas las conexiones desde
  `127.0.0.1`. Un MCP propio en stdio no lo necesita: manda la cabecera solo.
- **Variables nuevas, todas opcionales** (los valores por defecto sirven):
  `LOCAL_DELEGATE_CALL_MAX_S` (1800 s; plazo de una llamada en el daemon, cola incluida; `0` lo
  apaga), `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` (900 s sin que la cola avance antes de fallar con «cola
  saturada»), `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` (20 s entre avisos de progreso) y
  `LOCAL_DELEGATE_MACHINE_NAME` (nombre de la máquina en el log y en la cabecera; por defecto, el
  nombre corto del equipo). Detalle en `docs/wiki/Configuration.md`.

### Añadido

- **El log de uso dice desde qué máquina vino cada delegación y dónde esperó** (tarjeta
  «Concurrencia y cola PC+Mac», paso 0). Cada entrada lleva `host` (nombre corto del equipo, o
  `LOCAL_DELEGATE_MACHINE_NAME`) y, si pasó por el backend, `concurrency`: hora UTC de inicio y fin
  de cada fase (turno, plaza, backend), el modelo pedido y, si la llamada lleva más de 3 s esperando
  al backend, qué tenía cargado llama-swap en ese momento y si esperaba un cambio de modelo. Una
  llamada que llega al `/mcp` del daemon desde otra máquina queda con el `host` de esa máquina (y
  `host_via`) en el log y en `/api/inflight`. Toda petición al backend lleva la cabecera
  `X-Local-Delegate-Host`, y el daemon apunta las peticiones en vuelo que ve en llama-swap con su
  máquina de origen. Campos nuevos y opcionales: el panel y `/api/stats` leen igual los logs viejos.
  Cómo cruzar los logs de la PC y la Mac, en `docs/wiki/Savings-and-metrics.md`.

### Corregido

- El mod y el panel ya no confunden la delegación que procesa el backend con las que esperan (issue #477): cada entrada de `/api/inflight` lleva `state` (`running`, `retrying` o `queued`, y `queue_position` en una espera de turno), sacado de la plaza que tiene la llamada y de su espera reales, no del texto de la fase. La banda del mod nombra primero la que está en el backend y, si no hay ninguna, la más antigua en cola diciendo que espera (`en cola · 4 min 0 s`); «En curso» del panel separa «Procesando (n)» y «En cola (m)». Con un daemon anterior, sin `state`, los dos se comportan como antes.
- **Las delegaciones abortadas ya cuentan como errores** (#476). Una llamada que se cortaba por
  plazo o que moría con una excepción no dejaba línea en `usage-YYYYMM.jsonl`, y el panel
  enseñaba 0 % de errores con fallos reales. Ahora queda con `ok: false`, el motivo y lo medido
  hasta ese momento (duración, esperas de turno y de plaza, llamadas reales).
- **Plazo propio del daemon por llamada: `LOCAL_DELEGATE_CALL_MAX_S`** (1800 s; `0` lo apaga)
  (#476). Antes no había tope: un cliente que se rinde no siempre se lo dice al daemon, y la
  operación seguía trabajando trozo a trozo sin que nadie la esperara. El plazo aplica a **todos**
  los clientes, también a los de `stdio` y al puente de Claude Desktop: una llamada que pase de
  1800 s en el daemon, cola incluida, se cancela con un error que dice por qué y queda en el log con
  `cancel_reason: "deadline"`. Si de verdad necesitas llamadas más largas, súbelo o ponlo a `0`.
- **Cola saturada con aviso claro** (#476). Si quien espera turno o plaza lleva
  `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` (900 s) sin que la cola avance (ningún trozo terminado por quien
  tiene el turno o la plaza, ni cambio de quién lo tiene), la llamada falla en el acto con «cola
  saturada…», qué hay por delante y qué hacer, en vez de bloquear al cliente hasta su plazo. Una
  cola lenta que avanza no corta a nadie, y una llamada sola, sin cola, no cambia.
- **Las delegaciones en cola ya no se cortan a los 300 s** (#479). Claude Code corta una tool
  que pasa 300 s «sin respuesta ni progreso», y una delegación que esperaba turno o hacía una
  inferencia larga no mandaba nada. Ahora cada llamada viva envía `notifications/progress` cada
  `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` (20 s) con su fase: «esperando turno, puesto N», «esperando
  una plaza libre», «procesando el trozo k/N». Funciona en el daemon HTTP, en stdio y en el puente
  de Claude Desktop, siempre que el cliente pida progreso (`progressToken`).
- **Ninguna llamada ocupa el turno sin verse** (#479). Una delegación viva de más de 30 min salía
  de `/api/inflight` y del panel por la limpieza de entradas huérfanas, aunque seguía con su
  puesto en la cola del turno: las de detrás veían `turn_position: 5` sin nadie delante. Ahora una
  llamada viva del daemon sigue visible tenga la edad que tenga; la limpieza queda para las
  huérfanas de verdad. Límite: cada proceso solo conoce sus propias llamadas vivas. Una llamada de
  más de 30 min de otro proceso (un servidor `stdio`, como el de Codex) se sigue quitando del panel
  del daemon por edad, aunque siga en marcha.
- En Windows, «En curso» y la banda del mod ya no arrastran durante 30 min las delegaciones de un daemon o proceso `stdio` que murió (issue #483): `_pid_alive` comprobaba solo que el proceso se pudiera abrir, y eso funciona mientras alguien conserve un handle suyo. Ahora pide el código de salida y solo `STILL_ACTIVE` cuenta como vivo; el handle se cierra siempre. Un PID que existe pero no se puede consultar (otro usuario: acceso denegado en Windows, `EPERM` en Linux y macOS) cuenta como vivo, en vez de purgarse.

## [0.44.2] - 2026-10-28

Esta versión corrige dos casos en que la delegación ocultaba información: el mod de lectura ya no
resume una lectura por rango en un subagente ni en un fichero corto, y `local_extract` avisa cuando
trocea un documento y algún campo queda sin valor, en vez de devolver `null` en silencio.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP y el mod de la 0.44.1 hasta que se reinician.
- **Ejecuta `local-delegate update`** (y reinicia el daemon si lo usas), como en cada versión.

### Corregido

- **El mod de lectura ya no resume una lectura por rango en un subagente ni en un fichero corto**
  (#472). Un rango que, sumado a lo leído antes en la sesión, llegaba al 80 % del fichero se
  sustituía por un resumen; en un fichero de unas 130 líneas eso saltaba enseguida y un subagente
  que necesitaba las líneas exactas acabó leyéndolo con `python -c` por Bash. Ahora en un subagente
  un rango pasa siempre literal: permite editar el fichero después, como cualquier lectura literal,
  pero no gasta el margen del 80 % del hilo principal, que puede seguir leyendo por rangos y
  editando lo que el subagente leyó entero. En el hilo principal un rango también pasa literal si el
  fichero es corto (200 líneas o menos y menos de 32 KB) o si empieza después de su última línea.
  Cuando un rango sí se resume, el aviso dice qué líneas no llegaron literales y cuántas se pueden
  pedir todavía en tramos más cortos, o que ya no queda margen en esta sesión.
- **`local_extract` ya no devuelve campos `null` en silencio con un documento troceado** (#473).
  Con un documento mayor que la ventana del modelo, si algún campo quedaba `null` en todos los
  trozos el resultado no lo decía, y ese `null` se leía como «no existe» cuando solo significaba «no
  visto». Ahora `_local_delegate.chunked` trae cuántos trozos hubo y qué campos quedaron sin valor
  (`pieces`, `null_fields`, `notice`), y `warning` lleva el aviso si no había ya uno de truncado.
  Las claves que ya existían no cambian.
- **La combinación final de `local_extract` ya no pierde un valor que algún trozo sí traía**
  (#473). Cuando varios trozos traen datos, el modelo los combina y podía devolver `null` en un
  campo que un trozo tenía. Ahora cada campo que queda `null` tras combinar toma el primer valor no
  nulo de los trozos, en orden, sin llamar al modelo; nunca se sobrescribe un valor del modelo.

## [0.44.1] - 2026-10-28

Esta versión corrige el aviso de lectura con imágenes: al leer una imagen grande, el hook y el mod
del plugin recomiendan ahora `local_describe_image` con `path` en vez de leerla por rangos de
líneas, y los ficheros que ninguna tool local puede tratar pasan en silencio.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP y los hooks de la 0.44.0 hasta que se reinician.
- **Ejecuta `local-delegate update`** (y reinicia el daemon si lo usas), como en cada versión.

### Corregido

- **El aviso de lectura ya no manda a leer una imagen por rangos de líneas** (#469). Al hacer `Read`
  de una imagen grande, el hook de lectura y el mod del plugin recomendaban `local_extract` y
  `offset`/`limit` (en un subagente) o «una tool local_*» genérica (en el hilo principal), que no
  sirven para un binario. Ahora una imagen que acepta `local_describe_image` (`.png`, `.jpg`,
  `.jpeg`, `.gif`, `.webp`) recibe esa tool con `path`, en la misma banda de tamaño que antes, y el
  resto (`.svg`, `.bmp`, `.ico`, una imagen pequeña y los documentos `.pdf`/`.ipynb`, que `Read`
  tampoco muestra por líneas) pasa en silencio. `hook classify` añade el campo `describable`.

## [0.44.0] - 2026-10-28

Esta versión blinda el instalador y afina dos tools. `install`, `uninstall` y `update` ya no
reescriben un fichero de configuración que no saben leer, escriben de forma atómica y no pisan lo
que Claude Code guarde mientras tanto; el arranque de llama-swap deja de ejecutar un `llama-swap.exe`
de la carpeta actual. `local_explain_code` con `path` da números de línea reales, y
`local_commit_msg` se ciñe a lo que trae el diff y sigue el idioma del historial del repo.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP de la 0.43.0 hasta que se reinician.
- **Ejecuta `local-delegate update`** (y reinicia el daemon si lo usas), como en cada versión.
- **Si usas `LLAMASWAP_EXE`:** tiene que ser una ruta **absoluta** a un fichero que exista. Con una
  relativa o una que no existe, el arranque de llama-swap avisa y no arranca (antes la aceptaba o
  caía al nombre suelto). Sin la variable, `llama-swap` se busca solo en las carpetas absolutas del
  `PATH`.
- **Si `install`/`update` falla diciendo que un fichero no es UTF-8:** guárdalo en UTF-8 (p. ej.
  un `CLAUDE.md` en cp1252 o UTF-16) y repite; el fichero no se ha tocado.

### Corregido

- `install`, `uninstall` y `update` ya no reescriben un `CLAUDE.md`, `AGENTS.md`, el `config.toml`
  de Codex o `~/.claude.json` que no esté en UTF-8 (cp1252, UTF-16) o no se pueda leer: antes lo
  rehacían desde vacío y daban la acción por buena, perdiendo tus reglas y otros `[mcp_servers.*]`.
  Ahora la acción falla con un mensaje claro y el fichero queda intacto (un UTF-8 con BOM sí vale y
  el BOM se conserva). El `.bak` se crea **una sola vez**, la primera que se toca el fichero, y no
  se pisa después; y `update` cambia el pin solo en la entrada de local-delegate (en
  `~/.claude.json`, vía JSON), nunca en el resto del fichero (#462).
- Las escrituras de `~/.claude.json`, `~/.claude/settings.json` y del resto de configuraciones son
  atómicas (temporal en la misma carpeta + reemplazo, conservando BOM, fin de línea y permisos): un
  corte a mitad ya no deja el fichero truncado. Si Claude Code guarda el fichero mientras `install`,
  `uninstall` o `update` lo modifica, el cambio se reaplica sobre lo nuevo en vez de pisarlo; si
  vuelve a cambiar, o sigue bloqueado en Windows, la acción falla con un mensaje claro sin tocarlo.
  Si el JSON resultante es idéntico, ya no se reescribe ni se crea `.bak` (#467).
- Un `--python` con espacios o `\` (p. ej. `C:\Program Files\Python312\python.exe`) ya no deja en
  `settings.json` hooks que el shell parte en el espacio (y que en `UserPromptSubmit` bloqueaban
  cada prompt): el intérprete se escribe con `/` y entre comillas, como la ruta del script; un
  nombre suelto como `python` queda igual. Límite: un comando que empieza entre comillas no lo
  ejecuta PowerShell; Claude Code ejecuta los hooks con `sh` (#465).
- `local_explain_code` con `path` da números de línea reales: el modelo ve cada línea con su número
  del fichero (también en cada trozo cuando se trocea) y el paso final conserva `nombre: línea`, así
  que se puede preguntar dónde está algo y leer solo ese rango con `Read`. Con `code=` en línea no se
  numera (#464, cierra #460).
- `local_commit_msg` con diffs grandes ancla el mensaje a la lista de archivos (con su estado
  A/M/D/R) y a las definiciones de primer nivel añadidas, quitadas o tocadas, calculadas del diff sin
  modelo, para no mencionar cambios que no están en él. Sin `LOCAL_DELEGATE_COMMIT_LANGUAGE`, si el
  diff está dentro de un repo cuyos últimos commits están claramente en español o en inglés (se lee
  el reflog, sin lanzar `git`), el mensaje sigue ese idioma; si no, el del producto, como antes
  (#463, cierra #461).

### Seguridad

- El arranque de llama-swap (`update --restart-backend`, el arranque que se ofrece y
  `LOCAL_DELEGATE_AUTOSTART`) ya no ejecuta un `llama-swap.exe` que esté en la carpeta actual (en
  Windows se buscaba ahí primero, así que uno incluido en un repo clonado corría con tus permisos):
  lo busca solo en las carpetas absolutas del `PATH`. Si `LLAMASWAP_EXE` no es una ruta absoluta a
  un fichero que exista, avisa y no arranca. El doctor tampoco ejecuta un `llama-server` suelto desde
  la carpeta actual (#466).

## [0.43.0] - 2026-10-27

Esta versión cierra dos fallos de las delegaciones troceadas. El map/reduce ya no da por buenos los
parciales que el modelo cortó por `max_tokens`: los parte y los reintenta, y si aun así queda alguno
cortado, el aviso dice qué trozo y qué líneas. Y el panel deja de mezclar trozos con llamadas al
backend: la actividad pinta `3 +1` (tres trozos y una combinación) y «En curso» dice en qué fase va.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Las sesiones
  abiertas siguen con el servidor MCP de la 0.42.0 hasta que se reinician.
- **Ejecuta `local-delegate update`** (y reinicia el daemon si lo usas), como en cada versión.
- **Si lees el log de uso con tus propios scripts:** los eventos troceados llevan ahora `pieces`
  (el número de trozos). `chunks` no cambia de significado: sigue siendo el número de llamadas al
  backend, así que lo que ya sumabas sigue valiendo. Los eventos anteriores no traen `pieces`.

### Corregido

- El map/reduce ya no acepta un parcial cortado por `max_tokens`: si un paso del map o del
  reagrupado sale por `length`, se descarta, se parte el trozo (o el grupo) y se reintenta, hasta
  dos niveles, como ya hacía el troceado de las transformaciones. `local_explain_code` tiene un
  tope propio en el map (proporcional al trozo, hasta `CHUNK_MAX_TOKENS`) en vez de los 764
  tokens comunes con los que cortaba sus notas en todas las delegaciones troceadas. Si aun así
  queda un parcial cortado, el aviso dice qué trozo y sus líneas, y en el log el paso
  reemplazado lleva `"retried": true` (#455).
- **El panel ya no confunde trozos con llamadas al backend en una delegación troceada.** «En
  curso» mostraba «Trozo 3/3» y la actividad, al terminar, «4×»: eran 3 trozos y 1 combinación.
  El log guarda ahora también `pieces` (los trozos) junto a `chunks` (que sigue contando las
  llamadas, por compatibilidad), y la actividad pinta `3 +1` con el título «3 trozos · 4 llamadas
  al backend»; el diálogo de detalle de la fila muestra las dos cifras. Los eventos viejos, sin
  `pieces`, se ven como antes. «En curso» dice «Combinando 3 trozos…» durante la combinación y
  «Reintentando trozo n/total» cuando un trozo cortado se vuelve a partir, también en el
  map/reduce. (#454)

## [0.42.0] - 2026-10-27

Esta versión cierra la mayor parte de la revisión de seguridad del 2026-10-23 sobre el panel y el
puerto del daemon: rechaza un `Host` o un `Origin` ajenos (DNS rebinding), `record-read` ya no
escribe donde diga la petición, el panel escapa lo que pinta y se sirve con una
Content-Security-Policy, la web del modo stdio pide el token y una variable vacía ya no abre el
panel a todas las interfaces. Además, con el backend inalcanzable las `local_*` dejan de insistir y
los avisos dejan de sugerir delegar, la banda del mod no cuenta como delegaciones los intentos
fallidos ni enseña las delegaciones de otra sesión, y los subagentes reciben sus propias reglas.

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Los mods y los
  hooks se cargan al empezar la sesión: las abiertas siguen con los de la 0.41.1.
- **Ejecuta `local-delegate update`.** Reescribe el bloque gestionado de `CLAUDE.md`/`AGENTS.md`
  (con las reglas nuevas para subagentes) y añade el hook `SubagentStart` en las instalaciones por
  settings. Quien use el plugin lo recibe con él.
- **Si entras al panel por un nombre que no es `localhost`/`127.0.0.1`** (por ejemplo, con
  `tailscale serve` o un proxy), **pon ese nombre en `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS`** en el
  entorno del daemon (su lanzador o tarea programada). Si no, el panel y `/api/*` responden 421.
  Varios nombres van separados por comas.
- **La web del modo stdio pide ahora el token.** Si tienes `LOCAL_DELEGATE_WEB_TOKEN` puesto, la web
  que levanta un proceso stdio cuando el daemon no corre exige ese token igual que el daemon.
- **Una variable vacía ya no cuenta como puesta.** Si alguna de tus variables de local-delegate
  queda vacía (por ejemplo, un `${VAR}` que expande a nada), ahora toma su valor por defecto: en el
  caso de `LOCAL_DELEGATE_WEB_HOST`, el panel y el MCP pasan a escuchar solo en `127.0.0.1`.
- **En la Mac (o en cualquier equipo donde el daemon lo lance un script propio), comprueba que el
  lanzador exporta `LD_HOOK_TELEMETRY_LOG`.** `record-read` solo escribe en la telemetría del propio
  daemon; si el lanzador no la exporta, el daemon responde 403 y el mod registra sus decisiones por
  el proceso, que puede perder alguna tras el diálogo.

### Seguridad

- **El puerto del daemon rechaza un `Host` o un `Origin` ajenos y cierra el DNS rebinding.** El
  panel, `/api/*`, `/daemon/status` y `/mcp` (y la web del modo stdio) responden 421 a un `Host`
  que no sea loopback o el propio `LOCAL_DELEGATE_WEB_HOST`, y 403 a un `Origin` de otra web.
  Hasta ahora, sin token, una página cualquiera que hiciera rebinding a `127.0.0.1` podía leer todo
  el panel y usar `/api/hook/classify` como oráculo para saber qué ficheros existen. La variable
  nueva `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS` añade nombres permitidos (SDD `panel-host-check`, #446).
- **`record-read` solo escribe en la telemetría del propio daemon.** `POST /api/hook/record-read`
  escribía en el fichero que dijera la petición; ahora solo en el `LD_HOOK_TELEMETRY_LOG` del
  lanzador del daemon, y otro destino da 403 sin escribir (el mod registra entonces por el
  proceso). Las rutas `/api/hook/*` exigen `application/json` y rechazan cualquier `Origin`, haya
  token o no: una web abierta en el equipo podía añadir una línea a cualquier `.jsonl`
  (SDD `panel-record-read-and-xss`, #448).
- **El panel escapa lo que pinta y se sirve con una Content-Security-Policy.** Todos los campos del
  log que el panel muestra se escapan, también dentro de atributos (una guarda en los tests cuenta
  todas las plantillas), y la CSP solo deja correr los scripts del propio panel: una línea hostil
  en el log ya no se ejecuta al abrirlo (#448).
- **La web del modo stdio exige el token.** Cuando el daemon no corre, el proceso stdio levanta su
  propia web; esa web servía el panel y `/api/*` sin credencial aunque `LOCAL_DELEGATE_WEB_TOKEN`
  estuviera puesto. Ahora lo exige igual que el daemon (#451).
- **Una variable vacía o solo con espacios cuenta como no puesta.** Con `LOCAL_DELEGATE_WEB_HOST`
  vacía (un `${VAR}` que expande a nada), el panel y el MCP escuchaban en todas las interfaces y sin
  la guarda del `Host`; ahora escuchan en `127.0.0.1`. Lo mismo vale para `BASE_URL`, los
  `MODEL_*`, `BACKEND_ORIGIN` y `LLAMASWAP_LISTEN`, que toman su valor por defecto (#451).

### Añadido

- **Hook `SubagentStart`.** Al arrancar cada subagente le recuerda cargar las tools `local_*` (son
  diferidas y un subagente no las tiene a mano) con `ToolSearch` y leer los ficheros grandes por
  rangos. Se instala siempre, por plugin y por settings (issue #443, #447).
- **Reglas para subagentes.** El bloque de `CLAUDE.md`/`AGENTS.md`, el catálogo de los subagentes y
  la skill `local-delegation` (sección «Subagentes», con ejemplos de revisión e implementación)
  explican cómo delegar desde un subagente. `update` reescribe los bloques viejos (#447).
- **El backend inalcanzable se detecta y se deja de insistir.** Tras 3 fallos de conexión seguidos
  (por ejemplo, una VPN que impide resolver el nombre del backend), las `local_*` responden al
  momento que el backend no está y que hagas tú la tarea, sin llamarlo y sin contarlo como
  delegación ni como fallo. Se recupera solo: al vencer la espera (60 s, que se dobla hasta 600 s)
  la siguiente llamada vuelve a probar, y `local_status` o el panel lo cierran en cuanto ven el
  backend. Mientras dura, los avisos de `Read`, de la shell y del prompt y el mod de lectura dejan
  de sugerir delegar. Se ajusta con `LOCAL_DELEGATE_BACKEND_BREAKER`, `_FAILURES`, `_S` y `_MAX_S`
  (issue #436, #449).
- **`/api/stats` trae `total.connection_failures`** y **`/api/inflight` acepta `?session=<id>`**,
  que marca cada entrada con `mine` (y añade `mine_count`); sin el parámetro responde igual que
  antes (#444, #445).

### Corregido

- **La banda del mod ya no cuenta como delegaciones los intentos fallidos.** Con el backend
  inalcanzable marcaba 17 delegaciones donde hubo 2; ahora dice `2 delegaciones · 15 fallidas`. Y un
  fallo de conexión (`dns`, `refused`…) ya no suma «llamadas reales» al backend en el panel
  (issue #436, #444).
- **Solo la sesión que delega ve «DELEGANDO».** Las demás sesiones veían la tool, el tiempo y los
  trozos de una delegación ajena como si fuera suya; ahora ven ` ● LISTO ` con «en uso por otra
  sesión», sin detalles de la llamada (issue #442, #445).
- **Los subagentes localizan con `local_*` y leen solo el rango.** Dentro de un subagente, el aviso
  del hook de `Read` (mod y settings) daba permiso para leer entero un fichero grande «si necesitas
  líneas exactas», y no valía para el código. Ahora pide localizar las líneas con
  `local_extract`/`local_explain_code` (con `path`) y leer ese rango con `offset`/`limit`. El hilo
  principal no cambia (issue #443, #447).

### Dependencias

- **Al día (#450, que agrupa los PRs #437–#441 de Dependabot, y #452):** `fastapi` 0.161.1,
  `httpx2` y `httpcore2` 2.16.0, `filelock` 4.2.4, `platformdirs` 4.13.5; de desarrollo, `ruff`
  0.17.2, `playwright` 1.64.1 y `virtualenv` 21.14.13. Socket les da 0,7 o más en todas.

## [0.41.1] - 2026-10-23

La banda de estado del mod estrena diseño propio en la terminal y en Claude Desktop, se refresca
sin esperar al turno y dice qué tool está trabajando, con minutos y trozos (SDD
`claude-plugin-and-mods`, F4-band, F4-live-fixes y F4-desktop-spacing). Además, las decisiones del
diálogo del mod de lectura llegan por fin a la telemetría, una sola línea por decisión, y el resumen
dice la regla real para leer el fichero literal (F4-read-fixes y F4-live-fixes).

### Cómo actualizar

- **Abre una sesión nueva de Claude Code (o de Claude Desktop) tras actualizar.** Los mods se
  cargan al empezar la sesión: las abiertas siguen con la banda de la 0.41.0 hasta que las cierres.
- **La banda tiene dos estilos:** la opción nueva `status_style` vale `bar` (por defecto, una fila)
  o `line` (una raya sobre una línea de texto). Se cambia en el menú de configuración del plugin
  (`/plugin`).

### Añadido: la banda de estado nueva

- **Terminal: una barra de una fila.** Con el fondo de los mensajes del tema, una etiqueta de
  estado en vídeo inverso (` ● LISTO `, ` ◐ DELEGANDO `, ` ○ CAÍDO `, ` ◌ SIN DATOS `,
  ` ○ SIN SERVICIO `), el modelo atenuado, las cifras en negrita con sus etiquetas atenuadas y el
  modo de lectura a la derecha. Sin raya y sin filas vacías encima ni debajo: pasa de tres filas a
  una, y sin modelo cargado ya no queda un `·` pegado a la etiqueta (`● LISTO 29 delegaciones`).
  Con `status_style` = `line`, una raya atenuada sobre `local-delegate · ● qwen3-8b listo ·
  3 delegaciones · 12,3k tokens ahorrados ≈ $0,18 · lecturas: pregunta`, en dos filas.
- **Claude Desktop: una sola línea de texto en dos tonos, como las de la propia app.**
  `local-delegate · ● Listo · qwen3-8b · 3 delegaciones · 12,3k tokens ahorrados ≈ $0,18`, con los
  datos en color normal, el resto atenuado, el color solo en el punto (y en la palabra cuando el
  modelo está caído o el servicio no responde) y el modo de lectura a la derecha. Delegando:
  `◐ Delegando local_summarize 7/9 · 3 min 16 s +1 más`, con el verbo atenuado y la tool en color
  normal para que se distingan. Sin borde, fondo, enlace ni props de tipografía: la primera versión
  de F4-band (una píldora con borde y el nombre como enlace al panel) parecía un botón, inflaba la
  tarjeta, sacaba el enlace de la línea base y lo abría en 401, porque el panel pide token. Los
  tamaños de letra, la monoespaciada y las cifras tabulares esperan a que la CLI mínima los
  acepte: la 2.1.292 rechaza el árbol entero por `size` y dibuja su propia banda.
- **Se refresca sin esperar al turno.** Un temporizador relee `/api/inflight` y `/api/backend`
  (solo HTTP al daemon, nunca un proceso) cada segundo mientras hay una delegación en curso o un
  modelo cargando, y cada 30 s si no; una llamada a una tool de local-delegate pone el ritmo rápido
  al instante y, al acabar, trae las cifras de la sesión. Solo se redibuja si algo cambió, y el
  temporizador se para al cerrar la sesión.
- **Dice qué tool está trabajando, con minutos y trozos.** En «delegando», la tool y lo que lleva
  (`◐ qwen3-8b delegando · local_summarize 4 s`; con varias, la más antigua y `+N`), y el punto
  gira (◐◓◑◒) con esos segundos. Pasado el minuto sale en minutos (`3 min 16 s`; en inglés
  `3m 16s`) en vez de `196 s`, y una delegación partida en trozos dice por cuál va
  (`local_summarize 7/9 · 3 min 16 s`).
- **Textos más claros.** «modelo local listo / delegando / caído», «servicio local sin respuesta»,
  «tokens ahorrados», un estado «sin datos» cuando el backend no responde a la consulta, el modo de
  lectura según haya diálogo («lecturas: pregunta» o «lecturas: resume solo») y sin el rombo ◆.

### Corregido

- **Las decisiones del diálogo del mod de lectura llegan a la telemetría.** En la 0.41.0 el mod
  registraba sus decisiones solo con un proceso, y las que se tomaban en el diálogo («resumir» /
  «leer entero» / cerrarlo) no llegaron nunca: no había ni una línea `summarized`, `read_whole` ni
  `dismissed`. Ahora van primero al daemon (`POST /api/hook/record-read`, con token y solo desde
  `127.0.0.1`), que escribe la misma línea que `hook record-read` con el entorno del cliente, y el
  proceso queda de respaldo. Si ninguna vía la toma, queda rastro (log de depuración y
  `hook-failures.jsonl`, sin ruta ni contenido) y se reintenta en la siguiente llamada a una tool.
- **Una decisión del mod de lectura deja una sola línea en la telemetría.** En la prueba en vivo
  una lectura resumida dejó dos líneas `summarized`: el daemon, ocupado, contestó después del tope
  de 1 s del mod pero escribió la línea; el mod la dio por perdida (con su rastro en
  `hook-failures.jsonl`) y la volvió a escribir en la llamada siguiente. Ahora cada decisión lleva
  un `id` que el mod pone una vez y manda por todas las vías, y `record-read` no escribe un `id` que
  ya está en la cola del fichero. Si el daemon se pasa del tope, la línea espera a la siguiente
  llamada (sin lanzar el proceso a la vez ni dejar rastro) y solo queda rastro si ese intento
  también falla.
- **El resumen dice la regla real para leer el fichero literal.** Decía «léelo antes con
  `offset`/`limit`», y una franja que llevaba lo leído del fichero al 80 % se volvía a resumir sin
  explicar por qué. Ahora dice hasta cuántas líneas se pueden leer literales en la sesión y, si se
  resumió una franja, que fue por lo acumulado (no por el tamaño del tramo), cuántas líneas se
  llevan y cuántas quedan; y que para editar basta una lectura literal del tramo que se va a
  cambiar. El rechazo de `Edit`/`Write` tras un resumen dice lo mismo. El criterio no cambia.
- **Banda en Claude Desktop: textos menos pegados.** En la letra proporcional de Desktop el
  espacio normal sale estrecho y ` · ` quedaba casi pegado a los textos. Ahora el `·` va entre dos
  espacios de medio cuadratín (U+2002), que tienen ancho fijo y el navegador no colapsa, y el punto
  de estado se une a su palabra con un espacio que no se parte (U+00A0). La terminal no cambia.
- **Banda en Claude Desktop: ya no pierde las cifras mientras delega.** El recorte contaba cada
  letra como una celda de la fuente monoespaciada, pero Desktop dibuja la banda con su letra
  proporcional, que ocupa unas tres cuartas partes de una celda, así que quitaba las cifras con
  media tarjeta vacía. Ahora en Desktop cada letra cuenta 0,75 celdas (y el espacio ancho, una): en
  una banda de unas 100 celdas siguen las delegaciones y los tokens ahorrados, y con sitio, también
  el modo de lectura a la derecha. Siempre en una sola fila.

## [0.41.0] - 2026-10-23

El mod de lectura del plugin de Claude Code, encendido por defecto (SDD `claude-plugin-and-mods`,
F3 y F4): la prosa grande que se lee entera llega resumida por `local_summarize` como resultado de
la propia tool, y mientras el mod actúa los hooks de lectura de esa sesión se apartan. Un solo
clasificador decide qué lee cada llamada, para el mod y para los hooks, y el mod se lo pregunta al
daemon en vez de arrancar un proceso: medido con `claude -p` en Windows, la sobrecarga por llamada
`Bash` quedó en −9 ms de mediana y −49 ms de p95 (tope +150 / +300 ms), es decir, dentro del
ruido. El mod gana una banda de estado sobre el prompt. En macOS las credenciales salen también
del Llavero. Una delegación cuyo cliente se va se para de verdad. Los siete nombres retirados en
la 0.38.0 salen del registro de obsoletos, y `doctor` pasa a 34 checks.

### Lo que rompe y cómo actualizar

- **Abre una sesión nueva de Claude Code tras actualizar.** Los mods se cargan al empezar la
  sesión: las que ya estaban abiertas siguen con el mod de la 0.40 (sin lectura guiada ni banda
  nueva) hasta que las cierres.
- **El mod de lectura sale encendido.** Con el plugin, una lectura entera de prosa grande (`.md`,
  `.txt`, `.markdown`, `.rst` por encima de `LD_HOOK_READ_SUGGEST_KB`) con la capa que bloquea
  encendida ya no se rechaza: llega resumida (con diálogo, la persona elige «resumir con el modelo
  local / leer entero»). Tras un resumen, escribir en ese fichero se rechaza hasta leerlo de
  verdad. La opción `read_mod_enabled` **sin valor guardado cuenta como encendida** en el mod, en
  los hooks de lectura del plugin y en `doctor`; solo `false` la apaga.
  - Si en la 0.40.0 guardaste `read_mod_enabled` en `false` desde el menú de configuración del
    plugin, **sigue apagado**: para encenderlo, vuelve a ese menú (el de configuración del plugin en Claude
    Code, `/plugin`) y ponla en `true`; después abre una sesión nueva.
  - Para volver al comportamiento de la 0.40, ponla en `false` en ese mismo menú.
- **Los siete nombres retirados en la 0.38.0 salen del registro de obsoletos**: `doctor` y
  `local_status` ya no avisan, `update` e `install` ya no los migran y el subcomando y la opción
  viejos dan el error genérico de argparse (código 2). Siguen sin efecto, igual que desde la
  0.38.0. Si alguno sigue puesto, renómbralo a mano: `recalcular-coste` → `recompute-cost`,
  `--reiniciar-calibracion` → `--reset-calibration`, `LD_HOOK_READ_BLOQUEAR` →
  `LD_HOOK_READ_BLOCK`, `LD_HOOK_READ_INTERRUPTOR` → `LD_HOOK_READ_SWITCH_FILE`,
  `LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO` → `LOCAL_DELEGATE_STRUCTURED_SUMMARY`,
  `LOCAL_DELEGATE_COSTE_RESPALDO` → `LOCAL_DELEGATE_COST_FALLBACK` y
  `~/.claude/local-delegate-bloqueo-apagado` → `~/.claude/local-delegate-block-off`.
- **`head X` ya no se bloquea** en el hook de shell (saca diez líneas, no el fichero entero), y
  `type X` y `gc X` solo cuentan como volcado en PowerShell (en Bash, `type` dice qué es un
  comando).

### Añadido

- **Mod de lectura** (pieza `read` del mod, opción `read_mod_enabled`, encendida por defecto;
  REQ-020 a REQ-022). Clasifica cada llamada que puede leer o escribir un fichero. Una lectura
  entera de prosa grande, o unas franjas que juntas cubren el 80 % de sus líneas, pasa por
  `local_summarize` y el resumen, como texto limpio (sin el envoltorio `{"result": …}`), llega como
  resultado de la tool: con diálogo la persona elige, sin diálogo (`-p`, subagentes) el mod resume
  solo. El código, la config y los datos pasan literales y se registran como `not_prose`. Si el
  resumen o el clasificador fallan (también un `isError` o un `[local-delegate error]`), la lectura
  real pasa: nunca bloquea sin dar contenido. Tras un resumen, `Edit`, `Write`, `NotebookEdit` y
  las escrituras de shell sobre ese fichero se rechazan hasta una lectura real; la lista se guarda
  por sesión y aguanta `--resume`. Cada decisión queda en la telemetría con `hook record-read`.
  Verificado en vivo con `claude -p` en Windows: control positivo (sin el mod, `Write` pasa) y
  negativo (con el mod, tras un resumen, `Write` se rechaza y el fichero no cambia), guarda tras
  `--resume`, hook que se aparta y latido. **Pendiente de verificar en sesión interactiva**: los
  botones «resumir / leer entero» y la guarda tras `--resume` en una terminal.
- **Los hooks de lectura se apartan del mod de lectura** (REQ-023): el de `Read` y el de
  `Bash|PowerShell` se apartan solo con cuatro condiciones a la vez (opción encendida, latido de su
  misma sesión con `read_mod_active` y `process_run` de menos de 24 h, capa que bloquea en `on` y
  una lectura que el mod sabe tratar). Si falta cualquiera, actúan como en la 0.40. Al apartarse
  dejan `step_aside: "read_mod_active"` en `blocks.jsonl`. El latido de la sesión dice
  `read_mod_active` desde el inicio. Check nuevo de `doctor`, **`mod.read_overlap`** (ya son 34):
  avisa si quedan hooks de lectura en `settings.json` con el mod encendido, o si la opción está
  encendida con la capa activa apagada.
- **Clasificador único de lectura** (`resources/hooks/read_classifier.py`, REQ-019): decide si
  una llamada lee un fichero, cuál y con qué alcance (`whole`, `range`, `partial` o
  `unclassifiable`), y si escribe (`Edit`, `Write`, `NotebookEdit`, `>`, `tee`, `sed -i`,
  `Set-Content`, `Out-File`, `cp`/`mv`…). Lo usan los hooks de lectura y de shell, que ya no
  llevan reglas propias, y el mod. Comandos nuevos: `local-delegate hook classify` (con
  `summarizable`), `hook classify --config` (tools, extensiones de prosa, umbral y primeros tokens
  inofensivos, para que el mod no lleve copia de las reglas en JS), `hook classify --list-tools`
  y `hook record-read`, que escribe la misma línea que el hook más `decision` y `source: "mod"`,
  para que la serie de P-4 no se corte. Cada evento de los hooks de lectura y de shell lleva `via`
  y `scope`, y su huella incluye la del clasificador.
- **Rutas del daemon para clasificar**: `POST /api/hook/classify` y `POST /api/hook/classify-config`,
  con el token del panel y solo desde loopback. La respuesta es la del CLI byte a byte (un test lo
  compara sobre todo el corpus de lecturas); el daemon usa las variables que le manda el mod
  (`hook_entry.CLASSIFY_ENV`), no las de su proceso.
- **Banda de estado del mod** sobre el prompt (pieza `status`, opción `status_enabled`):
  `◆ local-delegate · ● qwen3-8b · 3 delegaciones · 12,3k tok ahorrados ≈ $0,18`, bajo una regla
  `─` atenuada que la separa del chat y con una fila vacía que la centra entre la regla y el
  prompt. El punto es verde (listo), ámbar (ocupado) o rojo (backend caído); sin delegaciones dice
  «sin delegaciones aún»; con el daemon caído, «daemon sin respuesta»; con el mod de lectura,
  «lectura guiada». Si no cabe, quita primero lo menos importante, y se aparta ante una encuesta.
  No enseña la cuota de Claude (es de la status line) ni usa `$.ui.status`, que Claude Code pinta
  como aviso con ⚠ amarillo.
- **`/api/stats` acepta `session=`**: cuenta solo las delegaciones de esa sesión de Claude Code.
  `record-call` guarda una clave de un solo sentido de la sesión (`session_key`) y el daemon la
  copia al log como `caller_session_key`; el id en claro no se guarda en ningún sitio. Las líneas
  anteriores no cuentan para ninguna sesión.
- **`scripts/measure_read_paths.py`**: cuenta, en los transcripts de Claude Code (subagentes
  incluidos, sin ventanas de prueba), por qué vía se lee cada fichero, con el resultado, el tamaño
  y lo que entró al contexto; usa el clasificador único y, con `--corpus`, escribe un corpus de
  comandos anonimizado. En esta PC (30 días, 36 583 lecturas): `sed -n` mueve tanto volumen como
  `Read` por franjas, y tras un `Read` bloqueado el fichero se rehace por franjas hasta el 96 %
  (mediana); de ahí el umbral de 0,8.

### Rendimiento

- **El mod de lectura le pregunta al daemon en vez de arrancar un proceso**: 1,3 ms de mediana y
  1,6 ms de p95 por clasificación, frente a 89–90 ms y 97–99 ms del proceso (30 repeticiones). Sin
  token, con el daemon caído, a los 300 ms, con 401, con un daemon de otra versión o con una
  respuesta inválida, vuelve al proceso y no le pregunta al daemon durante 5 minutos.
  `record-read` sigue siendo un proceso. En la medición de F4-live (`claude -p`, en caliente,
  3 repeticiones por brazo) la sobrecarga por llamada `Bash` fue de −9 ms en la mediana y −49 ms
  en el p95, sin ningún proceso del mod por llamada; con la clasificación por proceso había sido
  de +49,5 / +92 ms.
- **El proceso de respaldo ya no carga el servidor**: `hook classify` y `hook record-read` se
  lanzan con `python -I -m local_delegate.hook`, sin importar el servidor ni el SDK de MCP; cada
  `classify` baja de ~765 ms a ~125 ms de mediana. Un test ejecuta los argumentos exactos de
  `mod/read.js` y falla si cargan `local_delegate.server` o `mcp`.
- **Un prefiltro decide antes de clasificar**: el mod pide una vez por sesión `classify --config`
  y después solo clasifica cuando la llamada nombra un fichero de prosa, un fichero guardado tras
  un resumen o un fichero de al menos el umbral (comprobado con `$.fs.stat`, sin proceso). En el
  guion de F4-live (11 comandos), las clasificaciones pasan de 6 a 0. `echo`, `printf`,
  `Write-Host` y `Write-Output` pasan a la lista de inofensivos (con redirección siguen yendo al
  clasificador).

### Corregido

- **`/local-summarize`, `/local-commit` y `/local-lint` enseñan el texto limpio**, no el JSON
  crudo `{"result": "…"}` de FastMCP; un `[local-delegate error]` o un resumen vacío cuentan como
  fallo.
- **En macOS, las credenciales salen también del Llavero** (issue #409): el MCP, el daemon y el mod
  buscan cada credencial en la variable de entorno y, si falta, en el Llavero
  (`local-delegate-remote`, `local-delegate-web-token`) con `/usr/bin/security`, tope de 3 s y una
  consulta por proceso; un `${VAR}` sin expandir ya no cuenta como clave. `doctor` dice de dónde
  sale la clave y da `[WARN]` en macOS si solo está en el entorno del shell. Windows y Linux no
  cambian.
- **Una delegación cuyo cliente se va se para**: con `notifications/cancelled` (el Esc de Claude
  Code), el `DELETE` de la sesión o una conexión cortada, deja de esperar turno y plaza, corta el
  envío en curso, no manda más trozos y sale de `inflight.json` (antes seguía hasta el final: un
  resumen de 256 KB, 302 s, con otra llamada esperando 192 s). El registro de uso la apunta con
  `error: "cancelled"` y `cancel_reason`. `desktop-bridge` sale en ≤ 3 s al cerrarse stdin, sin
  dejar un proceso huérfano.
- **`install` y `update` conservan `bearer_token_env_var` con comillas simples** en
  `~/.codex/config.toml` (antes la reinstalación la quitaba y Codex recibía 401), y `doctor` lee
  igual esa entrada (`service.daemon_auth` y `scaffold.mcp_codex`, que ahora reconoce `url='…'`
  sin espacios alrededor del `=`).

### Seguridad

- **Suelo para `opentelemetry-api`** (`>=1.45.1,<2`), dependencia transitiva de `mcp` y `fastapi`:
  hasta la 1.45.0 tenía GHSA-xcq7-p3pf-p88h (alerta 26 de Dependabot, gravedad media). Va en
  `pyproject.toml` para que el wheel publicado lo lleve consigo.

## [0.40.0] - 2026-10-22

Entrega por plugin de Claude Code y su mod (SDD `claude-plugin-and-mods`, F1 y F2): `install` y
`update` instalan los hooks como el plugin `local-delegate@local-delegate` en vez de escribirlos en
`settings.json` y migran una instalación por settings conservando el bloqueo de lectura; el mod del
plugin trae los comandos `/local-summarize`, `/local-commit` y `/local-lint`, que no gastan turno
del modelo, y deja fijas cuatro tools para que no haya que buscarlas; `install --desktop` (solo
Windows) conecta el chat de Claude Desktop por un puente stdio que lee el token él mismo; `doctor`
pasa a 33 checks, y el panel cuenta aparte las delegaciones del mod. El MCP no va dentro del
plugin, y las tools MCP no cambian de contrato.

### Lo que rompe y cómo actualizar

- **`local-delegate update` migra al plugin** una instalación por settings que cumpla las
  condiciones (Claude Code ≥ 2.1.292, instalación con `uv tool`, fuera de WSL), con el interruptor
  del bloqueo de lectura como estaba. Las sesiones abiertas siguen con los hooks que cargaron:
  reinícialas. Para quedarte en settings: `local-delegate install --claude-delivery settings`, que
  `update` respeta.
- **Bajar a la 0.39 exige `local-delegate uninstall` antes**, con la 0.40 todavía instalada. La 0.39
  no conoce el plugin y no lo quita. Si no lo haces, el plugin se queda y su `ld_bin` apunta al
  intérprete de `uv tool`, que ya tiene la 0.39: **cada hook carga el paquete de la 0.39**
  (medido: 0,7–1,2 s, porque carga el servidor) **y deja un error no bloqueante en cada llamada**
  (sale con código 1), porque la 0.39 no tiene `local_delegate.hook`. No bloquea, pero frena cada prompt y cada tool, y
  el `install` de la 0.39 deja además los hooks duplicados. Arreglo a posteriori: `claude plugin
  uninstall local-delegate@local-delegate --scope user` y `claude plugin marketplace remove
  local-delegate`. Ver [Bajar a la 0.39](docs/wiki/Claude-plugin.md#bajar-a-la-039).

### Añadido

- Toda rueda lleva el mod del plugin: un hook de hatchling (`hatch_build.py`) genera `register.js` desde `mod/*.js` en cada build (`uv build`, `uv tool install .`, `pip install .` y la rueda construida desde el sdist, que trae `build_mod.py` para eso); `.gitignore` lo deja fuera del repo, `[tool.uv] cache-keys` hace que `uv sync` lo regenere al cambiar el mod, y `publish.yml` comprueba que la rueda lo lleva antes de subirla a PyPI (SDD `claude-plugin-and-mods`, build-mod-in-build).
- Núcleo de la entrega por plugin para Claude Code, todavía sin llamadores: `install_state` guarda en `install-state.json` la vía de entrega y las piezas que escribió `install` (si falta, «no se sabe»); `claude_plugin` decide plugin o settings (CLI ≥ 2.1.292, fuera de WSL, `ld_bin` solo de una instalación `uv tool`) y arma los `claude plugin …` no interactivos con `CLAUDE_CONFIG_DIR` en HOME simulado; `plugin_migration` copia `settings.json` antes de todo, conserva el estado del bloqueo de lectura en `read-hook.json`, instala, comprueba `plugin list --json` y solo entonces retira nuestros hooks de settings, con vuelta atrás en un paso (SDD `claude-plugin-and-mods`, F1-delivery-core).
- El paquete trae el plugin de Claude Code `local-delegate` (`src/local_delegate/resources/claude-plugin/`) y un marketplace que lo publica, también en la raíz del repo (`.claude-plugin/marketplace.json`). Sus hooks declaran los mismos eventos y filtros que la entrega por `settings.json` de la 0.39 y corren el intérprete del entorno de `uv tool` con `-I -m local_delegate.hook`, así que una instalación vieja, ausente o rota deja pasar en vez de bloquear. `bump_version.py` sube también su versión, y el CI gana el job `plugin` en los tres sistemas: `claude plugin validate --strict`, la rueda con el plugin y la carga en una configuración aislada con la CLI 2.1.292 (SDD `claude-plugin-and-mods`, F1-package). Todavía no lo instala nadie: `install` lo usará en la próxima ola.
- Núcleo del puente del chat de Claude Desktop, solo Windows (SDD `claude-plugin-and-mods`, F1-desktop-bridge; todavía sin cablear al CLI): `desktop_bridge` es un MCP por stdio que reenvía al `/mcp` del daemon (sesión, SSE, sesión rehecha si el daemon se reinicia, 401 y daemon caído como errores MCP claros), lee el token de la variable de usuario del registro (`HKCU\Environment`) sin escribirlo ni registrarlo nunca y admite las dos instancias que lanza Desktop; `desktop_config` escribe solo la clave `local-delegate` de `claude_desktop_config.json` con copia previa rotada, no reemplaza una entrada ajena sin pedirlo y detecta `${…}` sin expandir o un token literal sin mostrarlo.

- Hooks por subcomando para la entrega por plugin: `python -I -m local_delegate.hook <nombre>` (y `local-delegate hook <nombre>`) con `prompt`, `record-call`, `read`, `mcp-read` y `shell`. Corre el mismo script que la entrega por settings, con la misma huella de telemetría, sin cargar el servidor (p95 ≤ 130 ms en Windows), con la salida en UTF-8, y **nunca bloquea**: un nombre desconocido o un fallo sale con 0 (los fallos dejan una línea en `hook-failures.jsonl`). El hook de lectura se activa también con el fichero de estado `read-hook.json` del directorio de datos; el bloqueo sigue igual (`local-delegate-block-off` > `LD_HOOK_READ_BLOCK`) (SDD `claude-plugin-and-mods`, F1-hook-entry).
- El panel cuenta aparte las delegaciones que pide el mod del plugin (`tool_use_id` `toolu_plugin_…`): siguen dentro del total y «Quién delegó» las dice junto a cada cliente («N del mod»); `/api/stats` las da en `mod_calls`. Nuevo `scripts/measure_plugin_adoption.py`, la medición fijada antes de la 0.40.0: % de sesiones interactivas de Claude Code con al menos una delegación decidida por el modelo, sin el mod, las pruebas, los subagentes ni las sesiones `-p`, con base desde el 2026-10-08 y el criterio (≥ +10 puntos con ≥ 30 sesiones a los 14 días) impreso con su estado (SDD `claude-plugin-and-mods`, F2-attribution).
- `install` y `uninstall` ya usan la entrega por plugin de Claude Code: `install` instala el plugin `local-delegate@local-delegate` cuando se cumplen las condiciones (si no, settings, avisando del motivo) y migra una instalación por settings sin duplicar hooks; `--claude-delivery plugin|settings` elige la vía a mano y `settings` vuelve atrás desinstalando el plugin; `--disable-read-hook` apaga la capa activa del hook de lectura; `--desktop` (solo Windows) escribe la entrada del chat de Claude Desktop que lanza el nuevo subcomando `desktop-bridge`, reemplazando una entrada ajena con aviso y copia. `uninstall` lee `install-state.json` y quita solo lo que puso `install`: plugin y marketplace, la entrada de Desktop (sin reponer una ajena reemplazada, que podía llevar el token; dice en qué copia quedó) y lo que `--agents` añadió a los subagentes. El job `plugin` del CI ejercita la secuencia contra la CLI real con `scripts/check_plugin_install.py`, y la wiki gana [Entrega por plugin de Claude Code](docs/wiki/Claude-plugin.md) (SDD `claude-plugin-and-mods`, F1-install).

- `doctor` con la entrega por plugin (SDD `claude-plugin-and-mods`, F1-doctor; ya son 32 checks): `claude.delivery` (la vía que guarda `install-state.json`), `claude.version` (≥ 2.1.292), `plugin.installed` (instalado, habilitado, con la versión del paquete y el idioma vigente), `plugin.ld_bin` (existe y es el entorno de `uv tool` de esta versión) y `hooks.duplicates` (hooks en `settings.json` y plugin a la vez, p. ej. tras bajar a la 0.39 sin `uninstall`). Con plugin, que no haya hooks en settings es lo correcto y los scripts sueltos son huérfanos; dentro de WSL no se espera plugin. `service.desktop_auth` avisa de `${…}` y de un token escrito en la entrada de Claude Desktop sin imprimirlo, y con la entrada del puente prueba el token que lee el puente. La wiki dice las mínimas de la pestaña Code (2.1.286) y de VS Code (2.1.299).
- Pieza de comandos del mod del plugin, sin turno del modelo (SDD `claude-plugin-and-mods`, F2-commands; se activa cuando el esqueleto del mod la cargue): `/local-summarize <ruta>` llama a `local_summarize`; `/local-commit` pasa `git diff --cached` a `local_commit_msg` y **solo muestra** el mensaje; `/local-lint <fichero|comando>` resume un fichero o corre el comando (argumentos partidos con las reglas de Windows o POSIX, tope de 30 s) y resume su salida. Los temporales con el diff o la salida se vacían y se borran siempre, también si la llamada falla. Sin `process.run`, `/local-lint` solo acepta un fichero y lo dice; con el MCP o el daemon caídos, error claro. Textos en `mod/i18n/{es,en}.json`, con test de paridad.
- `update` con la entrega por plugin (SDD `claude-plugin-and-mods`, F1-update): si el plugin está viejo corre `claude plugin marketplace update` y después `claude plugin update local-delegate@local-delegate`; si falta, o su `ld_bin` o su idioma no son los de ahora, lo reinstala con la misma acción que `install`; si encuentra nuestros hooks en `settings.json` junto al plugin los **retira**, y con el plugin puesto ya nunca los repone. Una instalación por settings que cumple las condiciones del plugin se migra con la misma orquestación que `install`, conservando el interruptor del bloqueo de lectura, y avisa de reiniciar las sesiones abiertas. Si cambia el ejecutable, reescribe la ruta de la entrada del puente de Claude Desktop que puso `install --desktop`. El pin y la entrada MCP de `~/.claude.json` no cambian.
- `update` respeta la vuelta atrás a settings: `install --claude-delivery settings` anota en `install-state.json` que la vía la eligió el usuario (campo opcional `claude_delivery_explicit`, sin cambiar el esquema) y, con esa marca, `update` repara los hooks de `settings.json` en vez de migrar al plugin; `install` sin el flag o con `--claude-delivery plugin` la quita, y una instalación vieja sin marca se sigue migrando. Medido con la CLI 2.1.307: reinstalar el plugin ya instalado con otro `--config` sí vuelve a aplicar las opciones, y `scripts/check_plugin_install.py` lo comprueba en el CI (SDD `claude-plugin-and-mods`, F1-settings-choice).
- Esqueleto del mod del plugin y tools fijas (SDD `claude-plugin-and-mods`, F2-mod-core; ya son 33 checks): `register.js`, generado por `scripts/build_mod.py` desde `mod/*.js` y sin versionar, junta en un solo fichero las piezas presentes y registra cada una en su propio `try`, con su interruptor en la `userConfig` (`pinned_tools`, `commands_enabled`, `status_enabled`, `read_mod_enabled`); los comandos de F2-commands ya cargan. La pieza de tools fijas saca de ToolSearch `local_summarize`, `local_extract`, `local_lint_summary` y `local_commit_msg` (lista configurable; vacía = apagada; solo `mcp__local-delegate__*`). `mod/common.js` solo lee el secreto `LOCAL_DELEGATE_WEB_TOKEN`, solo habla con `127.0.0.1:9393` y escribe un latido por sesión, que lee el check nuevo `mod.loaded` de `doctor`. El CI corre `claude plugin test` sobre el mod.
- Medición en vivo de la entrega por plugin y del mod en Windows (SDD `claude-plugin-and-mods`, F2-live; sin cambios de código): los hooks siempre declarados añaden +80 ms de mediana y +79 ms de p95 a una llamada `Bash` (+125,5 y +124 ms con la capa de lectura encendida; tope +150/+300); cada hook tiene p95 ≤ 116 ms; con `ld_bin` inexistente o apuntando a la 0.39 el prompt y la tool pasan; con las piezas del mod a `off` o con `register.js` roto, `record-call` y el MCP siguen; una llamada del mod y una del modelo en la misma sesión dan `mod_calls: 1` de 2; el puente de Desktop responde con solo la lista fija de variables. Queda pendiente `process.run` en la pestaña Code de Desktop, tras instalar la 0.40.0.

### Cambiado

- Documentación de la release: el README presenta el plugin de Claude Code, los comandos del mod e `install --desktop`; la wiki gana [Bajar a la 0.39](docs/wiki/Claude-plugin.md#bajar-a-la-039) y, en [Savings & metrics](docs/wiki/Savings-and-metrics.md#delegaciones-del-mod-y-adopción-del-plugin), `mod_calls` y la medición de adopción con `scripts/measure_plugin_adoption.py`.
- El hook de shell (`suggest_delegate_shell.py`) deja de reconocer el volcado de fichero de la CLI envolvente que ya no se usa; las formas que bloquea quedan en `cat`, `type`, `more`, `Get-Content`, `gc` y `head` sin recorte. Se retiran del repo las demás menciones a esa CLI.

## [0.39.0] - 2026-10-21

Restos menores que quedaron abiertos tras la 0.37.0 y la 0.38.0 (SDD `backlog-minor-leftovers`):
`doctor` gana un check para el `settings.json` de Claude Code (ya son 27), el panel sigue el tema
del sistema y escribe los booleanos como `on`/`off`, el autocompletado cierra sus cabos sueltos y
la wiki documenta el presupuesto mínimo de razonamiento del rol `code`. Las tools MCP no cambian
de contrato.

### Añadido

- `doctor` gana el check «settings.json de Claude Code»: avisa si `~/.claude/settings.json` no es UTF-8 válido aunque sea un JSON correcto, y si queda la copia `settings.json.retired-names*.bak` de la migración (puede llevar claves del `env`), con la sugerencia de borrarla.
- La wiki ([Configuration](docs/wiki/Configuration.md#presupuesto-mínimo-para-el-rol-code)) documenta el presupuesto mínimo de razonamiento para el rol `code`, medido en vivo con Qwen3.6: **4096 tokens** (por debajo, la respuesta se corta o arrastra razonamiento); sin razonamiento, las tres tools del rol salieron completas y unas 6 veces más rápidas.

### Corrige

- El panel sigue el tema claro u oscuro del sistema mientras no elijas uno con el botón (tu elección guardada manda), y el diálogo de una delegación escribe los booleanos de los parámetros del backend como `on`/`off`, igual que la CLI, `doctor` y `local_status`.
- Autocompletado: `uninstall` borra también las carpetas vacías que creó `install` (`Documents/`,
  `.local/share/local-delegate/`) y nunca una ajena o que ya existía; con HOME simulado la política
  de PowerShell se marca como supuesta; el `--dry-run` de solo autocompletado acaba con su línea
  final; y un manifiesto con un idioma desconocido se trata como ilegible (SDD
  `backlog-minor-leftovers`, L1).

## [0.38.0] - 2026-10-21

Autocompletado de la CLI en PowerShell, zsh y bash (SDD `cli-completion`), retirada de los nombres
viejos en español que vivían con aviso desde la 0.35.0 (SDD `retire-legacy-aliases`) y duraciones
del panel en minutos y horas. Las tools MCP no cambian de contrato.

**Versión incompatible.** Los nombres viejos en español que se renombraron en la 0.35.0 y siguieron
funcionando con aviso en la 0.35.x, 0.36.x y 0.37.x **ya no tienen efecto**: `doctor` y
`local_status` los nombran (hasta la 0.40.x) y `update` migra los que puede. Antes de actualizar,
ejecuta `local-delegate doctor`.

### Lo que rompe y cómo actualizar

**Qué deja de funcionar**

| Nombre viejo | Nombre nuevo | Qué pasa si sigue puesto |
|---|---|---|
| `recalcular-coste` (subcomando) | `recompute-cost` | Sale con código 2 y un error que nombra `recompute-cost`; no recalcula nada. |
| `--reiniciar-calibracion` (opción de `recompute-cost`) | `--reset-calibration` | Sale con código 2 y un error que nombra `--reset-calibration`. |
| `LD_HOOK_READ_BLOQUEAR` | `LD_HOOK_READ_BLOCK` | Los hooks no la leen: el bloqueo de lectura queda **apagado** (su valor por defecto). |
| `LD_HOOK_READ_INTERRUPTOR` | `LD_HOOK_READ_SWITCH_FILE` | Los hooks no la leen: vuelven a mirar `~/.claude/local-delegate-block-off` y el fichero de tu ruta ya no apaga el bloqueo. |
| `LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO` | `LOCAL_DELEGATE_STRUCTURED_SUMMARY` | El paquete no la lee: el resumen por secciones se apaga. |
| `LOCAL_DELEGATE_COSTE_RESPALDO` | `LOCAL_DELEGATE_COST_FALLBACK` | El paquete no la lee: el coste se valora con el respaldo por defecto. |
| `~/.claude/local-delegate-bloqueo-apagado` (fichero interruptor) | `~/.claude/local-delegate-block-off` | Los hooks no lo miran: con `LD_HOOK_READ_BLOCK=1`, el bloqueo **se enciende**. |
| `LOCAL_DELEGATE_MODEL_FAST`, `LOCAL_DELEGATE_MAX_CHARS_FAST`, `LOCAL_DELEGATE_FALLBACK_FAST` | — (rol `fast`, retirado en la 0.30.0) | Ya no tenían efecto; ahora `doctor` tampoco avisa de ellas. |
| `enfriamiento.json` (escrito además de `cooldown.json`) | `cooldown.json` | El daemon deja de escribirlo: los hooks de una versión anterior no ven el enfriamiento hasta que `update` los cambia. |

**Por qué ahora.** Es el plazo que anunció la 0.35.0: los alias vivirían con aviso en la 0.35.x,
la 0.36.x y la 0.37.x y se retirarían en la 0.38.0. Mantenerlos más tiempo es mantener dos
nombres para cada cosa en el código, en los hooks y en la documentación. No se rompe el arranque a
propósito: un nombre viejo se ignora y se avisa de él, como al retirar el rol `fast` en la 0.30.0,
porque un ajuste que deja de hacer algo en silencio es justo el fallo mudo que este proyecto
persigue.

**Qué notas si aún usas un nombre viejo**

- **El subcomando o la opción del CLI** (`recalcular-coste`, `--reiniciar-calibracion`): el
  comando sale con código 2 y un error que nombra el sucesor, sin recalcular nada. Una tarea
  programada o un script que los use falla a la vista; cámbialos por `recompute-cost` y
  `--reset-calibration`.
- **Las variables del bloqueo de lectura** (`LD_HOOK_READ_BLOQUEAR`, `LD_HOOK_READ_INTERRUPTOR`):
  los hooks no las leen. Con solo la vieja puesta, el bloqueo queda apagado y una ruta de
  interruptor propia deja de apagarlo.
- **El fichero interruptor viejo** (`~/.claude/local-delegate-bloqueo-apagado`): ya no apaga el
  bloqueo. Con `LD_HOOK_READ_BLOCK=1`, el bloqueo se enciende hasta que exista el nuevo. Para
  apagarlo a mano: `New-Item "$HOME\.claude\local-delegate-block-off" -ItemType File` (PowerShell)
  o `touch ~/.claude/local-delegate-block-off`.
- **Las variables del paquete** (`LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO`,
  `LOCAL_DELEGATE_COSTE_RESPALDO`): el daemon y la CLI no las leen; la función vuelve a su valor
  por defecto. `local_status` es quien avisa de lo que sigue puesto en el entorno del daemon.
- **Las variables del rol `fast`** (`LOCAL_DELEGATE_MODEL_FAST`, `LOCAL_DELEGATE_MAX_CHARS_FAST`,
  `LOCAL_DELEGATE_FALLBACK_FAST`): no tenían efecto desde la 0.30.0 y ahora `doctor` tampoco avisa
  de ellas. Puedes borrarlas.
- **`enfriamiento.json`**: el daemon solo escribe `cooldown.json`. Los hooks de una versión vieja
  que sigan instalados dejan de ver el enfriamiento (y bloquean como si no lo hubiera) hasta que
  corras `local-delegate update`, que los cambia. El fichero viejo no se borra ni se modifica:
  puedes borrarlo tú. La lectura de los ficheros de datos viejos no cambia: si no hay
  `cooldown.json`, el daemon arranca desde `enfriamiento.json`.

**Cómo actualizar**

- **Antes de actualizar, corre `local-delegate doctor`**: el check «nombres obsoletos» dice qué
  nombre sigue puesto y por cuál cambiarlo. Después de actualizar sigue avisando, hasta la 0.40.x,
  de los nombres retirados que encuentre.
- **`update` (e `install`) migran lo que pueden** antes de diagnosticar: renombran las claves
  viejas del `env` de `~/.claude/settings.json` (mismo valor y misma posición; si ya estaba el
  nombre nuevo, quitan el viejo) y el fichero interruptor viejo (si ya existe el nuevo, borran el
  viejo). Antes de escribir `settings.json` guardan el original en
  `~/.claude/settings.json.retired-names.bak` (o en una copia con fecha UTC si esa ya existe).
  **Esa copia lleva el `env` completo, que puede contener claves**: bórrala cuando compruebes que
  todo va bien. Si `settings.json` no se puede leer, no lo tocan y lo dicen. Con `--dry-run` solo
  enseñan el plan, con nombres y nunca valores. Lo migrado queda anotado en
  `retired-names-migration.json`, junto al log de uso.
- **Lo que no migra nadie**: las variables del sistema o del usuario, el perfil de la shell y el
  lanzador del daemon. De esas avisan `doctor` (las de su entorno) y `local_status` (las del
  daemon) hasta la 0.40.x; cámbialas a mano y reinicia el daemon. Tampoco mira nadie
  `~/.claude/settings.local.json`, `~/.claude.json` ni el `settings` de un proyecto: revísalos tú
  si pusiste ahí alguno de estos nombres.
- **Quien venga de la 0.34 o anterior** no vio nunca el aviso de los nombres viejos: corre
  `local-delegate update` y luego `local-delegate doctor`, y revisa el perfil de la shell y el
  lanzador del daemon.

### Añade

- **Autocompletado de la CLI en PowerShell, zsh y bash** (SDD `cli-completion`). El subcomando
  nuevo `local-delegate completion powershell|zsh|bash` imprime un script estático, generado desde
  el propio parser, que completa subcomandos de todos los niveles, opciones y valores fijos (roles,
  claves de `backend-params`, `--lang`…) y deja rutas y demás valores libres al shell. Cargarlo o
  pulsar Tab no arranca Python. El de PowerShell es solo ASCII y vale para `pwsh` 7 y Windows
  PowerShell 5.1; el de bash, para bash 3.2 o posterior. Las descripciones salen en el idioma vigente
  (#360, #361, #362, #363).
- **`install --shell-completion [auto|powershell|zsh|bash]`** (repetible, opt-in) escribe el
  fichero en `<datos>/completion/` y un bloque entre marcadores en el perfil del shell, más un
  manifiesto `installed.json`. Idempotente y con `--dry-run`. En PowerShell enseña, por edición, la
  ruta del perfil y la política de ejecución efectiva. Respeta la codificación, el fin de
  línea y los enlaces del perfil, y hace su copia en `<perfil>.local-delegate.bak`. Una edición de
  PowerShell con política `Restricted`, `AllSigned` o `Undefined` se salta con un aviso que dice
  cómo arreglarlo. `uninstall --shell-completion` quita solo el autocompletado, un `uninstall` sin
  restricciones también lo quita, y el perfil vuelve byte a byte a como estaba (#364).
- **Check `scaffold.shell_completion` en `doctor`** (ya son veintiséis): compara cada fichero
  instalado con el que genera la versión actual en el idioma del manifiesto y mira que cada perfil
  conserve su bloque, sin lanzar shells. **`update` regenera** los ficheros viejos en el idioma
  configurado (también tras cambiar de idioma), aunque no haya ningún cliente (#366).
- **E2E del autocompletado instalado** en Windows, macOS y Linux: instala dos veces en un HOME
  temporal con perfiles sembrados, completa en el shell real cargando el perfil y desinstala
  comprobando los perfiles byte a byte (#367).

### Corrige

- **`install`, `update` y `uninstall` ya no vacían un `settings.json` o un `~/.claude.json` que no
  entienden**: leen el BOM UTF-8 (el que pone PowerShell 5.1) y lo conservan al reescribir; si el
  fichero no es un objeto JSON legible, el paso que lo escribiría lo deja byte a byte como estaba,
  avisa de cómo arreglarlo y el comando termina con error. Antes se reescribía desde cero y se
  perdían el `env` (también el recién migrado), las claves ajenas y el bloqueo de lectura. `doctor`
  también lee los ficheros con BOM (#379).
- **Ningún comando de la CLI se cae ya por la codificación de la salida.** Con la salida redirigida
  a un fichero o a una tubería en Windows (cp1252), que es como lo lanzan Claude Code, un script o la
  tarea programada, `update` reventaba con `UnicodeEncodeError` en la flecha de la migración de los
  nombres retirados: la migración quedaba a medias y los hooks sin registrar. Ahora los subcomandos
  sustituyen por `?` lo que la consola no puede escribir (el servidor MCP por stdio no cambia) y la
  migración se describe con `->` (#381).
- **El panel escribía las duraciones largas solo en segundos** («947,2 s»). Desde un minuto se leen
  en minutos y segundos («15 min 47 s») y desde una hora en horas y minutos («1 h 5 min»), en la
  tarea en curso, la actividad, la latencia media y el desglose espera/inferencia; el `title` de la
  tarjeta de latencia conserva los segundos exactos (SDD `dashboard-duration-minutes`, #378).

### Interno

- **Retirada de los nombres viejos** (SDD `retire-legacy-aliases`), en lotes que dejan `main` verde
  uno a uno: fuera las variables del rol `fast` y la doble escritura de `enfriamiento.json` (#370);
  el registro distingue los retirados con sucesor (#371); fuera el subcomando y la opción viejos,
  con un chequeo previo que nombra el sucesor (#372); las variables viejas del paquete dejan de
  tener efecto y `local_status` avisa (#373); los hooks leen solo los nombres nuevos del bloqueo
  (#374); migración en `update` e `install` (#375); el registro pasa a retirados con sucesor y los
  guardianes de la 0.38.0 (#376); documentación de la retirada (#377); el test del registro vale
  antes y después del bump (#380).

## [0.37.0] - 2026-10-20

Parámetros de muestreo y de razonamiento por rol en las peticiones al backend (SDD
`backend-extra-params`), configurables desde un fichero, una variable de entorno y un subcomando
nuevo, y un arreglo del razonamiento en el benchmark. Aditivo: las tools MCP no cambian de
contrato. Nada rompe.

### Añade

- **Parámetros por rol en las peticiones al backend** (SDD `backend-extra-params`). Cada rol
  (`mechanical`, `long`, `code`, `vision`) puede llevar parámetros de muestreo (`temperature`,
  `top_k`, `top_p`, `min_p`, penalizaciones, DRY, XTC, mirostat) y de razonamiento
  (`enable_thinking`, `reasoning_budget_tokens`, `reasoning_effort`) de una lista cerrada de 21
  claves, validadas por tipo y rango. Se guardan en `backend-params.json`, junto al log de uso, y se
  editan con el subcomando nuevo `local-delegate backend-params show|set|unset|reset` (`set`
  valida antes de escribir y, si rechaza, sale con código 2 sin tocar el fichero). La variable
  `LOCAL_DELEGATE_BACKEND_PARAMS` (`rol.clave=valor;…`) los pisa clave a clave. Una clave no
  permitida, reservada o fuera de rango se quita sola, con un aviso que nunca repite el valor. El
  fichero se relee en cada operación (sin reiniciar el daemon); la variable exige reiniciarlo.
  Las tools MCP no ganan argumentos: el modelo que delega no puede fijar nada (#347, #348, #350,
  #351).
- **Razonamiento con presupuesto obligatorio.** Se enciende con `enable_thinking` **y**
  `reasoning_budget_tokens` (1–8192), que se suma al `max_tokens` de cada llamada;
  `reasoning_effort` solo no lo enciende. Una llamada cuyo razonamiento no cabe en el contexto del
  modelo (leído de `--ctx-size` en la config de llama-swap, o un estimado de 8192) va sin
  razonamiento. Si el backend rechaza los parámetros con un 400, la operación se reintenta una vez
  sin ellos (#350, #353).
- `doctor` y `local_status` muestran los parámetros de cada rol y sus avisos, y el
  panel marca las delegaciones que razonaron o llevaron parámetros, con el detalle en un diálogo.
  Campos nuevos del log de uso, que se omiten si no aplican: `backend_params`, `reasoning_chars`,
  `backend_params_rejected` y `reasoning_skipped`. Detalle en la wiki
  ([Configuration](docs/wiki/Configuration.md#parámetros-del-backend-por-rol) y
  [Savings & metrics](docs/wiki/Savings-and-metrics.md)) (#346, #351, #354, #355).

### Corrige

- **`local-delegate benchmark --reasoning-effort` no encendía el razonamiento.** Ahora un esfuerzo
  distinto de `off` (de la opción o del caso) manda `chat_template_kwargs.enable_thinking: true`,
  `reasoning_effort` en la raíz y el presupuesto de `--reasoning-budget N` (1–8192, obligatorio;
  sin él la corrida sale con error antes de llamar al backend) sumado al `max_tokens` del caso, con
  la misma regla que producción. Los metadatos de la corrida apuntan el presupuesto y qué claves de
  rol había activas; el benchmark no las aplica (#352).

### Interno

- **Red de compatibilidad de las tools:** tests que fijan los cuerpos de las peticiones y los
  argumentos de cada tool MCP, para que un cambio de firma o de cuerpo no pase sin que falle
  ninguno (#345).
- **Corpus de pruebas:** los hashes de la línea `index` de los diffs del corpus ya no dependen del
  repo local, y `test_corpus` pasa igual en local que en el CI (#349).
- **Prueba en vivo, benchmark y capturas** del cambio contra el backend real, y cierre del SDD
  `backend-extra-params` (gates `quality`, `conformance` y `memory`) (#356, #357).

## [0.36.1] - 2026-10-19

Cierra el cambio del idioma y del renombrado (SDD `english-names-bilingual-output`) con los restos
de la 0.36.0: `local_lint_summary` con logs muy grandes, el panel alineado y las muestras de
idioma en español, inglés y francés. Nada rompe.

### Cambiado

- **`local_lint_summary` con logs muy grandes: el resumen final ya no se corta ni inventa
  recuentos por fichero** (backlog §1.8). En el lint troceado el resumen da entrada solo a los diez
  ficheros más nombrados y el programa añade cuántos más hay; las cifras (total de cada fichero
  cuando el formato lo permite, veces de cada código en todo el log) las pone el programa, y con
  logs que no dan cifras por fichero (pytest, eslint) no se da ninguna. Los pasos intermedios
  responden en formato escueto y sin cifras, y los topes pasan a 1 392 tokens (pasos intermedios) y
  2 784 (paso final). Medido en vivo con cuatro logs de 115–210 k (ruff, pytest, eslint, tsc) y 3
  repeticiones: pasos finales cortados 7 → 0 de 12, cifras por fichero mal 130 → 7, invenciones por
  respuesta 2,17 → 0,33, códigos nombrados por el modelo 0,47 → 1,00, latencia mediana 189 → 152 s.
  Límite conocido: algunos pasos intermedios aún acaban cortados (10 de 12 respuestas con alguno).
  Medición: `.sdd/changes/english-names-bilingual-output/evidence/lint-large-logs/live.md`.

- **La lista de excepciones del detector de nombres vive ahora en `scripts/data/`.** Pasa de las
  tablas de `.sdd/changes/english-names-bilingual-output/rename-exceptions.md` a
  `scripts/data/name_exceptions.json` (motivos y formato en `name_exceptions.README.md`), que
  `scripts/detect_spanish_names.py` lee por defecto. El guardián
  `test_repo_has_no_spanish_name_outside_the_exception_list` ya no se salta si falta la carpeta del
  cambio: si falta la lista, falla; y exige también **0 palabras sin clasificar** (REQ-044), tras
  clasificar a mano las 111 que quedaban (16 español, 95 inglés).
- **`local_lint_summary` copia los recuentos por regla en vez de contarlos** (llamada única). El
  inventario de ficheros y códigos que el programa pone delante del log lleva ahora, junto a cada
  código, las veces que aparece en todo el log, y el prompt pide nombrar cada regla por su código y
  copiar esa cifra. En la pasada en vivo de la 0.36.0 el resumen en español de un log de `ruff` de
  14 k caracteres dio 2 de 15 cifras mal (D101 6 en vez de 5, D400 4 en vez de 3); con el cambio,
  0 de 15 en las 3 repeticiones, y el rol largo en español nombra todos los códigos que antes
  traducía. El lint troceado no cambia. Medición:
  `.sdd/changes/english-names-bilingual-output/evidence/lint-counts/live.md`.
- **Vuelve la afinidad de `local_lint_summary`, una celda por idioma.** Si `gemma4-26b-a4b` ya está
  cargado, el lint corto puede ir a él en vez de cargar `gemma3-4b`. Para eso la llamada del rol
  mecánico también recibe el inventario con los recuentos (sin él, el 26B no nombraba los códigos
  en español), y como el prompt de lint depende del idioma de respuesta, cada celda lleva su idioma
  (`matrix.Cell.language`): la del otro idioma ni se usa ni hace avisar a `doctor`. Aprobadas en
  `es` y en `en` en 3 de 3 repeticiones. Medición:
  `.sdd/changes/english-names-bilingual-output/evidence/affinity-by-language/live.md`.

### Corregido

- **Las tarjetas del panel tienen ancho fijo.** Una cifra muy larga (por ejemplo, el «Contexto
  conservado» de un rango largo) ensanchaba su tarjeta y contraía las demás de la fila: las
  columnas eran `1fr`, que en CSS crece con el contenido. Ahora la fila de KPIs y las demás filas
  de tarjetas usan columnas de ancho fijo; la cifra que no cabe reduce su tamaño y, si ni así
  cabe, se muestra en forma corta («45,7 mil M tok», «45.7B tok» en inglés) con el valor exacto al
  pasar el ratón. El hero pasa de 1,7 a 1,4 veces el ancho de las demás, para que títulos como
  «Delegaciones» quepan sin «…». En el móvil la página ya no se sale por la derecha.
- **La fila de KPIs casa con los dos paneles de arriba.** Las tres primeras tarjetas ocupan justo
  el ancho del panel de modelos y rendimiento, y las tres últimas el del panel de GPU y procesos,
  con el mismo hueco central; la fila de cuota e imágenes, también. Las tarjetas normales miden lo
  mismo entre sí y el hero se queda el resto, y el tamaño no cambia con las cifras. Entre 880 y
  1320 px, con los paneles aún lado a lado, van tres bajo cada panel; más estrecho, como antes.
- **Las cifras de coste, cuota e imágenes no invaden la columna de al lado.** «17.232.705 B» en
  «Imágenes» quedaba pegada a la cifra siguiente. Ahora esas cifras se ajustan a su columna igual
  que las de los KPIs (fuente más pequeña o forma corta) y el valor exacto queda al pasar el ratón.
- **Los títulos de los KPIs caben también sin la fuente del panel.** Si Google Fonts no llega y la
  fuente de reserva del sistema es más ancha (la de Linux lo es más que Segoe UI), los seis títulos
  se aprietan por igual (primero el espaciado y luego el cuerpo) antes de recortarse con «…».

### Interno

- **Juez de idioma:** la regla R1 quita la línea «Sin mencionar (…)» / «Not mentioned (…)» que
  añaden `local_lint_summary` y `local_explain_code`, en todos los idiomas del catálogo (#338).
- **Muestras en vivo del idioma de respuesta (REQ-028)** en español, inglés y francés, con 5
  documentos por tool y 3 repeticiones (#339). Con ellas se cierra el SDD
  `english-names-bilingual-output` (gates `quality`, `conformance` y `memory`).
- **Dependencias:** `fastapi` 0.143.2, `filelock` 4.2.0, `platformdirs` 4.13.3; de desarrollo,
  `ruff` 0.17.1, `pre-commit` 4.7.0 y `playwright` 1.64.0 (#334–#337).

### Documentación

- **Poca RAM libre con los modelos grandes cargados**: nueva sección en
  [Troubleshooting](docs/wiki/Troubleshooting.md) y nota en la receta de llama-swap. Con los MoE
  grandes y `--load-mode mmap` quedan 0,4–1,4 GB libres mientras el modelo espera su `ttl`; la
  palanca es un `ttl` más corto solo para ellos, con `local-delegate llamaswap residency --ttl
  <modelo>=<segundos>`.

## [0.36.0] - 2026-10-18

Esta versión hace que todo `local-delegate` hable **en español o en inglés**: el CLI y su `--help`,
`doctor`, `install`/`update`/`uninstall`, las salidas y los avisos de las tools MCP,
`local_status`, los hooks, la skill, el bloque de memoria, el catálogo de los subagentes y el panel
(este, por visitante). El modelo local responde en el mismo idioma. Por dentro, termina de pasar a
inglés los nombres del código (olas A7–A10, sin cambio de funcionamiento).

### Cómo se elige el idioma

`LOCAL_DELEGATE_LANG` (`es` o `en`), si no la preferencia guardada en `language.json` (la escriben
`install` y `update`), si no el idioma de la interfaz del sistema (en Windows, el de la interfaz y
no el formato regional), y si no inglés. `doctor` y `local_status` dicen el idioma vigente, su
origen y la ruta de `language.json`. Detalle en la wiki: [Idioma](docs/wiki/Language.md).

### Lo que rompe y cómo actualizar

- **El idioma por defecto cambia.** Hasta la 0.35 todo salía en español; desde la 0.36.0 sigue al
  sistema, así que con el sistema en inglés se pasa a ver inglés. Para elegir español:
  `LOCAL_DELEGATE_LANG=es local-delegate install` (o `update`), que lo guarda en `language.json`
  para el daemon y los hooks. Para volver a seguir al sistema: borra `language.json` y ejecuta
  `local-delegate install`. El daemon resuelve el idioma al arrancar: `install` y `update` lo
  reinician.
- **Contrato de las tools MCP en inglés (incompatible).** Las subclaves de `_local_delegate` y los
  marcadores de aviso, respaldo y entrada truncada pasan a inglés y ya no dependen del idioma; solo
  se emite la forma nueva:

  | Hasta la 0.35 | Desde la 0.36.0 |
  | --- | --- |
  | `truncado` | `truncated` |
  | `aviso` | `warning` |
  | `leido_server_side.{chars, tokens_aprox}` | `read_server_side.{chars, approx_tokens}` |
  | `respaldo.{respondio, en_lugar_de, motivo, clase}` | `fallback.{answered_by, instead_of, reason, class}` |
  | `crudo` | `raw` |
  | `[local-delegate aviso: …]` | `[local-delegate warning: …]` |
  | `[local-delegate respaldo: …]` | `[local-delegate fallback: …]` |
  | `[local-delegate: entrada truncada — …]` | `[local-delegate: input truncated — …]` |
  | `[local-delegate error]` | sin cambio |

  `truncated`/`warning` significan ahora «salida truncada en un trozo» (`local_extract` ya lee la
  entrada entera). El `reason` de un salto por enfriamiento es `cooldown`. Tabla también en
  [Configuration](docs/wiki/Configuration.md).
- **Las descripciones de las tools están en inglés** (docstrings, títulos y la descripción del
  servidor), iguales con cualquier idioma; nombres y parámetros no cambian. El cliente MCP cachea la
  lista de tools por sesión: reconecta (`/mcp`) para ver las nuevas. Para las mediciones de
  adopción, este cambio es una frontera de tramo: se separa por la versión (`v`) de cada fila y por
  la huella de cada hook, no por fecha.
- **`local_commit_msg` escribe en el idioma del producto** (antes, en el predominante del diff) y
  siempre con cuerpo. `LOCAL_DELEGATE_COMMIT_LANGUAGE=diff` devuelve la regla de antes.
- **Las cifras de las salidas MCP van sin separador de miles** y con punto decimal en los dos
  idiomas («197789», no «197,789»).
- **En inglés, `doctor` e `install` marcan lo que falta con `[MISS]`** (en español sigue `[FALT]`).

### Añade

- **El CLI, `doctor`, llama-swap y `benchmark` en español o en inglés.** Todo `cli.py`, también la
  ayuda y los errores de `argparse`, pasa por el catálogo; los números de la terminal llevan el
  formato de cada idioma (coma decimal en español). `doctor` muestra en su cabecera el idioma, su
  origen, la ruta de `language.json` y cómo volver a seguir al sistema. `measure_cooldown.py`,
  `pair_sheet.py` y `analyze_benchmark.py` siguen la misma regla; `pair_sheet` lee para siempre las
  hojas con `empate`.
- **Las salidas de las tools MCP y `local_status` en español o en inglés:** errores, recibos de
  lectura, avisos del troceado y el estado, con el idioma de respuesta efectivo y su origen.
- **El modelo local responde en el idioma elegido.** `local_summarize`, `local_lint_summary`,
  `local_explain_code` y `local_describe_image` llevan una orden de idioma, también en cada paso del
  troceado. `LOCAL_DELEGATE_OUTPUT_LANGUAGE` (validada) pide otro idioma de respuesta (`fr`, `pt`…)
  sin cambiar la interfaz (issue #260).
- **`install`, `update` y `uninstall` en español o en inglés, y la preferencia de idioma.**
  `install` y `update` guardan el idioma de la sesión en que corren en `language.json` (en el
  directorio de datos) con su origen, para que el daemon y los hooks, que no ven tu shell, hablen
  el mismo idioma. `LOCAL_DELEGATE_LANG` se guarda siempre; el idioma del sistema solo si no había
  una elección explícita; la reserva nunca. `uninstall` lo borra. Para volver a seguir al sistema
  tras elegir con la variable: borra `language.json` y ejecuta `install`. Con `--home` de prueba
  no se toca salvo con `LOCAL_DELEGATE_LOG_DIR`. Ver la página nueva de la wiki
  [Idioma](docs/wiki/Language.md).
- **La skill, el bloque de memoria y el catálogo de los subagentes en inglés.** `install` los
  escribe en el idioma vigente (`SKILL.en.md` y `local-delegate.en.md` en el paquete);
  reinstalar en el otro idioma deja un solo bloque. Los subagentes con la sección «Delegation to
  local models» también reciben el catálogo. Un bloque o un catálogo al día en cualquiera de los
  dos idiomas da `OK` en `doctor` y `update` no lo reescribe. Un guardián exige que las dos
  skills listen las mismas tools con los mismos argumentos.

- **El panel en español o en inglés, por visitante.** Selector `ES`/`EN` en la cabecera; la
  elección se guarda en el navegador (`ld-lang`) y, sin ella, el panel sigue al idioma del
  navegador (español si empieza por `es`, inglés si no). El mismo daemon sirve a la vez a un
  visitante en cada idioma: lo que redacta el servidor (causas del backend, motivos del coste y de
  la cuota, roles y resumen de cada tool) llega con `?lang=` en los `/api/*`. Números y fechas con
  los separadores de cada idioma. Todo el texto del panel vive en el catálogo `panel.*`.

### Cambia

- **Los hooks hablan el idioma de la integración.** El aviso de delegar, la sugerencia de lectura
  y los dos bloqueos (lectura y `cat`) salen en español o en inglés según `LOCAL_DELEGATE_LANG` o
  el `language.json`, con la misma regla que el resto del paquete, y en ASCII: la raya del motivo
  del bloqueo se veía como basura en una consola cp1252. Los textos viven en el propio
  `hook_common.py`, porque un hook instalado no puede importar el paquete.
- **`measure_adoption.py` separa los tramos por versión, no por fecha.** Cada evento de hook se
  asigna por la huella del script que lo escribió (`scripts/data/hook_hashes_after.json`, que crea
  y amplía `bump_version.py --boundaries` en cada release, sin quitar nunca una huella), y cada fila
  del log de uso por su `v`. Un evento con huella vieja y fecha nueva sigue en «antes».

- **Afinidad: `local_lint_summary` ya no se va a `gemma4-26b-a4b` aunque esté cargado.** Su celda
  se volvió a medir con los prompts de la 0.36.0, en español y en inglés (4 casos, 3 repeticiones,
  la tool real del daemon): con la orden de idioma nueva el 26B deja de nombrar los códigos de
  regla (en español, en 3 de 4 casos) o las cifras, y queda por debajo del modelo del rol;
  `qwen36-35b-a3b` tampoco llega. Antes la celda estaba aprobada, pero desde la orden de idioma su
  huella ya no coincidía y `doctor` avisaba «afinidad sin base»; ahora no hay celda y no avisa.
  Quedan tres celdas (traducir con los dos alternativos y `local_delegate` con el 26B).
- **«Procesos del backend» ya no cuenta los `llama-swap` de los tests.** Solo el que escucha en el
  puerto de `LOCAL_DELEGATE_BASE_URL`; la línea de órdenes de cada `llama-swap` se lee en segundo
  plano (PowerShell en Windows, `/proc` en Linux).
- **`/api/stats`: las claves de `cost.bar.excluded_by_reason` son valores de máquina**
  (`not_claude`, `tests`) en vez de prosa en español.

- **`local_commit_msg` escribe siempre un cuerpo** de 2 a 6 viñetas que dicen qué cambia y para
  qué, también en el paso final del map-reduce. Topes: 700 tokens en la llamada única (antes 256) y
  250 palabras en el paso final (antes 90). Con «cuerpo opcional» el modelo paraba tras la primera
  línea.
- **`local_explain_code` y `local_extract` leen la entrada entera.** Lo que no cabe en el rol ya no
  se trunca: `local_explain_code` hace map-reduce por `def`/`class` de primer nivel y lleva al paso
  final la pregunta y el inventario de nombres; `local_extract` extrae por trozos y combina los
  parciales con un paso final con schema (sin él si solo un parcial trae datos).
- **Contrato de `local_extract` (incompatible):** `_local_delegate.truncated`/`warning` significan
  ahora «salida truncada en un trozo» (alguna llamada acabó por `max_tokens`), no «entrada
  truncada», que ya no ocurre.
- **La orden de idioma de `local_summarize` y `local_lint_summary` es más precisa:** pide redactar
  cada frase en el idioma de respuesta, con frases completas y sin copiar frases de la entrada, y
  dice qué se queda tal cual (títulos pedidos literales, rutas, código, identificadores y códigos
  de regla o de error). En la muestra en vivo las respuestas fallidas no estaban en el otro idioma
  sino mezcladas, con fragmentos de la entrada sin traducir.
- **`local_lint_summary` traduce también sus etiquetas:** la orden de idioma dice que las etiquetas
  en negrita, los nombres de sección y los de cada chequeo o prueba van en el idioma de respuesta;
  solo se quedan tal cual las rutas, el código, los identificadores y los códigos de regla o de
  error. En una prueba en vivo el modelo copiaba en español 5 a 8 etiquetas del informe de
  `doctor` al resumir en inglés.
- **`local_summarize` traduce también sus etiquetas en negrita**, también las que nombran una
  subsección; solo los títulos `## ` de las secciones siguen literales. En la muestra en vivo copiaba
  5 y 4 subtítulos del documento como etiquetas en el otro idioma.
- **Topes de salida de `local_lint_summary` más altos:** 3 tokens por palabra más 128 en la llamada
  única (antes 2 más 96: 496 tokens para 200 palabras) y 3 más 96 en cada paso del troceado (antes
  2 más 64). Con la orden de idioma endurecida, `gemma4-26b-a4b` cortaba 3 de 4 resúmenes de lint
  justo en 496. Valores provisionales hasta la medición en vivo.
- **El log de uso guarda `chars_out_raw`:** los caracteres que generó el modelo antes del
  post-proceso, para saber cuánto se perdió entre lo generado y lo devuelto. Sin el texto.

### Corrige

- **`local_lint_summary` conserva los códigos de regla con logs largos.** Los logs de 6 000 a
  48 000 caracteres los resume en una sola llamada el modelo del rol largo (`gemma4-26b-a4b`), que
  con la orden de idioma nueva describía cada regla en palabras y omitía su código («Línea
  demasiado larga» en vez de `E501`): en español nombraba un tercio de los códigos. Ahora esa
  llamada lleva delante del log la lista de ficheros y códigos que nombra, sacada por programa y
  sin recuentos (como el troceado), detrás la línea «Sin mencionar: …» si el resumen deja alguno de
  los más nombrados fuera, y el doble de tope de salida (1 456 tokens para 200 palabras), porque
  al nombrar cada código la respuesta de los logs con más reglas se cortaba. En la medición en vivo
  el modelo pasó a nombrar por sí solo tres cuartos de los códigos en español (antes un cuarto) y
  todos en inglés, sin más cifras inventadas y sin respuestas cortadas (antes 6 de 30). Los logs
  cortos, que van al rol mecánico, no cambian.
- **`local_lint_summary` ya no pide cantidades que el log no da.** El formato pedía «el conteo por
  tipo de error/regla» sin condición, y en logs sin cifras el modelo las inventaba («Claude Code
  Client (3)»): en la medición en vivo, 12 fallos de fidelidad en 10 logs (9 antes). Ahora la
  cantidad sale solo de una cifra que el log escribe o de contar las líneas que repite; si no, sin
  número. Y si el log trae una línea de total («Found 10 errors.», «57 passed»), el resumen la copia
  tal cual: con la primera regla, los resúmenes de `ruff` la perdían. Va en la llamada única y en el
  paso final del troceado.
- **`local_lint_summary` ya no se corta con logs de muchos elementos iguales.** Un bloque seguido de
  10 o más líneas iguales salvo un nombre llega al modelo con sus 3 primeras líneas y «… y N líneas
  más como las anteriores (M en total)», con las dos cifras contadas por el programa, que el
  resumen copia como cualquier otra cifra del log. Antes, un log de 89 líneas con más de 80 elementos con el mismo aviso agotaba el tope
  de salida enumerándolos uno a uno. Las líneas con ruta o posición de fichero nunca se agrupan: un
  log de lint por fichero llega entero.
- **`local_lint_summary` troceado conserva el formato de lint.** El paso final usaba el resumen
  por defecto («prosa sin enumerar») y devolvía párrafos sin un fichero ni un código de regla.
  Ahora lleva el formato de la tool (agrupado por archivo, con la regla de la cantidad y la de
  idioma) y, delante de los parciales, la lista de ficheros y códigos del log entero, sacada por
  programa y sin recuentos. Si el resumen deja fuera alguno de los 10 ficheros o los 10 códigos más
  nombrados, el programa añade una línea «Sin mencionar: …» con ellos. La llamada única no cambia.
  El paso final (y el reagrupado) tiene su propio tope de salida, el triple del de cada trozo
  (2 088 tokens para 200 palabras, antes 696); la llamada única y los trozos conservan los suyos.
  En la medición en vivo de logs de 9 000 a 208 000 caracteres, el resumen pasó de nombrar 0 de 10
  códigos y 1 de 10 ficheros a unos 6 y 7 por sí solo (y, con la línea añadida, a todos). Límite
  conocido: en logs de 6 trozos o más el resumen sigue cortándose (en el paso final y en los
  trozos), tarda un 25 % más, y en logs sin recuentos (`pytest --collect-only`) escribe recuentos
  por fichero que el log no da.
- **`local_explain_code` troceado no pierde lo que una función registra.** El inventario del paso
  final añade los nombres que registra cada función (`sub.add_parser("doctor")`, calculados con
  `ast`), dentro del mismo tope; sin registros, el inventario de antes, byte a byte. Si la
  explicación deja fuera alguno, el programa añade una línea «Sin mencionar: …» con ellos. En la
  medición en vivo (`cli.py` y `benchmark.py`, 5 repeticiones), la explicación nombra todos los
  subcomandos registrados (antes, 44 de cada 100; el modelo solo, 80), `doctor` y `benchmark`
  incluidos.
- **El log de uso registra cada paso de una operación troceada** (`steps`: tipo, `chars_out` y
  `finish_reason`, sin el texto). `LOCAL_DELEGATE_DUMP_CHUNK_NOTES=<dir>` (apagado por defecto)
  vuelca el texto de cada paso a un JSON local, solo para medir.

- **El resumen por secciones ya no duplica una sección cuando el modelo traduce su título.** La
  «Introducción» sintética sale en el idioma de respuesta (no en el del producto), y si el modelo
  escribe un título en otro idioma en su sitio, el servidor lo reconoce y le devuelve la forma del
  documento en vez de añadirlo otra vez como «(sin resumir)».
- **Una sección vacía en el propio documento ya no se avisa como «sin resumir»** y no se le piden
  palabras (el presupuesto se reparte por el cuerpo de cada sección, sin su título): pedírselas
  invitaba al modelo a inventar.
- **El corte por `max_tokens` ya no borra una sección entera:** solo se quita la última línea si es
  un título cortado (no más largo que el título más largo esperado), no cualquier línea que empiece
  por `#`.
- **Un documento con su propia «Introduction»/«Introducción» ya no sale con esa sección dos
  veces:** el producto no añade la suya.

### Interno

- **Nombres del código en inglés** (olas A7–A10 y cierre del frente A): `server.py`, `checks.py`, el
  resto de `src/`, el JS del panel, los tests, los scripts de medición y sus datos, con lectura
  dual de los valores y ficheros viejos. El detector de nombres en español queda en 0. Sin cambio
  de funcionamiento.
- **Guardianes del idioma:** un catálogo por idioma y superficie con paridad de claves y
  marcadores, un guardián que exige que cada texto de salida venga del catálogo, un detector de
  idioma y la suite entera también con `LANG=es_ES.UTF-8` en el CI (`test-lang-es`), más los tests
  del CLI en Python 3.11–3.14.
- **CodeQL a 0 alertas**, arregladas en el código; la suite del CI corre en paralelo con
  `pytest-xdist`.
- **La captura del README sale en español.** Desde que el panel sigue al idioma del navegador,
  `capture_dashboard.py` (Chromium sin `locale`, `en-US`) la generaba en inglés; ahora fija
  `es-ES` y el manifiesto guarda el idioma de la página, que comprueba `tests/test_capture.py`.
- **El detector de nombres en español corre en la suite:** 0 fuera de la lista de excepciones del
  cambio, para que un nombre nuevo no espere al cierre para verse.
- Dependencias: `mcp` 2.3.0, `fastapi` 0.143.0, `httpx2` 2.13.1, `platformdirs` 4.12.4 y `ruff`.

## [0.35.0] - 2026-10-13

Esta versión pasa a inglés los nombres de cara afuera: comandos, opciones, variables, el fichero
interruptor, un hook, la skill, los ids y grupos de los checks de `doctor`, la cookie del panel y
los ficheros de datos. Lo que lee el usuario sigue en español.

### Qué cambia de nombre

| Qué | Antes | Ahora | Plazo del nombre viejo |
| --- | --- | --- | --- |
| Subcomando | `recalcular-coste` | `recompute-cost` | alias con aviso hasta la 0.37.x |
| Opción | `--reiniciar-calibracion` | `--reset-calibration` | alias con aviso hasta la 0.37.x |
| Variable | `LD_HOOK_READ_BLOQUEAR` | `LD_HOOK_READ_BLOCK` | alias con aviso hasta la 0.37.x |
| Variable | `LD_HOOK_READ_INTERRUPTOR` | `LD_HOOK_READ_SWITCH_FILE` | alias con aviso hasta la 0.37.x |
| Variable | `LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO` | `LOCAL_DELEGATE_STRUCTURED_SUMMARY` | alias con aviso hasta la 0.37.x |
| Variable | `LOCAL_DELEGATE_COSTE_RESPALDO` | `LOCAL_DELEGATE_COST_FALLBACK` | alias con aviso hasta la 0.37.x |
| Interruptor | `~/.claude/local-delegate-bloqueo-apagado` | `~/.claude/local-delegate-block-off` | sigue apagando con aviso hasta la 0.37.x |
| Hook | `anotar_llamada.py` | `record_call.py` | `install`/`update` borran el viejo |
| Skill | `delegacion-local` | `local-delegation` | `install`/`update` borran la vieja |
| Checks de `doctor` | `config.coste`; grupos `entorno`, `andamiaje`, `servicio` | `config.cost`; `environment`, `scaffold`, `service` | sin alias |
| Cookie del panel | `ld_sesion` | `ld_session` | sin alias: se pide el token una vez |
| Enfriamiento | `enfriamiento.json`, `enfriamiento-eventos.jsonl` | `cooldown.json`, `cooldown-events.jsonl` | `enfriamiento.json` se sigue escribiendo hasta la 0.37.x |
| Relleno | `atribucion-AAAAMM.json` | `attribution-AAAAMM.json` | se lee el viejo mientras no haya nuevo |
| Agregados del coste | `coste-agregados.json` | `cost-aggregates.json` | se lee el viejo mientras no haya nuevo |
| Registro del statusline | `cuota-statusline.jsonl` | también `quota-statusline.jsonl` | el viejo vale sin plazo |
| Temporal de hooks | `local-delegate-bloqueos.jsonl`, `local-delegate-llamadas/`, `local-delegate-salud-<huella>.json` | `local-delegate-blocks.jsonl`, `local-delegate-calls/`, `local-delegate-health-<huella>.json` | el daemon lee los dos |
| Datos del paquete | `resources/datos/precios.json`, `densidad.json` | `resources/data/prices.json`, `density.json` | viajan con el código |

### Plazos

- Los alias (subcomando, opción, variables e interruptor) funcionan con aviso en la 0.35.x, la
  0.36.x y la 0.37.x, y **se retiran en la 0.38.0**. El aviso del CLI y el check «nombres
  obsoletos» de `doctor` dicen esa versión. Si están el nombre viejo y el nuevo, gana el nuevo.
- La doble escritura de `enfriamiento.json` (para los hooks de una versión anterior) **también se
  retira en la 0.38.0**.

### Lo que rompe y cómo actualizar

- **Volver a una versión anterior no está soportado.** Los ficheros de datos nuevos
  (`cooldown.json`, `attribution-AAAAMM.json`, `cost-aggregates.json`) no los lee la 0.34.0.
- **Los ids de los checks de `doctor` cambian** (`config.coste` → `config.cost`) y también sus
  grupos. `doctor` no los imprime: afecta a quien lea `checks.CHECKS` o la wiki.
- **El panel pide el token una vez** tras actualizar, porque la cookie de sesión cambia de nombre.
- **Hooks nuevos con daemon viejo**: entre `install`/`update` y el reinicio del daemon, los hooks
  ya son los nuevos y el daemon sigue siendo el de antes. Durante esa ventana el daemon viejo no
  ve los temporales con nombre nuevo y algunas llamadas quedan sin atribuir; no hay errores.
  `update` reinicia el daemon y la cierra. Al revés (hooks viejos con daemon nuevo) no se pierde
  nada: el daemon lee los dos nombres y sigue escribiendo `enfriamiento.json`.
- **En Windows, para el daemon antes de `uv tool install --force`.** Con el daemon corriendo, la
  reinstalación puede fallar a mitad y dejar roto el entorno de la herramienta; `schtasks /End` no
  basta porque el lanzador está desacoplado, hay que parar su proceso `pythonw`.
- Tras instalar, `local-delegate update` repone la skill, los hooks y el bloque gestionado de
  `CLAUDE.md`/`AGENTS.md` si quedaron desfasados.

### Changed
- **El subcomando, su opción y cuatro variables de entorno pasan a inglés.** Los nombres viejos
  siguen funcionando igual, con un aviso, durante esta versión y las dos menores siguientes, y se
  retiran en la tercera. Si están el viejo y el nuevo, gana el nuevo.
  - `recalcular-coste` pasa a `recompute-cost`, y su opción `--reiniciar-calibracion` a
    `--reset-calibration`. Los viejos ya no salen en la ayuda y avisan en `stderr`.
  - `LD_HOOK_READ_BLOQUEAR` pasa a `LD_HOOK_READ_BLOCK` y `LD_HOOK_READ_INTERRUPTOR` a
    `LD_HOOK_READ_SWITCH_FILE`: los hooks instalados leen los dos nombres.
  - `LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO` pasa a `LOCAL_DELEGATE_STRUCTURED_SUMMARY` y
    `LOCAL_DELEGATE_COSTE_RESPALDO` a `LOCAL_DELEGATE_COST_FALLBACK`.
- **El check `config.deprecated_names` de `doctor` se llama ahora «nombres obsoletos»** y avisa
  también de estas variables viejas si siguen en la shell o en el `env` de
  `~/.claude/settings.json`. `local_status` dice los nombres viejos que leyó el daemon o el
  servidor por stdio, que `doctor` no ve.
- **El fichero que apaga el bloqueo pasa a `~/.claude/local-delegate-block-off`.** El viejo,
  `local-delegate-bloqueo-apagado`, sigue apagando con aviso durante el mismo plazo que los demás
  alias, y `doctor` avisa si existe.
- **El hook `anotar_llamada.py` pasa a llamarse `record_call.py`.** `install` y `update` borran la
  copia vieja y su registro en `settings.json`, así que la nota de cada llamada no se escribe dos
  veces.
- **Los ficheros que comparten los hooks y el daemon en el temporal pasan a inglés:**
  `local-delegate-blocks.jsonl` (antes `local-delegate-bloqueos.jsonl`), `local-delegate-calls/`
  (antes `local-delegate-llamadas/`) y `local-delegate-health-<huella>.json` (antes
  `local-delegate-salud-<huella>.json`). El daemon sigue leyendo los viejos, por si queda un hook
  de una versión anterior instalado.
- **La telemetría de los hooks escribe sus claves y valores en inglés:** `reason` (antes
  `motivo`), `block` (antes `bloqueo`, con `on`, `off_file` y `off_variable`), `route` (antes
  `camino`) y `paths` (antes `rutas`), y los motivos `bounded`, `code`, `small`,
  `backend_missing`, `model_cooled`, `large_prose`, `not_a_dump`, `no_file`, `not_prose`,
  `block_off` y `foreign_mcp`. El panel y los scripts de medición leen los dos formatos, también
  mezclados en el mismo fichero. `/api/hooks` devuelve `by_reason` (antes `by_motivo`).
- **Los hooks dicen qué nombres viejos leyeron.** Con la telemetría encendida, cada evento lleva
  `deprecated_names` cuando la invocación leyó una variable o el interruptor con su nombre viejo, y
  el check «nombres obsoletos» de `doctor` lo avisa mirando los últimos 7 días del fichero.
- **El log de uso (`usage-*.jsonl`) escribe sus claves y valores de fallo en inglés:**
  `block_id` (antes `bloqueo_id`), `sections` (antes `secciones`) y `connection_failure` (antes
  `fallo_conexion`, con las causas `refused`, `no_route`, `connect_timeout`, `credential`,
  `no_response`, `invalid_response`, `invalid_url`, `transport` y `unknown`). Las clases de
  `error_class`, `fallback_class` y `affinity_dropped_class` pasan a `request`,
  `capacity_or_load`, `read_timeout`, `configuration`, `model`, `unclassified` y `cooldown`, y
  las de los eventos de enfriamiento también. El panel, `local_status`, `doctor` y los scripts de
  medición (`medir_enfriamiento.py` incluido, con el mismo nombre y las mismas opciones) leen los
  dos formatos, también mezclados en el mismo fichero, y los cuentan juntos.
- **`/api/backend`, `/api/status` y `/api/backend/stats` devuelven la causa como `cause`, `label`
  y `detail`** (antes `causa`, `etiqueta` y `detalle`). `doctor` entiende también la respuesta de
  un daemon de la 0.34.0.
- **El estado de enfriamiento pasa a `cooldown.json` y su registro de episodios a
  `cooldown-events.jsonl`**, los dos en `LOG_DIR` y con claves y valores en inglés: `failures`,
  `wait_s`, `until` y `reentries` en el estado (antes `fallos`, `espera_s`, `hasta` y
  `reentradas`), y `model`, `event`, `class` y `after_expiry` en los episodios (antes `modelo`,
  `evento`, `clase` y `tras_vencer`), con los eventos `enter`, `reenter` y `clear` (antes `entra`,
  `reentra` y `limpia`). El daemon arranca desde `enfriamiento.json` si aún no hay
  `cooldown.json`, y si están los dos manda el nuevo. Durante esta versión y las dos menores
  siguientes escribe además `enfriamiento.json` con las claves viejas, para que los hooks de una
  versión anterior sigan viendo los modelos enfriados; los hooks nuevos leen `cooldown.json` y, si
  no existe, `enfriamiento.json`. `enfriamiento-eventos.jsonl` ya no crece, pero
  `scripts/medir_enfriamiento.py` (mismo nombre, mismas opciones) lee los dos registros y da el
  mismo informe con filas viejas, nuevas o mezcladas.
- **La caché del relleno pasa a `attribution-AAAAMM.json`** (antes `atribucion-AAAAMM.json`), con
  claves y valores en inglés: `entries`, y en cada entrada `match`, `bench` y `expiries` (antes
  `entradas`, `cruce`, `banco` y `caducidades`), con los cruces `exact`, `window`, `window+path`,
  `ambiguous` y `no_match` (antes `exacto`, `ventana`, `ventana+path`, `ambiguo` y `sin_cruce`).
  Mientras de un mes solo exista el fichero viejo, el panel, `doctor`, `recompute-cost` y los
  scripts de medición lo leen traducido. La primera escritura de ese mes siembra el nuevo desde el
  viejo, una sola vez y con la regla de siempre (un cruce solo lo sustituye otro mejor); desde ahí
  solo se lee el nuevo, y el viejo queda intacto. El resumen «cruces» que imprime
  `recompute-cost` en la terminal sigue diciendo los rótulos de la 0.34.0 (`exacto`, `ventana`,
  `ambiguo`, `sin_cruce`): la candidata los imprimía en inglés y se corrigió antes de publicar
  (#263).
- **`/api/stats` devuelve la cuota como `quota`** (antes `cuota`), con sus campos en inglés:
  `status` (`calibrated` o `uncalibrated`; antes `estado` con `calibrado` o `sin calibrar`),
  `reason`, `points`, `rejection_points`, `discards`, `drift`, `reset`, `median_C`, `warning` y
  `pct_reason` (antes `motivo`, `puntos`, `puntos_rechazo`, `descartes`, `deriva`, `reinicio`,
  `mediana_C`, `aviso` y `motivo_pct`), y `has_aggregates` y `command` (antes `hay_agregados` y
  `comando`). No cambia nada de lo que se ve en el panel.
- **Las filas de `/api/events` llevan la densidad y la atribución en inglés:** `density`,
  `family`, `marks`, `caller_origin` y `fallback_invalid` (antes `densidad`, `familia`, `marcas`,
  `caller_origen` y `respaldo_invalido`). El origen del modelo es `line`, `backfill` o `fallback`
  (antes `linea`, `relleno` o `respaldo`); el de la celda de densidad, `measured`, `unnumbered` o
  `conservative` (antes `medida`, `sin_numerar` o `conservadora`); y las marcas, `assumed_family`
  y `family_density` (antes `familia supuesta` y `densidad de la familia`). Los tramos de la barra
  de cobertura de `/api/stats` son `excluded`, `at_call`, `backfilled`, `pending` y `assumed`
  (antes `excluido`, `al_momento`, `por_relleno`, `pendiente` y `supuesto`). Son datos que el
  servidor calcula al vuelo: no hay nada guardado que convertir.
- **Los agregados del coste pasan a `cost-aggregates.json`** (antes `coste-agregados.json`), con
  claves y valores en inglés: `generated`, `cleanup_days`, `check`, `n_by_month`, `points`,
  `discards`, `resets` y `sources` (antes `generado`, `plazo_dias`, `cotejo`, `n_por_mes`,
  `puntos`, `descartes`, `reinicios` y `fuentes`). En el cotejo, `date`, `table_version`, `judged`,
  `outside`, `unpriced` y `verdict`, con `pass` o `fail` (antes `pasa` o `falla`). En cada punto
  de cuota, `source` (`statusline` o `rejection`, antes `rechazo`), `type`, `start`, `end`, `marks`
  y `unpriced_requests`. Las marcas pasan a valores de máquina: `low_bound`, `check_only`,
  `low_bound_if_other_surfaces` y `reset` (antes «cota baja», «solo comprobación», «cota baja si
  hubo uso en otras superficies» y «reinicio»); y los motivos de descarte, `corrupt_line`,
  `out_of_range`, `small_delta`, `no_local_use`, `contaminated`, `overlapping`, `expired` y
  `reset`. Mientras solo exista el fichero viejo, el panel, `doctor` y `recompute-cost` lo leen
  traducido; la primera corrida de `recompute-cost` siembra el nuevo desde él, una sola vez y con
  los puntos ya traducidos antes de juntarlos, así que un punto viejo y el mismo punto sacado otra
  vez de los transcripts cuentan como uno. Desde ahí solo se lee el nuevo, y el viejo queda
  intacto. El panel y el resumen de `recompute-cost` siguen diciendo los motivos y el veredicto en
  palabras.
- **El registro del statusline se busca también como `~/.claude/quota-statusline.jsonl`.** El
  nombre de siempre, `cuota-statusline.jsonl`, sigue valiendo sin plazo: lo escribe tu statusline,
  no local-delegate. Si existen los dos, `recompute-cost` lee los dos.
- **`/api/stats` devuelve el coste como `cost`, las imágenes como `images` y la tabla de densidad
  como `density_table`** (antes `coste`, `imagenes` y `densidad_tabla`), con sus campos en inglés:
  `figure` (`low_bound` y `estimate`), `reason`, `events`, `bar` (con `valued`,
  `with_assumed_model`, `excluded_by_reason` y `cleanup_days`), `fallback` (`model`, `name`,
  `thread`, `invalid`), `n_origin` (`backfill`, `aggregate` y `declared`), `n_declared`, `density`
  (`origin`, `families`, `assumed_family` y `family_density`), `unpriced`, `outside_base`
  (`images` y `output_to_file`), `breakdown` (`model`, `name`, `thread`, `effort`, `cases`,
  `low_bound` y `estimate`; el esfuerzo sin dato es `no_data`), `table` (`consulted` y `source`) y
  `command`; en las imágenes, `chars_returned`. No cambia nada de lo que se ve en el panel.
- **Las tablas de precios y de densidad del paquete pasan a `resources/data/prices.json` y
  `resources/data/density.json`** (antes `resources/datos/precios.json` y `densidad.json`), con
  claves en inglés. En la de precios, `source`, `consulted`, `web_search_per_1000` y `models`, y en
  cada modelo `input`, `cache_read`, `output`, `family` y `supports_effort` (antes `fuente`,
  `consultado`, `busqueda_web_por_1000`, `modelos`, `entrada`, `lectura`, `salida`, `familia` y
  `admite_esfuerzo`); `w5m` y `w1h` no cambian. En la de densidad, `measured_on`, `families` y
  `measured_with` (antes `medido`, `familias` y `medido_con`), las columnas `unnumbered` y
  `read_format` (antes `sin_numerar` y `formato_read`) y las clases de contenido `prose`, `code`,
  `log`, `structured`, `diff` y, fuera de la tabla, `other` (antes `prosa`, `codigo`,
  `estructurado` y `otro`). Las familias de tokenizador son `new` y `previous` (antes `nueva` y
  `anterior`). Viajan con el código que las lee, así que no hay nada guardado que convertir.
- **Por eso cambian también `/api/stats` y `/api/events`:** `density_table` trae las claves nuevas
  de `density.json`, `cost.density.families` cuenta por `new` y `previous`, y el campo `family` de
  cada fila de `/api/events` vale `new` o `previous`. El panel sigue diciendo «nueva» y
  «anterior».
- **El módulo `precios` pasa a `pricing`** (`load_prices`, `load_density`, `normalize_id`,
  `entry`, `family`, `check_rows` y `verdict`), y el cotejo responde `inside`, `outside` o
  `unpriced` por fila y `pass` o `fail` de veredicto. `cost-aggregates.json` ya guardaba el
  veredicto como `pass` o `fail`: su formato no cambia.
- **`vendor.json` documenta el vendorizado con `_about` y `_provenance`** (antes `_acerca_de` y
  `_procedencia`). `scripts/check_vendor.py` no las lee: la auditoría no cambia.
- **La skill pasa a llamarse `local-delegation`** (antes `delegacion-local`), en
  `~/.claude/skills/` y en `~/.config/opencode/skill/`. `install` y `update` instalan la nueva y
  borran la vieja de cada destino; `uninstall` borra las dos. Una skill tuya con otro nombre no se
  toca. El bloque gestionado de `CLAUDE.md`/`AGENTS.md` y el catálogo de los subagentes nombran ya
  la skill nueva.
- **`doctor` avisa si el bloque gestionado de `CLAUDE.md`/`AGENTS.md` está desfasado, y `update`
  lo repone.** Antes solo miraba que estuvieran los marcadores, y la 0.35.0 habría dejado el bloque
  nombrando una skill ya borrada. Ahora el bloque se compara con el del paquete (sin fijarse en
  los saltos de línea ni en los espacios al final): si no coincide, `scaffold.memory` da `[WARN]`
  y `update` reescribe solo lo que hay entre los marcadores, dejando un `.bak`. **Ojo:** lo que
  hayas editado a mano **dentro** de los marcadores también da aviso y `update` lo sobrescribe;
  fuera de ellos no se toca nada.
- **`update` regenera el catálogo de los subagentes que ya lo tienen.** En
  `~/.claude/agents/*.md`, si un subagente trae los marcadores `local-delegate:catalog` y su bloque
  no es el del paquete, se reescribe lo de entre los marcadores, sin necesidad de `--agents` y sin
  tocar la línea `tools:`. Un subagente sin marcadores queda igual.
- **La cookie de sesión del panel pasa a `ld_session`** (antes `ld_sesion`), con el prefijo firmado
  `ld-session|v1`. Las sesiones abiertas con la versión anterior dejan de valer: el navegador vuelve
  a pedir el token una vez, sin ningún error.
- **Ids y grupos de los checks en inglés.** El check `config.coste` pasa a `config.cost`, y los
  grupos `entorno`, `andamiaje` y `servicio` a `environment`, `scaffold` y `service` (`backend` no
  cambia). `doctor` no imprime ni ids ni grupos: se nota solo en `checks.CHECKS` y en la wiki.
  Siguen siendo 25 checks.
- **El módulo `secciones` pasa a `sections`** (`detect`, `complete`, `match_headings`,
  `sections_for_summary`, `chunks_by_sections`, `allocate_words`, `split_chunk`,
  `sanitize_focus`, y las clases `Heading`, `Structure`, `Section` y `Chunk`). El resumen
  estructurado de `local_summarize` no cambia.

## [0.34.0] - 2026-10-08

### Added
- **Las pruebas ya no ensucian las métricas: ventanas de prueba y una sola regla.** Antes de una
  prueba en vivo contra el MCP o el daemon, `local-delegate test-window start --label "…"` abre una
  ventana e imprime su id; `local-delegate test-window stop <id>` la cierra; `add INICIO FIN` añade
  una pasada y `list` dice cuántas filas del log caen en cada una. Viven en
  `LOG_DIR/test-windows.json` (cada máquina las suyas). Una fila es una prueba si es del cliente
  `mcp` de los scripts, de un banco o cae en una ventana, y esa regla la aplican el panel entero,
  `local_status`, el coste equivalente, `recalcular-coste` y los medidores de `scripts/`. El log no
  se reescribe: se filtra al leer.
- **Interruptor «Pruebas» en el panel.** Apagado (por defecto) aparta las pruebas de todo el panel;
  encendido, las enseña (`include_tests=1` en `/api/events`, `/api/stats` y `/api/hooks`). Su ⓘ dice
  cuántas filas quedaron fuera, y un punto en el botón avisa si hay una ventana abierta, con la
  orden para cerrarla. El coste y la cuota no dependen del interruptor.
- **`doctor` comprueba las ventanas de prueba** (`metrics.test_windows`): avisa si el fichero es
  ilegible, si hay entradas ignoradas o si una ventana lleva abierta más de 12 h. `local_status`
  dice cuántas filas de prueba quedaron fuera y qué ventanas siguen abiertas.

### Changed
- **Las cifras del panel y de `local_status` bajan, a propósito.** Las filas del cliente `mcp` y de
  bancos, que hasta ahora solo apartaba el coste, dejan de contar también en los KPIs, las tablas,
  los gráficos y la tarjeta de hooks. No es una regresión: es lo que antes se contaba de más.
- **`--excluir` de `scripts/medir_enfriamiento.py` cambia de regla.** Antes comparaba cadenas con un
  intervalo semiabierto (`inicio <= ts < fin`), que dejaba colarse una fila `…01:20:05+00:00`
  frente a un inicio `…01:20:05.255Z`; ahora compara instantes con la regla de las ventanas
  (intervalo cerrado, al segundo). Las cifras de P-4 pueden moverse un poco. Los dos medidores
  (`medir_enfriamiento.py` y `medir_adopcion.py`) leen ahora el `LOG_DIR` de `config` y se corren con
  `uv run python`; `--include-tests` desactiva las ventanas del fichero.

### Fixed
- **`scripts/medir_enfriamiento.py` vuelve a arrancar.** Su `main()` leía `args.exclude` en vez de
  `args.excluir` y reventaba siempre con `AttributeError`, así que la medición de P-4 no se podía
  hacer. Un test corre ahora el `main()` de verdad.
- **`install` y `update` ya no borran el plazo que subiste a mano.** Al reescribir la entrada
  `local-delegate` de cada cliente se perdía el `tool_timeout_sec` de Codex (que corta a los 60 s,
  menos de lo que puede durar una espera de turno), el `timeout` de Claude Code y el de opencode.
  Ahora se leen de la entrada que ya hay y se vuelven a escribir tal cual, en `stdio` y en `http`;
  en Codex también `startup_timeout_sec` y `startup_timeout_ms`. Sin plazo previo no se añade
  ninguno. Con un plazo, opencode se registra escribiendo el fichero y no con `opencode mcp add`,
  que no lo expresa, y si `claude mcp add-json` no lo deja escrito se escribe `~/.claude.json`.
  `doctor` enseña el plazo puesto en la línea de cada entrada.
- **La tarjeta «Sistema» ya no lleva frases ni el host como texto plano.** En la Mac, con el backend
  en la PC, salían dos frases en dos tipografías («RAM y VRAM no se miden en macOS todavía.» y «El
  backend corre en …»). Ahora son filas etiqueta/valor con la letra del panel: «Backend» enlaza, en
  pestaña nueva, al panel de la máquina del backend (mismo host, puerto web del daemon; `/api/system`
  trae `panel_url`), y «RAM / VRAM» dice «—». La explicación pasa al diálogo ⓘ de la tarjeta. Un
  test con Playwright recorre todas las tarjetas en los tres estados (local, remoto y macOS) y falla
  si algún texto sale con una fuente que no sea una de las dos del panel.

## [0.33.0] - 2026-10-08

### Added
- **`local_commit_msg` ya pide idioma.** Antes el prompt no decía en cuál escribir y el modelo
  elegía: sobre 30 commits de un repo documentado en español, `gemma4-26b-a4b` escribió 17 mensajes
  en inglés y `qwen36-35b-a3b`, 6. La variable nueva `LOCAL_DELEGATE_COMMIT_LANGUAGE` (`es`, `en`,
  `fr`, `pt`, `de`, `it`, o un nombre libre) fija el idioma del mensaje entero, primera línea y
  cuerpo. Sin ella, el prompt pide el idioma predominante de los textos del diff (comentarios,
  documentación y mensajes). Vale para `conventional` y `plain`, y también para la redacción final
  de un diff que no cabe y se procesa por partes; las notas intermedias no llevan la orden.
- **El daemon reparte el backend por turno entre los modelos que chocan.** Con un llama-swap local,
  el extra `[llamaswap]` y `LLAMASWAP_CONFIG`, el daemon lee los grupos de la config (con la regla
  de `load.go` de v255) y, si dos delegaciones piden modelos que se desalojarían entre sí, la
  segunda espera su turno en vez de quitarle el modelo a la primera. Las compatibles pasan sin
  esperar, nadie se queda detrás para siempre, un salto de respaldo suelta su plaza y vuelve a
  pedir turno, y una cola que no avanza se destraba sola: la primera se concede forzada a los
  `LOCAL_DELEGATE_TURN_MAX_S` (600 s) sin llamadas en vuelo (`turn: "forced"` en el log). Sin
  config, con el router `matrix` o con backend remoto, todo va como antes; `local_status` dice
  «Turno: sí (…)» o «Turno: no (<motivo>)». Una espera de turno puede pasar del plazo de tu cliente
  MCP (Codex corta a los 60 s): la wiki dice cómo subirlo.
- **Espera de turno en el panel.** La fila del modelo dice «en cola local» y su `title`, como «En
  curso», «esperando turno del daemon (en uso: …)»; `/api/inflight` lleva `local_wait: "turn"`,
  `turn_in_use` y `turn_position`, y el log, `turn_wait_ms`.
- **Espera e inferencia por separado, y «lento».** Con los `timings` de llama-server, cada evento
  lleva `inference_ms`, `wait_ms` (turno, plaza, cola de llama-swap y carga), `tok_s` y
  `prefill_tok_s`. Cada evento con referencia (la velocidad normal del modelo: la mediana de sus
  últimos 50 eventos, con 10 como mínimo) lleva `pace_rel` y `slow`; si genera a menos de
  `LOCAL_DELEGATE_SLOW_THRESHOLD` (0,5) de esa velocidad, `slow: true` y, con backend local,
  `free_ram_mb`. El panel enseña «espera X s · inferencia Y s» y la marca
  «lento ×0,37»; `local_status`, el ritmo de referencia de cada modelo. Sin `timings`, los campos se
  omiten.
- **Afinidad: usar el modelo que ya está cargado.** Si el modelo grande ya está en memoria, las
  tools con una celda aprobada por la medición de `benchmarks/afinidad-2026-10` lo usan en vez de
  cargar el mecánico: `local_translate` → `gemma4-26b-a4b` y → `qwen36-35b-a3b`,
  `local_lint_summary` → `gemma4-26b-a4b` y `local_delegate` → `gemma4-26b-a4b`. Las demás celdas
  se rechazaron, `local_commit_msg` incluida. Solo con el alternativo cargado con margen
  (`LOCAL_DELEGATE_AFFINITY_MARGIN_S`, 5 s de TTL) y sin nadie esperando turno. El evento lleva
  `routing: "affinity"`, `model_requested`, `affinity_foreign_flight` y, si hubo que cargarlo,
  `affinity_failed`; no cuenta como respaldo. Si el alternativo falla, también por capacidad, se
  prueba el modelo del rol y su cadena (`affinity_dropped`, `affinity_dropped_class`). En otra
  máquina, donde los GGUF medidos no existen, la afinidad queda inerte y `doctor` lo dice.
- **`local-delegate llamaswap residency`.** Muestra qué modelo se queda cargado y el TTL efectivo de
  cada uno («sin residente (recomendado)» o «residente: X»), y lo cambia: `--none` (volver a
  ningún residente), `--pin MODEL` (residencia opt-in, que retiene VRAM y se niega si no cabe;
  hoy pide `--vram-model ID=GiB`), `--ttl MODEL=SECONDS` y `--restore BAK`. Edita solo las
  líneas que cambian, deja una copia `<config>.<AAAAMMDD-HHMMSS>.bak`, reemplaza de forma atómica,
  no escribe con delegaciones o peticiones en curso (salvo `--now`, porque la recarga corta lo que
  esté corriendo) y dice qué hizo llama-swap: recargó, rechazó (y restaura la copia), no vigila el
  fichero o caído. La credencial la pone el daemon: tres endpoints nuevos tras el token del puerto,
  `GET /api/llamaswap/status`, `POST /api/llamaswap/watch` y `GET /api/llamaswap/watch/<id>`.
- **Dos checks en `doctor`, que ya tiene 24.** `backend.residency`: `[ OK ]` sin residente o con
  uno elegido con `--pin` (con la VRAM que retiene), `[WARN]` con un grupo `persistent` de TTL
  mayor que 0 o una celda de la afinidad cuya huella ya no coincide. `backend.topology`: si el
  daemon tiene turno y, si no, por qué.
- **Equivalente estimado a precio de API, con sus supuestos a la vista.** El panel dice
  «Equivalente estimado a precio de API: entre $X y ~$Y», con la nota «no es dinero que hayas
  ahorrado: tu suscripción es de tarifa plana». Es una **estimación**, no una medida: valora el
  contexto que no entró a Claude como si Claude lo hubiera leído entero una vez con `Read`, al
  precio de lista del modelo que pidió cada delegación. La cota baja cuenta una sola escritura en
  la caché; la estimación suma las peticiones siguientes en las que ese contenido se habría vuelto
  a leer (`N`, medido en los transcripts) y las veces que la caché habría caducado. Junto a la
  cifra se ven siempre la barra de cobertura (cuántas delegaciones tienen modelo atribuido, cuántas
  se valoran con el modelo de respaldo y cuántas quedan fuera por ser de pruebas o de clientes que
  no son Claude), de dónde sale cada `N`, la densidad usada, la fecha de la tabla de precios y un
  desglose por modelo, hilo y esfuerzo. No descuenta las relecturas del mismo fichero (medidas
  entre ~3 % y ~30 %). Sin tabla de precios o sin delegaciones valorables, el panel dice el motivo
  en vez de enseñar $0. En la máquina de referencia, del 6 de septiembre al 6 de octubre de 2026:
  1,84 millones de tokens netos, cota baja $11,50 y estimación $92,69; la cifra se reproduce al
  céntimo con el script de la investigación. La tabla de precios viaja en el paquete y el panel no
  usa la red para calcularla.
- **Bloque de cuota, «sin calibrar» hasta que haya datos.** Cuánto de una ventana de 5 h o de la
  semanal supone lo delegado solo se puede saber calibrando contra las medidas que da el
  statusline de Claude Code. El bloque dice qué falta («faltan 3 puntos del statusline»), cuántas
  medidas se descartaron y por qué, y los rechazos de cuota observados, que sirven solo de
  comprobación. Un tipo pasa a calibrado con al menos tres medidas de ventanas distintas y una
  dispersión menor del 25 %; hasta entonces **no enseña ningún porcentaje**. En la máquina de
  referencia sigue sin calibrar en los dos tipos.
- **Bloque «Imágenes».** Las delegaciones de `local_describe_image` se enseñan aparte, con su
  número, los bytes leídos en local y los caracteres devueltos a Claude, sin ninguna cifra de
  tokens de Claude: sin las dimensiones de la imagen no hay forma honesta de calcularla.
- **`local-delegate recalcular-coste`.** Lee en local tus transcripts de `~/.claude/projects`, el
  registro del statusline y el log de uso, y escribe junto al log solo agregados: a qué modelo,
  hilo y esfuerzo corresponde cada delegación pasada, los `N` por grupo, los puntos de
  calibración de la cuota y el cotejo de la tabla de precios contra lo que calcula Claude Code. Ni
  texto, ni rutas, ni ids de sesión. Es idempotente y no escribe nada en `~/.claude`. Hay que
  lanzarlo antes de que Claude Code borre los transcripts (`cleanupPeriodDays`, 30 días por
  defecto); en la máquina de referencia tarda 3,3 s sobre 456 transcripts. Con
  `--reiniciar-calibracion five_hour|seven_day` se descarta la calibración de un tipo cuando
  cambian los límites.
- **Check `config.coste` en `doctor`, que ya tiene 22.** Avisa si hay delegaciones sin atribuir
  que están a menos de 10 días de quedarse sin transcript, o si el último cotejo de precios no
  cuadró (nombrando los modelos); da `ok` si cuadró y `unknown` si el comando nunca se lanzó.
- **Hook `anotar_llamada.py`.** Un `PreToolUse` sobre las tools de local-delegate que se instala
  siempre con los demás. No avisa ni bloquea: deja una nota con el agente, su tipo, el esfuerzo y
  el transcript, y el servidor la recoge al escribir la línea del log para guardar quién pidió la
  delegación (`caller_model`, `caller_kind`, `caller_effort`). El log guarda también el
  `tool_use_id` que manda Claude Code.
- **Vigilante semanal de precios y límites.** Un workflow propio mira cada lunes la tabla oficial
  de precios y el artículo de límites de uso, y abre un PR cuando cambian: con la tabla nueva, o
  con el texto nuevo del artículo y cómo reiniciar la calibración. Falla en voz alta si la página
  no responde o no se puede leer, en vez de darlo por «sin cambios». Es el único workflow con
  permisos de escritura; sus commits los firma GitHub y él mismo lanza los checks del PR.

### Changed
- **El panel, más legible y simétrico.** Las tarjetas de coste, cuota e imágenes llevan cifras y no
  párrafos: la prosa (supuestos del coste, calibración de la cuota, nota de las imágenes y la de los
  hooks) pasa a un diálogo de información con un botón ⓘ por tarjeta (se cierra con Esc). La cuota
  sin calibrar no se pinta y, calibrada, sale como medidor por ventana; las imágenes se ocultan si
  no hay ninguna. Las tablas enseñan etiquetas en español en vez de claves internas (categorías y
  motivos de los hooks, clientes, esfuerzo, hilo, origen, estado del modelo) y comparten tipografía.
  La fila de KPIs queda simétrica (títulos en una línea: «Generado», «Latencia», «Errores»; cifra
  y pista a la misma altura; la línea del hero ya no pisa su pista; la pista de
  «Delegaciones» es una línea y el desglose va al tooltip) y la cifra de «Contexto conservado» ya no
  corta la unidad. «Sistema» cambia el «GPU N%» de la cabecera por una fila con barra, «Carga de la
  GPU». Todas las cifras usan coma decimal. Se quita el donut «Dónde corrió el cómputo», que siempre
  daba 100 % de un lado (el backend es fijo por instalación). Además: hueco uniforme entre tarjetas,
  icono del calendario visible en modo oscuro y la flecha del selector de rango ya no desaparece al
  pasar el ratón.
- **Cadenas de respaldo sin residente; código y largo nunca caen al mecánico.** El paso
  `residente` pasa a llamarse `loaded`: los alternativos con celda aprobada para la tool que ya
  están cargados, resueltos al saltar y sin cargar nada (si no hay, se salta sin gastar salto).
  Cadenas por defecto: `code → loaded → long`, `long → loaded → code` y `mechanical → loaded →
  long`. `residente` y `resident` siguen valiendo en `LOCAL_DELEGATE_FALLBACK_<ROL>`, y `doctor`
  pide renombrarlos. `local_status`, `doctor` y la wiki solo hablan de un residente si la config
  tiene un modelo con TTL efectivo 0.
- **Un fallo de capacidad sin nada en `loaded` ya no tiene respaldo.** Antes saltaba al modelo
  mecánico, que sin residente había que cargar, justo lo que el respaldo de capacidad quería
  evitar. Ahora vuelve el error de siempre (consecuencia aceptada). La excepción es la afinidad.
- **`init-llamaswap` deja de recomendar residente.** `--resident` es la residencia opt-in,
  `--ttl-resident` vale 0 por defecto (con `persistent` y TTL mayor que 0 no había residencia de
  verdad) y `--force` deja una copia con fecha en vez de pisar un `.bak` fijo. El README y la
  receta de grupos recomiendan ningún residente.
- **El estimador de VRAM de `check-llamaswap` e `init-llamaswap` cambia.** Suma el fichero de
  `--mmproj`, resta con `-ncmoe`/`--n-cpu-moe N` los expertos de las capas `i < N`, y un `--mmproj`
  que no existe pasa a ser un error de estimación (código 2).
- **Un salto de respaldo suelta su plaza de concurrencia** y la vuelve a pedir, también sin turno:
  puede verse una espera de plaza entre el intento fallido y el respaldo. El tope de
  `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` no cambia.
- **«Contexto conservado» se cuenta en tokens de Claude de verdad, y la cifra sube.** La
  conversión de caracteres a tokens deja de ser `÷ 4` y usa una tabla de densidad medida por
  familia de tokenizador (la de Opus 5.5, Sonnet 5.5, Opus 5 y Fable 5.1, y la anterior, de Haiku
  4.5) y por tipo de contenido (prosa, código, log, estructurado, diff), con la numeración de líneas
  de `Read` cuando la entrada fue por `path`. Python resuelve la densidad de cada fila y el JS del
  panel solo divide, así que las dos cuentas no pueden separarse. En la máquina de referencia,
  septiembre pasa de 800 928 a **1 589 552** tokens netos; las cifras en caracteres no cambian.
  Las imágenes salen enteras del neto y van a su bloque. La coletilla de ahorro, el recibo de la
  salida a fichero y `tokens_aprox` de `local_extract` dicen «≈ N tokens de Claude» con la misma
  conversión, y la coletilla de `local_describe_image` dice solo los bytes. `÷ 4` queda solo para el
  modelo local. La descripción de la página del panel pasa a «contexto conservado, equivalente a
  precio de API y estado de la cuota».
- **«Contexto conservado» pasa a ser un neto, y las cifras históricas bajan.** El KPI enseña lo
  que no entró a tu contexto menos lo que la tool te devolvió, y su pista dice los dos números
  («bruto X − devuelto Y»); el tooltip avisa de que no descuenta relecturas. El neto puede ser
  negativo, y el KPI, la chispa y «Ahorro por herramienta» lo enseñan con su signo. Como las
  cuentas se hacen al leer el log, los meses pasados se recalculan solos: agosto, en la máquina
  de referencia, baja un 32 % solo por sacar los fallos del bruto, y septiembre, todavía con
  `÷ 4`, quedaba en 800 928 tokens netos (873 270 de bruto menos 72 342 devueltos); con la
  conversión por densidad de la entrada anterior son 1 589 552. `/api/stats` añade `tokens_returned`,
  `tokens_context_net`, el desglose en caracteres (`chars_saved_text`, `bytes_saved_image`,
  `chars_saved_output`, `chars_returned`) y `tokens_net` por herramienta, por origen y por
  cliente; `tokens_context_saved` sigue siendo el bruto. `local_status` dice
  `~N tokens netos (bruto ~M)`, con la misma función que el panel.
- **Hacen falta dos sondeos fallidos seguidos para que el panel diga «caído».** Un fallo suelto
  conserva el badge y el último estado de cada modelo, y el `title` del badge añade «último
  sondeo: …». Al reconectar, el panel refresca el estado y las métricas del backend sin esperar
  al ciclo de 60 s. La lista de modelos ya no cambia con la conexión: el daemon guarda la última
  buena de cada URL y las filas salen siempre en el mismo orden (por rol y después por id).
- **Presentación del panel.** Los miles van siempre agrupados y los decimales con coma, sin
  depender del idioma del navegador; las latencias, en segundos con un decimal («116,9 s»); los
  plurales, sin paréntesis («1 delegación», «4 estimados»); y cada texto en su familia: Inter para
  etiquetas y prosa, la monoespaciada para cifras, ids y rutas.
- **`filelock` adopta el major 4: el techo sube de `<4` a `<5`.** Lo único que rompe la 4.0.0 es
  `SoftReadWriteLock`, que cambia cómo guarda su estado en disco
  ([tox-dev/filelock#738](https://github.com/tox-dev/filelock/pull/738)); aquí solo se usa
  `FileLock`, en `daemon.py`, `enfriamiento.py` y `server.py`. El suelo sube a `>=4` porque es
  la versión que prueba la suite. El techo se sube, no se quita, como pide la política de
  `techos-major-dependencias`. Para resolverlo hace falta `virtualenv` 21.13 o posterior: las
  anteriores, que trae `pre-commit` en el entorno de desarrollo, piden `filelock<4`.
- **Dependencias al día.** Siete actualizaciones de Dependabot en un solo cambio: `filelock` 3.32.6
  → 4.0.3, `anyio` 4.14.2 → 4.15.1, `platformdirs` 4.11.10 → 4.11.13, `pyjwt` 2.13.0 → 2.15.0,
  `uvicorn` 0.53.0 → 0.54.0 y, en desarrollo, `ruff` 0.16.8 → 0.16.9 y `virtualenv` 21.6.0 →
  21.14.5 (arrastra `python-discovery` 1.4.3 → 1.6.1). Socket les da 0.9 o más en todas las
  categorías.

### Fixed
- **Los fallos inflaban el ahorro.** Una delegación que no llegaba a conectar «ahorraba» el
  documento entero, y una troceada que fallaba a mitad contaba como si hubiera terminado. Ahora un
  fallo (`ok` exactamente `false`) no ahorra, no devuelve y no cuenta como estimado; sí cuenta los
  tokens que el backend llegó a gastar. «Tasa de error», el punto rojo de la actividad y
  `/api/stats` usan ese mismo criterio, así que un evento con `ok: null` ya no cuenta como error.
- **El badge, `local_status` y `doctor` dicen la causa de un fallo de conexión.** Antes todo era
  «caído»; ahora un clasificador único distingue el nombre que no resuelve, el puerto sin nadie
  escuchando, la red sin ruta, la conexión que no contesta (el caso de una VPN), la credencial
  rechazada, el error HTTP, la respuesta que no se entiende y la lectura agotada. El badge tiene
  cuatro aspectos: «conectado» en verde, la etiqueta sola en ámbar cuando alguien contesta pero no
  sirve («sin acceso»), «caído · no resuelve» en rojo cuando no se llega, y «comprobando…» neutro
  al abrir el panel. La línea `Backend:` de `local_status` dice `arriba`, `SIN ACCESO`,
  `RESPONDE CON ERROR` o `CAÍDO`, cada una con el detalle. `doctor` enseña el detalle en el check
  «backend», distingue si el 401 lo vio él (falta la clave en esa consola) o el daemon (la clave
  del lanzador no vale), y su pista depende de dónde esté el backend. El error de una delegación
  dice `no se pudo conectar con el backend: <detalle>` y el log de uso guarda la causa en la clave
  nueva `fallo_conexion`. Los sondeos de estado se rinden a los 3 s al conectar y a los 2 s al
  leer.
- **Ya no se ofrece arrancar un backend que está en otra máquina.** Con el backend remoto, un
  fallo de conexión no pregunta «¿Lo arranco?» ni intenta el autoarranque, y ninguna pista de
  `doctor` dice «arranca llama-swap» a secas.
- **Una delegación que no puede conectar se rinde a los 10 s.** Con una VPN que se comía el
  tráfico, cada delegación esperaba entre 75 y 95 s a que el sistema operativo agotara la conexión.
  Solo cambia el plazo de conexión: la lectura sigue en `LOCAL_DELEGATE_TIMEOUT`, así que la
  espera mientras llama-swap carga un modelo no cambia.
- **Estados del panel que engañaban.** La tarjeta de métricas de llama-swap culpaba a la versión
  («requiere llama-swap ≥ v236») con cualquier fallo; ahora solo con un 404, y con el resto dice
  «sin datos: <causa>». Cada modelo distingue «en cola local» (espera dentro de local-delegate),
  «cargando», «procesando», «esperando turno» y «descargando», y la chip de estado acepta
  cualquier valor. «En curso» pasa a «Última delegación» cuando nada corre. El panel
  Sistema explica el cómputo remoto («El backend corre en `<host>`…») y dice cuándo una
  plataforma no tiene lista de procesos o medida de RAM y VRAM. El sondeo de «En curso» y el del
  backend van por separado y sin solaparse, así que un backend lento ya no congela «En curso».

## [0.32.0] - 2026-09-23

### Added
- **`local_summarize(focus=...)`**: parámetro opcional para decir qué interesa del documento
  (p. ej. `"cifras de configuración"`); el resumen lo prioriza y conserva literales sus datos. Se
  sanea a una línea de 200 caracteres y va delimitado en el prompt; el log guarda `focus: true`,
  nunca el texto. En las mediciones, Claude lo usó por su cuenta en todas las corridas.
- **Resumen por secciones, experimental y apagado por defecto**
  (`LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO=1`): con un Markdown que va al modelo largo, el resumen
  sigue la estructura (una línea `## <título>` por sección, con introducción y subsecciones) y el
  servidor completa las que el modelo se salte. Nombra el 100 % de los títulos en los documentos
  de prueba, pero no redujo las relecturas de Claude en la medición con `claude -p` (releía para
  comprobar datos), así que se deja apagado. Con él encendido, el log guarda `secciones: N`.

### Fixed
- **Un trozo cortado por `max_tokens` en map-reduce se aceptaba en silencio.** `local_summarize`,
  `local_lint_summary` y `local_commit_msg` registraban `finish_reason: stop` aunque un resumen
  parcial se hubiera cortado y perdido material. Ahora el resultado lo avisa y el evento lleva
  `finish_reason: length` y `truncated_out: true`. En `local_commit_msg` el aviso queda dentro del
  texto devuelto. **Corte de serie en el log crudo** (el panel no lee esos campos).
- **El aviso de delegar saltaba con mensajes que no escribió el usuario.** Claude Code dispara
  `UserPromptSubmit` también con el informe de un subagente, el aviso de fin de una tarea en segundo
  plano y los mensajes entre sesiones; como suelen decir «summary», recibían el aviso y contaban como
  un prompt más. El payload no trae campo de origen, así que el hook los reconoce por cómo empieza el
  texto (`<task-notification>`, `<agent-message`, `<cross-session-message`, `<system-reminder>`) y
  no avisa ni los registra. **Discontinuidad en el panel:** la telemetría anterior incluye esos
  eventos sin marca, así que el total de prompts y su tasa de aviso bajan a partir de esta versión.
- **El bloqueo del hook de Shell ofrecía una ruta que el servidor no encontraba.** Con
  `cat docs/x.md` el aviso decía `path="docs/x.md"`, y el daemon, que corre en otro directorio,
  resolvía esa ruta contra el suyo. Además, la nota del bloqueo se anotaba con la relativa, así que
  nunca casaba con la delegación y el bloqueo no contaba como aceptado. Ahora el hook resuelve la
  ruta con el `cwd` de la sesión y ofrece y anota la absoluta. **Discontinuidad en la medición:**
  `scripts/medir_adopcion.py` suma Read y Shell en la tasa de aceptación; a partir de esta versión
  los bloqueos de Shell empiezan a poder contar como aceptados, así que la tasa puede subir sin que
  cambie la conducta. Compárala por tramos de versión de hook.

### Changed
- **El hook de prompt registra la sesión, la versión del script y el estado del bloqueo** en cada
  evento, como ya hacían los de lectura. Sin la sesión no se podía atribuir un evento a su corrida.

## [0.31.4] - 2026-09-22

### Fixed
- **Una `~/.codex/config.toml` reescrita por otro programa rompía Codex al reinstalar.** El plugin
  de JetBrains, al añadir su servidor, indenta el fichero entero y se come los comentarios, marcador
  de cierre incluido. La búsqueda de `[mcp_servers.local-delegate]` exigía la cabecera al principio
  de la línea: `doctor` daba la entrada por ausente con Codex funcionando, e `install`/`update`
  añadían una segunda tabla con el mismo nombre —TOML inválido, y Codex sin cargar ningún MCP—.
  Ahora se acepta la sangría. Y la entrada ya no se quita emparejando marcadores: un `begin`
  huérfano se habría emparejado con el `end` del bloque nuevo y la siguiente reinstalación habría
  borrado todo lo de en medio. Se quita la tabla por su nombre y las líneas de marcador sueltas.
  `doctor` da `[ OK ]` con el marcador de apertura, y dice cuándo falta el de cierre.

## [0.31.3] - 2026-09-22

### Fixed
- **`doctor` daba 401 falso con el token de Claude Desktop cuando el `Bearer` va dentro de la
  variable.** Con `--header "Authorization:${AUTH_HEADER}"` y `env.AUTH_HEADER = "Bearer xxx"` —la
  forma que recomienda `mcp-remote`—, el chequeo quitaba el prefijo `Bearer ` antes de expandir la
  variable, probaba `Bearer Bearer xxx` contra el daemon y culpaba a un token que era bueno. Ahora lo
  quita también después de expandir.

## [0.31.2] - 2026-09-22

### Fixed
- **`update` no reponía los hooks de una versión anterior.** El chequeo `scaffold.hook_files` solo
  miraba que los scripts existieran con su nombre, así que unos hooks viejos daban `[ OK ]`, y la
  reparación solo actuaba si faltaba la carpeta entera. Actualizar el paquete no toca
  `~/.claude/hooks/`, de modo que `uv tool install … && local-delegate update` dejaba corriendo los
  hooks del último `install`: la Mac pasó una semana en la 0.31.1 con los hooks de la 0.27, sin la
  telemetría de F1 ni el bloqueo. Ahora el chequeo compara cada script con el del paquete, byte a
  byte, y avisa también si falta uno que no se registra (`hook_common.py`); `update` los repone en
  los dos casos.
- **Al reponer los hooks, `update` quitaba el de lectura.** Reescribía su registro en
  `settings.json` sin la bandera del hook de lectura, y `merge_hook_settings` retira antes todas
  nuestras entradas. Hasta ahora solo pasaba si faltaba la carpeta de hooks; con el arreglo anterior
  habría pasado en cada actualización. Ahora `update` deja el de lectura como estaba.

## [0.31.1] - 2026-09-22

### Security
- **Suelo `anyio>=4.14.2,<5`.** `anyio` es transitiva (llega a través de `mcp`, `httpx2` y `starlette`), y
  por debajo de 4.14.2 arrastra tres avisos: GHSA-82r6-8w77-94w6 (**crítico**: la codificación IDNA
  2003 del nombre de host en `TLSStream` permite suplantar un certificado TLS), GHSA-3w57-8xmc-8v26
  (alto: `run_process` ignora `extra_groups`) y GHSA-5p39-cfhj-2xmp (medio: los procesos del pool se
  bloquean si nadie vacía su stderr). Ninguno está en código nuestro, pero bajaban la nota del
  paquete. Subir el lock no bastaba, porque el wheel publica rangos y no el lock: el suelo tiene que
  viajar en `pyproject.toml`.

### Changed
- Dependencias al día en `uv.lock` (se absorben los PRs #206–#210 de Dependabot): `anyio` 4.14.2,
  `httpx2` y `httpcore2` 2.13.0, `uvicorn` 0.53.0, `platformdirs` 4.11.10, y en desarrollo `ruff`
  0.16.8 y `playwright` 1.63.0.

## [0.31.0] - 2026-09-16

### Added
- **`doctor` vigila la entrada de Claude Desktop** (check `service.desktop_auth`). Claude Desktop no
  está en el registro de clientes: su entrada `local-delegate` se pone a mano, va por `mcp-remote` y
  lleva el token del puerto escrito literal. Al rotar ese token, `install` arreglaba los otros tres
  clientes y este se quedaba en `401` sin que nada lo dijera. Ahora `doctor` lee
  `claude_desktop_config.json`, saca el token del `--header` y **lo prueba contra el daemon**, porque
  un token viejo tiene la misma forma que uno bueno. Solo lee: no escribe el fichero ni imprime el
  token. Sin Claude Desktop, sin entrada nuestra, por stdio o apuntando a otra máquina, sale
  `[ -- ]` y no cuenta como aviso. Que `install` escriba esa entrada queda para más adelante.

## [0.30.0] - 2026-09-15

### Removed
- **El rol `fast` se retira (breaking).** No tenía carga real: sobre 164 registros del log de uso
  —que cubre también las llamadas de otras máquinas que delegan en este backend— solo **5** eran de
  su modelo, y **3 de esos 5 venían de un test de concurrencia**; los otros 2 fueron `local_delegate`
  con `model` explícito, ambos de hace casi dos meses. Ninguna tool lo enrutaba: solo aparecía en la
  lista de `local_status`, en la fila del panel y en una cadena de respaldo inalcanzable. Se va de
  `ALLOWED_MODELS`, del catálogo de roles, de los topes por rol, de las cadenas y del panel.

  **Qué notas si lo usabas.** Una llamada con `model="qwen35-2b"` (o el que tuvieras en
  `LOCAL_DELEGATE_MODEL_FAST`) ahora responde `[local-delegate error] modelo inválido …` con la
  lista de válidos, **sin gastar backend**; si tu cliente admite `elicitation`, se te pregunta antes
  cuál usar. Los roles vigentes son `mechanical`, `long`, `code` y `vision`.

### Added
- **`doctor` avisa de las variables del rol retirado.** `LOCAL_DELEGATE_MODEL_FAST`,
  `LOCAL_DELEGATE_MAX_CHARS_FAST` y `LOCAL_DELEGATE_FALLBACK_FAST` dejan de tener efecto, y una
  variable que deja de hacer algo en silencio es justo el fallo mudo que este proyecto persigue: el
  check `config.rol_retirado` las nombra una por una y dice qué quitar. No se rompe el arranque a
  propósito — eso castigaría a quien actualiza con la variable puesta, que no hizo nada malo.

## [0.29.0] - 2026-09-15

### Fixed
- **Reinstalar ya no borra la cabecera del token.** `install --mcp-mode http` sin
  `--web-token-env` reescribía la entrada MCP sin `Authorization` aunque la de antes la llevara, y
  contra un daemon con token el cliente pasaba a `401` al instante (Claude Code: «Dynamic Client
  Registration rejected»). Ahora, si no pasas ningún flag, se conserva tal cual la cabecera que ya
  tuviera cada cliente —Claude Code, Codex y opencode—, también si referencia otra variable, y el
  plan lo dice («conserva la cabecera de autorización que ya tenía»). Para quitarla a propósito
  existe `--no-web-token-env`; los dos flags juntos se rechazan. Un token escrito a pelo se
  conserva en disco, pero `--dry-run` no lo imprime.

## [0.28.0] - 2026-09-15

### Added
- **El bloqueo de lectura se apaga al momento con un fichero.** Si existe
  `~/.claude/local-delegate-bloqueo-apagado`, el hook no bloquea aunque `LD_HOOK_READ_BLOQUEAR`
  diga 1, y lo comprueba en cada lectura: no hace falta cerrar la sesión. La variable sola no
  servía de freno, porque una sesión abierta sigue con el entorno con el que arrancó. Cada evento
  de la telemetría anota el estado (`bloqueo`). Ruta configurable con `LD_HOOK_READ_INTERRUPTOR`.

- **El bloqueo no manda a un modelo parado.** Si el modelo que haría el resumen está en
  enfriamiento, la lectura pasa y el evento lo dice (`motivo: modelo_enfriado`).

- **Las lecturas por otros MCP se cuentan.** `--enable-read-hook` registra también el hook para las
  tools de lectura de otros servidores MCP (`mcp__*__read_*`, `mcp__*__get_file_contents`). Nunca
  las bloquea: solo deja el evento (`camino: mcp`), para que la medición tenga el denominador
  completo. Reinstala con `install --enable-read-hook` para que se registre.

- **Registro de episodios de enfriamiento y `scripts/medir_enfriamiento.py`.** Cada vez que un
  modelo entra en enfriamiento, vuelve a entrar o se recupera, se añade una línea a
  `enfriamiento-eventos.jsonl`, junto al log de uso: modelo, hora, clase del fallo, espera y
  reentradas; nunca prompts ni rutas. El script lo cruza con el log de uso y dice si los números
  del enfriamiento (3 fallos, 120 s, tope 900 s) deben cambiar, quedarse o si aún no hay datos.
- **Cadenas de respaldo por rol, visibles antes de que el salto exista.** Cada rol tiene una lista
  ordenada de modelos a los que saltar cuando el suyo falla, declarada **por rol** y resuelta con la
  configuración vigente: código → residente → largo, largo → residente → código, mecánico → largo,
  visión sin respaldo. El residente es el modelo del grupo `persistent` de llama-swap, que ya está en
  memoria; si esa configuración no se puede leer, el del rol mecánico. Se sobrescriben con
  `LOCAL_DELEGATE_FALLBACK_<ROL>` (roles o ids separados por comas; `none` desactiva, porque en
  Windows una variable vacía no existe). `local_status` muestra cómo quedan, y `local-delegate
  doctor` suma una comprobación que avisa si una cadena nombra algo que no está en el catálogo.

- **El salto: cuando el modelo de un rol falla por su culpa, responde el siguiente de su cadena.**
  Solo saltan los fallos del modelo (un 5xx, una respuesta rota); un 4xx, un backend caído, un
  timeout de lectura o un razonamiento que agotó `max_tokens` devuelven el error de siempre. Un
  modelo que no se pudo cargar (falta de memoria) salta **solo al residente**, que ya está en
  memoria, y sin segundo salto. Como mucho dos saltos por llamada (`LOCAL_DELEGATE_FALLBACK_MAX_HOPS`),
  dentro de la misma plaza de concurrencia, y un candidato cuyo tope de entrada no admite la
  petición se salta sin llamarlo: en un resumen por partes de un documento largo, el respaldo
  nunca entra, porque ningún otro rol admite trozos de ese tamaño. La respuesta avisa de qué modelo
  respondió en lugar de cuál y por qué, **siempre fuera del contenido**: en los metadatos de
  `local_extract` y en el recibo de `local_boilerplate`, nunca en el fichero. En un documento por
  trozos, el modelo cambia como mucho una vez. `local_delegate` con `model` no salta nunca.
  `LOCAL_DELEGATE_FALLBACK=0` lo apaga.

- **El salto se ve: en el log, en el panel y en `local_status`.** Cada evento con salto guarda qué
  modelo se pidió (`model_requested`), por qué respondió otro (`fallback_reason`, `fallback_class`)
  y, si falló, la clase del fallo (`error_class`), así que un razonamiento que agotó `max_tokens`
  queda como causa de configuración y no como un error más. `model` sigue siendo el que respondió
  y `chunks` cuenta también las llamadas del respaldo, de modo que el histórico se lee igual. El
  panel marca las filas con salto, cuenta cuántas operaciones lo tuvieron y sus causas, y atribuye
  tokens al modelo que respondió. `local_status` lista los modelos enfriados, con lo que les queda y
  cuántas veces seguidas han vuelto a entrar.

- **Enfriamiento por modelo, compartido entre procesos.** Un modelo que falla tres veces seguidas
  por su culpa deja de recibir peticiones durante 120 s; al vencer, un éxito lo deja limpio y un
  solo fallo lo vuelve a enfriar con la espera doblada, hasta 900 s. El estado lo comparten el daemon
  y los procesos stdio (`enfriamiento.json`, junto al log de uso) y sobrevive a un reinicio; si no se
  puede leer, se sigue sin enfriamiento. Configurable con `LOCAL_DELEGATE_COOLDOWN`, `_FAILURES`, `_S`
  y `_MAX_S`. Un modelo enfriado no recibe peticiones: se va directo a su cadena, y si no queda
  candidato la tool falla al momento diciendo hasta cuándo, sin esperar ningún timeout. Un `model`
  explícito se envía igual. Un éxito sin fallos previos no escribe el fichero.

- **`LLAMASWAP_CONFIG`, `LLAMASWAP_EXE`, `LLAMASWAP_LISTEN` y `LLAMASWAP_WATCH_CONFIG` pasan por el
  inventario de variables.** Tres módulos las leían del entorno por su cuenta, y por ahí la suite
  heredaba la configuración de la máquina que la corría.

- **`local-delegate benchmark` mide la memoria del proceso, y no la del sistema**
  (`--probe-process`, `--gpu-luid`, solo Windows). El canary de julio descartó un modelo midiendo
  la RAM de toda la máquina, que daba 27-29 GiB con el modelo entero en GPU. La sonda lee por
  proceso la RAM privada **y** el working set —los dos siempre, porque con los pesos mapeados lo
  mapeado no cuenta como privado y los expertos de un MoE desaparecerían de la cuenta— y la VRAM
  dedicada y compartida del adaptador correcto. Sin dependencias nuevas: `ctypes` y `typeperf`.

  Cada supuesto se comprobó ejecutándolo antes de escribir el código, y tres salieron distintos
  de lo previsto: la instancia de GPU va por adaptador y hay que filtrarla por LUID o se suma la
  VRAM de la gráfica integrada; `typeperf` no se cierra cuando el proceso muere, sino que emite
  `-1` cada segundo; y un lanzador intermedio tiene otro PID que el proceso medido, así que el
  proceso se busca por nombre. Una corrida sin muestras, con dos `llama-server` vivos o con cambio
  de proceso a mitad lleva `annul` en el JSONL y se repite; no se publica vacía.

  La RAM que se publica es **`host_private_bytes_peak`**: el pico de privada menos VRAM dedicada,
  restado muestra a muestra. Medido en esta máquina, en Windows la RAM privada **incluye la VRAM
  reservada**, así que al pasar expertos de un MoE a RAM la privada casi no se mueve (lo que sale de
  la VRAM compensa lo que entra); solo la diferencia los sigue, y solo con `--load-mode none`.

- **La regla puede rechazar una lectura, y no solo sugerirla.** Cuatro mediciones seguidas dieron
  adopción cero —la última ya con el aviso acertando el tipo de fichero, `.md` 49 y `.txt` 15 de
  85 avisos—, así que el problema dejó de ser la puntería: sugerir no cambia la conducta. El hook
  de lectura puede ahora bloquear con `permissionDecision: deny`, nombrando la tool que sirve, el
  `path` para llamarla y la salida de emergencia (leer por franjas con `offset`/`limit`, que nunca
  se bloquean).

  **Nace apagado** (`LD_HOOK_READ_BLOQUEAR=0`) y se enciende cuando esté escrito el criterio de la
  quinta medición, incluido el resultado que lo retira. Para apagarlo **sin reiniciar la sesión**
  está el fichero interruptor (ver arriba): la variable sola no basta, porque está medido que una
  sesión abierta hereda el entorno del lanzador y un freno que exige reiniciar no frena nada.

  El caso es estrecho a propósito. Solo `.md` y `.txt` leídos enteros y por encima del umbral:
  `.json`, `.csv`, `.log` y `.yaml` **se avisan pero no se bloquean**, porque ahí se busca un valor
  exacto —un `package.json`, la línea del error— y un resumen no sustituye a la lectura. De `.csv`
  y `.log` no hubo **ni un aviso** en el periodo medido, así que bloquearlos habría sido inventar
  el caso.

- **Un hook nuevo para la otra mitad de la superficie de lectura** (`suggest_delegate_shell.py`,
  matcher `Bash|PowerShell`). Cerrar la tool `Read` y dejar `cat informe.md` abierto no cambia la
  conducta: la muda de sitio, y entonces la adopción medida sube sin que se ahorre un token. Se
  registra **todo** comando, se bloquee o no, porque sin denominador no se sabe cuánta lectura se
  va por ahí.

  Reconoce solo formas simples e inequívocas —`cat`, `type`, `more`, `Get-Content`, `gc`,
  `head`— sobre una única ruta. Con una tubería, una redirección, dos comandos
  encadenados, una sustitución o un flag que ya acota, **no bloquea**: un comando mal parseado que
  se rechaza no es un consejo malo, es impedir algo que el usuario pidió.

- **El bloqueo se cae solo cuando no hay a dónde delegar.** Si el backend local no responde, la
  lectura pasa. El dato no sale de las delegaciones anteriores —sería un círculo cerrado: sin
  delegaciones no hay marca fresca, sin marca fresca no se bloquea, y sin bloqueo no hay
  delegaciones—, sino de un sondeo propio cacheado un minuto, con 300 ms de plazo. Marca ausente,
  vieja, corrupta o ilegible significan **no bloquear**.

- **«Ofrecido» y «aceptado» ya son dos números comparables.** Cada aviso y cada bloqueo llevan un
  identificador, la sesión que lo provocó y la **huella del script que corrió** —un sha256 del
  fichero, no una constante que alguien tenga que acordarse de subir—. El hook deja una nota con
  ese identificador y una huella de la ruta, y la tool que recibe ese mismo `path` se queda con él
  en su evento (`bloqueo_id`). El identificador no viaja por el agente a propósito: pedirle que lo
  pase sería depender de que obedezca, que es justo lo que se quiere medir.

- **`scripts/medir_adopcion.py`**, que responde por fin «de los avisos dados, cuantos acabaron
  en delegacion». Las cuatro mediciones anteriores ataron los dos logs a mano y esa pregunta se
  quedo sin respuesta. Da el denominador por motivo y por camino, la tasa de aceptacion, y
  cuantas delegaciones fueron espontaneas —esas no se las puede apuntar la regla—. Avisa si la
  ventana mezcla dos versiones de script, porque una sesion abierta hereda el entorno del
  lanzador y entonces la muestra junta dos politicas sin decirlo.

- **Los eventos de lectura llevan la huella de la ruta** (nunca la ruta). Sin ella no se podia
  agrupar por fichero, y esa es justo la pregunta pendiente de la guarda de «lectura acotada»:
  de las 252 lecturas por franjas registradas, cuantas eran de un fichero que acabo leyendose
  entero de todas formas.

- **La wiki tiene por fin una página de catálogo de tools** (`docs/wiki/Tools.md`). Hasta ahora las
  once tools `local_*` solo estaban en la tabla resumen del README y en la skill: la wiki no las
  nombraba en ningún sitio, así que `local_boilerplate` no aparecía en toda la documentación
  extendida. La página lleva, por tool, la firma exacta, qué devuelve, qué modelo la atiende y qué
  pasa cuando la entrada no cabe, más la letra pequeña que solo estaba en el código:

  - que **map-reduce y troceado no son lo mismo** —el primero reduce (`local_summarize`,
    `local_lint_summary`, `local_commit_msg`) y el segundo transforma trozo a trozo
    (`local_delegate`, `local_translate`), porque fundir una traducción perdería contenido—;
  - que `local_extract` **trunca** y lo dice dentro del propio objeto, con la clave reservada
    `_local_delegate`;
  - que `local_status` no llama al backend de chat, así que **no** prueba que la credencial sirva;
  - y que un diff que no cabe da un mensaje de commit que solo describe el principio del cambio.

  El catálogo sale de `server.mcp.list_tools()`, o sea de lo que el cliente MCP ve de verdad. Tres
  tests nuevos en `tests/test_wiki.py` lo mantienen así: uno compara las secciones con el servidor
  en los dos sentidos, otro la tabla índice, y otro el número escrito con letra. Añadir una tool
  sin documentarla pone el CI en rojo en el mismo PR que la introduce.

### Changed
- **BREAKING: los modelos por defecto de largo, código y visión son los que ganaron la medición.**
  `LOCAL_DELEGATE_MODEL_LONG` pasa de `llama31-8b` a `gemma4-26b-a4b`, `LOCAL_DELEGATE_MODEL_CODE`
  de `qwen25-coder-14b` a `qwen36-35b-a3b` y `LOCAL_DELEGATE_MODEL_VISION` de `qwen3-vl-8b` a
  `gemma4-12b`. Se decidió con un corpus sacado de delegaciones reales y comparación por pares a
  ciegas: 15 a 0 en largo y en código. El mecánico (`gemma3-4b`) y el rápido (`qwen35-2b`) no
  cambian. **Si tu llama-swap tiene los nombres viejos, las tools de esos roles fallarán al
  actualizar.** Dos salidas: renombrar (o cargar) los modelos en tu `config.yaml`, o fijar los
  nombres viejos con `LOCAL_DELEGATE_MODEL_LONG`, `_CODE` y `_VISION` en el entorno del cliente o
  del daemon. La configuración de referencia para 16 GB de VRAM está en la wiki (Configuration).

- **La clasificación de fallos reconoce las cargas fallidas de verdad, y sabe si el modelo se estaba
  montando.** Dos piezas, las dos sacadas de respuestas **capturadas** de llama-swap v255 y
  llama-server b10909, no escritas a mano (`tests/fixtures/backend/`):

  - Un modelo que no se puede montar —un OOM con la política «Prefer No Sysmem Fallback», o un
    modelo que no existe— da en llama-swap el mismo `500` con `upstream command exited prematurely`.
    Antes se leía como fallo del modelo; ahora es de capacidad o carga, que no enfría ni debe saltar a
    otro modelo grande.
  - Un `ReadTimeout` se clasifica con el estado que tenía el modelo **al vencer el plazo**: un
    temporizador por intento consulta `/running` justo antes de que venza y la clasificación usa esa
    muestra. Consultar después vería el estado de después, y una carga que termina en ese hueco se
    contaría contra un modelo que solo tardaba en montarse. En el camino feliz el temporizador se
    cancela sin consultar nada. Sin llama-swap (Ollama, LM Studio) no hay señal y el timeout se trata
    como carga.

- **Versiones recomendadas del backend: llama.cpp b10909 y llama-swap v255** (antes b9925 y
  v238). Son las de la medición del catálogo de modelos, y la producción del autor ya corre sobre
  ellas con el catálogo de siempre: los cinco modelos cargan y responden por el daemon, el residente
  sigue cargado al entrar otro modelo y `apiKeys` responde 200 con la clave y 401 sin ella. Dos cosas
  que conviene saber al actualizar: b10909 trae `--fit on`, que recorta capas en silencio para que
  el modelo quepa (fija `--fit off -ngl 99` si prefieres un OOM claro), y v255 **no arranca** si
  falta la variable que referencia `apiKeys`. `doctor` compara contra estos valores.

- **La clasificación de fallos sale de `server.py` a un módulo puro** (`fallos.py`): recibe el
  resultado o la excepción y devuelve la clase, sin red, sin estado y sin decidir reintentos. Es la
  primera de las tres capas que el respaldo entre modelos necesita, y las siete clases de la tabla
  ya existen aunque algunas todavía no tengan quien las consuma.

  Lo desconocido va a `sin_clasificar`, **nunca** a «del modelo»: esa es la única clase que
  disparará el respaldo, así que leer mal una variante nueva provocaría saltos de modelo y
  expulsiones de VRAM por un fallo que quizá era de la petición.

- **El hook de lectura empieza a avisar a los 8 KB y no a los 32, porque el aviso no se ignoraba:
  no llegaba.** La pregunta era por qué el asistente no delega cuando toca, y la respuesta que
  parecía obvia —se salta la sugerencia— resultó falsa al medirla: el hook `PreToolUse/Read` está
  encendido, pero con el umbral en 32 KB **se callaba** ante los ficheros que se estaban leyendo
  (`9,5 KB` y `14,2 KB`). Los avisos que sí aparecían eran del hook de `UserPromptSubmit`, que
  dispara por el texto del prompt y no sabe qué fichero viene.

  El número nuevo sale de la telemetría, no de una estimación: sobre las **96 lecturas** registradas
  desde que el log guarda la extensión, el hook callaba por tamaño **24 veces y las 24 eran `.md`,
  `.json` o `.txt`** —ni una de código—, con **17 entre 8 y 16 KB**. Con 8 KB, **20 de esas 24**
  pasan a avisar. La banda `strong` se queda en 100 KB **a propósito**: se cambia una sola cosa,
  para que la próxima medición sepa a qué atribuir la diferencia.

  **Lo que este cambio NO hace, y por qué:** no bloquea la lectura. Que el asistente obedezca el
  aviso *cuando llega* sigue sin estar medido —en los casos observados no llegó—, así que construir
  el bloqueo ahora sería pagar su coste sin saber si hace falta. El criterio de decisión está
  escrito **antes** de ver el resultado en `.sdd/changes/read-obliga-a-delegar/research.md`.

- **El umbral vivía en cuatro sitios y nada los ataba** (`config.py`, el literal del hook, su
  docstring y la tabla de la recipe). El hook no puede importar `config` —es stdlib pura porque se
  copia al HOME—, así que la duplicación no se elimina: se ata.
  `test_el_umbral_del_hook_de_lectura_no_tiene_dos_valores` compara los tres valores configurables
  y falla si alguno se separa, para que nadie configure un número creyendo otro.

- **BREAKING — `local-delegate benchmark` corre el corpus v2 de tareas reales y deja de aceptar el
  de julio.** `--cases` apunta ahora a `benchmarks/catalogo-2026-09/cases.json` (`schema_version:
  2`); un corpus v1 falla al cargar. El de julio (`benchmarks/moe/cases.json`) se conserva como
  archivo: ningún requisito pide repetir aquella prueba y mantener dos esquemas vivos era
  superficie sin uso. Cada caso manda **el prompt real de su tool**, capturado de producción, con
  la fuente congelada y verificada por hash, en vez de un relleno repetido hasta un tamaño.

  El puntuador cambia en las cinco cosas que hundieron el canary de julio:

  - **Normaliza antes de comparar** (NFKD, sin marcas combinantes y `casefold`): un resumen en
    español correcto perdía la mitad de la cobertura por escribir «cómputo» con tilde.
  - **Un término prohibido pone la calidad a 0** aunque acierte lo demás, y el registro dice qué
    componente la hundió (`zero_by`).
  - **Una respuesta truncada no cuenta como mala**: se marca `truncado` y se repite una vez con el
    doble de `max_tokens`. Las dos corridas quedan en el JSONL.
  - **Gastar el presupuesto pensando sin contestar es `configuracion`**, no mala calidad.
  - **Un prompt que no cabe en el contexto es `rechazo_por_contexto`**, una clase propia: en julio
    se contaron como fallos del modelo.

  Y además: los casos de imagen mandan `image_url` (el rol de visión no se podía medir),
  `--reasoning-effort off` apaga el razonamiento y el valor del caso manda sobre el del modelo,
  `--role` e `--input-control` seleccionan casos, y `thermal_state` marca fría solo la primera
  petición tras un cambio de proceso de `llama-server` —antes, la primera de cada caso—, o nada si
  no hay sonda. `--load-mode` se anota en `variant` junto a `--context-size`: con los pesos
  mapeados el contador de memoria privada no los ve, así que dos corridas con modos distintos no
  son comparables.

- **`local-delegate benchmark` repite de verdad la corrida anulada, puntúa el truncado que no
  termina y ejecuta el código generado.** Tres cosas que salieron del primer piloto contra la
  máquina real, y las tres escondían un resultado:

  - **La corrida anulada por la sonda se repite**, con los mismos `max_tokens` y hasta dos veces.
    Esta misma entrada decía ya que «se repite», y el código no lo hacía: la primera corrida de
    cada modelo, la que carga el proceso, quedaba descartada y el caso se medía con dos corridas
    en vez de tres. Cada intento lleva ahora `retry_reason` (`anulada` o `truncado`).
  - **Un truncado que vuelve a cortarse con el doble de `max_tokens` puntúa 0**
    (`zero_by: truncado_repetido`). Antes salía «sin puntuación» y caía del agregado, así que un
    modelo atrapado en un bucle —medido: la misma línea repetida decenas de veces— no pagaba nada
    por el peor fallo posible.
  - **Los casos con `execution_checks` ejecutan el código generado** y puntúan la proporción de
    comprobaciones que pasa. Dos funciones rotas sacaban 1,0 porque nombraban los términos
    esperados. El código pasa por el mismo quitado de vallas que `local_boilerplate` y corre en
    otro proceso con `python -I`, carpeta temporal, entorno vacío, sin stdin y 10 s de tope; no es
    un sandbox del sistema.

  `scripts/analizar_benchmark.py` juzga cada corrida por su **último** intento, y un rol cuyos
  casos quedaron todos en techo en el piloto ya no es indecidible: con la misma calidad se queda el
  modelo más rápido.

- **`local-delegate benchmark` mide con la temperatura de producción, 5 corridas por defecto y una
  semilla por corrida; y el texto abierto ya no lo juzga la cobertura de términos.** Salió de tres
  pilotos más contra la máquina real:

  - **Temperatura de producción y `seed + run - 1`.** El runner forzaba temperatura 0 y, con
    `-np 1`, las tres corridas salían idénticas byte a byte: la banda de ruido no medía nada. Cada
    petición lleva ahora la temperatura que el corpus capturó de la tool, y el registro guarda
    `temperature` y la semilla de la corrida. **`--runs` pasa de 3 a 5**: con ruido real, una corrida
    mala movía la mediana de tres.
  - **La sonda relanza `typeperf` aunque el PID no cambie** si la cabecera llegó sin la instancia
    del proceso: pasa cuando `typeperf` arranca antes de que `llama-server` cree su contexto CUDA,
    y un bloque entero de corridas se anulaba con `zero_vram_samples`.
  - **Conteos de lint contra la fuente** (`expected_counts`, `counts_ratio`): un modelo se inventaba
    «10 archivos» donde había 5 y la cobertura le daba 1,0.
  - **Formato de la tool** (`format_ok`, `format_words`, `format_list_lines`): límite de palabras y
    prosa, sacados del prompt. Se guardan pero no entran en la calidad.

  `scripts/analizar_benchmark.py` compara cada caso contra **su propia** banda de ruido (y el
  agregado contra la media de las de sus casos): la del rol la fijaba el caso más inestable y vetaba
  a todos. Y **cada caso tiene su juez**: una hoja por pares a ciegas (`scripts/hoja_pares.py`) mostró
  que la cobertura de términos coincidía con el juicio humano en 6 de 13 pares, así que los seis
  casos de texto abierto (`automatic_scoring: false`) los decide la comparación por pares, con una
  prueba de signos en `decidir --pares`; las métricas objetivas (ejecución, JSON, cifras) siguen
  decidiendo donde las hay.

### Removed
- **Retirado el `retry_exhausted` del final de `_post_chat`**, que no se alcanzaba nunca. No se
  dedujo leyendo: se enumeraron las **16 formas** de terminar el `try` y se ejecutaron todas, y
  ninguna llegaba hasta ahí. Con control positivo, además —quitando la guarda del número de intento,
  dos de esos caminos sí la alcanzaban—, porque un no-resultado no es evidencia si no se comprueba
  que el experimento podía encontrar algo. Lo que esa línea prometía lo garantiza ahora
  `tests/test_post_chat_caminos.py`, que enumera los mismos 16 caminos y **sí se ejecuta**.

- **Retiradas `LD_HOOK_OUTPUT_STATS`, `LD_HOOK_OUTPUT_UMBRAL_KB`, `LD_HOOK_OUTPUT_MIN_MUESTRAS` y
  `LD_HOOK_OUTPUT_PROPORCION`.** Se quedaron **sin un solo consumidor** cuando la 0.27.0 retiró
  `output_policy.py` y `output_stats.py`, y su comentario seguía explicando por qué las leía un
  hook que ya no existe. Comprobado por búsqueda antes de tocarlas, no a ojo.

### Fixed
- **`content: null` reventaba la tool entera.** `choice["message"]["content"].strip()` lanzaba
  `AttributeError`, y ese tipo no estaba en el `except` que lo rodeaba: la excepción se escapaba de
  `_post_chat`. Ahora es un fallo clasificado con mensaje legible. Y si el motivo de parada fue
  `length` con razonamiento no vacío, el error lo dice en claro —el modelo gastó `max_tokens`
  pensando—, que es configuración y no avería: taparlo haría que nadie lo arreglara.

- **`ConnectTimeout` no ofrecía arrancar el backend.** Caía en el `except HTTPError` genérico y se
  clasificaba como `http_error`, porque **no es subclase de `ConnectError`**: son ramas hermanas de
  `TransportError`. Resultado: un backend apagado que agotaba el plazo de conexión no disparaba el
  autoarranque, que era exactamente lo que lo habría arreglado.

- **`ReadTimeout` se confundía con un backend caído.** Ahí el backend **sí** aceptó la conexión, así
  que lo más probable es que llama-swap esté montando el modelo: arrancar otro no arregla nada. Pasa
  a tener clase propia y mensaje propio.

- **`doctor` leía como `b0` las versiones nuevas de llama.cpp.** Desde que llama.cpp numera en
  semver, `--version` imprime `version: 0.4.0-dev (build 10909, commit ...)`, y la expresión que
  buscaba el primer número tras `version:` se quedaba con el `0` **sin avisar**: el doctor daba por
  desactualizado un build más nuevo que el recomendado. Ahora lee primero `build N` y solo acepta el
  formato viejo (`version: 9925 (...)`) con el paréntesis detrás, así que un semver sin número de
  build da «salida inesperada» en vez de una versión inventada. Salió al migrar esta máquina a b10909.

- **Un razonamiento que agotaba `max_tokens` llegaba como respuesta vacía y correcta.** El error
  que lo explica («súbelo, o desactiva el razonamiento») solo saltaba con `content: null`, y
  llama-server b10909 no lo devuelve así: capturado contra el backend real, llega `content: ""` con
  `finish_reason: length` y el razonamiento lleno. Ahora un contenido vacío con esas dos señales es
  un fallo de configuración con su mensaje; cualquier otro `""` se sigue tratando como antes.

- **Dos roles sobre el mismo modelo se rebajaban el tope de entrada el uno al otro.** El tope se
  guardaba por nombre de modelo, y el último rol del literal pisaba al resto sin avisar: con
  `LOCAL_DELEGATE_MODEL_CODE` igual al modelo largo, un resumen de 30 000 caracteres se hacía en tres
  llamadas en vez de una y `local_translate` recortaba el texto a 20 000. Ahora el tope es **del
  rol**, y cada tool usa el de su rol. Las variables `LOCAL_DELEGATE_MAX_CHARS_*` no cambian.

- **El check `hooks copiados` contaba `__pycache__` como si fuera un script.** Decía «4 script(s)»
  donde había 3, porque contaba las entradas del directorio y Python deja ahí su caché en cuanto
  los hooks se ejecutan una vez. No es cosmético: **ese número es justo el que se mira para
  confirmar que un script retirado desapareció** —así se verificó la retirada de `output_policy.py`
  y compañía en la 0.27.0—, así que un directorio de más hacía que el check afirmara lo contrario
  de lo que había pasado.

  Se cuentan los `.py`. Medido antes de tocar nada sobre los **tres** probes que listan un
  directorio: `scaffold.hook_orphans` y `scaffold.skill` no tenían el defecto —usan la lista para
  saber si el directorio existe, no para contar—, así que el arreglo es de un solo sitio y no de
  tres. Dos tests nuevos, uno de ellos el control que impide que el otro pase en vacío.

- **La wiki llevaba cuatro versiones sin actualizarse, y ahora hay quien lo note.** `docs/wiki/`
  no se tocaba desde la 0.23.0: la tabla de comprobaciones de `doctor` tenía **diecisiete** filas
  con dieciocho checks en el registro —faltaba `service.daemon_auth`, el «token del puerto del
  daemon» que nació en la 0.26.0— y el texto seguía prometiendo «las dieciséis piezas». La fila de
  la skill también describía solo la de Claude Code, cuando desde la 0.19.0 se escribe también en
  opencode.

  Lo que lo dejó pasar es que `checks.py` **sí** tenía guardián (sus frases de tamaño estaban al
  día) y la wiki no. Ahora `tests/test_wiki.py` compara la tabla contra `checks.CHECKS` fila por
  fila y comprueba el número escrito con letra: añadir un check sin documentarlo pone el CI en
  rojo en el mismo PR que lo introduce.

- **Una justificación medida también caduca, y esta caducó.** El código, la wiki y el docstring de
  su test decían que una clave de primer nivel desconocida hace que opencode **no arranque**
  (`ConfigInvalidError`). Medido el 2026-09-08 con los dos binarios el mismo día: `1.18.11`
  rechaza el config entero (`Unrecognized key`, exit 1) y **`1.18.29` ya la tolera**. La medición
  original era correcta; el cliente relajó la validación.

  **No cambia el comportamiento del paquete**: se sigue escribiendo solo dentro de `mcp`, ahora
  por prudencia —la versión la elige el usuario— y porque lo que **no** ha cambiado en ninguna de
  las dos versiones es que una entrada mal formada *dentro* de `mcp` (sin `type`, sin `command`, o
  con `command` que no sea un array) sí impide arrancar. Tampoco cambia la ausencia de
  `--force-mcp-opencode`, que se sostiene por el otro motivo, intacto: sin marcadores no hay forma
  de distinguir nuestra entrada de una escrita a mano.

## [0.27.0] - 2026-09-08

### Changed
- **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
  a `local_boilerplate(spec, language, target, overwrite=False)`: `target` es obligatorio y debe
  ser una ruta **absoluta**. La tool devuelve un recibo de dos líneas —ruta, líneas, chars y los
  tokens que no entraron al contexto— y el código generado viaja al archivo, no de vuelta.

  El proyecto existe para que el contenido voluminoso no pase por el contexto caro, y esta era la
  única tool que aún lo mandaba entero de vuelta. `target` es obligatorio a propósito: como
  parámetro opcional, el ahorro habría dependido otra vez de que el modelo se acordara de usarlo,
  y de eso ya hay tres mediciones seguidas con cero adopción. Esta es la vía que ahorra **sin
  depender de que nadie obedezca un aviso**.

  Detalles del contrato nuevo:

  - **Se valida antes de gastar backend.** Ruta relativa, destino que ya existe sin
    `overwrite=True`, `target` vacío o fuera de `LOCAL_DELEGATE_ALLOWED_DIRS` fallan sin llamar al
    modelo. Generar código para tirarlo es el peor de los dos errores posibles.
  - **No pisa nada por defecto**; `overwrite=True` es explícito.
  - **Un fallo del backend no deja archivo.** El mensaje de error se devuelve como en cualquier
    otra tool, en vez de quedarse en disco con nombre de código fuente.
  - Los directorios que falten se crean, se escribe siempre con `\n` (el separador no depende de
    en qué sistema corra el daemon) y se garantiza el salto de línea final.
  - Sus anotaciones MCP dejan de decir `read_only_hint: true`, que en esta tool ya sería mentira:
    ahora declara `read_only_hint: false` con `destructive_hint: false` (por defecto solo crea) e
    `idempotent_hint: false`. El resto de las tools no cambia.

- **El panel cuenta el ahorro de salida.** Los eventos que escriben su resultado a un archivo
  llevan `output_to_file` en el log, y la contabilidad suma esos tokens al «contexto conservado»
  —usando el token real que reportó el backend, no una estimación por caracteres—. Es un ahorro
  distinto del de leer la entrada server-side (`source=path`) y se suma, porque una misma llamada
  puede ahorrar por los dos lados. La regla se actualizó en sus **dos** copias, la de Python y el
  espejo JavaScript del dashboard, y el test de paridad que las compara ejercita ya el caso nuevo.

### Removed
- **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
  mecanismo que reescribía un comando para mandar su salida a un fichero, y se quedaron sin
  consumidor cuando ese mecanismo se descartó: el cliente ya persiste la salida grande por su
  cuenta, y `updatedInput` se salta el allowlist de permisos —el permiso se evalúa sobre el
  comando original, medido—.

  La última puerta que les quedaba la cerró la medición de `PostToolUseFailure`, el evento que
  faltaba por probar. **Sí existe y sí se dispara** cuando un comando Bash termina con código
  distinto de cero (`PostToolUse` no lo hace), y su payload trae el error y admite inyectar
  contexto. Pero no habilita ningún ahorro: cuando dispara, la salida truncada ya entró al
  contexto, y lo que sobraba no está en ninguna parte —a diferencia de los comandos que
  terminan bien, los que fallan **no** persisten su salida en disco ni traen
  `persistedOutputPath`—. Medido con control positivo y negativo: cinco comandos fallidos de
  18 900 bytes y ni un archivo persistido, frente al de código 0 que sí lo dejó entero.

  Eran 590 líneas de módulos y 475 de tests. Nunca llegaron a PyPI —se crearon después de la
  0.26.0, así que esta habría sido la primera release en empaquetarlos— pero sí estaban copiados
  en `~/.claude/hooks/`, puestos ahí por una instalación desde el repo. Quedan declarados en la
  lista de **scripts retirados** de `install`, para que esas copias se limpien en vez de volverse
  inmortales.

- **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
  ejecutarlo, y la medición de 21 días de uso real le dio **366 disparos y 1 acierto** (0,3 %), con
  la mediana de salida en 402 bytes: lo que de verdad lo activaba eran las palabras `test` y
  `build` dentro de rutas. Un aviso que casi nunca tiene razón enseña a ignorar todos los avisos,
  incluidos los que la tienen. Ampliarle la lista de comandos no lo salvaba — ningún ejecutable del
  corpus superaba el umbral de tamaño en más del 9 % de sus ejecuciones.

  `install` retira la entrada de `settings.json` y borra el fichero de las instalaciones que lo
  tuvieran. Para que eso sea posible existe una lista de **scripts retirados**: sin ella, un script
  que deja de empaquetarse se vuelve inmortal, porque la limpieza de huérfanos se deriva de lo que
  hay en el directorio del paquete.

  Con esto, por defecto no queda registrado ningún hook `PreToolUse`.

### Fixed
- **El reintento del map-reduce reconoce el desborde de contexto venga como venga.** La detección
  comparaba contra tres literales de un proveedor y no cubría el `500` con
  `Context size has been exceeded.`, así que en ese caso el troceado se rendía en el primer trozo
  sin reintentar. Ahora se compara sin distinguir mayúsculas, por códigos de error conocidos o por
  la presencia de una palabra de «contexto» junto a una de «exceso». Y cuando el reintento se agota
  de verdad, el mensaje dice qué modelo se quedó corto y qué se puede tocar, en vez de devolver el
  error crudo del backend.

## [0.26.0] - 2026-08-18

### Added
- **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo
  `service.daemon_auth`: si el puerto del daemon exige token, comprueba que las entradas en modo
  HTTP de los tres clientes lleven con qué entrar.

  Sale de una avería real. `install` sin `--web-token-env` escribe la entrada **sin** cabecera
  `Authorization` —y de paso borra la que hubiera—, así que contra un daemon con token Claude Code
  cae al flujo OAuth y responde «Dynamic Client Registration rejected (HTTP 401)»: las once tools
  desaparecen. Y `doctor` decía **todo a punto**, porque el check de andamiaje sólo comprueba que
  la entrada exista.

  Es la tercera vez que el mismo patrón muerde —2026-07-31, 2026-08-06 y ahora— y las tres el
  diagnóstico miraba por un camino distinto del roto. El check nuevo es hermano de
  `service.credential` un piso más arriba: aquel mira la puerta del **backend** y este la del
  **daemon**, que se cierran por separado.

  Reconoce las tres formas en que `install` escribe la autenticación (`headers.Authorization` en
  Claude Code y opencode, `bearer_token_env_var` en Codex), no cuenta las entradas `stdio` —de
  esas ya avisa `service.credential`— y avisa aparte, redactado como sospecha y no como veredicto,
  cuando la cabecera referencia una variable que este proceso no ve: el entorno de `doctor` es un
  testigo del que verá el cliente, no una prueba.

## [0.25.0] - 2026-08-18

### Added
- **El panel dice quién delegó.** Cada línea del log de uso lleva ahora el nombre del cliente MCP
  que pidió la llamada, y `/api/stats` trae el desglose por cliente. El KPI de ahorro es
  acumulativo y no distinguía un mes de smoke tests de un mes de trabajo real: en la medición del
  3-ago las 20 líneas de una prueba sólo se separaron cruzando a mano contra los transcripts de
  Claude Code, algo que el panel no puede hacer. Las líneas anteriores a este cambio, y las que no
  vienen de una sesión MCP, caen en «desconocido» —casilla propia, ni repartidas ni descartadas—.

  La identidad viaja en un `ContextVar` que el middleware fija antes de ceder el paso al handler.
  Que sobreviva al salto al threadpool (las tools son síncronas y el SDK las corre allí) se midió
  antes de diseñarlo, y que llegue con el SDK real por medio se comprueba levantando el daemon y
  mirando la línea que queda en disco.

- **La tarjeta de hooks muestra la puntería del hook de lectura**: de todas las lecturas que vio,
  en cuántas avisó y por qué se calló en el resto (`codigo`, `acotada`, `pequeno`). Es lo que
  faltaba para que el defecto que costó tres semanas —el hook apuntando a código— fuera visible
  desde la interfaz y no sólo desde un script. Los eventos anteriores al PR #146, que no traen el
  motivo, cuentan como «sin registrar» en vez de recibir una razón que nunca tuvieron.

  Sigue sin mostrarse ninguna tasa de conversión: nada enlaza una sugerencia con la delegación que
  vino después, y presentarlo como un dato sería inventar la correlación.

### Security
- **`cryptography` sube de 49.0.0 a 50.0.0**, que cierra la alerta `high` de Dependabot: un
  oráculo de Bleichenbacher distinguible por errores y por tiempos al descifrar PKCS#7
  `EnvelopedData`. Entra como transitiva por `pyjwt[crypto]` y el paquete no descifra PKCS#7, así
  que la vía no era explotable aquí; se actualiza igual.

### Changed
- **Dependencias al día**: `uvicorn` 0.52.0 → 0.52.3, `platformdirs` 4.11.0 → 4.11.3, `filelock`
  3.32.2 → 3.32.3, y en desarrollo `ruff` 0.16.1 → 0.16.3 y `pre-commit` 4.6.1 → 4.6.2. Los seis
  bumps van en un solo cambio y no en cinco PRs encadenados, porque cada uno toca `uv.lock` y
  mezclarlos de uno en uno hace que los demás conflicten. Auditados con Socket: todos los
  `depscore` por encima de 93.
- **El hook de lectura sólo avisa de lo que de verdad se puede delegar.** Medido sobre 14 días de
  uso real (49 sesiones, 1 579 lecturas, 10 153 eventos de telemetría): el hook avisaba en 572 de
  852 lecturas y **sólo 29 apuntaban a una transformación global**. Las otras eran código que hay
  que leer literal para editarlo (562 lecturas), franjas pedidas a propósito con `offset`/`limit`
  (542) y archivos medianos. La conversión de esas 1 409 sugerencias fue **cero**, y no por la
  redacción del aviso: un control con `claude -p` mostró que el modelo delega solo cuando la tarea
  es una transformación global, con hook y sin él. El problema era el ruido — un aviso que acierta
  el 5 % enseña a ignorarlo y se lleva por delante los casos en que tenía razón.

  Ahora se calla ante código, ante lecturas acotadas, y los umbrales por defecto suben de 8/32 KB
  a **32/100 KB**. Sobre las mismas 852 lecturas reales: de 572 avisos a **29**.

- **La telemetría registra la extensión del archivo (`ext`) y el motivo del descarte.** Sin ese
  dato nadie podía ver que el hook llevaba tres semanas apuntando a código: el log guardaba
  tamaño y banda, pero no qué se estaba leyendo. La extensión se acota a 12 caracteres
  alfanuméricos y se descarta si no lo es; el log sigue sin guardar rutas ni nombres de archivo.
  Los descartes se registran en vez de callarse, porque sin denominador no hay puntería que medir.

## [0.24.0] - 2026-08-04

### Fixed
- **`local_commit_msg` deja de redactar el mensaje sobre el principio del diff.** Era la única tool
  de reducción que seguía truncando la entrada: por encima de 20 000 caracteres, el resto se
  descartaba con un aviso de apariencia inocua. Medido sobre un diff de 164 585 chars y 44
  archivos, el modelo veía 20 027 —siete archivos, todos de `.sdd/`— y devolvía `chore: update
  GitHub Actions pages artifact version`, o sea el primer archivo por orden alfabético de rutas.
  Como `git diff` sale ordenado por ruta, lo que se perdía era justo `src/` y `tests/`.

  Ahora el diff entra entero: se parte **por archivo** —un splitter nuevo, porque un diff no tiene
  headers Markdown y caía a párrafos, cortando hunks por la mitad—, cada trozo produce sus notas y
  el mensaje se redacta sobre ellas más el **inventario completo** del diff, que se calcula sin
  modelo porque es un conteo y no un juicio. La salida dice sobre cuántos archivos y cuántos
  caracteres se redactó, para que procesar de menos no vuelva a ser invisible.

- **Un trozo que no cabe en el contexto del modelo ya no aborta la operación.** Los presupuestos de
  troceado están en caracteres y el límite del modelo en tokens, y la relación entre los dos
  depende del contenido: la prosa de un `.md` da 3,12 chars/token y `uv.lock` —hashes y URLs— da
  1,57. El mismo presupuesto que sirve para un documento revienta con otro. Cuando el backend
  responde `exceed_context_size`, el trozo se parte y se reintenta, así que el presupuesto en
  caracteres pasa a ser una estimación inicial y quien manda es el límite real. Afecta también a
  `local_summarize` y `local_lint_summary`, donde el defecto estaba latente desde su migración.

## [0.23.0] - 2026-08-03

### Added
- **El dashboard ya no pide el token en cada visita.** Con `LOCAL_DELEGATE_WEB_TOKEN` puesto, la
  única credencial que un navegador sabe mandar sin una pantalla de login es Basic, y Basic solo lo
  recuerda mientras la ventana vive y por origen exacto: el panel volvía a pedir el secreto al
  reabrir el navegador, y otra vez al entrar por `localhost` en lugar de por `127.0.0.1`. Eso no es
  una molestia sin consecuencias — una protección que hay que teclear varias veces al día es una
  protección que se acaba quitando.

  Ahora, al entrar con Basic el daemon devuelve una **cookie de sesión** de un año que se renueva
  sola en cada visita. Sin estado en el servidor y sin fichero de sesiones que mantener: la cookie
  lleva su propia caducidad firmada con HMAC-SHA256 **usando el token como clave**, de donde salen
  tres propiedades gratis — no se puede fabricar sin conocer el token, no se puede alargar a mano
  porque la fecha va dentro de lo firmado, y **rotar el token invalida todas las sesiones vivas**.

  Es `HttpOnly` y `SameSite=Lax`, que es lo que aquí hace de protección CSRF, y no lleva `Secure` a
  propósito: el daemon habla HTTP plano aunque el TLS lo ponga un proxy delante (`tailscale
  serve`), y con `Secure` se rompería el acceso directo por `http://<ip>`. Solo la recibe quien
  entra por Basic; un cliente MCP o el CLI mandan Bearer en cada llamada y no tienen dónde
  guardarla.

  `LOCAL_DELEGATE_WEB_SESSION_DAYS` cambia la duración y `0` la desactiva, dejando la puerta como
  estaba. Quien no tenga token configurado no nota nada: sin token no hay middleware.

## [0.22.1] - 2026-08-03

### Fixed
- **La captura del README publicaba el log real de quien la regeneraba.** El script promete
  interceptar `/api/*` con datos de ejemplo para no publicar actividad real, pero dos endpoints se
  habían quedado fuera de la lista: `/api/stats`, de donde salen los **cuatro KPIs grandes** de la
  cabecera, y `/api/hooks`, que pinta la tabla de sugerencias. Los dos llegaban al servidor real,
  así que la imagen enseñaba las cuentas y la telemetría de quien capturó.

  No saltó a la vista porque **dependía del entorno**: sin `LD_HOOK_TELEMETRY_LOG` definida la
  tarjeta de hooks se esconde sola, así que para quien no tuviera esa variable el escape era
  invisible. La imagen sí lo delataba, y llevaba varias releases haciéndolo: el pie decía
  «390 eventos» —los de ejemplo— y el KPI de al lado «120 delegaciones», que eran de otro sitio.

  Ahora los dos están mockeados, y el de `/api/stats` **se deriva de los mismos eventos de
  ejemplo** en vez de llevar números a mano, así que la cabecera no puede volver a contradecir al
  resto del panel. `tests/test_captura.py` gana un guardián que compara los `/api/*` que la página
  pide con los que el script intercepta: un endpoint nuevo sin mock rompe el test en vez de
  filtrarse callado.

### Changed
- **Dependencias al día.** Seis actualizaciones de Dependabot, sin cambios de código propio:
  `fastapi` 0.140.7 → 0.141.1, `uvicorn` 0.51.0 → 0.52.0, `filelock` 3.32.0 → 3.32.2 y `ruff`
  0.16.0 → 0.16.1 en el grupo de desarrollo. Las cuatro son bumps de minor o parche dentro de los
  rangos ya declarados —`filelock` sigue bajo su techo `<4`— y ninguna requirió tocar
  `pyproject.toml`.

- **`actions/upload-pages-artifact` y `actions/deploy-pages`, de la v4 a la v5** en
  `pages.yml`. Son bumps de **major**, así que se comprobó qué cambia antes de mezclarlos: el
  `action.yml` de la v5 conserva las dos cosas de las que depende el workflow —el input `path` en
  la primera y el output `page_url` en la segunda—, y el major solo mueve el runtime
  (`deploy-pages` pasa a `node24`; `upload-pages-artifact` usa `upload-artifact` v7 por dentro).
  Ninguna entrada del workflow cambia.

## [0.22.0] - 2026-08-02

### Added
- **opencode como tercer cliente de `install`, `doctor` y `update`.** Hasta ahora el instalador
  conocía dos clientes y la lista estaba repartida en cinco sitios. Quien tuviera **opencode** no
  tenía ningún camino soportado: ni entrada MCP, ni diagnóstico, ni reparación. Y no había herencia
  que salvara el caso — está **medido** que opencode no lee la configuración MCP de Claude Code
  (`~/.claude.json`) ni la de Codex (`~/.codex/config.toml`).

  Ahora `--clients opencode` (y la detección automática) le escriben la entrada MCP —`type: "local"`
  con `uvx`, o `type: "remote"` contra el daemon—, el bloque de memoria en
  `~/.config/opencode/AGENTS.md` y la skill en `~/.config/opencode/skill/delegacion-local/`.
  `doctor` gana la comprobación **nº17**, `scaffold.mcp_opencode`, y las que ya existían —memoria
  global y skill— pasan a mirar los tres clientes en vez de uno; `update` repone lo que falte. Verificado de punta a punta contra el binario real: tras instalar en un HOME
  simulado, `opencode mcp list` responde `✓ local-delegate connected`.

  Todo lo que se afirma sobre opencode está medido contra la **1.18.11** ejecutándolo, no leído de
  su documentación (traza en `.sdd/changes/opencode-tercer-cliente/`). Las cuatro decisiones que
  no se deducen del código:

  - **Dónde vive su configuración es una función, no una ruta.** `XDG_CONFIG_HOME` gana sobre
    `HOME`, así que un `home/.config/opencode` escrito a mano habría hecho que `install` escribiera
    un fichero que el cliente nunca lee y que `doctor` dijera que falta la entrada recién puesta.
    Con `--home` la variable se ignora, para que el árbol simulado siga siendo un sandbox.
  - **Se escribe con `opencode mcp add`, y el camino propio es el de socorro.** Su config es JSONC
    y admite comentarios aunque el fichero se llame `.json`: un `json.dumps` de ida y vuelta los
    borraría **sin que el fichero pareciera roto**. Su CLI los conserva. Cuando no está y el fichero
    tiene comentarios —o no parsea—, la entrada **no se escribe**, se avisa con la ruta y el resto
    de componentes sí se instala. Es la misma regla que ya protege el Codex escrito a mano.
  - **Nunca se escribe una clave que no sea `mcp`.** Una clave de primer nivel desconocida hace que
    opencode **no arranque** (`ConfigInvalidError`): el castigo por una forma mala no es una entrada
    rota, es un cliente inutilizable. Por eso ahí no hay marcadores `local-delegate:begin/end` y la
    entrada se identifica por su nombre, como en Claude Code.
  - **Cada cliente tiene su sintaxis para referenciar un secreto y la del otro no se expande.**
    En opencode es `{env:VAR}`; escribir el `${VAR}` de Claude Code dejaría la variable literal, que
    se ve como un `401` y no como una configuración mala. El secreto sigue sin escribirse nunca.

  Fuera de alcance, y por un motivo medido: **los hooks no portan**. opencode no tiene el mecanismo
  de Claude Code — extiende con plugins en TypeScript y otra superficie de eventos—, y nuestros tres
  hooks son scripts de Python que hablan el protocolo de Claude Code. Tampoco declara
  `elicitation` (solo `roots`), así que las tools que saben preguntar en vez de fallar siguen
  degradando al error de siempre en ese cliente: ya funcionaba así y la documentación ahora lo dice
  en vez de prometer lo contrario.

## [0.21.0] - 2026-08-01

> La tanda del **backlog cerrado entero**: los dos puntos vivos que quedaban, los tres «no
> auditables» resueltos o cerrados como decisión, y **cinco defectos nuevos** que destapó la
> auditoría — entre ellos un ciclo de importación real y una opción del instalador que no hacía
> nada. Cada arreglo verificado **al revés**: neutralizado el cambio, el test se pone rojo por lo
> que dice.

### Added
- **`local-delegate --version`.** Salía con código 2 y un `usage`: el parser raíz exigía subcomando
  y no exponía la bandera, así que la única forma de saber qué versión estaba instalada era
  preguntarle a `pip`/`uv`. El hueco raro estaba en un proyecto donde **dos checks del diagnóstico
  comparan la versión instalada con la publicada**. Sale de `server._get_version()`, la misma
  fuente que el handshake `initialize` y que `__version__`: tres canales públicos y un solo dato.

  Ese dato se muda a **`version.py`, un módulo hoja** que no importa nada del paquete. No es
  cosmética: lo necesitan cuatro sitios que no se conocen entre sí, vivía dentro de `server.py` —el
  módulo más pesado, que arrastra el SDK, httpx2 y filelock— y `cli` importándolo cerraba un
  **ciclo de importación**, porque `server.main()` importa `cli` en cuanto hay argumentos. Diferir
  el import lo escondía sin quitarlo. Un test lo fija **sobre el AST** y no importando el módulo:
  importarlo pasaría igual con un import perezoso dentro de una función, que es justo la forma de
  volver a esconder el ciclo.

- **`main()` sale de `server.py` a `entrypoint.py`, y el ciclo de importación desaparece de
  verdad.** Sacar la versión quitó la mitad (`cli` → `server`); la otra mitad era que `server`
  importaba `cli` para despachar los subcomandos, cerrando `cli` → `daemon` → `server` → `cli`.
  Los imports diferidos lo hacían funcionar, pero el grafo mantenía el ciclo —**seis** alertas del
  analizador— y contradecía lo que el propio docstring de `cli.py` afirmaba: que `server` no
  conoce al CLI.

  La forma correcta es la de siempre: quien despacha va **por encima** de los dos. Un punto de
  entrada puede conocer al CLI y al servidor; el servidor no tiene por qué saber que existe un
  CLI. El import de `cli` sigue siendo diferido, pero ahora por la única razón que siempre debió
  ser: coste de arranque. Un test lo fija sobre el AST **incluyendo los imports dentro de
  funciones**, que es donde estaba escondido.

- **El panel se prueba interactuado, en un navegador de verdad** (`tests/test_dashboard_ui.py`).
  Es la capa que faltaba: `test_metrics.py` prueba lo que sirve el backend, `test_dashboard_js.py`
  ejecuta con node las funciones puras, y ahora se carga la página entera y **se pulsan los
  controles** — lo único que puede ver un `onclick` que no se registró, un id renombrado a medias o
  un botón que no se deshabilita en la última página. Verificado al revés: neutralizado el
  manejador de «siguiente», dos de los tres tests se ponen rojos.

  **Una premisa del pendiente era falsa**: hablaba de «paginación y **filtros de tool/modelo**», y
  esos filtros **no existen** en el panel. Los controles reales son el selector de rango, el pager,
  el tema, el auto-refresco y recargar. Se cubre lo que hay, y el módulo dice que es lo que hay.

  Va dentro del job `lint`, que ya es exigido por el ruleset y ya monta Node: **no se añade ningún
  job**, y por tanto no se toca la protección de la rama — este repo ya pagó una vez el precio de
  un check exigido que nadie reporta. El módulo se salta solo donde no hay navegador, y lleva
  dentro una guarda que **falla si se salta con `CI=true`**: un test que se salta en todas partes
  es verde sobre cero comprobaciones.

- **El instalador se ejercita de punta a punta en los tres sistemas**
  (`scripts/check_install_e2e.py`). El backlog daba el camino de macOS por «no auditable sin un
  Mac». **No hacía falta un Mac, hacía falta un runner** — y `test (macos-latest)` llevaba tiempo
  en la matriz corriendo la suite entera. Lo que nunca se había ejecutado era el *comando*, con su
  parser, su plan y su escritura real.

  Instala dos veces contra un HOME temporal (la idempotencia es lo que más fácil se rompe en un
  instalador y una sola pasada no la vería), comprueba que `--dry-run` no escribe, cuenta los hooks
  registrados y verifica que `uninstall` deja el directorio como estaba — «reversible» está escrito
  en el docstring del módulo y hasta ahora nadie lo ejercía entero.

- **Playwright, por fin declarado** (`[dependency-groups] ui`). Lo necesitan
  `scripts/dev/capture_dashboard.py` y el flujo de la captura del README, y no estaba en ninguna
  parte: por eso `uv sync` lo desinstalaba y las capturas dejaban de funcionar sin que nada
  avisara. Va en su propio grupo y fuera de `dev` porque arrastra un navegador de ~150 MB.

### Changed
- **`clients.jsonl` tiene techo, y el techo no ciega al diagnóstico.** Crecía sin límite. Es un
  crecimiento lentísimo —medido: ~144 B por arranque de proceso MCP, una línea por identidad nueva
  y no por mensaje— pero sin nada que lo pare. Ahora rota a los 256 KB conservando una generación.

  **Se rota por tamaño y no por mes**, y esa decisión es la mitad del cambio: lo que este fichero
  responde es «¿qué clientes se han visto?», y un corte mensual haría desaparecer del diagnóstico a
  un cliente visto en enero por el simple hecho de que llegó febrero.

  Y por lo mismo, `client.observed` ahora lee **todas** las generaciones: leer solo la viva habría
  cambiado un crecimiento sin límite por un diagnóstico que miente, que es peor. Ese riesgo tiene
  su propio test, verificado al revés — reducido el lector al fichero vivo, se pone rojo.

### Fixed
- **`install --enable-read-hook` enciende el hook de verdad.** Registraba el script y ya está: el
  hook seguía exigiendo además `LD_HOOK_READ_ENABLED=1` en el entorno, que nadie ponía. Eran **dos
  puertas y la bandera abría una**, así que la opción no hacía nada — y en silencio, que es lo
  peor: quedaba escrita en `settings.json`, aparecía en el plan del instalador y no sugería jamás.

  Cómo sobrevivió: `test_read_hook_is_opt_in` probaba que el instalador registra y
  `test_read_hook_is_disabled_by_default` probaba que el script obedece la variable. Los dos en
  verde y **ninguno cruzaba las dos piezas** — probar la pieza no es probar el uso. El test nuevo
  coge el comando **tal cual quedó en `settings.json`**, lo ejecuta con el entorno limpio y mira si
  sugiere; y lleva su control negativo, porque sin él pasaría igual un hook que sugiriera siempre.

  Se arregla por argumento (`--enabled` en el registro) y no escribiendo la variable en el
  `settings.json` del usuario: la variable sería global a la sesión y `uninstall` no la retiraría.
  Así **el registro mismo es el interruptor**. La variable sigue valiendo para instalaciones a
  mano.

  Es además lo que tenía bloqueado el brazo B del piloto A/B de hooks.

- **Ctrl+Break ya no mata el proceso por la vía mala, en ninguno de los dos caminos.** Windows
  tiene **dos** eventos de consola y Python solo convierte uno en `KeyboardInterrupt`: con
  `CTRL_BREAK_EVENT`, `local-delegate serve` salía con **3** y el MCP stdio con **`0xC000013A`**
  (`STATUS_CONTROL_C_EXIT`), sin llegar a imprimir nada. Un servicio que cierra bien pero devuelve
  un código distinto de cero hace que un gestor de servicios se apunte una caída.

  El diagnóstico del `3` **no estaba en nuestro código**, y por eso el arreglo no es un `except`
  más. uvicorn captura `SIGINT`, `SIGTERM` y `SIGBREAK`, y al terminar restaura el handler original
  y **vuelve a lanzar la señal** (`Server.capture_signals`). Para `SIGINT` el original es
  `default_int_handler`, así que la re-emisión produce el `KeyboardInterrupt` que `serve` ya cazaba
  —de ahí el comentario que llevaba ahí desde hace tiempo—; para `SIGBREAK` el original era
  `SIG_DFL` y la re-emisión mataba el proceso **a mitad del apagado**. Medido con un envoltorio:
  `serve()` no llegaba a retornar y `atexit` no corría, con el gestor de sesiones del SDK ya
  cerrado.

  Así que el arreglo cambia **cuál es el handler original**: `server.preparar_ctrl_break()` pone
  `default_int_handler` en `SIGBREAK` antes de servir, y Ctrl+Break desemboca en el mismo camino
  que Ctrl+C, que ya estaba probado. Solo pisa `SIG_DFL` —un handler ajeno manda— y fuera del hilo
  principal no hace nada.

  Los tests nuevos lanzan **procesos de verdad** y le piden el código de salida al sistema
  operativo, que es el único sitio donde la diferencia entre los dos eventos existe: los que ya
  había inyectan la excepción ya construida y por eso no podían ver esto. Cada uno lleva su control
  positivo (al stdio se le habla MCP y se espera su `result`; al daemon se le pregunta por
  `/api/daemon`) para que no puedan pasar sobre un proceso que murió por otra cosa.

- **`serve` con el lock ocupado dice dónde está el daemon vivo.** El lock es **uno por usuario**
  (`LOG_DIR/daemon.lock`), no uno por puerto, pero el mensaje hablaba del puerto que se pidió: con
  el daemon en el 9393, `serve --port 9899` respondía «lock ocupado pero no responde un daemon en
  127.0.0.1:9899». Cierto y engañoso a la vez — el daemon existía y estaba en otro sitio, y el
  mensaje mandaba a buscarlo donde no estaba. `daemon.json` tenía el dato y esa rama no lo leía.

  Ahora `daemon_registrado()` mira dónde el daemon dijo estar y **le pregunta por HTTP** antes de
  anunciarlo: un `daemon.json` huérfano no puede convertirse en «tu daemon está en …», que sería
  cambiar un diagnóstico incompleto por uno falso. El docstring de `serve` decía «idempotente por
  usuario/puerto» y ahora dice la verdad: por usuario.

## [0.20.0] - 2026-07-31

> La tanda que **vació el backlog auditado**: los siete puntos que la auditoría del 2026-07-31
> dejó confirmados, más el `Ctrl+C` reportado durante la propia sesión.

### Added
- **Los PNG de la marca quedan atados al `favicon.svg` del que salen.** `icon.src.html` ya cargaba
  el SVG canónico en vez de redibujar la marca, pero **nada obligaba a regenerar los PNG cuando el
  icono cambiaba**: los tests comprobaban que existen, que la cabecera es la de un PNG y que están
  declarados en el HTML, y ninguno miraba si su contenido seguía correspondiéndose. El propio repo
  lo llamaba «riesgo aceptado».

  Se cierra **por procedencia y no rasterizando en el CI**, que era lo que el pendiente daba por
  necesario: `scripts/dev/capture_icons.py` regenera los dos PNG con un comando y escribe
  `site/icons.json` con el **sha256 del SVG** con el que se generaron, más el de cada PNG. Tres
  tests lo comprueban, y entre ellos cubren los tres descuidos posibles: tocar el icono sin
  regenerar, regenerar los PNG por fuera del script, y añadir un icono sin declararlo.

  Mismo trato que el manifiesto de la captura del README: **lo escribe quien captura, nunca se
  toca a mano**. Uno actualizado a mano cumpliría el check sin que nadie regenerara nada.

- **El JavaScript del panel se prueba ejecutándolo, no leyéndolo.** De sus 674 líneas, hasta ahora
  solo una función se ejecutaba en la suite (la paridad de `acct()` con Python); el resto se
  cubría con `node --check` y *grep* sobre el HTML, que comprueba que el fichero parsea y que
  cierto texto está ahí — no lo que hace.

  Nace `tests/test_dashboard_js.py`, que corre con node las funciones donde un fallo **cambia lo
  que ves**: `computeRange` (decide qué periodo se le pide al backend), `localDayKey` y `byDay`
  (agrupan por tu día natural, cruzando la frontera de zona horaria), `agg` (alimenta los donuts)
  y `fmtHace`.

  **Los tests fijan `TZ` a una zona con offset negativo** en vez de confiar en la del que ejecuta:
  con `TZ=UTC` un `localDayKey` escrito con `toISOString()` pasaría en verde, que es exactamente
  cómo sobreviven estos fallos. Se verificó al revés con diez mutantes —día en UTC, off-by-one en
  el preset de 7 días, el rango personalizado cortando el último día a medianoche, `agg` sin
  filtrar los ceros, `fmtHace` pasándose una frontera— y todos caen.

  Se resolvió sin meter Playwright en el CI, que era lo que el pendiente daba por necesario.

### Fixed
- **`Ctrl+C` sobre `local-delegate` ya no escupe un traceback.** Parar el proceso a mano es la
  forma normal de pararlo, no un fallo, y hasta ahora el camino stdio —`local-delegate` a secas,
  que es como lo lanzan los hosts MCP y como se prueba en una terminal— dejaba subir el
  `KeyboardInterrupt` hasta arriba. Lo que salía no era una línea: el SDK corre sobre anyio, así
  que Python imprimía un `ExceptionGroup` anidado con el rastro de las tareas del grupo.

  El defecto no fue no saber qué hacer: **`daemon.serve` capturaba esa interrupción desde hacía
  tiempo**, con su comentario explicando por qué. Eran dos caminos hasta el mismo `Ctrl+C` y solo
  uno estaba preparado. Medido antes de tocar nada: por stdio el `KeyboardInterrupt` salía sin
  capturar y con traceback; por `serve`, cierre limpio y código 0.

  Ahora los dos salen por 0 y en silencio —quien pulsó `Ctrl+C` ya sabe que paró el proceso—, y un
  test los comprueba **juntos en la misma corrida**, que es lo que impide volver a arreglar uno y
  dar el problema por cerrado.
- **El `cancelled` del CI en `main` tenía la causa mal diagnosticada, y ahora tiene firma
  reconocible.** `ci.yml`, `ci_gate.py` y `Repo-hardening.md` sostenían que `timeout-minutes` «no
  dispara» sobre el job colgado de Windows, deducido de verlo más de 10 minutos vivo con el límite
  en 8. **Es falso**: lo que se estaba viendo era el periodo de gracia.

  La medición que lo tumba son los tres runs `cancelled` de `main` del 2026-07-31: los tres
  murieron a los **13:00 exactos** desde el inicio del job, y con **estados internos distintos** —
  dos con `Tests (pytest)` todavía `in_progress` y uno con todos los pasos en `success`,
  `Complete job` incluido. Trece minutos clavados con tres estados distintos solo lo explica un
  temporizador, y **13 = 8 del límite + 5 de gracia**. De ahí que la conclusión sea `cancelled` y
  no `timed_out`.

  Consecuencia práctica, que antes no se podía dar: un `cancelled` en `main` de ~13 minutos **no es
  una avería del repo**, y ahora está escrito dónde se busca.

  Además, la medición enseñó que en dos de los tres casos quien seguía corriendo era **pytest** y
  no el runner, así que el paso `Tests (pytest)` pasa a tener su propio `timeout-minutes: 5`: corta
  ese cuelgue pronto y **con log**, en vez de arrastrar trece minutos que acaban sin log
  (`BlobNotFound`). Dos tests atan los números al texto que los explica — un comentario no falla
  nunca por su cuenta, y este ya estuvo equivocado una vez.

### Added
- **El dashboard ya lee la telemetría de los hooks.** El dato se escribía desde hacía tiempo —1817
  eventos en tres días en la máquina de referencia— y `metrics.py` no mencionaba `telemetry` ni
  `hook` ni una vez. Nace `GET /api/hooks` y una tarjeta en el panel, con el mismo rango temporal
  que el resto de la página.

  **Lo que mide, y lo que deliberadamente no mide:** cuenta las veces que un hook **sugirió**
  delegar. No cuenta cuántas sugerencias se siguieron, porque nada une una sugerencia con una
  delegación posterior —son dos registros sin identificador común— y cruzarlos sería inventar una
  correlación. La propia tarjeta lo dice, y hay un test que falla si ese aviso desaparece.

  Dos decisiones más que salen de lo mismo: la tarjeta **se esconde** cuando no hay telemetría en
  vez de enseñar ceros (un panel a cero se leería como «los hooks no sugieren nada», leyendo un
  fichero que no existe), y el endpoint distingue `enabled: false` de «activada y sin eventos».

  El desglose por categoría resultó más informativo que el total: con 17,0 % global, `bash`
  acumulaba 1396 eventos y **cero** sugerencias mientras `lint` iba 283 de 283.

- **La wiki nativa se sincroniza sola desde `docs/wiki/`.** Era el último fleco manual del release:
  `scripts/release.py` no mencionaba la wiki y ningún workflow la tocaba (`pages.yml` publica
  `site/`, no `docs/`). El resultado, medido: los **once** ficheros divergidos —`Repo-hardening.md`
  291 líneas, `Daemon.md` 154, `Integration-install.md` 142— y la wiki congelada desde el 28 de
  julio, con tres releases publicadas encima.

  El nuevo `wiki.yml` se dispara en cada push a `main` que cambie `docs/wiki/**`, **no en el tag**:
  la wiki documenta lo que está en `main`, y atarla al release la dejaría mintiendo entre versión y
  versión — una forma más lenta del mismo problema.

  De paso se arregla algo que la copia manual venía publicando roto: **18 enlaces en 6 páginas**.
  Los que salen del directorio (`../recipes/…`, `../../README.md`) son un 404 en la wiki, donde los
  `.md` se sirven planos y en otro repositorio, y no se ven rotos en el fuente porque navegando el
  repo funcionan. `scripts/sync_wiki.py` los reescribe a URLs absolutas al publicar, y deja
  relativos los enlaces entre páginas hermanas — convertirlos también sacaría al lector de la wiki
  en cada clic.

  De propina, un test que caza en Windows algo que `ruff` solo ve en Linux: **un script con
  shebang tiene que estar marcado ejecutable en git** (`EXE001`). El bit de ejecución no existe en
  Windows, así que el lint local pasa en verde y el CI falla — la peor forma de enterarse, y pasó
  con este mismo script. El test lee el modo que git registra, que sí es el mismo dato en los tres
  sistemas.
- **El puerto del daemon puede exigir un token, y con él se cierra de una vez el endpoint MCP, el
  dashboard y `/api/*`.** Define `LOCAL_DELEGATE_WEB_TOKEN` en el entorno del daemon y todo el
  puerto lo pide; sin la variable no cambia absolutamente nada, porque exigirlo siempre rompería
  toda instalación existente el día que se actualiza.

  El agujero que cierra, medido y no supuesto: el daemon escucha en `127.0.0.1`, pero **cualquier
  proxy delante lo publica sin tocar `LOCAL_DELEGATE_WEB_HOST`** —un túnel, un nginx, un reenvío de
  puerto de una VPN— y conecta contra loopback igual que el usuario, así que ni esa variable ni la
  IP de origen delatan nada. Y quien alcance ese puerto **puede delegar con la credencial del
  backend que el daemon ya tiene cargada**.

  **La protección anti-DNS-rebinding del SDK no cubría esto**, y merece decirse porque invitaba a
  darlo por resuelto: rechaza con `421` un `Host` que no sea loopback, pero se salta mandando
  `Host: 127.0.0.1:9393` a mano. Es defensa contra un navegador engañado —que no puede fijar esa
  cabecera— y nunca pretendió ser control de acceso.

  El token se acepta como `Bearer` (clientes MCP, CLI) y como `Basic` (el navegador, que no manda
  una cabecera Bearer por escribir una URL; el usuario da igual y el token va de contraseña). Una
  sola puerta envuelve la app raíz **después** de montar el dashboard, así que una ruta nueva queda
  protegida por existir y no por acordarse de protegerla.

  El secreto no se escribe en ningún fichero de configuración: `install --mcp-mode http
  --web-token-env` deja a Claude Code con `${LOCAL_DELEGATE_WEB_TOKEN}` en `headers` —verificado
  contra la 2.1.220, que lo expande— y a Codex con `bearer_token_env_var`, que es su mecanismo para
  esto y además el único posible, porque su validador rechaza un token literal en ese transporte.

### Fixed
- **`doctor` deja de acusar al propio daemon de ser «otro proceso» cuando lo que falta es el
  token.** Con el puerto protegido y sin credencial en el entorno, el check de servicio decía
  «alguien escucha en 127.0.0.1:9393 pero no es nuestro daemon»: cierto hasta que existió una
  segunda causa para el mismo silencio, y falso desde entonces. Los dos diagnósticos llevan a
  acciones opuestas —matar un proceso ajeno, o exportar una variable—, así que ahora se separan.

  La distinción se apoya en el `realm` del `401`, no en el código de estado a secas: cualquier cosa
  escuchando en ese puerto puede responder `401`, y atribuírselo al daemon sería cambiar un
  diagnóstico falso por otro. Y la pregunta se hace **sin** cabecera de autorización, que es la
  única forma de ver lo que encuentra quien no lleva el token — mirar por el camino que sí tiene
  credencial es exactamente lo que ya tapó una avería durante un día entero en este repo.
- **El paquete deja de declarar su versión a mano.** `local_delegate.__version__` estaba clavado
  en `"0.10.0"` y llevaba **nueve releases mintiendo**: `scripts/bump_version.py` sube la versión
  en los cuatro sitios que conoce —`pyproject.toml`, las dos de `server.json` y `uv.lock`— y ese
  atributo no estaba en la lista, así que nadie lo tocaba nunca. Ahora se deriva de la metadata
  del paquete instalado, por la **misma** llamada que el servidor MCP usa para declararse en el
  handshake `initialize`, de modo que los dos canales públicos no pueden discrepar.

  No engañaba a nadie dentro del repo (nadie lo leía), pero es el dato que consulta quien importa
  el paquete. Se descartó añadirlo a `bump_version.py`: eso convertiría cuatro declaraciones
  coordinadas en cinco, o sea un sitio más donde mentir. Un test nuevo lo ata a `pyproject.toml`
  y distingue en su mensaje «alguien clavó un literal» de «el entorno está desincronizado», para
  no mandar a mirar el fichero equivocado.

## [0.19.0] - 2026-07-31

### Added
- **`doctor` mira si el cliente podrá autenticarse contra el backend, y no solo si el backend está
  vivo.** Nace `service.credential`, la comprobación **nº16**. Sale de una avería real que **ningún
  check veía**: en una máquina con el backend exigiendo API key, las entradas MCP registradas en
  modo `stdio` y el secreto viviendo solo en el lanzador del daemon (DPAPI en Windows), **todas las
  tools `local_*` llevaban un día devolviendo `401`** — última llamada con éxito el 2026-07-30 a
  las 09:36— mientras `doctor` daba **todo `[ OK ]`**, backend incluido.

  No es una regresión del arreglo anterior: el proceso `stdio` que lanza el cliente hereda el
  entorno del cliente, no el del lanzador del daemon, así que son dos caminos distintos y solo uno
  tiene credencial. Preguntar por el camino del daemon estaba bien para *diagnosticar el backend* y
  era el camino equivocado para *saber si el cliente puede usarlo*.

  De ahí el diseño: el check pregunta al backend **sin cabecera de autorización**, que es la única
  forma de ver lo que se encontrará quien no lleva la key. Si el backend está abierto, el modo de la
  entrada da igual y sale `ok`; si exige credencial y alguna entrada habla por `stdio` sin tenerla,
  sale `warn` nombrando al cliente y ofreciendo `install --mcp-mode http`, que es el arreglo que
  funciona sin escribir el secreto en ningún fichero. Vive en el grupo `servicio` y no en
  `andamiaje` porque sale a la red, y ese grupo no lo hace por contrato — es lo que permite a
  `install` reportar sin tocar nada externo.

### Changed
- **`--dry-run` enseña el comando literal que va a escribir, no solo cuántos escribe.** Lo pedía el
  incidente de los hooks en Windows del 2026-07-30: el plan decía «registra 2 hook(s)» y el defecto
  vivía en el **string generado** —un comando de shell sin comillas—, así que revisar el plan antes
  de aplicarlo no habría avisado de nada. Ahora, debajo de cada acción que escribe algo *generado*
  (los comandos de los hooks y la entrada MCP de Claude Code y de Codex), el plan imprime el texto
  exacto. Solo en `--dry-run`: al aplicar de verdad, la salida ya la escribe la acción con lo que
  pasó.

## [0.18.1] - 2026-07-31

### Fixed
- **`doctor` ya no se lleva un 401 del backend: le pregunta al daemon, que sí tiene credencial.**
  La clave del backend se lee **del entorno del proceso**, y ahí está la asimetría: el daemon la
  recibe de su lanzador —en Windows, descifrada con DPAPI—, pero un `local-delegate doctor` escrito
  en una consola cualquiera no la tiene. Así que el diagnóstico probaba el backend por su cuenta,
  cobraba un `401` y se quedaba en `[ -- ] está arriba pero rechaza la credencial`… en una máquina
  donde el daemon estaba viendo el backend y sus cinco modelos sin ningún problema.

  El dato existía, autenticado, en el **mismo servicio** que el check de al lado ya consultaba.
  Ahora `service.backend` mira primero `/api/backend` del daemon y solo prueba por su cuenta si no
  hay daemon al que preguntar — que es cuando ese camino sigue siendo el correcto.

  Dos matices deliberados: cuando el daemon dice que el backend **no** está disponible, eso es un
  diagnóstico y no una duda (cuenta como aviso, no como `[ -- ]`), porque él **sí** tiene con qué
  autenticarse; y una respuesta del daemon **sin el campo `available`** se trata como «no se pudo
  preguntar», porque leer su ausencia como una caída sería inventarse un fallo.

  **No se toca la clave en ningún sitio nuevo**: sigue sin salir del proceso que la tiene.

- **`doctor` decía «el daemon sirve la vieja» aunque fuera al revés, y ofrecía un arreglo que no
  arreglaba.** El check comparaba las dos versiones con `!=`, que dice que difieren pero no **cuál**
  está atrasada, y asumía siempre que la vieja era la del daemon. Con una instalación editable —el
  daemon corriendo del repo, por delante del CLI publicado— el mensaje afirmaba lo contrario de lo
  que pasaba y mandaba **reiniciar el daemon**, que ahí no cambia nada.

  Ahora se comparan como números, con la misma función que ya usaba el check de versión publicada, y
  cada sentido dice lo suyo: si el atrasado es el daemon, reiniciar; si es la instalación, el comando
  de actualización que corresponda a **esa** instalación. Y si las dos versiones no se pueden ordenar
  se avisa de la diferencia **sin** ofrecer arreglo, porque cualquiera de los dos podría ser el
  equivocado.

  Encontrado en uso real justo después de publicar la 0.18.0.

## [0.18.0] - 2026-07-31

### Added
- **`doctor` ya enseña con qué clientes MCP se ha hablado de verdad**, que era el dato que el daemon
  aprendió a registrar y que hasta ahora solo se veía por `/api/status`. Es la comprobación **nº15**
  del registro: nombre del cliente, versión, revisión de protocolo negociada y si declara
  `elicitation` — o sea, si las tools pueden preguntarle en vez de fallar seco.

  **Lee `clients.jsonl` y no `/api/status`, y no es un detalle de implementación:** ese endpoint
  expone la memoria del proceso del daemon, y Claude Code y Codex hablan por *stdio*, cada uno con
  su propio proceso. El daemon del 9393 **no los ve**. El fichero es la única fuente que los ve a
  todos, y además no exige que el daemon esté arriba.

  **Es informativo a propósito: nunca `[WARN]` ni `[FALT]`, así que jamás sube el exit code.** Un
  cliente que no declara `elicitation` no está mal configurado —es otro producto, con menos
  capacidades—, no hay ningún comando de local-delegate que lo cambie, y avisar sin poder decir qué
  hacer es ruido. Cuando todavía no ha hablado nadie, sale `[ -- ]`, que es lo que verá cualquier
  máquina hasta que esta versión se publique.

  El registro es histórico y acumula **una línea por cada arranque de proceso**, así que el check
  agrupa por cliente y enseña la observación más reciente de cada uno; si no, el mismo cliente
  saldría repetido tantas veces como se haya lanzado.

- **Una tool que se topa con un problema cuyo arreglo ya conoce ahora lo pregunta, en vez de fallar
  seco.** Tres casos, los tres con la misma forma: el servidor sabía la solución y solo enunciaba el
  error. (1) **Backend caído**: pregunta si arrancarlo, y lo arranca si dices que sí — no cambia el
  «backend opt-in», sigue sin arrancar nada sin permiso, solo que ahora ese permiso se puede dar en
  caliente. (2) **Modelo fuera del catálogo**: ofrece los válidos, que ya iban en el texto del error.
  (3) **`output_format` en blanco** en `local_delegate`: pregunta el formato en vez de dejar que el
  modelo improvise.

  Se apoya en `elicitation` del protocolo MCP, adoptada **después de medir que hace falta**: Claude
  Code y Codex la declaran los dos, cosa que hasta ahora nadie sabía porque el daemon no miraba las
  capabilities de nadie.

  **El plazo no es una precaución, es el requisito que sostiene todo.** Está medido que un cliente
  que declara la capability y no contesta **cuelga la tool para siempre**: el SDK no impone ningún
  timeout. Y la forma intuitiva de ponerlo —`move_on_after` alrededor de la llamada— **ni siquiera
  se puede escribir** desde el hilo en que corren las tools: lanza `NoEventLoopError`. Agotado el
  plazo, la tool sigue como si no hubiera preguntado.

  Preguntar nunca empeora nada: sin la capability, sin canal de vuelta, sin respuesta, con una
  negativa o con un fallo inesperado, el comportamiento es **exactamente** el de antes. Se apaga con
  `LOCAL_DELEGATE_ASK=0` y el plazo se ajusta con `LOCAL_DELEGATE_ASK_TIMEOUT` (30 s por defecto).
  **Lo que sí cambia de verdad:** con respuesta, una llamada con el modelo mal escrito —que hoy
  falla al instante y sin gastar backend— pasa a ejecutar inferencia con el modelo elegido. Sin
  respuesta, sigue fallando igual de rápido y sin tocar el backend.

  Ninguna tool cambia su schema: el contexto de la petición viaja por `ContextVar` desde un
  middleware, no por las firmas.

- **El daemon ya sabe con qué cliente habla: registra qué capabilities declara cada uno y qué
  revisión de protocolo negoció de verdad.** Hasta ahora no había ni una ocurrencia de
  `capabilities` en el paquete, así que preguntas como «¿puede este cliente responder a una
  pregunta de una tool?» no tenían respuesta más que suponiendo. Un `ServerMiddleware` observa cada
  conexión y deja el dato en dos sitios: una línea por cliente en `clients.jsonl` (junto al log de
  uso) y el estado en vivo en `GET /api/status`, bajo la clave `clients`.

  Tres cosas se midieron contra el SDK antes de escribir el código, y las tres cambiaron el diseño.
  **En `initialize` no hay nada que leer**: el middleware corre antes del commit del handshake y ve
  `None` en capabilities y en identidad, así que registrar «en `initialize`» —que era el plan
  original— no habría registrado nada; el primer mensaje útil es `notifications/initialized`. **La
  revisión negociada no la predicen las constantes del SDK**: con `LATEST_PROTOCOL_VERSION` en
  `2026-07-28` y el defecto en `2025-03-26`, lo negociado fue `2025-11-25`, que no es ninguna de las
  dos — motivo suficiente para medirla en vez de deducirla. Y desde la revisión `2026-07-28` **las
  capabilities pueden llegar sin identidad** (el `client_info` es opcional), así que las dos cosas
  se leen por separado y el nombre puede faltar.

  Es un `ServerMiddleware`, **no** el `Extension`/`intercept_tool_call` que este repo descartó: aquel
  se descartó porque la telemetría de coste vive en los caminos al backend y el borde MCP no ve los
  tokens reales; el dato de identidad, al revés, **solo** existe en el borde. Observar nunca altera
  la petición: un fallo del registro no llega al cliente.

- **`ci-gate`: un job que da el veredicto del run mirando los *steps*, para que el «job fantasma» no
  bloquee un merge.** GitHub dejaba `test (windows-latest)` en `in_progress` **para siempre** con
  sus ocho pasos en `success` —incluido el `Complete job` que pone el propio runner— y
  `completed_at: null`; como el ruleset exige los checks por nombre, el merge quedaba bloqueado
  hasta cancelar y relanzar a mano. Pasó **tres veces en dos días** (PRs #77, #86 y #88) y es un
  [problema conocido de GitHub sin solución oficial](https://github.com/orgs/community/discussions/161434).
  Como los pasos **sí** terminan, `scripts/ci_gate.py` consulta la API y aprueba un job cuyo runner
  llegó al final aunque GitHub no lo haya cerrado — y **suspende** si algún paso falló.

  Tres decisiones que lo sostienen: el criterio es **el nombre del último paso** (`Complete job`) y
  no contarlos, porque la numeración salta; los **pasos malos se miran antes** que el fantasma,
  porque cuando un paso falla el `Complete job` sale en `success` igualmente y al revés sería un
  falso verde; y el plazo de espera cubre **cola + ejecución**, que no es lo que mide
  `timeout-minutes`. El patrón habitual —`needs` + `always()`— **no sirve**: `needs` espera a que el
  job termine, que es justo lo que no pasa.

  El gate **solo lee** (`actions: read`): automatizar `cancel` + `rerun` habría pedido
  `actions: write`, y se descartó por eso. **Lo que cambia para quien contribuye:**
  `test (windows-latest)` deja de exigirse por nombre —lo cubre el gate— y, en cambio,
  **`install-smoke` pasa a bloquear un merge**, cosa que antes no hacía; eso último depende de PyPI
  en vivo, así que un índice degradado bloqueará PRs sin que nada esté roto.

### Fixed
- **Dos líneas de la landing competían con la retícula del fondo.** El papel de la página es una
  retícula de 1px de `--hair` cada **64px**, y tanto el borde superior del pie como el separador de
  cada fila de la tabla de tools eran **exactamente eso mismo** —1px sólido de `--hair`— cayendo
  donde la retícula no pasa: se leían como líneas del papel mal alineadas. El pie **pierde el borde**
  y deja que la retícula lo cruce entera; el separador de la tabla pasa a **punteado**, que es el
  recurso que ya usaba `.line .dots` del recibo para un contenido de dos columnas idéntico. La
  textura distinta es lo que desambigua: dice «esto es una tabla», no «esto es el papel».
  Comprobado en el navegador en los dos temas.

- **El botón de idioma activo de la landing dejaba de usar el amarillo de la vía local.** En esa
  paleta el amarillo tiene un solo significado y está escrito en el propio CSS —«la vía que se
  toma»—, y elegir idioma no es tomar una ruta: la misma mezcla que se corrigió en el titular, en
  una superficie que entonces no se contó. Ahora el estado activo se marca **invirtiendo**
  (`--ink` de fondo, `--paper` de texto), que además sube el contraste a **13,90:1** en claro y
  **15,17:1** en oscuro —medido en el navegador— frente a 9,34 y 11,92. De paso desaparece un
  `color` declarado dos veces en la misma regla, que **no era residuo**: `--ink` es casi blanco en
  tema oscuro, así que hacía falta un literal para que el texto no se perdiera sobre el amarillo;
  al invertir, los dos tokens se intercambian juntos y el literal sobra. Se revisaron los **18**
  usos del token antes de tocar uno: los otros 17 se quedan, con el porqué escrito.

### Changed
- **`ci.yml` declara `timeout-minutes` en sus cuatro jobs y `concurrency`.** Sin lo primero regían
  las **6 horas** del default de GitHub para un job que se atasque **ejecutando** (un test que no
  termina, una descarga colgada); ahora son 8 minutos el de los tests —unas 5,5 veces el peor caso
  real de 1 m 23 s— con el valor justificado en el propio fichero. Lo segundo hace que empujar un
  arreglo cancele el run anterior de esa rama; en `main` no, porque ahí el run es el registro de
  que ese estado pasó el CI.

  **Lo que esto NO arregla, dicho para que nadie se confíe:** el «job fantasma» que bloqueó tres
  merges en dos días, con `test (windows-latest)` en `in_progress` y **todos sus pasos terminados
  en `success`** —incluido `Complete job`— mientras GitHub Status decía «All Systems Operational».
  Ahí el cuelgue es **posterior a nuestro código**: el runner acaba en ~86 s y lo que falta es que
  GitHub cierre el job, así que `timeout-minutes` —que lo aplica el runner sobre algo que siga
  ejecutándose— no tiene nada que matar. Medido: más de 10 minutos `in_progress` con el límite en
  8. Se descartó por ejecución la causa clásica en Windows, un proceso huérfano reteniendo
  handles: la suite no deja procesos vivos. Es un
  [problema conocido de GitHub sin solución oficial](https://github.com/orgs/community/discussions/161434);
  el remedio hoy es `gh run cancel` + `gh run rerun`. El síntoma, cómo diagnosticarlo (mirar los
  *steps*, no el reloj) y la vía que queda por explorar quedan en `docs/wiki/Repo-hardening.md`.

### Added
- **La captura del README ya no puede quedarse vieja en silencio.** Junto a la imagen vive ahora
  `docs/assets/dashboard.json`, que declara con qué versión se generó y el hash del PNG, y un test
  falla si esa versión no es la de `pyproject.toml` o si la imagen cambió sin su manifiesto. Hasta
  ahora regenerarla se pedía **solo con palabras** en la wiki y no lo verificaba nadie: de **25
  releases, solo 5** la regeneraron en su commit de tag, y la **0.16.0 se publicó con el badge del
  header diciendo `v0.15.0`**. Dos detalles que hacen que el vigilante no se pueda engañar: el
  manifiesto lo escribe **el script que captura**, no el que sube la versión —si lo actualizara el
  bump, el check se cumpliría sin que nadie regenerara nada—, y la versión que registra es la que
  **sirvió el dashboard capturado** (`/api/status`), así que capturar contra el daemon instalado en
  vez de contra el repo deja constancia en lugar de colar un badge viejo. De paso, la wiki corrige
  el comando que documentaba para arrancar el dashboard, que **no funciona** con el daemon
  ocupando el 9393.
- **`local-delegate install --agents`: mantiene tus subagentes de Claude Code al día con el
  catálogo de tools.** Añade al frontmatter `tools:` las que falten y actualiza un bloque de
  catálogo entre marcadores. Es **opt-in** —sin el flag no se toca ningún agente— y solo actúa
  sobre los que **ya declaran** tools `mcp__local-delegate__*`: los ajenos ni se abren. Cada
  fichero modificado deja su `.bak`, y si no se reconoce dónde va el bloque, no se inserta.
  Sustituye a `docs/recipes/update_agents.py`, que no llegaba a ninguna máquina instalada.
  **El catálogo ya no se escribe a mano: se deriva de la tabla de la skill**, y un test nuevo
  falla si esa tabla y las tools que registra el servidor difieren en un solo nombre — que es lo
  que le pasó a la receta, cuyo texto anunciaba «10 tools» habiendo once.
- **`doctor` detecta los scripts de hooks que dejaron las instalaciones anteriores, e `install`
  los retira.** Las versiones viejas los ponían sueltos en `~/.claude/hooks/`; la actual usa
  `~/.claude/hooks/local-delegate/` y nunca limpiaba los otros, así que se quedaban para siempre.
  El borrado es **quirúrgico**: solo los nombres exactos de los scripts que este paquete instala,
  solo ficheros y solo en la raíz — `telemetry.jsonl`, `__pycache__`, los hooks de terceros y toda
  la instalación buena quedan intactos. Nota sobre lo que **no** hacía falta arreglar: no había
  entradas duplicadas en `settings.json`, porque `merge_hook_settings` ya desregistra las
  versiones anteriores por el nombre del script.
- **`update` avisa de que no actualiza el CLI instalado como `uv tool`, y dice cómo hacerlo.**
  Actualiza el pin, el andamiaje y el daemon, pero el ejecutable de `uv tool` se quedaba donde
  estaba sin que nadie lo dijera. Ahora, cuando hay una versión más nueva publicada, lo detecta
  —por el `uv-receipt.toml` del entorno, sin ejecutar `uv` ni depender de rutas de cada sistema— y
  da el comando exacto. **No lo ejecuta él a propósito:** probado en Windows, reinstalar el
  entorno desde el que corre el proceso falla al borrar `Scripts/` **y deja la instalación rota**,
  porque ya ha borrado el paquete. Como efecto colateral, la pista del `doctor` deja de sugerir
  `uv tool upgrade` a instalaciones que no lo son (`pip`, `pipx`): ahora distingue los tres modos.
- **`update` dice de dónde sacó la versión, y detecta el desfase de justo después de publicar.**
  La línea ahora nombra la fuente (el índice simple de PyPI, que se sirve con caché) y, cuando la
  versión **instalada** es más nueva que la que anuncia PyPI —la firma exacta de una release que
  aún no se ha propagado—, lo dice y recuerda `--version X.Y.Z` con la versión ya sustituida. El
  aviso es informativo: no cambia el plan de acciones ni el exit code. De paso deja de afirmar
  «última versión publicada» cuando la versión la escribió el usuario en `--version`.
- **`doctor` avisa cuando la instalación se quedó atrás de PyPI.** Comprobación nueva del
  registro (grupo *Entorno*): compara la versión instalada con la última publicada y la marca
  `[WARN]` si es más vieja, con el comando que la actualiza —`uv tool upgrade` o, si la
  instalación es editable, el `git pull` + `uv sync` del repo del que se sirve el código—. Hasta
  ahora ese caso pasaba el diagnóstico en silencio: con el CLI en 0.16.0 y la 0.17.0 publicada,
  `doctor` decía «todo a punto». Consulta con un timeout de dos segundos y degrada a `[ -- ]` sin
  red, así que un diagnóstico sin conexión sigue funcionando entero. **Solo la hace `doctor`**:
  ni el reporte de `install` ni el diagnóstico interno de `update` salen a internet por ella.
- **`install` y `uninstall` aceptan `--clients auto|claude|codex`** (repetible). Con `auto`
  —el nuevo valor por defecto— se configuran **solo los clientes que están instalados**,
  mirando si existen `~/.claude` y `~/.codex` con la misma definición que usan `doctor` y
  `update`. Nombrar un cliente sigue siendo una orden: se configura exista o no.
- **`install` termina diciendo el estado real del andamiaje**, con los mismos checks y el mismo
  formato que `doctor`, en vez de un «Listo» que solo contaba acciones aplicadas. El reporte es
  informativo y **no** altera el exit code, porque tras un install correcto quedan avisos
  legítimos (el CLI fuera del PATH si se instaló con `uvx`, un cliente ausente). No mira el
  daemon ni el backend a propósito: instalar unos hooks no es motivo para salir a la red.
- **`install` pregunta antes de reemplazar una entrada MCP de Codex escrita a mano.** Si
  `~/.codex/config.toml` tiene una sección `[mcp_servers.local-delegate]` sin marcadores, la
  escribió el usuario; ahora se pide confirmación en vez de pisarla. Sin terminal —CI, salida
  redirigida— se conserva y se sigue con el resto del plan; `--force-mcp-codex` la reemplaza sin
  preguntar. `uninstall` sí la retira sin preguntar: ahí es justo lo que se pidió.

### Changed
- **Los hooks de ruff en `pre-commit` pasan a ser locales** (solo desarrollo). Ejecutan el ruff
  del entorno del proyecto —el que fija `uv.lock` y el que corre el CI— en vez de descargar el
  suyo. Había **dos** versiones que se separaban en silencio: el hook estaba en 0.6.9 con el
  proyecto en 0.16.0, y formatean distinto un `assert x == y, "mensaje largo"`, así que el hook
  reformateaba, el `ruff format --check` del CI lo deshacía y el commit se abortaba. Subir el
  `rev` habría arreglado ese día y roto el siguiente, que es justo como se llegó a 0.6.9. De paso,
  `gitleaks` sube de `v8.18.4` a `v8.30.1`.
- **Cambio de comportamiento: el default deja de escribir en clientes que no existen.** Antes,
  sin flags, `install` equivalía a `--target all` y creaba `~/.codex/AGENTS.md` y
  `~/.codex/config.toml` en máquinas sin Codex. `--target` se conserva con su semántica exacta
  —incluido `all`, que sigue forzando los dos— y es la vía para el comportamiento anterior; lo
  que no se admite es combinarlo con `--clients`, que termina en error de uso sin escribir nada.

### Fixed
- **El header del dashboard enseñaba el icono anterior a la marca única.** Ahí había un SVG
  dibujado a mano, así que al unificar la marca se actualizó el favicon —el que sirve
  `/favicon.svg` y usa la landing— y el header se quedó con el viejo: el panel enseñaba una marca
  y su propia pestaña otra. Ahora se **inyecta** el mismo fichero (`resources/brand/favicon.svg`)
  y no pueden volver a separarse; hay un test que lo comprueba. La captura del README se regeneró
  en consecuencia.
- **`install --home` y `uninstall --home` ya no escriben fuera del HOME simulado.** El camino
  preferido para registrar el MCP es `claude mcp add-json --scope user`, que escribe **siempre**
  en el `~/.claude.json` del usuario real e ignora `--home`: instalando duplicaba configuración y
  desinstalando la borraba de verdad. `update` ya lo había corregido; `install` arrastraba el
  defecto, y la suite no podía verlo porque todas sus pruebas desactivaban ese camino.

### Removed
- **`docs/recipes/update_agents.py`.** Su trabajo lo hace ahora `local-delegate install --agents`,
  que sí viaja en el paquete y llega a la máquina donde están los subagentes.
- **`scripts/update_to_latest.sh`** (solo desarrollo). Había quedado reducido a un envoltorio de
  tres líneas que delegaba en `local-delegate update`, y mantener una segunda puerta de entrada al
  mismo comando obliga a acordarse de ella. La vía es `local-delegate update`, que además es la
  única que llega a la máquina que hay que actualizar: `scripts/` no viaja en el paquete.

## [0.17.0] - 2026-07-30

### Added
- **`local-delegate update`: un subcomando que revisa, completa, actualiza y deja el daemon
  arriba.** Sustituye a `scripts/update_to_latest.sh`, que solo cambiaba un número de versión y
  que además **nunca llegaba a la máquina que debía actualizar**: el wheel no empaqueta
  `scripts/`. Ahora el diagnóstico es el mismo que ve `doctor` —consume `checks.run_all`, sin una
  segunda definición de «estar a punto»— y lo que aporta el módulo nuevo es decidir qué se repara
  y controlar el ciclo de vida del daemon. Reinicia por el mecanismo registrado en cada sistema
  (tarea programada, LaunchAgent o `systemd --user`) y **verifica que el pid cambió**; si no hay
  ninguno registrado, cae a terminar y relanzar. Acepta `--dry-run`, `--home`, `--version`,
  `--restart-backend` y `--no-restart`.
- **El backend de inferencia no se toca al reiniciar el daemon.** Son dos procesos distintos y
  reiniciar llama-swap descargaría los modelos de la VRAM; hay que pedirlo con
  `--restart-backend`, que además no intenta nada si el backend es remoto y exige que el proceso
  del puerto se llame `llama-swap` antes de mandarle una señal.
- **`install` en modo `http` termina dejando el daemon arriba**, que es coherente con lo que
  acaba de escribir: la entrada MCP apunta a un servicio que tiene que existir.
- **`docs/wiki/Daemon.md` gana las recetas completas de macOS (LaunchAgent) y Linux
  (`systemd --user`)**, con los nombres canónicos que busca `update`. Un test falla si el módulo
  y la wiki se separan.
- **Una sola marca para la landing y el dashboard.** Hasta ahora eran dos iconos distintos —la
  landing con un glifo amarillo, el dashboard con un chip esmeralda—, y encima el amarillo es el
  color que el propio CSS de la landing declara como «de señal, rutas, no marca». Ahora hay un
  icono nuevo (un corchete de terminal abrazando el chevrón de delegación: «lo que entra aquí se
  queda aquí») y vive en **un solo fichero**, `resources/brand/favicon.svg`, que el dashboard
  sirve y la landing copia. Un test compara las dos copias byte a byte.
- **La landing declara Open Graph y Twitter Cards completas.** Antes tenía tres etiquetas `og:*`
  y ninguna de Twitter, así que el enlace compartido salía sin imagen. Ahora van `og:url`,
  `og:site_name`, `og:locale` (+ el inglés como alternativo), la imagen con sus medidas y texto
  alternativo, `canonical`, `theme-color` y `twitter:card=summary_large_image` — sin esa última,
  la imagen se recorta a un cuadrado diminuto.
- **Imagen social propia** (`site/og-image.png`, 1200×630) con el diagrama de conmutación que ya
  es la tesis de la página: la troncal baja entera y la rama a la nube se queda a medias. El PNG
  es un binario que no se puede revisar en un diff, así que **se versiona el HTML que lo genera**
  (`site/og-image.src.html`, con el procedimiento de regeneración dentro) y un test lee la
  cabecera del PNG para comprobar que mide de verdad lo que declaran los metadatos.
- **`build_site.py` ya no publica los ficheros fuente** (`*.src.html`): son la fuente revisable de
  un artefacto, no páginas del sitio. Mismo criterio por el que se publica `site/` y no `docs/`.

- **La landing del proyecto vive en `site/` y se publica sola en GitHub Pages.** Un workflow
  (`pages.yml`) la despliega en cada push a `main` que la toque. Se publica un directorio propio y
  no `docs/`, que guarda la wiki, las recipes y `plans/`: servir esa carpeta entera pondría todo eso
  en una URL pública sin que nadie lo haya decidido.
- **El número de versión de la página no se escribe a mano.** La landing trae un marcador
  `__LD_VERSION__` y `scripts/build_site.py` lo sustituye por lo que declare `pyproject.toml` al
  desplegar. Ya había cuatro copias de ese número en el repo; esta habría sido la quinta, y en el
  prototipo llegó a mentir con la primera release. Un test falla si alguien escribe una versión
  literal en la página.

- **La landing pasa el examen de un checker de OpenGraph, menos en lo que ese checker se
  equivoca.** Siete avisos, seis reales. Ahora sirve `apple-touch-icon.png` (180×180) y
  `favicon-32x32.png` —rasterizaciones del MISMO `favicon.svg` canónico, con su fuente
  revisable en `site/icon.src.html`—, porque iOS no usa el SVG para la pantalla de inicio y
  sin PNG hace una captura de la página. Declara además `twitter:site` y `twitter:creator`,
  un `site.webmanifest` honesto (`display: browser`: esto no es una PWA y el manifest no
  finge que lo sea) y datos estructurados JSON-LD de tipo `SoftwareApplication` —no la
  `WebPage` genérica que sugería el informe—, que es el vocabulario con el que un buscador
  puede hacer algo con un programa gratuito y MIT. La `og:description` baja de 213 a 149
  caracteres reutilizando la de Twitter: por encima de 160 las plataformas truncan, y dos
  textos que dicen lo mismo acaban separándose. **El séptimo aviso se descartó**: decía que
  el `canonical` apunta a otra URL, pero se analizó la dirección sin barra final y GitHub
  Pages responde 301 justo hacia la que el `canonical` ya declara. Ninguna ruta nueva es
  absoluta —los snippets del informe lo eran, y en un Pages *de proyecto* apuntan fuera del
  repo—, y hay un test que lo vigila.

### Fixed
- **`update --home <simulado>` ya no escribe en la configuración real del usuario.** El registro
  del MCP en Claude Code se hace con `claude mcp add-json --scope user`, que escribe siempre en el
  `~/.claude.json` de verdad ignorando el HOME que se le pase. Se descubrió al comprobar la
  idempotencia: la segunda pasada volvía a planificar la misma acción —el probe seguía viendo
  vacío el árbol simulado— mientras la configuración real sí se había reescrito.
- **El registro de comprobaciones decía que tenía once elementos y tiene doce.** `cli.path` entró
  en el PR #61 y el texto quedó desfasado en cuatro sitios; se llegó a planificar sobre ese dato
  falso. Ahora hay un test que compara las cuatro afirmaciones contra `len(CHECKS)`.
- **El titular de la landing ya no resalta «la nube» con el amarillo de la vía local.** En esa
  paleta el amarillo significa una sola cosa —la vía que se toma, tu máquina— y el titular dice
  justo lo contrario de la nube: pintarla de amarillo, y encima subrayarla con un trazo de 6px, la
  señalaba como el camino bueno. Ahora el resalte cae solo sobre «la nube» y va en el gris de la
  vía cara, la misma decisión que ya estaba tomada en la tarjeta social. Un test ata las dos cosas.

### Security
- **El paquete publicado deja de traer un instalador que descargaba código de la red y lo
  ejecutaba.** `scripts/install_claude_code_hooks_macos.sh` bajaba cuatro `.py` de
  `raw.githubusercontent.com` con `curl`, los registraba en `~/.claude/settings.json` y los
  ejecutaba acto seguido, sin verificar hash ni firma. No estaba roto: estaba **congelado en el tag
  `v0.10.0`** y seguía sirviendo hooks de seis versiones atrás. Nadie lo referenciaba, y su función
  ya la cumple `local-delegate install` desde `resources/hooks/`, sin tocar la red. Se borra sin
  sustituto.
- **`scripts/` sale del sdist.** El wheel nunca lo llevó, pero el sdist publicaba el repositorio
  entero —124 entradas— y es lo que analizan los auditores de cadena de suministro. El taller
  (release, bump de versión, canarios, handshake de instalación) no lo ejecuta quien instala el
  paquete. Los dos tests que cargan un script del taller se saltan cuando `scripts/` no está, y la
  condición mira el **directorio** y no el fichero: si el directorio está pero el script no, eso es
  un borrado accidental y la suite tiene que fallar, no callarse.

## [0.16.0] - 2026-07-30

### Fixed
- **`local-delegate --help` arrancaba el servidor MCP y se colgaba.** El despacho del binario
  comparaba el primer argumento contra una lista literal de siete subcomandos, y todo lo que no
  estuviera en ella caía al servidor MCP stdio a esperar por stdin: `--help` no imprimía nada,
  `-h` tampoco, y un subcomando mal escrito (`doctro`) se quedaba clavado en vez de decir «invalid
  choice». Ahora la frontera es una sola: **con argumentos es un CLI, sin argumentos es un servidor
  MCP stdio**, y de los argumentos responde el parser, que es quien sabe qué subcomandos existen.
  La invocación sin argumentos —la que usan Claude Code y Codex— no cambia.
- **La lista de subcomandos estaba escrita tres veces**: la que decidía el despacho, una copia
  muerta que no leía nadie, y las llamadas reales al parser. Queda solo la última, así que añadir
  un subcomando ya no exige darlo de alta en ningún otro sitio.

### Changed
- Escribir `local-delegate` a secas en una terminal avisa **por stderr** de que está arrancando el
  servidor MCP stdio y señala `local-delegate --help`. Solo cuando stdin es una TTY; con una
  tubería —o sea, bajo un host MCP— no se imprime nada. El servidor arranca igual en ambos casos.
- La descripción de `--help` ya no dice que el CLI sea solo para los groups de llama-swap.

## [0.15.0] - 2026-07-30

### Added
- **El `doctor` comprueba que `local-delegate` exista como comando.** Toda la documentación manda
  correr `local-delegate <algo>`, pero la instalación recomendada (`uvx local-delegate-mcp
  install`) **no deja ese comando en ninguna parte**: `uvx` monta un entorno efímero y lo borra al
  terminar. El andamiaje quedaba perfecto y el primer comando de la doc respondía «command not
  found». Ahora sale `[FALT]` con el arreglo (`uv tool install local-delegate-mcp`), y el propio
  `install` lo avisa al terminar en vez de dejar que lo descubras.
- **El `doctor` avisa si el daemon sirve una versión distinta de la instalada.** Un daemon es un
  proceso largo: tras actualizar sigue corriendo el código con el que arrancó, y los clientes
  hablan con la versión vieja sin que nada lo diga — el síntoma es «actualicé y el arreglo no
  está». Ahora es `[WARN]` con la comparación explícita.

## [0.14.0] - 2026-07-30

### Fixed
- **El instalador dejaba los hooks rotos en Windows, y con `UserPromptSubmit` eso bloquea todos los
  prompts del usuario.** El comando se registraba como `python C:\Users\...\hook.py` sin comillas;
  Claude Code lo entrega a un shell, que interpreta cada `\` como escape y lo borra, así que al
  intérprete le llegaba `C:UsersYohan.claudehooks...` y el hook moría con «can't open file». Ahora
  la ruta va **siempre entre comillas y con barras `/`** —Python las acepta en Windows—, que
  funciona en sh, cmd y PowerShell. Si te pasó: borra las entradas de local-delegate de
  `~/.claude/settings.json` y reinstala con esta versión.
- **`doctor` daba por CAÍDO un backend vivo que respondía 401.** Ahora distingue «no responde» de
  «responde 401/403 — está arriba y falta la credencial en este entorno», que se reporta `[ -- ]`
  en vez de mandarte a arrancar un servicio que ya está corriendo.

### Added
- **`doctor` ve por fin el sistema entero, no solo el backend.** Nace un registro único de
  comprobaciones (`checks.py`) con las **once** piezas del andamiaje —clientes, hooks copiados,
  hooks registrados, skill, memoria, entradas MCP de Claude y Codex, daemon, `/models` y las dos
  versiones del backend—, cada una con un `probe` **sin efectos**. Hasta ahora cada subcomando
  sabía un pedazo: `doctor` solo miraba el backend, `install` escribía sin verificar y nadie
  miraba el daemon. Cuatro estados (`[ OK ]`, `[WARN]`, `[FALT]`, `[ -- ]`) y, cuando algo falta,
  la línea de abajo dice qué comando lo arregla. Nuevo flag `--home DIR` para diagnosticar contra
  un HOME simulado.
- **Lo que no se pudo comprobar sale `[ -- ]`, nunca «falta».** Un cliente que no está instalado o
  un archivo sin permisos no son una ausencia: reportarlos como falta llevaría a que un arreglo
  automático sobrescribiera configuración ajena. `[ -- ]` no cuenta para el exit code, que
  conserva su semántica de siempre (0 sin avisos, 1 con al menos uno).
- **El dashboard mide ahora el coste, no solo el ahorro.** Nuevo KPI **Coste local** con los tokens
  de entrada que consumió de verdad el backend sumando **todas** las llamadas, y el KPI de
  delegaciones muestra al lado las **llamadas reales al backend**. Hasta ahora N llamadas se
  registraban como un evento y el panel no distinguía una delegación resuelta en una llamada de una
  que quemó la GPU dieciséis veces: el dato (`chunks`, `tokens_in`) ya estaba en el log y nadie lo
  leía. `/api/stats` expone `backend_calls`, `tokens_local_input` y `estimated_events`.

### Changed
- **Las cuentas usan el token real que reporta el backend**, no la estimación `chars ÷ 4`, que ahora
  es solo el respaldo para cuando el backend no da `usage`. El panel indica cuántos eventos del rango
  hubo que estimar. Medido sobre un log real, la estimación se desviaba entre **+8 %** y **+613 %**
  según la tool.
- **Los KPIs se sirven de `/api/stats` en vez de recalcularse en el navegador**: una sola
  implementación de la contabilidad. De paso cierra una incoherencia latente — el panel los sumaba
  sobre la lista de eventos **topada a 5000** mientras mostraba al lado el total real, así que en
  rangos grandes **subestimaba**.
- El **ahorro de contexto no cambia de definición** para texto: sigue siendo el contenido leído
  server-side contado **una vez** aunque se trocee. El trabajo extra de trocear lo paga la GPU, no
  el contexto de Claude, y por eso vive en el KPI de coste.

### Fixed
- **`local_describe_image` inflaba el ahorro ×46.** Su `chars_in` son **bytes de la imagen**, y el
  dashboard los dividía entre 4 como si fueran caracteres de texto: un solo PNG aportaba más ahorro
  fantasma que todo el resto del log junto. El evento declara ahora `input_unit: "bytes"` y esos
  casos se contabilizan con el token real. **El KPI «Contexto conservado» bajará** al aplicarse la
  corrección: es el arreglo de un defecto, no una regresión.

## [0.13.1] - 2026-07-29

### Changed
- **El panel «En curso» del dashboard ya no se queda en blanco cuando no hay nada corriendo:**
  enseña la **última delegación terminada** con cuánto hace, su tool, su modelo, su duración y el
  tamaño de la entrada, y el contador sube en vivo. Antes solo mostraba lo que se estaba
  ejecutando **en ese instante**, y como una tarea mecánica dura 2-4 segundos, el panel estaba
  vacío casi siempre: se delegaba, terminaba, y quien miraba el dashboard un momento después no
  veía **nada** — parecía que no había pasado. Se comprobó grabando el DOM durante una delegación
  real de 3,4 s. (El refresco al volver a la pestaña ya existía; el problema no era ese.)

### Fixed
- **`local_extract` con `path` devolvía siempre un error en vez de los datos.** La línea de ahorro
  («leído server-side: N chars…») se anexaba al texto del resultado, y como esta tool **parsea** su
  salida, ese sufijo convertía un JSON perfecto en uno imparseable: la respuesta acababa siendo
  `{"_local_delegate": {"error": "respuesta no parseable como JSON", …}}`. Afectaba justo al modo
  que ahorra contexto —el que vale la pena usar— y no al de `text`, que es por donde pasaban
  **todos** los tests de esa tool; de ahí que nadie lo viera. El dato de ahorro no se pierde: pasa a
  `_local_delegate.leido_server_side`, que es donde va lo que no son datos. Se apareció usando el
  propio MCP para revisar esta documentación.

### Changed
- **Revisión completa del README y la wiki.** Lo que estaba mal: el README recomendaba fijar
  `local-delegate-mcp==0.11.0` para el rollout remoto, y ese consejo hoy **rompe la instalación**
  —las versiones anteriores a la 0.12.2 piden `mcp` sin techo y mueren con el SDK 2.x—; había dos
  párrafos seguidos explicando lo mismo del map-reduce; la tabla de versiones probadas seguía en
  0.11.0; los ejemplos de configuración remota fijaban esa misma versión; y dos links internos
  estaban rotos. Lo que faltaba: Python 3.11+ en los requisitos, el subcomando `benchmark` —que no
  estaba documentado en ninguna parte—, y en *Troubleshooting* los tres fallos que este proyecto sí
  ha tenido (`Connection closed` por un major de dependencia y dónde está el traceback de verdad,
  el `421` del SDK 2.x fuera de loopback, y el dashboard enseñando gráficos viejos por la caché de
  24 h). *Publishing* recoge ahora `bump_version.py`, el CI completo con `install-smoke` y
  `vendor-audit`, y el paso de regenerar la captura del README.

## [0.13.0] - 2026-07-29

### Changed
- **Migración al SDK `mcp` 2.x.** El import pasa de `mcp.server.fastmcp.FastMCP` a
  `mcp.server.mcpserver.MCPServer`, y el daemon fija la ruta del MCP con
  `streamable_http_app(streamable_http_path=…)` porque el major sacó los campos de transporte de
  `Settings`. Las 11 tools conservan nombre, firma y salida: **la equivalencia es el criterio de
  éxito**, así que esta entrega no añade ninguna capacidad de las que 2.x trae. El techo se sube a
  `mcp>=2,<3` en vez de quitarse: la lección de la 0.12.1 fue que un rango sin techo es una bomba
  de tiempo, no que ese techo concreto sobrara.
- **Una sola librería HTTP: `httpx` sale y entra `httpx2`.** El SDK 2.x usa `httpx2`, y mantener el
  cliente propio en `httpx` habría dejado las dos instaladas para siempre. `httpx2` es de pydantic
  y marca 100 en las cinco dimensiones de Socket. Como efecto colateral, `respx` sale de las
  dependencias de desarrollo —declara `httpx>=0.25.0` y no soporta `httpx2`—: su sitio lo ocupa
  `tests/backend_mock.py`, construido sobre `httpx2.MockTransport`. Los 233 tests siguen ahí.

- **`local_extract` devuelve un objeto validado, no una cadena con JSON dentro.** Quien llamaba
  tenía que hacer un `json.loads` del resultado —y antes limpiar el aviso de truncamiento, que iba
  como texto **delante** del JSON y lo hacía imparseable—. Ahora las claves son exactamente las
  pedidas, y los dos casos que no son datos viajan bajo la clave reservada `_local_delegate`:
  `{"truncado": true, "aviso": …}` cuando hubo que recortar la entrada, y `{"error": …, "crudo": …}`
  cuando el modelo no devolvió JSON o el backend falló. **Cambio de contrato**: quien parseara la
  salida a mano debe quitar ese paso. Los clientes que no leen salida estructurada siguen recibiendo
  el JSON como texto, así que para ellos no cambia nada.
- **Las 11 tools se declaran como de solo lectura y de dominio cerrado** (`annotations`), y el
  servidor se presenta con `title`, `description` y `website_url`. Las anotaciones son las mismas
  para todas porque todas son de la misma naturaleza: ninguna toca los datos de quien llama —el log
  de uso es contabilidad interna del servidor— y ninguna sale a un mundo abierto, solo al endpoint
  configurado y a los archivos bajo las raíces permitidas.

### Fixed
- **El handshake ya dice qué versión de `local-delegate` corre.** `serverInfo.version` reportaba la
  versión **del SDK**, de modo que un `initialize` no servía para saber qué versión del paquete
  había enfrente. Ahora el server la declara con el `version=` que acepta `MCPServer`.

## [0.12.4] - 2026-07-29

### Changed
- **Chart.js sube de 4.4.1 a 4.5.1**, dos minors de atraso que el vigilante nuevo sacó a la luz en
  su primera corrida. Es el estreno del proceso, y funcionó de punta a punta: el aviso lo dio el CI,
  la copia se bajó del **tarball oficial de npm** —no de un CDN— y se verificó byte a byte, OSV no
  conoce vulnerabilidades para 4.5.1, y el dashboard se comprobó a ojo antes y después (mismos seis
  gráficos, cero errores de consola). Se actualiza también `chart.js-LICENSE.md`: sigue siendo MIT,
  cambia el rango de años del copyright.
  De paso caen **dos sitios que todavía clavaban la versión a mano** —un assert de
  `tests/test_metrics.py` y los tests de versión del vigilante—, que ahora la leen del manifiesto.
  Era exactamente el problema que `vendor.json` vino a resolver, y solo se ve cuando actualizas.

### Added
- **El JavaScript vendorizado deja de estar sin vigilancia.** `resources/vendor/` son 205 KB de
  Chart.js que ninguna herramienta miraba: Dependabot solo ve manifiestos, CodeQL analiza el
  Python y Socket cubre dependencias declaradas. No había ni un hash registrado, así que un cambio
  en ese fichero no dejaba rastro y un CVE publicado mañana no avisaba a nadie. Ahora hay un
  manifiesto (`resources/vendor/vendor.json`, que viaja en el wheel y es la **fuente de verdad de
  la versión**), un `scripts/check_vendor.py` de **solo stdlib** y un workflow propio
  `vendor-audit.yml` que corre en cada PR y en un cron semanal —los CVE se publican cuando les
  toca, no cuando hay PRs—. **Rompen el CI** un hash que no cuadra y una vulnerabilidad confirmada
  por OSV.dev; **solo avisan** que exista una versión más nueva y que OSV o npm no respondan: un CI
  que se pone rojo porque alguien publicó algo, o porque un servicio ajeno está caído, se acaba
  ignorando. El manifiesto documenta además la trampa que hace perder una tarde a quien verifique
  a mano: jsDelivr antepone a veces un banner propio de 274 bytes, así que comparar el hash contra
  su URL puede dar distinto sin que nada esté adulterado. Nada de esto entra en el runtime del
  paquete. El vigilante se estrenó con 4.4.1 —una versión de estado conocido— y su primer encargo
  fue subirla, que es el cambio de arriba.

### Fixed
- **`scripts/bump_version.py` se caía en la consola de Windows.** Imprime un `→` para marcar qué
  archivos cambia, y en una consola cp1252 —lo normal en Windows— eso es un `UnicodeEncodeError`
  que aborta el bump. Se descubrió preparando esta misma versión. Falla imprimiendo y no
  escribiendo, así que nunca dejó un bump a medias, pero un release que se cae con un traceback de
  codificación invita a hacer el bump a mano, que es justo lo que ese script existe para evitar.
- **`.gitattributes` impide que git normalice los finales de línea del contenido vendorizado.** Con
  `core.autocrlf=true` —el valor por defecto de Git for Windows— el checkout convertía los LF del
  blob de Chart.js en CRLF: 205 139 bytes en vez de 205 125. Un wheel construido en esa máquina
  llevaría un JavaScript distinto del que se publica desde Linux, y la comprobación de integridad
  nueva fallaría en cualquier clon de Windows sin que nadie hubiera tocado nada.

## [0.12.3] - 2026-07-29

### Changed
- **`platformdirs` y `filelock` quedan acotadas por debajo del major siguiente** (`<5` y `<4`). Para
  quien instala, el efecto es solo futuro: cuando salga `platformdirs` 5 o `filelock` 4, una
  instalación nueva se quedará en la serie que el proyecto probó en vez de saltar a ciegas. Ninguna
  instalación existente cambia de resolución, porque los techos van por encima de lo que ya se usa.
  Es la misma lección de la 0.12.1, generalizada: el wheel publicado es inmutable y resuelve libre
  **para siempre**, así que `install-smoke` —que corre cuando corre el CI— no puede cubrir un major
  que salga después del release; el techo, que viaja dentro del wheel, sí.
  `fastapi`, `uvicorn` y `httpx` **no** llevan techo, y el porqué de cada una está junto a su línea
  en `pyproject.toml`. El criterio completo, con su alcance y su coste, está en
  `docs/wiki/Repo-hardening.md`.

### Added
- **`scripts/release.py`: un comando para todo el release.** Construye, crea la GitHub Release con
  las notas sacadas de la sección del `CHANGELOG.md`, le adjunta wheel y sdist, y crea el tag que
  dispara `publish.yml`. Antes el tag se hacía a mano y dejaba fuera dos pasos que había que
  recordar cada vez —adjuntar los artefactos y crear la Release, que el workflow **no** crea—; en
  la 0.12.2 se olvidaron los dos. Aborta antes de tocar nada remoto si la versión no está en los
  tres archivos, si `main` no está sincronizada con el remoto, o si el tag o la release ya existen:
  **PyPI es inmutable** y publicar mal no se deshace. Tiene `--dry-run`.

## [0.12.2] - 2026-07-28

### Fixed
- **El paquete dejó de arrancar con el SDK `mcp` 2.0.0.** El SDK publicó un major que elimina
  `mcp.server.fastmcp` (el módulo pasó a `mcp.server.mcpserver`), y `local-delegate-mcp` declaraba
  `mcp>=1.2` **sin techo**: `uvx` resolvía al major nuevo y el proceso moría en el import antes de
  poder hablar MCP. El cliente solo enseña `MCP error -32000: Connection closed`, que es el
  síntoma del proceso muerto, no la causa — **el traceback real está en el `Server stderr`** del
  log del cliente (en macOS, `~/Library/Caches/claude-cli-nodejs/<proyecto>/mcp-logs-local-delegate/`).
  Afectaba a **toda instalación nueva** de la 0.12.1 en cualquier sistema. La dependencia queda
  acotada a `mcp>=1.2,<2`; migrar a la API 2.x es un cambio aparte. Quien aplicara el workaround
  `--with "mcp<2"` puede retirarlo, pero no está obligado.

### Added
- **Job `install-smoke` en el CI: el paquete construido se instala con resolución libre y se le
  exige un handshake MCP real.** Es el único job que **no** usa `uv.lock`, y esa es su razón de
  ser: el lock fija versiones buenas conocidas y por eso el CI estuvo verde mientras el paquete
  publicado estaba roto para todo el mundo. Instala con `--refresh` y `--resolution highest`
  porque un entorno limpio no implica caché limpia, y un check que no puede fallar no vigila nada.
  Cubre también al resto de dependencias: si cualquiera publica un major que rompa el import, este
  job lo detecta antes que un usuario.
- `scripts/check_install_handshake.py`, que hace esa comprobación y devuelve códigos de salida
  distintos para un fallo de import (regresión de dependencia) y uno de red o de arranque.
- **`setup_repo_security.sh` sirve para cualquier repositorio.** Los checks requeridos dejan de
  estar hardcodeados: `--checks "a|b|c"` (separador `|`, porque los nombres de job llevan comas y
  paréntesis) o `--check` repetible, y `--no-code-scanning` para repos sin CodeQL, donde exigir
  esa regla bloquearía los PR. Antes de aplicar **comprueba que alguien reporta cada check** y
  aborta si no: exigir uno que nadie publica deja todos los PR esperando para siempre. La
  comprobación mira la rama por defecto y el PR más reciente, y consulta *check-runs* **y**
  *commit statuses* — Actions publica lo primero, integraciones como Vercel lo segundo, y
  mirando solo check-runs `Vercel` parecía no existir.

### Changed
- `scripts/setup_repo_security.sh` protege **`~DEFAULT_BRANCH`** en vez de la rama literal —la
  regla sigue a la rama por defecto y no se queda protegiendo un nombre viejo si se renombra— y
  añade la regla **`code_scanning`**: que el job de CodeQL termine en verde no basta, puede acabar
  bien habiendo encontrado una alerta. Las dos mejoras vienen de comparar con el ruleset que ya
  tenía `angular-template-project`, al alinear los tres repos.

## [0.12.1] - 2026-07-27

### Fixed
- **Los estados vacíos del dashboard usaban otra tipografía.** `.empty` no declaraba
  `font-family`, así que heredaba la sans del `body` mientras todo su entorno —nombres de
  modelo, badges, chips, tabla, pie— va en monoespaciada. Se veía sobre todo en «sin datos
  (requiere llama-swap ≥ v236)», y el mismo panel llegaba a enseñar **dos** estados vacíos con
  tipografías distintas, porque el de tools usa `.tchip`, que sí la declara. Afectaba a los
  ocho estados vacíos del panel.

### Added
- **`scripts/update_to_latest.sh`**: pone este cliente en la última versión publicada. Pensado
  para la máquina que usa `uvx` con la versión fijada —la Mac que apunta al backend de la PC—,
  donde cada release obligaba a editar el pin a mano en `~/.claude.json` y `~/.codex/config.toml`.
  Consulta PyPI, cambia **solo** el número de versión (con copia `.bak`), precarga la caché de
  `uvx` y comprueba que arranca. Idempotente, con `--dry-run`, y no toca la API key ni ninguna
  otra entrada MCP. Si no hay pin, lo dice y no toca nada: `uvx` ya resuelve la última.

## [0.12.0] - 2026-07-27

### Added
- **`local_summarize` y `local_lint_summary` ya no truncan la entrada: hacen map-reduce.** Un
  documento que no cabe en el modelo se resume por partes y luego se resumen los resúmenes,
  jerárquicamente si hace falta (tope de 3 niveles). Antes se cortaba en
  `max_chars_for(modelo)` con un aviso, o sea que se resumía el principio y el resto se
  descartaba — en un log de CI eso significa perderse justo los errores del final, que suelen
  ser los que importan. El chunking de la 0.11.0 resolvía el caso de *transformar* (traducir,
  reescribir), donde concatenar las salidas es correcto; *reducir* pide otro diseño. Como allí:
  N llamadas, **un** evento de log con `chunks: N` y el progreso visible en «En curso».
  Verificado con un documento de 145.584 caracteres, procesado entero en 16 pasadas.

### Changed
- La documentación del backend remoto fija ya **0.11.0** en vez de 0.10.0: el rollout controlado
  de la Mac pasa a la versión vigente.
- **El CI corre los tests en Linux, Windows y macOS.** El paquete es multiplataforma de verdad
  —rutas, locks entre procesos y llamadas a Win32 por ctypes— y hasta ahora solo se probaba en
  Ubuntu: la fuga de handles que arregló la 0.11.0 era **exclusiva de Windows** y ningún job
  podía verla. El lint, el formato y la validación del JS siguen corriendo una sola vez, en un
  job aparte, porque su veredicto no depende del sistema.

### Added
- **`scripts/dev/`**: los bancos de prueba que la suite automática no cubre — un backend
  OpenAI-compatible falso y lento (para ver el panel «En curso» de verdad y ejercitar el
  chunking sin GPU), un comprobador del dashboard con la zona horaria forzada vía Playwright, y
  el procedimiento del instalador contra un HOME simulado. Se habían montado durante el
  desarrollo de la 0.11.0 y se perdieron al cerrar la sesión; reconstruir un banco de pruebas
  es la forma más fiable de acabar no verificando nada.

### Fixed
- **El instalador reescribía entero el `CLAUDE.md` del usuario en Windows.** `write_text` usa el
  terminador de línea de la plataforma, así que añadir el bloque de la regla de delegación a un
  archivo guardado en LF lo convertía a CRLF: el diff salía completo en rojo y, en un archivo
  compartido entre una Mac y un Windows, generaba conflictos. Ahora se escribe con el
  terminador que el archivo ya tenía, y `uninstall` vuelve a dejarlo **byte a byte** como
  estaba (verificado en Windows, no solo en Linux). Afectaba también a `settings.json` y al
  `config.toml` de Codex.
- Los archivos con `#!` (los tres hooks empaquetados y `scripts/bump_version.py`) no tenían el
  bit de ejecución en git. Solo se nota en sistemas POSIX —en Windows ese bit no existe, así
  que un `ruff check` local no puede verlo— y rompía el lint del CI.
- **ruff 0.16.0** (solo desarrollo). Promueve a estables reglas que sacaban 79 avisos en código
  hoy limpio; se aplican los arreglos que son mejora real (`datetime.UTC`, `re.MULTILINE`,
  `removeprefix`, `typing.Self` en los `__enter__`, `fromisoformat` sin el reemplazo de `Z` que
  3.11 ya no necesita) y se **ignoran con su motivo** las que chocan con decisiones deliberadas:
  `BLE001`/`S110` (diagnóstico, sysinfo e instalador son best-effort y nunca deben lanzar) y
  `PLW1510` (`subprocess.run` comprueba el returncode a mano para dar un mensaje propio). El
  formateador excluye los `.md`: 0.16 formatea los bloques Python embebidos y reescribía
  documentación histórica.

### Fixed
- **El origen del cómputo mentía detrás de un túnel.** `backend_origin()` clasifica por el host
  de `BASE_URL`, así que un `ssh -L 9292:…` o un port-forward de Tailscale —el backend remoto
  visto en `127.0.0.1`— se reportaba como **cómputo local**, justo en la topología Mac→PC que el
  proyecto recomienda. Un túnel es transparente por diseño y no hay forma fiable de detectarlo,
  así que se añade `LOCAL_DELEGATE_BACKEND_ORIGIN=local|remote` para declararlo; `auto` (el
  default) mantiene la heurística de siempre y un valor inválido cae a `auto` en vez de romper
  el arranque.

## [0.11.0] - 2026-07-27

### Added
- **Publicación automática en el registro oficial de MCP.** El tag `vX.Y.Z` ya publicaba en PyPI;
  ahora encadena un job que publica también `server.json` con `mcp-publisher login github-oidc`
  (sin secretos: el registro valida el namespace contra el token OIDC del workflow). Antes de
  tocar nada se comprueba que el tag, `pyproject.toml` y **las dos** versiones de `server.json`
  coinciden, y antes de publicar el descriptor se espera a que PyPI sirva la versión — el
  registro valida que el paquete exista. La coherencia de versiones se comprueba además en cada
  PR (`tests/test_release_metadata.py`).
- **`scripts/bump_version.py`:** sube la versión en los **cuatro** sitios donde vive
  (`pyproject.toml`, las dos de `server.json` y `uv.lock`) de una sola vez, y regenera el lock.
  Los guardarraíles anteriores solo *detectan* un bump a medias —y el histórico dice que pasa:
  en la 0.8.1 el lock se quedó en 0.7.0—; este lo evita. `--check` verifica la coherencia en
  local antes del push (incluido `uv.lock`, que ningún test miraba), `--dry-run` enseña el plan.
  Edita el texto en vez de reserializar, así el diff son cuatro líneas y no un reformateo.
- **`local-delegate install` / `uninstall`:** la instalación deja de ser solo el servidor MCP.
  Un comando registra la entrada MCP (Claude Code y Codex), copia los hooks consultivos a
  `~/.claude/hooks/local-delegate/` y los inscribe en `settings.json`, instala la skill
  `delegacion-local` y escribe un bloque gestionado con la regla de delegación en
  `~/.claude/CLAUDE.md` y `~/.codex/AGENTS.md`. Idempotente (marcadores `begin/end`, hooks
  desregistrados antes de reinscribirse), con `--dry-run`, backups `.bak`, exclusión por
  componente (`--no-hooks`/`--no-skill`/`--no-memory`/`--no-mcp`) y reversión completa. Los
  hooks, la skill y el bloque de memoria ahora viajan **dentro del paquete**
  (`src/local_delegate/resources/`).
- **Chunking de salida** en `local_translate` y `local_delegate`: las entradas largas se parten
  por límites naturales (headers Markdown → párrafos → líneas → corte duro) y se procesa un
  trozo por llamada respetando `max_tokens`, concatenando en orden y reponiendo el separador
  original en cada costura. Un documento de 20 000+ caracteres vuelve **completo** en vez de
  cortado con `[salida truncada]`; si un trozo aun así trunca, se vuelve a partir y se
  reintenta. La operación se registra como **un** evento con `chunks: N` y el panel "En curso"
  muestra el progreso `trozo i/N`. Configurable con `LOCAL_DELEGATE_CHUNK_CHARS`,
  `_CHUNK_MAX_TOKENS` y `_CHUNK_MIN_CHARS`; `local_delegate` acepta `chunk='auto'|'on'|'off'`.
- **Origen del cómputo en el log y el dashboard:** cada evento registra `backend`
  (`local`/`remote`, por el host del endpoint) y `backend_host`. El dashboard lo muestra en un
  donut nuevo, una insignia en el panel de backend, una columna en la actividad y agregados en
  `/api/stats`, así se distingue lo generado por el backend de esta máquina de lo generado con
  la GPU de otra (p. ej. la Mac usando la PC). Los eventos previos se muestran como `n/d`, no
  como locales. `local_status` también lo reporta.

### Security
- El repositorio incorpora CodeQL, Dependabot (dependencias y actions), `SECURITY.md` con canal
  privado de reporte, `CODEOWNERS` y `permissions:` de mínimo privilegio en los workflows.
  `scripts/setup_repo_security.sh` aplica de una vez lo que no puede versionarse: regla sobre
  `main` (PR obligatorio, CI en verde, sin force-push ni borrado), secret scanning con push
  protection, alertas de Dependabot y private vulnerability reporting.

### Changed
- **Chart.js se sirve desde el propio paquete** (`/vendor/chart.umd.min.js`) en vez de un CDN:
  el dashboard de una herramienta local-first ahora funciona sin conexión y no anuncia a un
  tercero que estás mirando tus métricas. La tipografía de marca queda como único recurso
  externo, es cosmética y se desactiva con `LOCAL_DELEGATE_WEB_FONTS=0`.
- El dashboard trabaja en la **zona horaria del equipo**: "Hoy" empieza a tu medianoche, las
  barras agrupan por tu día natural, el rango personalizado interpreta las fechas como locales
  y la tabla muestra tu hora (antes todo se calculaba en UTC, así que las delegaciones de la
  tarde/noche caían en el día equivocado o quedaban fuera de "Hoy"). El log sigue en UTC.
- El indicador de actividad tiene tres estados —`EN CURSO`, `EN VIVO`, `EN REPOSO`— y ya no
  depende del rango elegido ni del auto-refresco: se apoya en las delegaciones vivas y en el
  último evento de todo el histórico, se repinta cada segundo y descuenta el desfase entre el
  reloj del navegador y el del servidor. Los sondeos se refrescan al volver a la pestaña.
- `local_delegate` sube su techo de salida de 1024 a 2048 tokens.

### Fixed
- **Delegaciones en curso perdidas o fantasma:** `inflight.json` se publicaba a través de un
  temporal de nombre **fijo**, así que dos procesos MCP escribiendo a la vez (varias sesiones
  `stdio`, o una sesión y el daemon) se pisaban el temporal. Ahora el temporal lleva el pid.
- El sondeo del panel reescribía `inflight.json` cada 2 s aunque no hubiera cambios,
  compitiendo por el lock con las delegaciones reales; ahora solo se escribe si algo cambió y
  el sondeo nunca escribe sin el lock (una entrada recién registrada por otro proceso ya no
  puede perderse).
- Los hooks documentados usaban `{"type":"command","command":"python","args":[…]}`, formato que
  Claude Code no soporta: quedaban registrados pero **nunca ejecutaban** el script. El
  instalador y la recipe usan un único string de comando, y `install` **retira las entradas
  heredadas** de ese formato en vez de dejarlas como duplicados inertes.
- Si Chart.js no cargaba, el `Chart.register(...)` inicial abortaba el script del dashboard y se
  llevaba por delante KPIs, tabla, panel de backend e indicador de actividad. Ahora degrada a
  "sin gráficos" (además de servirse en local, con lo que el caso es ya improbable).
- `_pid_alive` en Windows llamaba a `OpenProcess` sin `restype`/`argtypes`, con lo que ctypes
  truncaba el HANDLE de 64 bits y `CloseHandle` recibía un handle inválido: el daemon filtraba
  un handle por cada sondeo del dashboard.

## [0.10.0] - 2026-07-23

### Added
- Topología remota recomendada **MCP local en Mac → backend llama-swap en PC**, con recipe de
  Tailscale Serve/HTTPS privado, Keychain/DPAPI, configuración de Claude Code y canary automatizado
  de 20 llamadas que valida auth, concurrencia, reinicio y un `path` exclusivo de macOS.
- `local-delegate benchmark`: runner reproducible para comparar modelos densos/MoE, contexto y
  offload sin promover automáticamente modelos al catálogo estable.
- `UserPromptSubmit` consultivo para intenciones mecánicas explícitas y telemetría metadata-only;
  suite A/B versionada para medir adopción y falsos positivos.
- `doctor --online` reporta edad de releases, compuerta de 7 días y hasta tres issues recientes con
  señales de crash/deadlock/regresión antes de recomendar un canary.

### Changed
- `LOCAL_DELEGATE_API_KEY` se aplica también a `/models`, `/running`, métricas del backend,
  autostart, doctor y benchmark; antes solo protegía `/chat/completions`.
- El piloto de hooks subió la adopción de 5/6 a 6/6 (+20% relativo). `UserPromptSubmit` y el flujo
  de lint quedan recomendados; `PreToolUse/Read` queda experimental y apagado por defecto porque
  avisó en 2/4 tareas negativas.
- Las versiones estables recomendadas continúan en llama-swap v238 y llama-server b9925: las
  releases más nuevas siguen en `HOLD` hasta cumplir soak y canary.

### Fixed
- La suite aísla `LOG_DIR`/`USAGE_LOG` por test para no contaminar la telemetría real del usuario
  con llamadas de fixtures.
- El sdist excluye configuración local de agentes (`.codex`), evidencia interna SDD, entornos y
  builds previos; esos directorios podían colarse aunque no estuvieran trackeados por Git.

## [0.9.0] - 2026-07-23

### Added
- **Daemon singleton HTTP:** `local-delegate serve` publica MCP Streamable HTTP en `/mcp` y el
  dashboard en `/` usando un único proceso persistente y un único puerto (default
  `127.0.0.1:9393`). Un lock por usuario evita daemons duplicados; `/api/daemon` expone estado,
  PID y URLs para diagnóstico. El transporte `stdio` sin argumentos se conserva compatible.

### Changed
- `check-llamaswap` e `init-llamaswap` rechazan por defecto modelos fuera de todos los `groups`,
  porque quedarían fuera del presupuesto de VRAM/RAM. `--allow-ungrouped` permite la exclusión
  deliberada con un aviso explícito.
- El autoarranque acepta `LLAMASWAP_WATCH_CONFIG=1` para añadir `-watch-config` cuando existe
  `LLAMASWAP_CONFIG`, evitando reinicios manuales en cambios futuros del catálogo o los grupos.
- Backpressure configurable con `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` (default `2`). En el
  daemon singleton el límite se comparte entre todos los clientes HTTP.

### Fixed
- El daemon puede ejecutarse con `pythonw.exe` en Windows sin consola visible: si el runtime no
  define `stdout`/`stderr`, usa `NUL` para que Uvicorn inicialice su logging sin fallar.
- El dashboard identifica el proceso servidor compartido como `DAEMON MCP`, evitando confundirlo
  con un proceso nuevo por cada sesión cliente.

## [0.8.1] - 2026-07-11

### Fixed
- Dashboard, panel «Backend local»: el estado **montado/loaded** de un modelo tardaba hasta 60 s
  en reflejarse porque el status loaded/unloaded (#901) solo se refrescaba vía `/api/status` (cada
  60 s). Ahora `GET /api/backend` incluye también `models: [{id, status}]` y el poll rápido (2 s) lo
  mantiene fresco, así un modelo recién cargado se marca «montado» casi al instante.
- Dashboard, panel «Backend local»: la columna de estado («frío»/«montado») no quedaba alineada
  entre filas — `.mstate` y `.mstatus` tenían ambos `margin-left:auto`, así que flexbox repartía el
  hueco y la posición dependía del ancho (variable) del badge de rol. Ahora la columna de estado y el
  badge tienen ancho fijo y se alinean en todas las filas.

## [0.8.0] - 2026-07-11

### Added
- **`local-delegate doctor`**: nuevo subcomando (opt-in, junto a `check-llamaswap`/
  `init-llamaswap`) que diagnostica la instalación del backend local. Detecta las versiones
  instaladas de `llama-server` (desde el `cmd` del `config.yaml`, con lectura de texto — funciona
  sin el extra `[llamaswap]`) y `llama-swap` (vía `LLAMASWAP_EXE` o el PATH), comprueba si el
  backend responde, y las compara contra las versiones probadas de esta release
  (`RECOMMENDED_VERSIONS` en `doctor.py`). Con `--online` consulta además la última release
  publicada en GitHub. Exit code `1` si hay actualizaciones sugeridas. Nuevo módulo `doctor.py`.
- Dashboard: panel **«Rendimiento del backend»** que muestra las métricas de actividad que
  llama-swap ≥ v236 persiste en SQLite (#898) — total de requests, tokens in/out, y percentiles
  (p50/p95) de tokens/segundo de generación y de prompt. Nuevo endpoint proxy
  `GET /api/backend/stats` (best-effort sobre `/api/metrics/stats` de llama-swap; degrada a «sin
  datos» con otro backend o una versión vieja).
- `init-llamaswap --store-path`: escribe `store.path` en el `config.yaml` para que las métricas
  de #898 sobrevivan a los reinicios de llama-swap (sin ella son in-memory).
- Nueva página de wiki **[Backend versions](docs/wiki/Backend-versions.md)**: versiones probadas
  de llama-server/llama-swap (b9925 / v238), estructura de workspace de referencia y guía de
  `local-delegate doctor`.

### Changed
- Dashboard y `local_status`: los modelos del backend ahora muestran su estado **loaded/unloaded**
  a partir del campo `status` de `/v1/models` (#901 de llama-swap, que lo expone como objeto
  anidado `{value: …}`, verificado en vivo). `GET /api/status` devuelve `backend.models` como
  `[{id, status}]` en vez de `[id]`. Degrada limpio con backends que no exponen `status` (Ollama,
  llama-swap < v236): `status` queda en `null` y simplemente no se muestra el badge.

## [0.7.0] - 2026-07-10

### Fixed
- Dashboard: el panel «En curso» nunca mostraba delegaciones activas si el navegador
  consultaba un proceso MCP distinto del que las ejecutaba (varias sesiones de Claude Code
  abiertas a la vez, o la web arrancada manualmente con
  `python -m local_delegate.web.metrics`) — el estado `inflight` vivía solo en memoria del
  proceso que ganaba el puerto 9393. Ahora `_inflight_start`/`_inflight_end`/
  `inflight_snapshot()` leen y escriben `LOG_DIR/inflight.json` bajo `FileLock`, así
  `/api/inflight` ve las delegaciones de **todas** las sesiones activas en la máquina, no
  solo la del proceso que sirve la web. Autolimpieza de entradas huérfanas (proceso muerto o
  con más de 30 min sin cerrarse) en cada lectura, sin hilo de fondo dedicado.
- Dashboard: el mensaje vacío «Sin delegaciones en curso» heredaba `Inter` en vez de
  `JetBrains Mono` como el resto del panel «Backend local» (badges, nombres de modelo,
  contador de tiempo).

### Added
- Dashboard: el modelo que está procesando una delegación ahora se marca en el panel
  «Backend local» (punto ámbar con pulso, estado «procesando») y la tool en uso se resalta
  en los chips de «Tools MCP disponibles», cruzando el modelo/tool de cada entrada de
  `/api/inflight` contra las filas ya renderizadas.

## [0.6.0] - 2026-07-10

### Added
- Dashboard: endpoint `GET /api/status` (versión del MCP en ejecución, modelos que el backend
  expone de verdad vía `/v1/models` — antes la web solo enseñaba modelos con eventos en el
  log —, catálogo de roles y lista de tools MCP) y `GET /api/system` (RAM y VRAM de sistema
  con uso/total/% + consumo por proceso de los servicios de debajo del MCP: llama-swap,
  llama-server, ollama…, y el propio proceso MCP). Nuevo módulo `web/sysinfo.py`, todo
  best-effort y de solo lectura; la VRAM por proceso en Windows (WDDM) sale de los perf
  counters `GPU Process Memory` muestreados en un hilo de fondo con TTL, porque `nvidia-smi
  --query-compute-apps` no la reporta en ese modo.
- Dashboard: panel «Backend local» (estado del endpoint, los modelos disponibles con su rol
  del catálogo y su estado montado/frío en llama-swap, delegaciones en curso, tools MCP) y
  panel «Sistema» (barras de RAM/VRAM con umbrales de color, utilización de GPU y tabla de
  procesos). Versión del MCP visible en el header.

### Changed
- Dashboard: rango temporal por defecto ahora es **Hoy** (antes: últimos 30 días); la tabla
  de actividad reciente se pagina de 10 en 10 (antes: primeras 30 filas fijas); la
  explicación de «¿cómo se calcula el ahorro?» pasa de un `<details>` al pie a un diálogo
  modal accesible desde el icono «?» del header.
- Dashboard: iconografía rehecha en SVG — botones del header sin glifos de texto ↻/⟳/◐,
  iconos de KPI nuevos (escudo, rayo, chip, gauge) y el icono de información pasa de un
  círculo CSS con letra a un SVG nítido; marca/favicon rediseñados para leerse bien a 16px
  (cuerpo del chip al ~62% del viewBox, solo 2 pines gruesos por lado y doble chevrón » de
  delegación en el núcleo).

### Removed
- Dashboard: filas de chips de filtro Tools/Modelos — redundantes con el panel «Backend
  local» (que ya lista modelos y tools reales) y con el rango temporal server-side; los
  agregados vuelven a computarse sobre todos los eventos del rango.
- README: la imagen del demo apunta por URL absoluta a `raw.githubusercontent.com`, de modo
  que también se renderiza en la página del paquete en PyPI (los links relativos solo
  funcionan dentro de GitHub); captura regenerada con el dashboard nuevo.

## [0.5.0] - 2026-07-09

### Added
- Guardrail de **RAM de sistema** (F7.9), además del de VRAM: `check-llamaswap` e
  `init-llamaswap` ganan flags opcionales `--ram-gb`/`--ram-margin-gb` (default de margen 2.0
  GiB); si no se pasan, el comportamiento es idéntico al de 0.4.0 (compatibilidad hacia
  atrás). Motivo: verificado en vivo durante la aplicación del ritual F7.8 que `llama-server`
  mapea el GGUF también en RAM del sistema (mmap) aunque el cómputo sea 100% GPU — un
  catálogo que cabe holgado en VRAM puede igual agotar la RAM y afectar otras ejecuciones del
  MCP en máquinas con menos de 32 GB. Nuevo `estimate_model_ram()` en `llamaswap_config.py`
  (pesos del GGUF, sin KV — asume offload completo a GPU; documentado como límite inferior si
  el `-ngl` es parcial); la aritmética de peor caso por grupo se generalizó
  (`worst_case_gb()`, con `worst_case_vram_gb` como alias retrocompatible) porque es idéntica
  para VRAM y RAM (llama-swap libera ambos recursos juntos al descargar un modelo).
- `local_status` añade una línea best-effort de RAM de sistema (Windows vía `ctypes`
  `GlobalMemoryStatusEx`, Linux vía `/proc/meminfo`; macOS no implementado, nunca rompe la
  tool). Verificado en vivo: con `qwen25-coder-14b` + `gemma3-4b` cargados a la vez, el
  estimador dio 10.69 GiB de RAM peor-caso vs. ~10.30 GB medidos con `Get-Process` — conforme
  al mismo margen conservador que ya tenía el estimador de VRAM.

## [0.4.0] - 2026-07-09

### Added
- Dos CLIs opt-in (F7): `local-delegate check-llamaswap --config <path> --vram-gb <N>` valida
  el peor caso de VRAM de los `groups` de un config.yaml de llama-swap contra un presupuesto
  con margen de seguridad; `local-delegate init-llamaswap` genera/actualiza `groups` (patrón
  residente + swap) sobre un config existente, corriendo el mismo guardrail internamente antes
  de escribir (nunca escribe si no cabe, nunca sobreescribe sin `--force`, siempre deja `.bak`).
  Requieren el extra opcional `[llamaswap]` (`pip install "local-delegate-mcp[llamaswap]"`,
  dependencia `pyyaml`); sin el extra, el resto del paquete se comporta exactamente igual que
  antes. El paquete nunca toca `config.yaml` de llama-swap por su cuenta — estos comandos son
  100% opt-in.
- Módulo `llamaswap_config.py`: estimador de VRAM por modelo GGUF con dos vías. Cuando el GGUF
  trae metadatos de arquitectura (capas, cabezas KV, dimensión de cabeza) y el `cmd` del modelo
  tiene `--ctx-size` explícito, calcula pesos + KV cache real (respeta `--cache-type-k/v`); si
  falta cualquiera de las dos cosas, cae a una estimación gruesa documentada
  (`tamaño_archivo * 1.2`). Verificado contra los GGUF reales del catálogo de referencia: el
  factor plano por sí solo subestimaba hasta 1.4 GiB en el caso de contexto grande sin
  cuantizar el KV cache — de ahí la vía fina con parser de header GGUF.
- `local_status` añade una línea best-effort con los `groups` activos en `LLAMASWAP_CONFIG`
  (solo si el extra `[llamaswap]` está instalado y el archivo existe; nunca rompe la tool).
- Recipe `docs/recipes/llama-swap-groups.md`: semántica de `groups` verificada contra el
  código real de llama-swap (v235/c59816b), presupuesto de VRAM con ejemplo real, los dos
  comandos, ritual de aplicación, y por qué el paquete no toca `config.yaml` solo.

## [0.3.0] - 2026-07-09

### Added
- Nueva tool `local_describe_image(path, question=None, max_words=200)` (F6): describe una
  imagen o responde una pregunta sobre ella con un modelo local de visión. La imagen se lee
  server-side (respeta `LOCAL_DELEGATE_ALLOWED_DIRS`), valida extensión
  (png/jpg/jpeg/webp/gif) y tamaño (`LOCAL_DELEGATE_MAX_IMAGE_MB`, default 8) antes de leerla
  completa. 11 tools en total. Guardrail de alcance: solo imagen→texto, nunca genera ni edita
  imágenes.
- Rol de modelo `LOCAL_DELEGATE_MODEL_VISION` (default `qwen3-vl-8b`), fuera de
  `ALLOWED_MODELS` (ese set es solo para el escape genérico `local_delegate`, texto→texto).
- `_chat` acepta `content` multimodal (lista de bloques `text`/`image_url` OpenAI-compatible)
  además de `str`, sin duplicar el manejo de inflight/log/feedback.
- `local_status` muestra el rol `vision` en el catálogo.
- Recipe `docs/recipes/llama-swap-vision.md`: entrada de `config.yaml` con `--mmproj`
  (Qwen3-VL-8B-Instruct Q4_K_M + mmproj Q8_0, ~5.78 GB), versión de `llama-server` probada
  pineada (9743/c57607016) con advertencia de multimodal experimental, y MiniCPM-V-4.5 como
  alternativa documentada.

## [0.2.1] - 2026-07-09

### Fixed
- `local_extract`: el schema de `response_format` restringe cada propiedad a tipos
  primitivos (`string`/`number`/`boolean`/`null`) en vez de un sub-schema vacío. Con el
  sub-schema vacío, algunos modelos (verificado con `gemma3-4b`) anidaban el valor en
  vez de devolverlo plano — `{"campo": {"valor": "x"}}` en lugar de `{"campo": "x"}`.
  Encontrado verificando la 0.2.0 en producción contra el backend real.

## [0.2.0] - 2026-07-09

### Added
- Nueva tool `local_status` (solo lectura): estado del backend (`/models`), catálogo de
  roles activo con `max_chars`, stats del log del mes actual, estado de la web de
  métricas, y VRAM (`nvidia-smi`) + modelo montado en llama-swap (`/running`) best-effort.
  10 tools en total.
- `local_extract` pide `response_format` con JSON schema por defecto
  (`LOCAL_DELEGATE_JSON_SCHEMA=auto|on|off`); si el backend responde 400 en modo `auto`,
  reintenta una vez sin schema.
- Feedback de ahorro: `_chat` anexa "leído server-side: N chars ≈ M tokens que no
  entraron a tu contexto" cuando `source=path` (apagable con `LOCAL_DELEGATE_FEEDBACK=0`).
- Log rotado por mes (`usage-YYYYMM.jsonl` en `LOCAL_DELEGATE_LOG_DIR`); el `usage.jsonl`
  legado se sigue leyendo como fuente adicional, sin migrarlo.
- Dashboard: selector de rango real (Hoy/7d/30d/mes anterior/todo/personalizado) que
  refetch server-side (`GET /api/events?from=&to=`, `GET /api/stats?from=&to=`) en vez de
  filtrar client-side; solo abre los archivos de log que tocan el rango pedido.
- Visibilidad de delegaciones en curso: `GET /api/inflight` y `GET /api/backend` (proxy de
  `/running` de llama-swap), con una tarjeta "En curso" en el dashboard.
- `LOCAL_DELEGATE_ALLOWED_DIRS`: restringe opcionalmente el parámetro `path` de todas las
  tools a una lista de raíces permitidas (`;` como separador). Vacío = sin restricción.
- Docstrings de las tools que aceptan `path` indican explícitamente cuándo preferirlas
  sobre leer el archivo con `Read`.
- Recipe de hooks de Claude Code (`docs/recipes/claude-code-hooks.md` +
  `docs/recipes/hooks/`) que sugieren delegar sin bloquear nunca la tool original.
- `update_agents.py` v2: mantiene un bloque de catálogo en prosa en los agentes que
  delegan, además de la línea `tools:`.

### Changed
- `_post_chat` devuelve un `ChatResult` estructurado (`ok`, `error`, `finish_reason`,
  `tokens_in`, `tokens_out`) en vez de codificar el error en el propio texto; el log de
  uso ahora registra tokens reales del backend cuando están disponibles, `finish_reason`,
  `error`, truncados y la versión del paquete.
- Cliente `httpx` module-level con keep-alive entre delegaciones.
- Escritura del log protegida con `filelock` (best-effort: si no consigue el lock en 1s,
  escribe igual, nunca bloquea la tool).

### Fixed
- Salida truncada por `max_tokens` ahora produce un aviso visible en el texto devuelto
  (antes se truncaba en silencio); igual para la entrada truncada al leer un `path`.
- Bloques `<think>`/`<thinking>` de modelos razonadores (Qwen3, R1-distill) se eliminan
  de la salida antes de devolverla.
- `local_commit_msg` valida `style` en vez de caer a `'plain'` en silencio si el valor no
  es reconocido.
- `local_extract` enruta por tamaño de entrada (mecánico/largo) igual que las demás tools
  con `path`, en vez de usar siempre el modelo mecánico.

## [0.1.1] - 2026-07-08

### Fixed
- Dashboard: el sparkline del KPI "Contexto conservado" ya no dibuja una línea sobre el texto
  cuando el ahorro es 0; ahora se ancla al borde inferior (`y.min=0`).

### Added
- Recipes de backends en `docs/recipes/`: llama-swap (RTX 5060 Ti Blackwell) y Ollama.
- Sección *Demo* en el README con screenshot del dashboard de ahorro.
- Wiki en `docs/wiki/` (+ wiki nativa de GitHub): Architecture, Configuration, Savings & metrics, Publishing, Troubleshooting.

### Changed
- `publish.yml`: `uv publish --check-url` para hacer la publicación idempotente ante
  re-ejecuciones sobre un tag existente.

## [0.1.0] - 2026-07-07

### Added
- Servidor MCP stdio con 9 tools texto→texto (`local_summarize`, `local_classify`,
  `local_extract`, `local_boilerplate`, `local_delegate`, `local_lint_summary`,
  `local_commit_msg`, `local_translate`, `local_explain_code`).
- Cliente genérico de cualquier endpoint OpenAI-compatible (llama-swap, Ollama, LM Studio, vLLM),
  configurable por variables de entorno; sin rutas hardcodeadas (`platformdirs` para el log).
- Web de métricas embebida (dashboard de uso/ahorro) en un hilo daemon.
- Logging JSONL por llamada (`usage.jsonl`) para calcular el ahorro de contexto.
- Auto-arranque de llama-swap opcional (opt-in, `LOCAL_DELEGATE_AUTOSTART=0` por defecto).
- Empaquetado para PyPI (`local-delegate-mcp`) ejecutable con `uvx`; `server.json` para el
  registro oficial de MCP.

[Unreleased]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.58.2...HEAD
[0.58.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.58.1...v0.58.2
[0.58.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.58.0...v0.58.1
[0.58.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.6...v0.58.0
[0.57.6]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.5...v0.57.6
[0.57.5]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.4...v0.57.5
[0.57.4]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.3...v0.57.4
[0.57.3]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.2...v0.57.3
[0.57.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.1...v0.57.2
[0.57.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.57.0...v0.57.1
[0.57.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.56.0...v0.57.0
[0.56.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.55.0...v0.56.0
[0.55.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.54.0...v0.55.0
[0.54.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.53.0...v0.54.0
[0.53.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.52.0...v0.53.0
[0.52.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.51.0...v0.52.0
[0.51.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.50.0...v0.51.0
[0.50.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.49.0...v0.50.0
[0.49.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.48.0...v0.49.0
[0.48.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.47.3...v0.48.0
[0.47.3]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.47.2...v0.47.3
[0.47.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.47.1...v0.47.2
[0.47.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.47.0...v0.47.1
[0.47.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.46.0...v0.47.0
[0.46.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.45.1...v0.46.0
[0.45.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.45.0...v0.45.1
[0.45.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.44.2...v0.45.0
[0.44.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.44.1...v0.44.2
[0.44.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.44.0...v0.44.1
[0.44.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.43.0...v0.44.0
[0.43.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.42.0...v0.43.0
[0.42.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.41.1...v0.42.0
[0.41.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.41.0...v0.41.1
[0.41.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.40.0...v0.41.0
[0.40.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.39.0...v0.40.0
[0.39.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.38.0...v0.39.0
[0.38.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.37.0...v0.38.0
[0.37.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.36.1...v0.37.0
[0.36.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.36.0...v0.36.1
[0.36.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.35.0...v0.36.0
[0.35.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.34.0...v0.35.0
[0.34.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.33.0...v0.34.0
[0.33.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.32.0...v0.33.0
[0.32.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.31.4...v0.32.0
[0.31.4]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.31.3...v0.31.4
[0.31.3]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.31.2...v0.31.3
[0.31.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.31.1...v0.31.2
[0.31.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.31.0...v0.31.1
[0.31.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.30.0...v0.31.0
[0.30.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.29.0...v0.30.0
[0.29.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.28.0...v0.29.0
[0.28.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.27.0...v0.28.0
[0.27.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.26.0...v0.27.0
[0.26.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.25.0...v0.26.0
[0.25.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.24.0...v0.25.0
[0.24.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.23.0...v0.24.0
[0.23.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.22.1...v0.23.0
[0.22.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.22.0...v0.22.1
[0.22.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.21.0...v0.22.0
[0.21.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.20.0...v0.21.0
[0.20.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.19.0...v0.20.0
[0.19.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.18.1...v0.19.0
[0.18.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.18.0...v0.18.1
[0.18.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.17.0...v0.18.0
[0.17.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.15.0...v0.16.0
[0.15.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.13.1...v0.14.0
[0.13.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.4...v0.13.0
[0.12.4]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.3...v0.12.4
[0.12.3]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.2...v0.12.3
[0.12.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.1...v0.12.2
[0.12.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.8.1...v0.9.0
[0.8.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/ZahiriNatZuke/local-delegate/releases/tag/v0.1.0
