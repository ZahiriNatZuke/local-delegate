**Español** · [English](Daemon.en.md)

# Daemon compartido

## Por qué existe

El transporte MCP `stdio` requiere un proceso por cliente o sesión. Eso es compatible y simple,
pero el dashboard embebido vive y muere con el proceso que ganó el puerto `9393`. Si ese proceso
termina, las demás instancias `stdio` no reclaman el puerto.

`local-delegate serve` evita ese ciclo de vida efímero: mantiene un único proceso por usuario que
sirve MCP Streamable HTTP y el dashboard juntos.

```text
Codex ───────┐
Claude Code ─┼── HTTP /mcp ──▶ local-delegate daemon ──▶ backend OpenAI-compatible
otro cliente ┘                       │
                                    └── dashboard /
```

## El panel

El daemon sirve en `/` el panel construido (Astro y Tailwind), sin conexión a terceros. Va en cuatro
partes: **ahora** (backend, modelos y lo que está en curso), **ahorro**, **detalle** (actividad,
clientes, proyectos y hooks) y **máquina** (memoria, procesos, rendimiento y tools). Si la salida
construida falta, `/` responde 503 y dice cómo arreglarlo; `/api/*` sigue respondiendo. Qué muestra
cada parte: [Ahorro y métricas](Savings-and-metrics.md#la-web).

## Arranque

```powershell
uv tool install local-delegate-mcp
local-delegate serve
```

Con `uvx` o `pip` también arranca, pero su ruta no dura: el daemon no puede dar la credencial del puerto a
los clientes, y lo dice en su log.

Defaults:

- MCP: `http://127.0.0.1:9393/mcp`
- Dashboard: `http://127.0.0.1:9393/`
- Estado: `http://127.0.0.1:9393/api/daemon`
- Lock/estado: directorio de datos del usuario (`daemon.lock` / `daemon.json`)
- Errores del propio daemon: `daemon-errors.log` en ese mismo directorio (avisos y errores, como
  máximo dos ficheros de 256 KB). Con `pythonw` es el único rastro de por qué se paró.

En Windows, un cliente que resetea su conexión antes de que se acepte ya no tumba el socket de
escucha: el daemon vuelve a lanzar ese `accept`. Si aun así el socket se cierra con el proceso vivo,
el daemon **sale con código 75** (`EX_TEMPFAIL`) en vez de quedarse sin atender: la tarea programada queda libre para
volver a arrancarlo. Y si un `serve` encuentra el lock retenido por un daemon registrado que lleva
más de un minuto vivo y cuyo puerto **rechaza** las conexiones, lo detiene y arranca en su lugar;
un daemon lento, que acepta la conexión aunque tarde en contestar, no se toca nunca.

`--host`, `--port` y `--log-level` permiten cambiar la escucha. Mantén `127.0.0.1` salvo que
hayas diseñado autenticación y firewall para exponerlo: el daemon no debe publicarse en la LAN.

Las variables de entorno de backend/modelos deben pertenecer al **proceso daemon**, no a cada
cliente. Por ejemplo, para autoarrancar llama-swap:

```powershell
$env:LOCAL_DELEGATE_AUTOSTART='1'
$env:LLAMASWAP_EXE='D:\ruta\llama-swap.exe'
$env:LLAMASWAP_CONFIG='D:\ruta\config.yaml'
$env:LLAMASWAP_WATCH_CONFIG='1'
local-delegate serve
```

## Clientes

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.local-delegate]
url = "http://127.0.0.1:9393/mcp"
```

Claude Code:

```powershell
claude mcp add --transport http --scope user local-delegate http://127.0.0.1:9393/mcp
```

opencode (`~/.config/opencode/opencode.json`, o su CLI):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "local-delegate": { "type": "remote", "url": "http://127.0.0.1:9393/mcp" }
  }
}
```

```bash
opencode mcp add local-delegate --url http://127.0.0.1:9393/mcp
```

Configura todos los clientes contra la misma URL. El daemon y `llama-swap` quedan como los dos
únicos procesos persistentes relevantes: el primero posee MCP/dashboard/telemetría; el segundo
posee el ciclo de vida y routing de modelos.

El daemon aplica además backpressure global con `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` (default
`2`). Este límite evita que una ráfaga de clientes cree solicitudes ilimitadas; `llama-swap`
continúa siendo la única fuente de verdad para decidir qué modelos pueden convivir en VRAM.

## llama-swap visto desde el daemon

**Turno.** Si el backend es un llama-swap **local** y el daemon tiene `LLAMASWAP_CONFIG` (con el
extra `[llamaswap]`), lee los grupos de esa config en caliente y reparte el backend por **turno**
entre los modelos que chocan: una delegación cuyo modelo desalojaría al que está en uso espera, y el
panel lo enseña como espera local («esperando turno del daemon (en uso: …)»). El turno se pide antes
que la plaza de `MAX_CONCURRENT_REQUESTS`, y una cola que no avanza se destraba sola a los
`LOCAL_DELEGATE_TURN_MAX_S` (600 s) sin llamadas en vuelo. Sin config, con `matrix`, con una config
que llama-swap rechazaría o con un backend remoto, el daemon va sin turno, como antes, y
`local_status` y `doctor` dicen por qué. Solo el daemon reparte: un proceso `stdio` suelto o la Mac
no piden turno, aunque sus peticiones en vuelo sí se ven al decidir la afinidad. Detalle en
[Architecture](Architecture.md#turno-afinidad-y-lentitud) y [Tools](Tools.md#turno-dos-tools-que-no-se-quitan-el-modelo).

**Endpoints para el CLI y `doctor`.** La API key de llama-swap vive en el lanzador del daemon, no en
tu shell, así que `local-delegate llamaswap residency` y `doctor` le preguntan al daemon. Los tres
van detrás del token del puerto (`LOCAL_DELEGATE_WEB_TOKEN`) y **nunca** devuelven `cmd`, cabeceras
ni claves:

| Endpoint | Qué devuelve |
|---|---|
| `GET /api/llamaswap/status` | `llamaswap` (`ok`, `down`, `unknown`) y `detail`; `models` (`id`, `state`, `ttl`); `in_flight` (peticiones en vuelo por modelo, de **cualquier** cliente); `own_delegations` (delegaciones propias vivas); `config_path` (la config que usa el daemon); `watch_config`, `autostart`; y el turno: `turn_active`, `turn_reason` (el motivo de «sin turno») y `turn_detail` (los choques por grupo) |
| `POST /api/llamaswap/watch` | Abre una **vigía de recarga**: se suscribe a `/api/events` de llama-swap con la key del daemon y responde `{"id": …}` cuando ya consumió la carga inicial, así que lo que se escriba después lo ve. `502` con `error` si no puede |
| `GET /api/llamaswap/watch/<id>` | `outcome` (`null` mientras no se sabe; luego `reloaded`, `rejected`, `not_watching`, `down` o `unresolved` si llama-swap empezó a recargar y no terminó en 45 s) y `line`, la línea de llama-swap que lo decidió. `404` si no existe esa vigía |

Si el daemon no responde, el CLI prueba contra llama-swap con `LOCAL_DELEGATE_API_KEY` de su shell;
si tampoco, el estado es «no se sabe», no escribe salvo con `--now` y **no pide la key**.

Para que `llamaswap residency` vea la recarga, llama-swap tiene que correr con `-watch-config`: si
lo arranca el daemon, pon `LLAMASWAP_WATCH_CONFIG=1` en su lanzador (como en el ejemplo de
[Arranque](#arranque)).

## El `Host` de cada petición

El token no es la única puerta. Sin mirar el `Host`, el puerto estaría abierto **a cualquier web
que visites**: con *DNS rebinding*, una página hace que su propio nombre resuelva a `127.0.0.1` y
el navegador la trata como si fuera del mismo origen que el panel. Así leía `/api/events`,
`/api/status`, `/api/system` y `/api/hooks`, y usaba `POST /api/hook/classify` para saber si existe
cualquier fichero y cuánto pesa.

Lo que esa página no puede cambiar es la cabecera `Host`: lleva su nombre, no `127.0.0.1`. Por eso,
desde la 0.42.0, **todo el puerto** —el panel, `/api/*`, `/daemon/status` y `/mcp`, y también la web del modo
`stdio`— responde **421** a un `Host` que no sea:

- `127.0.0.1`, `localhost` o `[::1]`, con cualquier puerto;
- el propio `LOCAL_DELEGATE_WEB_HOST`, si es una interfaz concreta;
- uno de `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS` (separados por comas).

Y responde **403** a una petición con `Origin` de otra web (`http(s)://` de otro host, o `null`):
una página ajena puede mandar un POST directo a `127.0.0.1` sin rebinding, y su `Host` sería válido.

**Si el puerto está detrás de un proxy**, añade el nombre con el que llega. Con `tailscale serve`
es el de la tailnet, y es lo que hace que el enlace al panel de la máquina del backend
(`panel_url`) funcione desde la otra:

```powershell
$env:LOCAL_DELEGATE_WEB_ALLOWED_HOSTS = 'own-pc.tailXXXX.ts.net'
```

La misma lista vale para `/mcp`, que antes tenía su propia comprobación (la del SDK) solo para
loopback: una variable abre los dos sitios a la vez.

Una `LOCAL_DELEGATE_WEB_HOST` **vacía** (o solo con espacios) cuenta como no puesta y vale
`127.0.0.1`: antes una entrada con `"${LOCAL_DELEGATE_WEB_HOST}"` que expandía a nada dejaba el
puerto escuchando en todas las interfaces y sin esta comprobación.

Con `LOCAL_DELEGATE_WEB_HOST=0.0.0.0` y la variable vacía no se comprueba nada —no hay forma de
saber por qué IP llegará la LAN—; con nombres en la variable, se aplica la lista. `*` la desactiva
del todo.

Fuera de loopback y sin token del puerto, el daemon **no arranca**, haya extensiones o no: lo dice
(también en el log de errores del daemon) y sale con el código 78 (configuración), sin relevar a
otro daemon y sin que el servicio instalado lo vuelva a arrancar; la web del modo
stdio tampoco abre el puerto, y `doctor` y `local_status` lo avisan. No hay opción para saltárselo:
quien publique en la red local pone `LOCAL_DELEGATE_WEB_TOKEN`. Con token, `doctor` avisa si
`LOCAL_DELEGATE_ALLOWED_DIRS` está vacía, porque quien tenga el token lee con las tools cualquier
fichero que no esté en la lista protegida. La entrada de desarrollo
(`python -m local_delegate.web.metrics`) solo escucha en loopback, y servir a mano la aplicación del
panel con `uvicorn` no está soportado: ninguna de las dos monta la puerta del puerto.

Esto **no es control de acceso**: un cliente que no sea un navegador manda el `Host` que quiera.
Para eso está el token, abajo.

## Autenticación del puerto

Desde la 0.60.0 el puerto **siempre exige un token**, también en loopback: sin él, cualquier programa
de la máquina podía delegar con la credencial del backend que tiene el daemon y leer el panel.
No hay que hacer nada. Si no hay ninguno, el daemon lo genera al arrancar, lo guarda en el
[almacén del sistema](#el-token-en-el-almacén-del-sistema) y nunca lo muestra. Si no puede guardarlo, no
escucha: lo dice y sale con el código 75, para que el gestor del servicio lo intente más tarde.

Un token propio se pone en el entorno **del daemon**, y manda sobre el del almacén:

```powershell
$env:LOCAL_DELEGATE_WEB_TOKEN = '<un secreto largo y aleatorio>'
```

**Todo** el puerto lo exige: el endpoint MCP, el dashboard y `/api/*`. También la
web que levanta un proceso `stdio` cuando el daemon no está corriendo y el 9393 queda libre: sirve el
mismo panel en el mismo puerto y con el mismo token. El mod, el CLI y `doctor` lo toman solos, y no
les importa qué proceso tiene el puerto. Se acepta de tres formas, porque hay tres clases de cliente:

| Cómo llega | Quién la usa |
| --- | --- |
| `Authorization: Bearer <token>` | clientes MCP, `curl`, el propio CLI |
| `Authorization: Basic <base64(usuario:token)>` | el navegador, la **primera** vez |
| `Cookie: ld_session=…` | el navegador, a partir de la segunda |

Para abrir el panel en el navegador, `local-delegate panel`: entra ya con la sesión iniciada, sin
que veas el token. Deja en la carpeta de datos una página que solo puedes leer tú y que manda al
daemon un código por POST; el código vale una vez y durante un minuto, y ni él ni el token aparecen
en ninguna URL. Con `LOCAL_DELEGATE_WEB_SESSION_DAYS=0` no hay sesión que abrir, y lo dice.
Un navegador instalado con snap puede no tener permiso para leer esa carpeta: ahí, escribe el token a mano.

También se puede escribir el token a mano. En el navegador, el usuario da igual —solo se compara la contraseña— y basta con pegar el token
donde pide la clave: el 401 lleva `WWW-Authenticate`, así que el diálogo sale sin más.

### La sesión del navegador

Basic tiene un problema práctico: el navegador solo lo recuerda mientras la ventana vive, y por
origen exacto. En la práctica el panel volvía a pedir el token al reabrir el navegador, y otra vez
al entrar por `localhost` en lugar de por `127.0.0.1`. Un secreto largo que hay que pegar varias
veces al día es un secreto que se acaba quitando.

Por eso, cuando entras con Basic el daemon te devuelve una cookie de sesión y a partir de ahí no te
pide nada durante **un año**, renovándola en cada visita. No hay pantalla de login, ni estado
guardado en el servidor, ni fichero de sesiones: la cookie lleva su propia fecha de caducidad
firmada con HMAC-SHA256 **usando el token como clave**. De ahí salen tres propiedades:

- no se puede fabricar sin conocer el token;
- no se puede alargar a mano — la fecha va *dentro* de lo firmado;
- **rotar el token echa a todas las sesiones** por el mero hecho de rotarlo.

La cookie es `HttpOnly` y `SameSite=Lax`, que es lo que hace de protección CSRF: una página ajena
no consigue que tu navegador la adjunte a un `fetch` ni a un POST contra el puerto del daemon. No
lleva `Secure` a propósito, porque el daemon habla HTTP plano incluso cuando el TLS lo pone un
proxy delante (`tailscale serve`), y con `Secure` se rompería el acceso directo por `http://<ip>`.

Solo la recibe el navegador: un cliente MCP o el CLI mandan Bearer en cada llamada y no tienen
dónde guardarla.

`LOCAL_DELEGATE_WEB_SESSION_DAYS` cambia la duración; `0` desactiva la sesión y deja la puerta
pidiendo credenciales en cada petición.

Desde la 0.35.0 la cookie se llama `ld_session` (antes `ld_sesion`) y se firma con el prefijo
`ld-session|v1`. Las sesiones abiertas con una versión anterior dejan de valer al actualizar: el
navegador vuelve a pedir el token **una vez**, sin ningún error, y desde ahí sigue como siempre.

### Que los clientes sigan funcionando

El token **nunca se escribe en un fichero de configuración**. Cada cliente lo toma del almacén:

```powershell
local-delegate install --mcp-mode http
```

- **Claude Code** ejecuta `local-delegate token --header` al conectar (`headersHelper`).
- **Codex y opencode** no tienen un comando de cabeceras: su entrada arranca
  `local-delegate desktop-bridge`, el mismo puente stdio de Claude Desktop, que lee el token y habla con
  el daemon. Se conservan los plazos y `omit_tools_from`.

**Las entradas que ya tenías se arreglan solas.** Al arrancar, el daemon busca en Claude Code, Codex y
opencode la entrada `local-delegate` que apunta a él sin credencial, y le pone la suya; lo que cambia
queda en su log (`daemon-errors.log`). No toca una entrada con otra dirección ni una con credencial propia (otra
variable, un token escrito, otro programa), ni un fichero de opencode con comentarios: ese lo dice.
`local-delegate update` hace lo mismo y corrige la ruta si el ejecutable se movió. Los clientes
abiertos lo ven al reiniciarse.

Al **reinstalar** no hace falta ningún flag: cada cliente conserva la credencial que ya tenía.
`--web-token-env` los pasa a todos al almacén, y `--no-web-token-env` quita la credencial a
propósito. Si `local-delegate` corre desde `uvx` o desde un clon, su ruta no dura y no se escribe en
ninguna entrada: instálalo con `uv tool install`.

### El token en el almacén del sistema

El token vive en el almacén de credenciales del sistema, sin dependencias nuevas y sin mostrarlo
nunca:

| Sistema | Almacén | Nombre |
| --- | --- | --- |
| Windows | Administrador de credenciales (credencial genérica, cifrada con DPAPI del usuario, solo en esta máquina) | `local-delegate-web-token` |
| macOS | Llavero (`security`) | servicio `local-delegate-web-token`, cuenta `$USER` |
| Linux | llavero de la sesión por `secret-tool` (libsecret) | atributos `service local-delegate-web-token` y `account $USER` |

En un Linux sin `secret-tool`, o cuyo llavero no responde, va en `~/.config/local-delegate/port-token`, un fichero que
solo puede leer tu usuario; si existe, manda sobre el almacén para todos. Con
`LOCAL_DELEGATE_CREDENTIAL_STORE=file` (contenedores y pruebas) es el único sitio, dentro de la carpeta de
datos, y no se toca ni el almacén ni la configuración de ningún cliente.

Si el almacén existe pero no responde (el Llavero bloqueado), no se escribe en él: podría haber
un token ya. En Linux se genera uno en el fichero, que manda. En Windows y macOS el daemon lo reintenta unos segundos y, si sigue igual, no escucha y lo dice.

Qué hace `install --web-token-env`, en este orden:

- si ya está en el almacén, no lo toca;
- si está en claro en `HKCU\Environment` (Windows), lo copia al almacén, lo vuelve a leer y lo
  compara, y **solo entonces** borra la variable; si algo falla, la variable se queda como estaba y
  la salida lo dice;
- si solo está en el entorno del proceso (un `export` en el perfil del shell), lo copia;
- si no está en ningún sitio, genera uno (`secrets.token_urlsafe`, 43 caracteres) y lo guarda.

El daemon, el puente de Claude Desktop, el CLI y `doctor` lo leen del almacén cuando la variable
no está. La clave del backend (`local-delegate-remote`) se lee igual, del Llavero, del
Administrador de credenciales o de `secret-tool`.

**En Windows, `local-delegate update` quita la variable en claro.** Pasa al almacén las entradas que
la leían y la borra solo cuando el almacén devuelve el mismo valor y ningún cliente la usa, tampoco
Claude Desktop; si alguno la sigue leyendo, la deja y dice cuál. `doctor` avisa, dentro de «autenticación del daemon», mientras el
token siga en claro en el registro, y dice si ya está también en el almacén.

Si el almacén ya tiene **otro** token, no se toca ninguno de los dos: borra el que sobre en el
Administrador de credenciales (o con `secret-tool clear` / `security delete-generic-password`) y
repite.

**Volver a la 0.59.0** funciona: lee el mismo almacén y ya tenía el puente. Dos cosas cambian: su mod
de Claude Code necesita la variable en Windows y Linux, y no conoce el fichero de Linux.

El CLI se autentica con la variable de su entorno o, si falta, con el almacén. Si no lo encuentra, `local-delegate
doctor` lo dice con todas las letras —«nuestro daemon escucha en … pero este entorno no tiene su
token»— en vez de acusar al puerto de estar ocupado por otro proceso.

## Inicio de sesión y rollback

El daemon se registra en el gestor de servicios del usuario de cada sistema, con estos **nombres
canónicos** —los mismos que busca `local-delegate update` para reiniciarlo:

| Sistema | Mecanismo | Nombre |
|---|---|---|
| Windows | Tarea programada *AtLogOn* | `LocalDelegateDaemon` |
| macOS | LaunchAgent | `com.local-delegate.daemon` |
| Linux | `systemd --user` | `local-delegate.service` |

Si el nombre no coincide, `update` no encuentra el servicio y cae al fallback (terminar el proceso
y relanzar `serve` desacoplado), que funciona pero deja el arranque automático sin usar. El comando
debe ejecutarse en **primer plano** dentro del gestor; no hace falta que `local-delegate` se
daemonice a sí mismo.

### El comando `service`

No hace falta escribir las plantillas a mano: `local-delegate service install` registra el daemon
al iniciar sesión con los nombres de la tabla, `service status` dice si está registrado (salida 0
o 1) y si el daemon responde y `service uninstall` lo quita. En Windows crea la tarea con el `pythonw.exe` del entorno,
directo y sin ventana, con `InteractiveToken` (nunca S4U ni «ejecutar aunque el usuario no haya
iniciado sesión»): el token del puerto y la clave del backend se leen del Administrador de
credenciales, y eso solo funciona con la sesión del usuario abierta. En macOS escribe el LaunchAgent
y en Linux la unidad `systemd --user`. Es idempotente: repetir `install` reemplaza lo registrado, y
`local-delegate update` lo encuentra por los mismos nombres. Las secciones siguientes explican lo
que el comando hace por dentro, para quien prefiera registrarlo a mano.

`service stop` para el daemon de verdad, el servicio y el proceso, y comprueba que su puerto dejó de
responder; `service start` lo arranca por el mismo mecanismo (o desacoplado si no hay servicio) y
espera a que responda. Parar el servicio a mano no basta: en Windows `schtasks /End` puede dejar vivo
el proceso. `service stop` solo termina el proceso que el propio daemon confirmó en `/api/daemon` y que además
es quien escucha en el puerto (en Linux esa comprobación necesita `lsof` o `ss`; sin ella avisa y no termina
nada), y
sale con 0 si quedó parado (también si ya lo estaba) o con 1 si sigue arriba o si otro proceso ocupa
el puerto. `service start` sale con 0 si el daemon responde. Ninguno toca el backend de inferencia.
En macOS, `stop` descarga el LaunchAgent y `start` (o `update`) lo vuelve a cargar. `service uninstall` primero para el daemon igual que
`stop` y después quita el registro; también para un daemon que respondía sin servicio registrado. Si
tras intentarlo el daemon sigue respondiendo, no quita nada y sale con 1, para que puedas cerrarlo y
repetir.

### Actualizar el paquete

Si instalaste con `uv tool`, para el daemon antes de reinstalar. En Windows, con el daemon en marcha
la reinstalación falla con «Acceso denegado» y puede dejar la herramienta a medio quitar.

```bash
local-delegate service stop
uv tool upgrade local-delegate-mcp
local-delegate update
```

Si instalaste con una versión fija o con extras, cambia la segunda línea por el
`uv tool install` que corresponda (ver
[Solución de problemas](Troubleshooting.md)). `update` repone hooks, skill y bloques que quedaron
desfasados y vuelve a levantar el daemon si algún cliente lo usa; si no lo usa ninguno, arráncalo con
`local-delegate service start`.

### Windows sin ventana visible

Una tarea marcada como `Hidden` queda oculta en el Programador de tareas, pero un ejecutable de
consola aún puede mostrar una ventana. Hay dos casos según necesites o no descifrar un secreto.

**Caso simple (sin backend autenticado).** Usa el `pythonw.exe` del entorno donde está instalado
`local-delegate`. Al pertenecer al subsistema GUI, nunca crea consola:

```powershell
$pythonw = 'C:\ruta\al\entorno\Scripts\pythonw.exe'
$action = New-ScheduledTaskAction `
  -Execute $pythonw `
  -Argument '-m local_delegate serve --log-level warning' `
  -WorkingDirectory 'C:\ruta\al\workspace'
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'LocalDelegateDaemon' -Action $action `
  -Trigger $trigger -Settings $settings -Description 'Daemon MCP local compartido' -Force
```

**Caso con secreto DPAPI.** Si el backend está autenticado, la acción ya no puede ser `pythonw`
directo: hace falta un launcher de PowerShell que importe el `SecureString` antes de arrancar el
daemon (ver [Remote-backend](Remote-backend.md)). Ese launcher **reintroduce la ventana**, y
`-WindowStyle Hidden` no la evita:

- `powershell.exe` pertenece al subsistema de consola, así que Windows le crea una consola al
  lanzarlo en una tarea con `LogonType = InteractiveToken`.
- En Windows 11 el terminal por defecto («Que Windows decida», `DelegationConsole` /
  `DelegationTerminal` a GUID nulo en `HKCU:\Console\%%Startup`) es Windows Terminal, que **ignora
  la petición `SW_HIDE`** al recibir el *handoff* de la consola. La ventana aparece igual, titulada
  con la ruta cruda del `.exe`.
- `Settings.Hidden` no interviene: solo oculta la tarea en la lista del Programador.

La solución es envolver el launcher en `conhost --headless`, que crea un pseudoconsole sin ventana:

```powershell
$ps1exe  = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$conhost = "$env:SystemRoot\System32\conhost.exe"
$arg = '--headless ' + $ps1exe +
       ' -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "C:\ruta\al\launcher.ps1"'
$action = New-ScheduledTaskAction -Execute $conhost -Argument $arg `
  -WorkingDirectory 'C:\ruta\al\workspace'
Set-ScheduledTask -TaskName 'LocalDelegateDaemon' -Action $action
```

Mantén `LogonType = InteractiveToken`. La alternativa de pasar la tarea a «ejecutar tanto si el
usuario inició sesión como si no» también elimina la ventana —corre en la sesión 0—, pero solo
sirve guardando la contraseña de la cuenta: la variante S4U no desbloquea el master key DPAPI del
usuario y el `Import-Clixml` del launcher falla.

Si el launcher hace `WaitForExit()` sobre el daemon, la ventana no era un parpadeo sino
persistente. Al cerrarla a mano el daemon sobrevive huérfano, pero la tarea registra
`LastTaskResult = 0xC000013A` (`STATUS_CONTROL_C_EXIT`); es la firma de este problema.

La tarea es de **Windows a nivel del usuario**. No pertenece a Codex ni a Claude Code: se inicia
una vez al entrar en Windows y atiende a todos los clientes por la misma URL. `IgnoreNew` y el lock
interno del daemon son dos defensas contra instancias duplicadas.

### macOS: LaunchAgent

El label **debe** ser `com.local-delegate.daemon`. Guarda esto en
`~/Library/LaunchAgents/com.local-delegate.daemon.plist`, sustituyendo las dos rutas:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.local-delegate.daemon</string>
  <key>ProgramArguments</key>
  <array>
    <string>/ruta/al/entorno/bin/python3</string>
    <string>-m</string>
    <string>local_delegate</string>
    <string>serve</string>
    <string>--log-level</string>
    <string>warning</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>LOCAL_DELEGATE_SUPERVISOR</key>
    <string>launchd</string>
  </dict>
  <key>KeepAlive</key>
  <dict>
    <key>SuccessfulExit</key>
    <false/>
  </dict>
  <key>StandardOutPath</key>
  <string>/tmp/local-delegate.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/local-delegate.err</string>
</dict>
</plist>
```

Se carga y se comprueba así:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.local-delegate.daemon.plist
launchctl print gui/$(id -u)/com.local-delegate.daemon   # lo que consulta `update`
```

Para reiniciarlo a mano, el mismo comando que usa `update`:

```bash
launchctl kickstart -k gui/$(id -u)/com.local-delegate.daemon
```

`KeepAlive` con `SuccessfulExit` en falso hace que launchd lo reponga si muere por un fallo, y no
si termina bien. launchd no sabe apartar un código de salida, así que `LOCAL_DELEGATE_SUPERVISOR`
le dice al daemon quién lo lanza: si se niega por su configuración (fuera de loopback sin token
del puerto) deja el motivo en su log y termina bien, y launchd no lo
relanza sin fin. Es lo mismo que escribe `local-delegate service install`. Por lo mismo, si al
arrancar ya responde otro daemon (uno lanzado a mano o por `update`), bajo launchd no termina bien
sino pidiendo otro intento (código 75), para que el servicio lo retome cuando ese otro se vaya.

Si el backend está autenticado, la key no puede
ir en el plist. **Guárdala en el Llavero** y el daemon la lee él mismo cuando la variable no está
en su entorno (que, lanzado por launchd, no tiene nada de tu `~/.zshrc`). Lo mismo vale para el
token del puerto:

```bash
security add-generic-password -U -a "$USER" -s local-delegate-remote -w      # clave del backend
security add-generic-password -U -a "$USER" -s local-delegate-web-token -w   # token del puerto
```

Con `-w` al final, `security` pide el valor por teclado: no queda en el historial del shell. `-U`
lo sustituye si ya existía. El orden es siempre el mismo: primero la variable de entorno y, si
falta, el Llavero, con un tope de 3 s (un Llavero bloqueado puede dejar a `security` esperando un
diálogo) y una sola consulta por proceso: si cambias el valor, reinicia el daemon con
`launchctl kickstart -k`. Detalle y diagnóstico en [Backend remoto](Remote-backend.md#credenciales-en-el-llavero-claude-code-y-claude-desktop).

### Linux: `systemd --user`

La unidad **debe** llamarse `local-delegate.service`. En
`~/.config/systemd/user/local-delegate.service`:

```ini
[Unit]
Description=Daemon MCP local compartido (local-delegate)
After=network.target

[Service]
Type=simple
ExecStart=/ruta/al/entorno/bin/python3 -m local_delegate serve --log-level warning
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=78

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now local-delegate.service
systemctl --user cat local-delegate.service    # lo que consulta `update`
systemctl --user restart local-delegate.service
```

`RestartPreventExitStatus=78` deja parado al daemon que se niega por su configuración (fuera de
loopback sin token del puerto): volvería a negarse en cada arranque. Un
daemon que muere por otro motivo sí se repone.

Si el daemon tiene que sobrevivir al cierre de sesión, habilita *lingering* para tu usuario con
`loginctl enable-linger $USER`; sin eso systemd cierra los servicios de usuario al salir.

### Qué significa «DAEMON MCP» en el dashboard

La tabla «Procesos del backend» muestra el daemon, `llama-swap` y los procesos `llama-server`
detectados. La insignia `DAEMON MCP` marca el proceso servidor compartido; debe existir una sola
fila con esa insignia. No cuenta sesiones de Codex/Claude ni conexiones HTTP. Una sesión nueva no
debe crear otra fila: solo abre otra conexión al mismo daemon.

Con el backend en otra máquina, la tarjeta lleva una fila **Backend** con el host como enlace al
panel de esa máquina (mismo host, puerto web del daemon; pide el token de aquella máquina), y la
tabla de procesos se oculta si aquí no hay ninguno. Donde no se miden RAM y VRAM (hoy, macOS) la
fila **RAM / VRAM** dice «—», y sin lista de procesos, la fila **Procesos** también. La explicación
está en el botón ⓘ de la tarjeta, no en ella.

Rollback: detén el servicio/tarea y restaura en cada cliente el bloque `command`/`args` de `stdio`:

```json
{"command":"uvx","args":["local-delegate-mcp"]}
```

El modo `stdio` continúa soportado; no depende del daemon HTTP.
