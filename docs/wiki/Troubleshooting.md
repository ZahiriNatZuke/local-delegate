**Español** · [English](Troubleshooting.en.md)

# Troubleshooting

## `MCP error -32000: Connection closed` — el cliente no ve nada más

Ese mensaje es el **síntoma de un proceso muerto**, no la causa, y el cliente no enseña más. La
causa suele ser que el paquete **no importa**: una dependencia publicó un major incompatible y
`uvx` resolvió a él.

**El traceback real está en el `Server stderr` del log de tu cliente**, no en la ventana de chat.
En macOS, `~/Library/Caches/claude-cli-nodejs/<proyecto>/mcp-logs-local-delegate/`.

Pasó de verdad con la 0.12.1: el SDK `mcp` publicó 2.0.0, que eliminó `mcp.server.fastmcp`, y la
versión publicada declaraba `mcp>=1.2` sin techo. Toda instalación nueva moría. Por eso hoy las
dependencias del camino de arranque llevan techo de major (ver
[Configuración del repositorio](Repo-hardening.md)) y hay un job `install-smoke` que instala el
wheel con resolución libre y le exige un handshake.

**Si te pasa:** mira el stderr, y como parche inmediato acota la dependencia culpable
(`uvx --with "mcp<3" …`). Fijar una versión **vieja** del paquete no ayuda — al contrario: congela
rangos de dependencias aún más antiguos.

## El daemon responde `421 Misdirected Request`

Solo con el SDK `mcp` 2.x, y solo si publicaste el daemon fuera de loopback. `streamable_http_app`
activa por su cuenta la protección contra *DNS rebinding* cuando el host es de loopback, y entonces
**solo admite** `127.0.0.1:*`, `localhost:*` y `[::1]:*`: cualquier cliente que llegue por la IP de
la LAN recibe 421.

Se corrigió pasándole el host configurado, así que con `LOCAL_DELEGATE_WEB_HOST=0.0.0.0` (que
desde la 0.59.0 exige `LOCAL_DELEGATE_WEB_TOKEN`: sin token el daemon no arranca) la
protección no se activa y la LAN funciona. Si lo ves igualmente, comprueba que el cliente manda el
header `Host` que esperas y que el daemon corre una versión **0.13.0 o posterior**.

Desde `panel-host-check` la comprobación cubre **todo el puerto** (panel y `/api/*` incluidos), y el
cuerpo dice `Invalid Host header`. Si llegas por un proxy (`tailscale serve`) o por un nombre que no
es loopback, añádelo a `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS`. Ver [Daemon](Daemon.md#el-host-de-cada-petición).

## El daemon no arranca tras actualizar a la 0.59.0 o posterior

Desde la 0.59.0 el daemon **se niega a escuchar fuera de loopback sin token del puerto**. Si tenías
`LOCAL_DELEGATE_WEB_HOST=0.0.0.0` (u otra interfaz) sin `LOCAL_DELEGATE_WEB_TOKEN`, al actualizar el
daemon sale con el código 78 y lo dice en la consola y en `daemon-errors.log` (en la carpeta de
datos);
`local-delegate update`, `local-delegate service start` y `local-delegate doctor` dan la causa.

Dos salidas: define el token (`local-delegate install --web-token-env` lo genera y lo guarda en el
almacén del sistema) o vuelve a `LOCAL_DELEGATE_WEB_HOST=127.0.0.1`; después, `local-delegate update`.

Con el servicio instalado, el gestor **no lo vuelve a arrancar** mientras se niegue: la unidad de
systemd aparta ese código (`RestartPreventExitStatus=78`) y, lanzado por launchd, el daemon termina
bien después de dejar el motivo en su log. Un servicio instalado **antes de la 0.59.0** todavía lo
relanza una y otra vez (launchd sin parar, systemd hasta su límite de arranques): `local-delegate
doctor` lo dice y `local-delegate service install` renueva la definición. Si escribiste la tuya a
mano, copia las líneas nuevas de [Daemon](Daemon.md#macos-launchagent).

## Un cliente recibe 401 tras actualizar a la 0.60.0

Desde la 0.60.0 el puerto exige token también en loopback. El daemon da la credencial a las entradas
de Claude Code, Codex y opencode que no la tenían, pero un cliente **abierto** sigue con su
configuración vieja hasta que lo reinicias. Si después sigue igual, `local-delegate doctor` dice qué entrada no puede
entrar y `local-delegate update` la corrige. Un programa tuyo que llamaba al puerto sin nada tiene que
mandar `Authorization: Bearer <token>`: `local-delegate token --header` imprime esa cabecera en JSON.

## La página del panel responde 503: «no está construido»

La raíz responde así cuando a la salida construida del panel le falta su `index.html` o está a medias
(un clon sin terminar de construir o un paquete roto). `/api/*` sigue respondiendo. Desde un clon,
`python scripts/build_panel.py`; si instalaste el paquete desde PyPI, reinstálalo.

## `[local-delegate error] no se pudo conectar con el backend: …`

El backend OpenAI-compatible no responde en `LOCAL_DELEGATE_BASE_URL`. Detrás de los dos puntos va
la **causa**, la misma que enseñan el badge del panel, `local_status` y `doctor`, y que el log de
uso guarda en la clave `connection_failure` (`fallo_conexion` hasta la 0.34.0, con los valores en
español: `rechazada`, `sin_ruta`, `timeout_conexion`…). Las versiones anteriores a la causa decían
«no se pudo conectar al endpoint» sin más.

| Causa (`connection_failure`) | Badge | Qué dice | Qué hacer |
|---|---|---|---|
| `dns` | caído · no resuelve | no se resuelve el nombre `<host>` (¿VPN o DNS?) | Revisa el nombre en `LOCAL_DELEGATE_BASE_URL`; con un backend remoto, `tailscale status` o usa la IP 100.x de la tailnet |
| `refused` | caído · nadie escucha | `<host>` rechaza la conexión: no hay nada escuchando en ese puerto | Arranca llama-swap (en local) o revisa el puerto; en otra máquina, arráncalo allí |
| `no_route` | caído · sin ruta | no hay ruta de red hacia `<host>` | Revisa la red hacia ese host: VPN, cortafuegos, Tailscale |
| `connect_timeout` | caído · no contesta | `<host>` no contesta a la conexión (ruta, cortafuegos o VPN) | Igual que `no_route`; es el caso típico de una VPN que se come el tráfico |
| `credential` | sin acceso (ámbar) | `<host>` responde `<N>`: está arriba pero rechaza la credencial | Falta o no vale `LOCAL_DELEGATE_API_KEY` en el entorno de quien llama (ver abajo) |
| `http_error` | responde con error (ámbar) | `<host>` responde HTTP `<N>` | Revisa `LOCAL_DELEGATE_BASE_URL` (¿falta `/v1`?) |
| `invalid_response` | respuesta no válida (ámbar) | `<host>` responde a `<endpoint>`, pero con un cuerpo que no se entiende | Lo que escucha en ese puerto no es un backend OpenAI-compatible |
| `no_response` | no responde a tiempo (ámbar) | `<host>` acepta la conexión pero no responde a tiempo | El backend está colgado o saturado; revísalo en ese host |
| `invalid_url` | caído · URL no válida | la URL del backend no es válida: revisa LOCAL_DELEGATE_BASE_URL | Corrige la URL |
| `transport` | caído · fallo de red | fallo de red con `<host>` | Sin pista específica: revisa el backend en ese host |
| `unknown` | caído · fallo inesperado | fallo inesperado al sondear `<host>` | Igual; el tipo de excepción va entre paréntesis en el detalle |

El badge rojo (con «caído») es para cuando no se llega al backend; el ámbar, para cuando **alguien
contesta** pero la respuesta no sirve. En el panel hacen falta dos sondeos fallidos seguidos para
pasar a «caído»; ver [Savings & metrics](Savings-and-metrics.md#estado-del-backend-y-de-los-modelos).

- Verifica que tu backend corre: `curl http://127.0.0.1:9292/v1/models`.
- Si usas llama-swap **en esta máquina** y quieres que el MCP lo arranque solo, activa el opt-in
  (`LOCAL_DELEGATE_AUTOSTART=1` + `LLAMASWAP_CONFIG`/`LLAMASWAP_EXE`). Ver
  [recipe de llama-swap](../recipes/llama-swap-blackwell.md).
- Otros backends (Ollama, LM Studio, vLLM) los arrancas tú; el auto-arranque es solo llama-swap.
- **Con un backend en otra máquina** el MCP no pregunta «¿Lo arranco?» ni intenta arrancarlo,
  tenga `LOCAL_DELEGATE_AUTOSTART` el valor que tenga: no puede arrancar nada fuera de esta máquina.
- **Una delegación se rinde a los 10 s si no puede conectar.** Ese plazo es solo el de
  **conexión**; la lectura sigue en `LOCAL_DELEGATE_TIMEOUT` (180 s por defecto), así que la
  espera mientras llama-swap carga un modelo no cambia. Antes, con una VPN que se comía el tráfico,
  cada delegación se quedaba colgada 75–95 s hasta que el sistema operativo agotaba la conexión.
- **Tras 3 fallos de conexión seguidos, las `local_*` dejan de intentarlo un rato.** Responden al
  momento «el backend no responde desde hace X min… haz tú esta tarea», sin llamarlo y sin contar
  como delegación ni como fallo. A los 60 s (doblando hasta 600 s) la siguiente llamada vuelve a
  probar, y `local_status` lo cierra en cuanto ve el backend. Ver
  [Corte por backend inalcanzable](Configuration.md#corte-por-backend-inalcanzable).

Si el backend está en otra máquina:

- `dns` (o `Could not resolve host` con `curl`): MagicDNS no está resolviendo; prueba primero
  `tailscale status` y `tailscale ping <PC>` desde la Mac.
- `connect_timeout` o `no_route` (`Operation timed out` con `curl`): DNS resolvió, pero falta
  ruta/grant, Tailscale Serve no está activo o una VPN se come el tráfico.
- `credential` (`401`): la red funciona; guarda la key en el Llavero (servicio
  `local-delegate-remote`, ver [Credenciales en el Llavero](Remote-backend.md#credenciales-en-el-llavero-claude-code-y-claude-desktop))
  y mira qué fuente dice `local-delegate doctor` en «credencial del backend».
- No cambies a MCP remoto completo para “arreglar” `path`: el MCP debe seguir local en la Mac.

Guía completa: [Backend remoto Mac → PC](Remote-backend.md).

## `[local-delegate error] <modelo> respondió 404` (o "model not found")

Los ids de modelo configurados no existen en tu backend. Ajusta
`LOCAL_DELEGATE_MODEL_MECHANICAL/_LONG/_CODE/_VISION` a los ids reales (p. ej. con Ollama,
`llama3.1`, `qwen2.5-coder:14b`…). Ver [Configuration](Configuration.md).

**Si empezó al actualizar a la 0.28.0:** los defaults de largo, código y visión pasaron a
`gemma4-26b-a4b`, `qwen36-35b-a3b` y `gemma4-12b`. Si tu `config.yaml` de llama-swap sigue con
`llama31-8b`, `qwen25-coder-14b` o `qwen3-vl-8b`, renómbralos allí o fija las variables a los ids
que tengas.

**Si `local_describe_image` empezó a fallar al actualizar a la 0.55.0:** el modelo de visión por
defecto pasó de `gemma4-12b` a `qwen36-35b-a3b-vision` (Qwen3.6 35B-A3B con `--mmproj`). Si tu
catálogo no tiene esa entrada, pon `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b` o añádela (ver la receta
`docs/recipes/llama-swap-vision.md`). `doctor` lo avisa en «modelo de cada rol».

**Si `local_explain_code`, `local_boilerplate` o `local_commit_msg` empezaron a fallar al
actualizar a la 0.56.0:** el modelo de código por defecto pasó de `qwen36-35b-a3b` a
`inkling2-mini` (Inkling 2 Mini), que necesita llama.cpp b12828 o posterior y su entrada en el
catálogo de llama-swap. Si no la tienes, pon `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`. `doctor`
lo avisa en «modelo de cada rol».

## `Error executing tool <nombre>` sin más texto

Desde la 0.48.0 (issue #552) un error de validación de la entrada (sin `text` ni `path`,
`fields=[]`, un `target` que ya existe, una ruta protegida o fuera de
`LOCAL_DELEGATE_ALLOWED_DIRS`, una imagen inválida) llega con su mensaje detrás:
`Error executing tool <nombre>: <qué corregir>`, por stdio y por el HTTP del daemon. Si ves la
línea sin texto detrás, o tienes una versión anterior (actualiza), o es un fallo interno, que se
sigue enmascarando a propósito.

## `UserPromptSubmit operation blocked by hook` — Claude Code no te deja escribir

Síntoma exacto, en cada prompt:

```
UserPromptSubmit operation blocked by hook:
python.exe: can't open file 'C:\\UsersTuUsuario.claudehookslocal-delegatesuggest_delegate_prompt.py'
```

Fíjate en la ruta: **perdió las barras**. Las versiones **anteriores a la 0.14.0** registraban el
hook como `python C:\Users\...\hook.py` sin comillas, y el shell al que Claude Code entrega ese
comando interpreta cada `\` como escape y lo borra. Solo afecta a Windows, y con
`UserPromptSubmit` no degrada: bloquea.

Cómo salir:

1. Quita las entradas de local-delegate de `~/.claude/settings.json` (las que apuntan a
   `hooks/local-delegate/`) para poder volver a escribir.
2. Actualiza a **0.14.0 o posterior** y reinstala: `uvx local-delegate-mcp install`. Desde esa
   versión la ruta va citada y con barras `/`, que funciona en sh, cmd y PowerShell.
3. Comprueba con `local-delegate doctor` — «hooks registrados» debe salir `[ OK ]`.

## `doctor` da `[WARN] hooks duplicados`

Claude Code tiene los hooks de local-delegate dos veces: en `~/.claude/settings.json` y en el
plugin. Cada evento corre dos veces. Suele pasar al bajar a la 0.39 sin `uninstall` antes: la
0.39 no conoce el plugin y vuelve a escribir sus hooks en settings.

- Para seguir en la 0.40 o posterior: `local-delegate update` retira los de settings y deja el
  plugin.
- Para volver a la 0.39: primero `local-delegate uninstall` con la versión actual, y luego la
  instalación de la 0.39.
- Para quedarse en settings con la versión actual: `local-delegate install --claude-delivery
  settings`, que desinstala el plugin y repone los hooks en el mismo paso.

Reinicia las sesiones abiertas de Claude Code después: los hooks se leen al empezar.

## `doctor` da `[FALT]` o `[WARN]` en el plugin de Claude Code

- **intérprete de los hooks del plugin** en `[FALT]`: la opción `ld_bin` apunta a un intérprete
  que ya no existe (se borró o se movió el entorno de `uv tool`). Los hooks del plugin dejan
  pasar todo sin actuar, así que no lo notarías. `local-delegate install` lo rellena de nuevo.
- **plugin de Claude Code** con otra versión o en otro idioma: `local-delegate update` (versión)
  o `local-delegate install` (idioma).
- **versión de Claude Code** por debajo de 2.1.292: actualiza Claude Code (`claude update`);
  hasta entonces `install` sigue por settings. La pestaña Code de Claude Desktop pide 2.1.286 y
  la extensión de VS Code 2.1.299, y esas versiones no se pueden leer desde el CLI.

## `doctor` dice que el backend está CAÍDO pero llama-swap está corriendo

Si responde a `curl` con **401**, no está caído: está arriba y **falta la credencial en ese
entorno**. Desde la 0.18.1 `doctor` ni siquiera llega ahí — le pregunta primero al daemon, que sí
tiene credencial, y solo prueba por su cuenta si no hay daemon. Si aun así lo ves, exporta
`LOCAL_DELEGATE_API_KEY` en la shell desde la que lo ejecutas.

Ahora `doctor` ya no lo llama «caído»: el check «backend» enseña el **detalle de la causa** (la
tabla de la sección anterior sobre «no se pudo conectar con el backend») y una pista que
depende de **quién** vio el fallo y de **dónde** está el backend:

- Un 401 visto por `doctor` en su propio sondeo sale `[ -- ]` (no se pudo comprobar) con la pista «exporta
  LOCAL_DELEGATE_API_KEY en este entorno»: lo que falta es la clave en **esta** consola.
- Un 401 que ve el **daemon** sale `[WARN]` con «la clave del daemon no vale: revisa
  LOCAL_DELEGATE_API_KEY en su lanzador».
- Con el backend en otra máquina, ninguna pista dice «arranca llama-swap» a secas: dice dónde
  («arranca llama-swap en `<host>` o revisa el puerto») o manda a revisar la red (VPN, cortafuegos,
  Tailscale).

`local_status` usa el mismo criterio en su línea `Backend:`: `arriba`, `SIN ACCESO: <detalle>`
(credencial), `RESPONDE CON ERROR: <detalle>` (alguien contesta, pero con error, con un cuerpo que
no se entiende o sin responder a tiempo) o `CAÍDO: <detalle>` (no se llega). Ni `doctor` ni
`local_status` esperan un segundo fallo como el panel: hacen una sola consulta y dicen lo que ven.
Los sondeos de estado se rinden a los 3 s si no pueden conectar y a los 2 s si no les llega la
respuesta, así que con el backend inalcanzable tardan como mucho eso.

## Las tools `local_*` responden `401` aunque `doctor` diga que el backend está bien

**Son dos caminos distintos al mismo backend, y solo uno lleva la credencial.** El daemon la recibe
de su lanzador (en Windows, descifrada con DPAPI); el proceso MCP en modo `stdio` lo arranca el
**cliente** y hereda el entorno del cliente, donde normalmente no está. Así que `doctor` puede
verlo todo bien mientras cada delegación falla.

Lo avisa el check **«credencial del backend»**:

```
[WARN] credencial del backend: el backend exige credencial y Claude Code habla por stdio
       sin ella: sus tools local_* responderán 401
       arréglalo con: local-delegate install --mcp-mode http
```

La salida es apuntar la entrada MCP al daemon, que ya tiene el secreto:

```bash
local-delegate install --clients claude --clients codex --no-hooks --no-skill --no-memory --mcp-mode http
```

Después **reinicia el cliente**, y comprueba que una tool responde de verdad — que `doctor` diga
`[ OK ]` no lo demuestra.

Ojo: `--api-key-env` **no** resuelve este caso. Reenvía `${LOCAL_DELEGATE_API_KEY}`, que sale del
mismo entorno que está vacío. Sirve cuando la variable sí existe y solo hay que propagarla.

## `uv tool upgrade local-delegate-mcp` dice «Nothing to upgrade» y la versión no cambia

Pasa cuando el paquete se instaló con una versión exacta
(`uv tool install "local-delegate-mcp==X.Y.Z"`): uv guarda esa fijación en el `uv-receipt.toml`
del entorno de la tool y `uv tool upgrade` la respeta, así que no actualiza nada y sale con código 0.

Reinstala sin fijación, con los mismos extras con los que instalaste:

```bash
local-delegate service stop   # antes de reinstalar: ver Daemon
uv tool install "local-delegate-mcp[llamaswap]@latest"   # o local-delegate-mcp@latest sin extras
local-delegate update
```

El porqué del primer paso está en [Actualizar el paquete](Daemon.md#actualizar-el-paquete).

Desde la 0.45.1 (issue #488), `local-delegate update` y
`local-delegate doctor` lo detectan solos: leen el receipt en la raíz del entorno de la tool (en
Windows `%APPDATA%\uv\tools\local-delegate-mcp\`, en macOS y Linux
`~/.local/share/uv/tools/local-delegate-mcp/`), avisan de que la instalación está fijada y dan ese
comando con tus extras en vez de `uv tool upgrade`. Si el receipt no se puede leer o no se
reconoce, siguen recomendando `uv tool upgrade`. Hazlo en otra terminal: `update` no reinstala el
entorno desde el que se está ejecutando.

## `uvx` no encuentra el comando / Claude no arranca el MCP

- Usa la ruta absoluta a `uvx` en `command` (Claude Desktop puede no heredar tu PATH),
  p. ej. `C:\Users\<tu>\.local\bin\uvx.exe`.
- El comando del paquete es `local-delegate-mcp` (o el alias `local-delegate`).

## La web no aparece en `http://127.0.0.1:9393`

- En modo daemon, verifica `GET http://127.0.0.1:9393/api/daemon` y arranca
  `local-delegate serve` si no responde.
- ¿`LOCAL_DELEGATE_WEB=0`? Quítalo.
- Si hay **otra instancia** de Claude (Code + Desktop) ya sirviendo el puerto, la segunda no monta
  una web embebida nueva. Migra los clientes al [daemon compartido](Daemon.md) para eliminar esa
  dependencia del ciclo de vida de `stdio`.

## El modelo tarda mucho en la primera llamada

Es el *cold-load* en VRAM (llama-swap carga el modelo al vuelo). Las siguientes van calientes.
Ajusta el `ttl` de llama-swap para el equilibrio VRAM/latencia — ver
[recipe · Descarga de VRAM](../recipes/llama-swap-blackwell.md#descarga-de-vram-ttl).

Para saber si fue carga o un modelo lento de verdad, mira la fila en la tabla de actividad: «espera
X s · inferencia Y s» separa lo que fue espera (turno, plaza, cola de llama-swap, **carga**) de la
generación. Si además lleva **«lento ×0,37»**, el modelo generó a un 37 % de su velocidad normal; con
backend local, el evento guarda `free_ram_mb`, y una RAM libre muy baja suele querer decir que
Windows echó parte del modelo de la VRAM (ver [Savings & metrics](Savings-and-metrics.md#qué-se-mide)).

## Queda muy poca RAM libre con un modelo grande cargado

Con los MoE grandes (`qwen36-35b-a3b`, 16,5 GB de GGUF; `gemma4-26b-a4b`, 12,7 GB) y
`--load-mode mmap`, llama-server mapea el fichero entero en RAM y deja en la CPU los expertos de las
capas de `-ncmoe`: en una PC de 32 GB compartida con navegador o video quedan entre 0,4 y 1,4 GB
libres **mientras el modelo espera su `ttl`** (medido en la pasada en vivo de la 0.36.0; durante las
llamadas no bajó de 1,5 GB). No es una fuga: es el modelo cargado. El riesgo es que otra app
pesada abierta en ese rato fuerce a Windows a sacar páginas del modelo (llamada «lenta») o, en el
peor caso, a quedarse sin memoria.

`local-delegate` no descarga modelos por su cuenta: la palanca es el `ttl` de cada modelo en la
config de llama-swap. Al descargarse, las páginas del GGUF pasan a la lista *standby* de Windows,
que cuenta como RAM disponible y se recupera sola si otra app la pide; si nadie la pide, la
siguiente carga las vuelve a mapear sin leer el disco. Por eso un `ttl` corto para los modelos
grandes cuesta poco: acorta el rato con la RAM justa y una ráfaga de llamadas seguidas sigue
caliente. Para bajarlo a 60 s solo en los dos grandes:

```bash
local-delegate llamaswap residency --ttl gemma4-26b-a4b=60 --ttl qwen36-35b-a3b=60 --dry-run
local-delegate llamaswap residency --ttl gemma4-26b-a4b=60 --ttl qwen36-35b-a3b=60
```

La escritura deja copia (`.bak`) y es atómica; con `-watch-config`, llama-swap recarga la config
(y descarga lo que tenga cargado), así que no lo hagas en mitad de una medición. Para comprobar el
efecto: carga el modelo con una llamada del rol largo y mira la RAM libre en el panel (o con
`Get-Counter '\Memory\Available MBytes'`) antes y después de que pase el `ttl`; la línea
`DESCARGADO por ttl` del monitor de llama-swap marca el momento. Si la recarga en frío de una
llamada aislada pesa más que la RAM ganada, vuelve al valor anterior con `--ttl <modelo>=120`.

## Una delegación espera turno («esperando turno del daemon»)

Es el **turno** del daemon, no una avería: su modelo choca en llama-swap con uno que está en uso
(cargarlo lo desalojaría), y espera a que esa operación termine en vez de quitarle el modelo. El
`title` de la fila y «En curso» dicen qué modelos tienen el turno; `local_status` dice «Turno: sí
(choques: …; en uso: …; esperan: N)».

- **Es lo esperado** con dos tools de modelos distintos a la vez (un resumen largo y un mensaje de
  commit, por ejemplo). La espera queda en el log como `turn_wait_ms`.
- **Una ráfaga que mezcla modelos puede esperar minutos** (issue #537). El turno atiende por orden
  de llegada y solo deja adelantar a quien es compatible con todo lo que va delante, así que una
  ráfaga que alterna tools de modelos que no caben juntos (resúmenes y explicaciones de código
  intercaladas) cambia de modelo en cada relevo. Caso medido: un `local_summarize` de 29 000
  caracteres tardó 343 s, de los que 292 fueron turno detrás de cuatro operaciones y cuatro
  cambios de modelo; la inferencia fueron 38 s. No es lentitud: Claude Code pasa la llamada a
  segundo plano a los 2 min y el resultado llega igual, porque el daemon manda progreso cada 20 s.
  Desde entonces, si la espera del turno llega a `LOCAL_DELEGATE_TURN_WAIT_NOTICE_S` (60 s), la
  respuesta lleva un aviso que lo dice (`[local-delegate warning: esta llamada esperó N s el
  turno común…]`; en `local_extract`, `_local_delegate.turn_wait`). **Agrupar las llamadas por
  tool** (todos los resúmenes, luego todo el código) evita los cambios de modelo y lo reduce.
- **Si no avanza nunca**: a los `LOCAL_DELEGATE_TURN_MAX_S` (600 s) sin ninguna llamada al backend en
  vuelo, la primera de la cola se concede forzada (`turn: "forced"` en el log). Si ves forzadas a
  menudo, algo se queda colgado con el turno en la mano: mira «En curso».
- **Si el cliente corta antes**: Codex corta una tool MCP a los 60 s y Claude Code tras 5 min sin
  respuesta por HTTP. Súbelos como dice [Instalación](Integration-install.md#plazos-de-los-clientes-mcp).
  Desde #479 el daemon manda progreso cada `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` (20 s) mientras la
  llamada espera o trabaja, así que el corte de Claude Code por inactividad no debería llegar.
  El daemon no siempre se entera de ese corte; por eso tiene su propio plazo,
  `LOCAL_DELEGATE_CALL_MAX_S` (1800 s), tras el que cancela la llamada y la deja en el log como
  fallo (`cancel_reason: "deadline"`).
- **«Cola saturada»**: llevabas `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` (900 s) esperando turno o
  plaza sin que la cola avanzara (ninguna llamada al backend terminó). Algo está colgado o hay
  demasiadas delegaciones a la vez para el backend: reintenta más tarde o haz la tarea sin delegar. Queda en el log como
  `error: "queue_saturated"` y cuenta en Errores. Bájalo si tu cliente corta antes (por ejemplo,
  por debajo de los 5 min de inactividad de Claude Code) para recibir el aviso a tiempo.
- **Si no quieres turno**: sin `LLAMASWAP_CONFIG` en el daemon no lo hay, y el daemon vuelve a dejar
  que llama-swap desaloje lo que haga falta.

## `llamaswap residency` no escribe, o dice qué hizo llama-swap

Escribir la config hace que llama-swap (con `-watch-config`) recargue en unos 2 s, **descargue todos
los modelos y corte las peticiones en curso de cualquier cliente**. Por eso el comando **no escribe**
si hay delegaciones de local-delegate en curso, peticiones en vuelo en llama-swap o modelos
cargados, ni si no puede saberlo («no se sabe»: sin daemon y sin la credencial de llama-swap en el
shell). El error dice cuál de esas es; espera, o usa `--now` si te da igual cortarlas.

Después de escribir dice qué hizo llama-swap, con la línea de su log que lo decidió:

| Mensaje | Qué pasó | Qué hacer |
|---|---|---|
| «llama-swap recargó la config» | La recarga fue bien | Nada |
| «llama-swap rechazó la config y sigue con la anterior» | llama-swap no la aceptó (`failed to reload config` o `failed to build new server during reload`). El comando **restaura la copia** para que el fichero coincida con lo que corre, y deja la rechazada en otra copia con fecha | Lee su error, corrige y vuelve a intentarlo |
| «llama-swap no vigila el fichero» | No apareció «reloading configuration» en 10 s: llama-swap corre sin `-watch-config` | El cambio se aplica en el próximo arranque. Si lo arranca el daemon, pon `LLAMASWAP_WATCH_CONFIG=1` en su lanzador |
| «llama-swap caído» | llama-swap no responde | El cambio se aplica en el próximo arranque |

Si empezó a recargar y no terminó en 45 s, dice «sin resolver». Para volver atrás:
`local-delegate llamaswap residency --restore <config>.<AAAAMMDD-HHMMSS>.bak`.

## El dashboard está vacío

No hay ningún `usage-YYYYMM.jsonl` todavía (se crea en la primera delegación tras arrancar
el MCP), o `LOCAL_DELEGATE_LOG_DIR`/`LOCAL_DELEGATE_LOG` apunta a otra ruta que la que lee
la web. El pie del dashboard muestra cuántos archivos leyó (`files_read`) — si es 0, es
justo esto.

## `doctor` da `[WARN] coste y relleno`

El check `config.cost` mira si la cifra de coste equivalente es de fiar y si se está perdiendo
histórico. No lee transcripts: lee lo que dejó `local-delegate recompute-cost` en `LOG_DIR`. Da
`warn` por dos motivos, y si se cumplen los dos los dice juntos:

- **«N delegación(es) pendiente(s) de relleno, la más antigua de hace D días»**. Hay delegaciones
  sin modelo atribuido cuyo transcript está a menos de 10 días de borrarse (Claude Code los borra a
  los `cleanupPeriodDays` de `~/.claude/settings.json`, 30 si no está puesto). Lanza
  `local-delegate recompute-cost`: las atribuye cruzando el log con los transcripts y el aviso
  desaparece. Una vez borrado el transcript, esa delegación se valora para siempre con el
  respaldo (ver [Configuration](Configuration.md#coste-equivalente)). Avisa aunque el comando no
  se haya lanzado nunca: lo que mira es la pendiente más antigua, no la fecha del último relleno.
- **«el último cotejo (…) no cuadra con lo que cobra Claude Code»**. La tabla de precios del
  paquete no reproduce el coste que Claude Code calcula en sus transcripts: falta un modelo (los
  nombra) o algún precio no casa. Mientras tanto, las delegaciones de un modelo sin precio no suman
  dólares y el panel las cuenta aparte. El arreglo es una tabla al día: actualiza el paquete (el
  vigilante semanal abre un PR cuando cambia la página de precios) y vuelve a lanzar el comando.

`unknown` («no hay cotejo guardado») no es un error: es una máquina sin transcripts de Claude Code
o en la que el comando no se ha lanzado. El check nunca da `missing`.

## El bloque de cuota dice «sin calibrar»

Es lo esperado. Para decir qué parte de una ventana de 5 h o de la semanal supone lo delegado,
hacen falta al menos **tres medidas del statusline de ventanas distintas** con una dispersión
menor del 25 %, y hasta entonces el panel no enseña ningún porcentaje. Esas medidas salen del
registro del statusline (`~/.claude/quota-statusline.jsonl` o `~/.claude/cuota-statusline.jsonl`,
que valen los dos), que solo existe si tu statusline lo
escribe; sin él, el bloque lo dice y no puede calibrar. Lanza `local-delegate recompute-cost`
para incorporar las medidas nuevas. El bloque enseña además cuántas se descartaron y por qué
(contaminado, variación pequeña, solapado…): una medida tomada mientras otra sesión que no está
en el registro gastaba cuota no sirve para calibrar. Si cambian los límites de uso (el vigilante
abre un PR con el texto nuevo), descarta la calibración vieja con
`local-delegate recompute-cost --reset-calibration five_hour` (o `seven_day`).
